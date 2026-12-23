"""Ranking, out-of-sample measure, block bootstrap and placebo. Markouts are the passive side's, in bp: low means toxic."""
import numpy as np, pandas as pd
import config as C

D0 = 10          # weight, in one-minute clusters, of the contract-wide variance inside each address's variance


def weights(df, caps=None):
    caps = df.groupby('coin').ntl.quantile(C.CAP_Q) if caps is None else caps
    return np.minimum(df.ntl, df.coin.map(caps).fillna(caps.median())).to_numpy(float), caps


def demean(df, w, y, by):
    """Subtract the weighted mean of each group."""
    k = df.groupby(by, sort=False).ngroup().to_numpy()
    return y-(np.bincount(k, w*y)/np.bincount(k, w))[k]


def shrink(ybar, v, mult=None):
    """Normal-normal empirical Bayes, prior variance by the DerSimonian-Laird moment estimator."""
    ok = np.isfinite(ybar) & np.isfinite(v) & (v > 0)
    p, y = 1/v[ok], ybar[ok]
    mu = (p*y).sum()/p.sum()
    tau2 = max(0., ((p*(y-mu)**2).sum()-(ok.sum()-1))/(p.sum()-(p**2).sum()/p.sum()))
    q = 1/(v[ok]+tau2)
    mu = (q*y).sum()/q.sum()
    out = np.full(len(ybar), np.nan)
    b = tau2/(tau2+v[ok])
    out[ok] = mu+(b if tau2 > 0 else 1e-9/v[ok])*(y-mu)
    return out, mu, tau2


class Panel:
    """Orders of one period reduced to one-minute clusters per address, so that a bootstrap draw is a few bincounts."""
    def __init__(s, df, y, w, n_addr):
        k = pd.DataFrame({'a': df.addr.to_numpy(), 'c': df.coin.to_numpy(), 'm': df.time.to_numpy()//60_000, 'w': w, 'wy': w*y, 'n': 1})
        g = k.groupby(['a', 'c', 'm'], sort=False).sum().reset_index()
        s.a, s.w, s.wy, s.n, s.N = g.a.to_numpy(), g.w.to_numpy(), g.wy.to_numpy(), g.n.to_numpy(), n_addr
        s.minute = g.m.to_numpy()
        s.blocks, s.b = np.unique(g.m.to_numpy()*60_000//C.BLOCK_MS, return_inverse=True)
        cy = s.wy/s.w
        c = g.c.astype('category').cat.codes.to_numpy()
        s.sig2 = (np.bincount(c, s.w*cy**2)/np.bincount(c, s.w))[c]

    def draw(s, rng):
        nb = len(s.blocks)
        return np.bincount(rng.integers(0, nb, nb), minlength=nb)[s.b].astype(float)

    def agg(s, m=None):
        """Per address: weight, mean, variance of the mean, orders, distinct minutes."""
        m = np.ones(len(s.a)) if m is None else m
        f = lambda x: np.bincount(s.a, m*x, s.N)
        W, K = f(s.w), f(1.)
        with np.errstate(all='ignore'):
            y = f(s.wy)/W
            r = s.wy-s.w*y[s.a]
            own = f(r**2)/W**2*K/(K-1)
            pool = f(s.w**2*s.sig2)/W**2
            v = np.where(K > 1, (D0*pool+(K-1)*np.nan_to_num(own))/(D0+K-1), pool)
        return W, y, v, f(s.n), K


def rank(p1, m=None, elig=None):
    W, y, v, n, K = p1.agg(m)
    if elig is None:
        mins = pd.DataFrame({'a': p1.a, 'm': p1.minute}).drop_duplicates().groupby('a').size().reindex(range(p1.N), fill_value=0).to_numpy()
        elig = (n >= C.MIN_ORDERS) & (mins >= C.MIN_MINUTES)
    e = elig & (W > 0)
    sc = np.full(p1.N, np.nan)
    sc[e], mu, tau2 = shrink(y[e], v[e])
    q = np.zeros(p1.N, int)                                   # 0 unranked, 1 benign ... 5 toxic
    i = np.flatnonzero(np.isfinite(sc)); o = i[np.argsort(-sc[i], kind='stable')]
    q[o] = np.minimum(np.arange(len(o))*C.Q//max(len(o), 1), C.Q-1)+1
    return dict(score=sc, q=q, elig=elig, mu=mu, tau2=tau2, y=y, v=v, n=n, W=W)


def spearman(a, b):
    ok = np.isfinite(a) & np.isfinite(b)
    if ok.sum() < 8:
        return np.nan
    r = lambda x: pd.Series(x).rank().to_numpy()
    return np.corrcoef(r(a[ok]), r(b[ok]))[0, 1]


def measure(q, score, W, S, n):
    """Period-2 numbers from address sums. `widen`: what the toxic fifth would have to pay on top; `refuse`: gain of the remaining flow."""
    k, w = np.bincount(q, S, C.Q+1), np.bincount(q, W, C.Q+1)
    with np.errstate(all='ignore'):
        by, inn = k/w, slice(1, C.Q)
        widen = k[inn].sum()/w[inn].sum()-by[C.Q]
        refuse = (k.sum()-k[C.Q])/(w.sum()-w[C.Q])-k.sum()/w.sum()
        rho = spearman(score, np.where(n >= C.MIN_ORDERS, S/W, np.nan))
    return dict(widen=widen, refuse=refuse, rho=rho, by=by, share=w/w.sum(), top_bottom=by[1]-by[C.Q])


def evaluate(d1, d2, col, by=('coin',), draws=C.DRAWS, seed=C.SEED, drop_addr=None, full=True, keep_draws=False):
    """Rank on d1, measure on d2. `by` is the set of keys whose weighted mean is removed inside each period."""
    d1, d2 = d1[d1[col].notna()], d2[d2[col].notna()]
    d2 = d2[d2.coin.isin(d1.coin.unique())]
    if drop_addr is not None:
        d1, d2 = d1[~d1.addr.isin(drop_addr)], d2[~d2.addr.isin(drop_addr)]
    ids = np.unique(np.r_[d1.addr.to_numpy(), d2.addr.to_numpy()])
    d1, d2 = d1.assign(addr=np.searchsorted(ids, d1.addr)), d2.assign(addr=np.searchsorted(ids, d2.addr))
    w1, caps = weights(d1); w2, _ = weights(d2, caps)
    by = list(by)
    p1 = Panel(d1, demean(d1, w1, d1[col].to_numpy(float), by), w1, len(ids))
    p2 = Panel(d2, demean(d2, w2, d2[col].to_numpy(float), by), w2, len(ids))
    r = rank(p1)
    W2, y2, v2, n2, _ = p2.agg()
    S2 = np.nan_to_num(y2)*W2
    res = measure(r['q'], r['score'], W2, S2, n2)
    e = r['q'] > 0
    W1, y1 = r['W'], r['y']
    res.update(n_ranked=int(e.sum()), n_both=int((e & (n2 >= C.MIN_ORDERS)).sum()), n_present=int((e & (n2 > 0)).sum()), n_addr=len(ids),
               blocks1=len(p1.blocks), blocks2=len(p2.blocks), orders1=len(d1), orders2=len(d2), tau=float(np.sqrt(r['tau2'])),
               insample=[float(np.nansum((y1*W1)[r['q'] == k])/W1[r['q'] == k].sum()) if (r['q'] == k).any() else np.nan for k in range(C.Q+1)],
               reliability=float(np.nanmedian(r['tau2']/(r['tau2']+r['v'][e]))) if e.any() else np.nan)
    if full:
        rng = np.random.default_rng(seed)
        keys = ('widen', 'refuse', 'rho', 'top_bottom')
        both, cond, byq = [], [], []
        for _ in range(draws):
            m2 = p2.draw(rng)
            f = lambda x: np.bincount(p2.a, m2*x, p2.N)
            W, S, n = f(p2.w), f(p2.wy), f(p2.n)
            a = measure(r['q'], r['score'], W, S, n)
            z = rank(p1, p1.draw(rng), r['elig'])
            b = measure(z['q'], z['score'], W, S, n)
            cond.append([a[k] for k in keys]); both.append([b[k] for k in keys]); byq.append(a['by'])
        for nme, x in (('ci', both), ('ci_fixed_ranking', cond)):
            x = np.array(x); res[nme] = {k: [float(t) for t in np.nanpercentile(x[:, i], [2.5, 97.5])] for i, k in enumerate(keys)}
        res['se'] = {k: float(np.nanstd(np.array(cond)[:, i])) for i, k in enumerate(keys)}
        res['by_ci'] = np.nanpercentile(np.array(byq), [2.5, 97.5], axis=0).T.tolist()
        i, pl = np.flatnonzero(e), []
        for _ in range(draws):
            pm = rng.permutation(i); q, s = r['q'].copy(), r['score'].copy()
            q[i], s[i] = r['q'][pm], r['score'][pm]
            z = measure(q, s, W2, S2, n2); pl.append([z[k] for k in keys])
        pl = np.array(pl)
        res['p_placebo'] = {k: float((1+np.nansum(pl[:, j] >= res[k]))/(1+np.isfinite(pl[:, j]).sum())) for j, k in enumerate(keys)}
        res['placebo_band'] = {k: [float(t) for t in np.nanpercentile(pl[:, j], [2.5, 97.5])] for j, k in enumerate(keys)}
    res['by'], res['share'] = res['by'].tolist(), res['share'].tolist()
    detail = pd.DataFrame({'addr': ids, 'q': r['q'], 'score': r['score'], 'raw1': y1, 'w1': W1, 'n1': r['n'], 'raw2': y2, 'w2': W2, 'n2': n2})
    return (res, detail, dict(both=both, fixed=cond, placebo=pl)) if keep_draws else (res, detail)
