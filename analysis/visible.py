"""What the maker can see when the identity is hidden: a ridge regression of the markout on order and book features, fitted on the ranking period only."""
import numpy as np, pandas as pd
from analysis import core

BASE = ['size_rel', 'size_depth', 'levels', 'burst1', 'burst10', 'opp10', 'ret1', 'ret10', 'imb', 'spread']
SHARES = (.05, .10, .20, .30, .50)


class Visible:
    def fit(s, d, w, y, hour=True, lam=1e-3):
        s.hour = hour
        s.med = d.groupby('coin').ntl.median()
        g = pd.Series(y).groupby(d.coin.to_numpy())
        s.lo, s.hi = g.quantile(.005), g.quantile(.995)
        c = d.coin
        yc = np.clip(y, c.map(s.lo), c.map(s.hi)).to_numpy(float)
        s.sd = pd.Series(yc).groupby(c.to_numpy()).std()
        X = s.raw(d)
        q = X.groupby(c.to_numpy())
        s.mu, s.sg = q.mean(), q.std().replace(0, 1).fillna(1)
        Z = np.c_[np.ones(len(d)), s.z(X, c)]
        t = yc/c.map(s.sd).to_numpy(float); v = w/w.mean()
        A = (Z*v[:, None]).T@Z/len(Z); A[np.arange(1, len(A)), np.arange(1, len(A))] += lam
        s.b = np.linalg.solve(A, (Z*v[:, None]).T@t/len(Z))
        return s

    def raw(s, d):
        X = d[[f for f in BASE if f != 'size_rel']].astype(float).copy()
        X['size_rel'] = np.log(d.ntl/d.coin.map(s.med).astype(float))
        if s.hour:
            a = (d.time.to_numpy() % 86_400_000)/86_400_000*2*np.pi
            X['hour_sin'], X['hour_cos'] = np.sin(a), np.cos(a)
        s.names = list(X.columns)
        return X

    def z(s, X, c):
        k = c.to_numpy()
        return np.clip((X.to_numpy()-s.mu.loc[k].to_numpy())/s.sg.loc[k].to_numpy(), -4, 4)

    def predict(s, d):
        return (s.b[0]+s.z(s.raw(d), d.coin)@s.b[1:])*d.coin.map(s.sd).to_numpy(float)


def frontier(pred, y, w, shares=SHARES):
    """Gain in the mean markout of the remaining flow when the worst predicted share of the flow is refused. y is already centred by contract."""
    o = np.argsort(pred, kind='stable'); cw = np.cumsum(w[o])/w.sum(); cs = np.cumsum((w*y)[o]); tot, W = cs[-1], w.sum()
    out = []
    for q in shares:
        i = min(np.searchsorted(cw, q), len(o)-2)
        out.append((tot-cs[i])/(W*(1-cw[i]))-tot/W)
    return out


def compare(d1, d2, col, hour=True):
    """Identity, visible features, and both, on the same orders of period 2."""
    d1, d2 = d1[d1[col].notna()].reset_index(drop=True), d2[d2[col].notna()].reset_index(drop=True)
    d2 = d2[d2.coin.isin(d1.coin.unique())].reset_index(drop=True)
    d1, d2 = (d.fillna({f: 0. for f in BASE if f in d}) for d in (d1, d2))
    w1, caps = core.weights(d1); w2, _ = core.weights(d2, caps)
    y1, y2 = (core.demean(d, w, d[col].to_numpy(float), ['coin']) for d, w in ((d1, w1), (d2, w2)))
    m = Visible().fit(d1, w1, y1, hour); p1, p2 = m.predict(d1), m.predict(d2)
    ids = np.unique(np.r_[d1.addr.to_numpy(), d2.addr.to_numpy()]); a1, a2 = np.searchsorted(ids, d1.addr), np.searchsorted(ids, d2.addr)
    x1 = d1.assign(addr=a1)
    r = core.rank(core.Panel(x1, y1, w1, len(ids)))
    z = core.rank(core.Panel(x1, core.demean(d1, w1, y1-p1, ['coin']), w1, len(ids)))
    known = np.where(np.isfinite(r['score']), r['score'], r['mu'])[a2]
    extra = np.where(np.isfinite(z['score']), z['score'], z['mu'])[a2]
    f = lambda p: frontier(p, y2, w2)
    # address level: does the visible score reproduce the ranking?
    W = np.bincount(a1, w1, len(ids)); mean_p = np.bincount(a1, w1*p1, len(ids))/np.where(W > 0, W, 1)
    e = r['q'] > 0
    q5 = r['q'][a2] == 5
    share5 = w2[q5].sum()/w2.sum()
    # residual widening: toxic fifth against the other ranked addresses once visible features are removed
    res2 = core.demean(d2, w2, y2-p2, ['coin'])
    g = lambda v, k: (v*w2)[k].sum()/w2[k].sum()
    q14 = (r['q'][a2] > 0) & ~q5
    zz = (pd.Series(y2) - pd.Series(p2)).to_numpy()
    return dict(shares=list(SHARES), identity=f(known), visible=f(p2), both=f(p2+extra), share5=float(share5), visible_at_share5=float(frontier(p2, y2, w2, (share5,))[0]),
                identity_at_share5=float(frontier(known, y2, w2, (share5,))[0]), rho_addr=float(core.spearman(np.where(e, r['score'], np.nan), np.where(e, mean_p, np.nan))),
                widen=float(g(y2, q14)-g(y2, q5)), widen_residual=float(g(res2, q14)-g(res2, q5)),
                r2=float(1-(w2*zz**2).sum()/(w2*y2**2).sum()), coef=dict(zip(m.names, [float(t) for t in m.b[1:]])))
