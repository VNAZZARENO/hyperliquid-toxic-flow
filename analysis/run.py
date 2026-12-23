"""Archive test. Steps: `orders` (one file a day), `pairs` (rank on day J, measure on J+1), `pool` (28 pairs together). Each step caches its parts."""
import json, os, sys, time
import numpy as np, pandas as pd
import config as C
from analysis import core, tape, visible
from analysis.archive import days

def save(path, writer):
    """Write aside, force to disk, rename: a power cut leaves either the old file or the new one."""
    t = path.with_name('.tmp_'+path.name); writer(t)
    with open(t, 'rb') as f: os.fsync(f.fileno())
    os.replace(t, path)


PAIRS, KEYS = C.DB/'pairs', ('widen', 'refuse', 'rho', 'top_bottom')
B_MAIN, B_SIDE, LAGS = 500, 100, (2, 3, 5, 7, 10)


def make_orders():
    v = json.loads((C.OUT/'mid_reconstruction.json').read_text())['chosen']
    for day in days():
        q = C.DB/f'orders_{day}.parquet'
        if q.exists():
            continue
        o = tape.day_orders(pd.read_parquet(C.DB/f'fills_{day}.parquet'), pd.read_parquet(C.DB/f'book_{day}.parquet'), v)
        f = o.select_dtypes('float').columns.difference(['time'])
        o[f] = o[f].astype(np.float32)
        save(q, lambda t: o.to_parquet(t, compression='zstd')); print(time.strftime('%T'), day, len(o), o.addr.nunique(), flush=True)


def load(day, cols=None):
    d = pd.read_parquet(C.DB/f'orders_{day}.parquet', columns=cols)
    return d[~d.liq].reset_index(drop=True)              # identified liquidations are described apart


def raw_levels(d1, d2, det, col):
    """Raw markout, without contract centring, by fifth on day 2."""
    d2 = d2[d2[col].notna()]; _, caps = core.weights(d1); w, _ = core.weights(d2, caps)
    q = d2.addr.map(det.set_index('addr').q).fillna(0).to_numpy(int)
    f = lambda y: (np.bincount(q, w*y, 6)/np.bincount(q, w, 6)).tolist()
    y = d2[col].to_numpy(float)
    return dict(raw_by=f(y), raw_all=float((w*y).sum()/w.sum()), half_by=f(d2.half.to_numpy(float)), half_all=float((w*d2.half).sum()/w.sum()),
                quoted_all=float((w*d2.quoted).sum()/w.sum()), ntl_share=(np.bincount(q, d2.ntl, 6)/d2.ntl.sum()).tolist())


def pair(i, D):
    f = PAIRS/f'{D[i]}.json'
    if f.exists():
        return
    t0 = time.time()
    d1, d2 = load(D[i]), load(D[i+1]); r = dict(day1=D[i], day2=D[i+1], horizons={}, coins={}, robust={})
    draws = {}
    for h in C.HORIZONS:
        n = B_MAIN if h == C.MAIN else B_SIDE
        z, det, dr = core.evaluate(d1, d2, f'm_{h}', draws=n, seed=C.SEED+i, keep_draws=True)
        r['horizons'][h] = z | raw_levels(d1, d2, det, f'm_{h}'); draws |= {f'{k}_{h}': np.array(v) for k, v in dr.items()}
        if h == C.MAIN:
            save(PAIRS/f'detail_{D[i]}.parquet', lambda t: det.assign(q=det.q.astype(np.int8)).to_parquet(t))
            main = det
    for h in ('1m', '5m'):                                # recorded book snapshot instead of the rebuilt mid
        r['horizons'][f'book_{h}'] = core.evaluate(d1, d2, f'book_{h}', full=False)[0]
    m = f'm_{C.MAIN}'
    both = pd.concat([d1.assign(p=1), d2.assign(p=2)], ignore_index=True)
    both['blk'], both['trend'] = both.time//C.BLOCK_MS, both.s
    r['robust']['side_time_effect'] = core.evaluate(both[both.p == 1], both[both.p == 2], m, by=('coin', 's', 'blk'), full=False)[0]
    r['robust']['no_twap'] = core.evaluate(d1[~d1.twap], d2[~d2.twap], m, full=False)[0]
    # influence of one address: the one whose removal lowers the widening most, searched among the ten heaviest contributors of the toxic fifth
    k = main[main.q == 5].assign(c=lambda x: x.raw2*x.w2).nsmallest(10, 'c').addr
    drop = [core.evaluate(d1, d2, m, full=False, drop_addr=[a])[0]['widen'] for a in k]
    r['robust']['worst_single_address'] = float(np.min(drop)) if drop else None
    r['robust']['per_contract_unit'] = core.evaluate(*[d.assign(z=d[m]/d.coin.map(d1.groupby('coin')[m].std())) for d in (d1, d2)], 'z', full=False)[0]['widen']
    for c in sorted(d2.coin.unique()):
        a, b = d1[d1.coin == c], d2[d2.coin == c]
        r['coins'][c] = {}
        for h in C.HORIZONS:
            z, det = core.evaluate(a, b, f'm_{h}', full=False)[:2]
            r['coins'][c][h] = z | raw_levels(a, b, det, f'm_{h}')
    r['lags'] = {L: {h: core.evaluate(d1, load(D[i+L]), f'm_{h}', full=False)[0] for h in (C.MAIN, '1m')} for L in LAGS if i+L < len(D)}
    r['visible'] = visible.compare(d1, d2, m)
    save(PAIRS/f'draws_{D[i]}.npz', lambda t: np.savez_compressed(t, **draws))
    save(f, lambda t: t.write_text(json.dumps(r))); print(time.strftime('%T'), D[i], round(time.time()-t0), 's', {k: round(r['horizons'][C.MAIN][k], 3) for k in KEYS}, flush=True)


def ci(x, q=(2.5, 97.5)):
    return [float(t) for t in np.nanpercentile(x, q)]


def day_ci(x, rng, L=3, B=20_000):
    """Mean of consecutive pairs, moving blocks of three pairs because neighbours share a day."""
    x = np.asarray(x, float); n = len(x); k = int(np.ceil(n/L))
    s = rng.integers(0, n-L+1, (B, k))[:, :, None]+np.arange(L)
    return ci(np.nanmean(x[s.reshape(B, -1)[:, :n]], axis=1))


def widest(a, b): return [min(a[0], b[0]), max(a[1], b[1])]


def pool():
    D = days(); P = [json.loads((PAIRS/f'{d}.json').read_text()) for d in D[:-1]]
    Z = [np.load(PAIRS/f'draws_{d}.npz') for d in D[:-1]]
    rng = np.random.default_rng(C.SEED); out = dict(n_pairs=len(P), first=D[0], last=D[-1], horizons={}, coins={}, robust={}, lags={})
    get = lambda f: np.array([f(p) for p in P], float)
    for h in C.HORIZONS:
        o = {}
        for j, k in enumerate(KEYS):
            x = get(lambda p: p['horizons'][h][k])
            within = ci(np.mean([z[f'both_{h}'][:, j] for z in Z], axis=0)); fixed = ci(np.mean([z[f'fixed_{h}'][:, j] for z in Z], axis=0)); across = day_ci(x, rng)
            pl = np.nanmean([z[f'placebo_{h}'][:, j] for z in Z], axis=0)
            o[k] = dict(mean=float(np.nanmean(x)), ci=widest(fixed, across), ci_blocks=fixed, ci_blocks_rerank=within, ci_days=across, p_placebo=float((1+(pl >= np.nanmean(x)).sum())/(1+len(pl))),
                        placebo_band=ci(pl), positive=int((x > 0).sum()), min=float(np.nanmin(x)), max=float(np.nanmax(x)), se_days=float(np.nanstd(x, ddof=1)/np.sqrt(len(x))), by_pair=x.tolist())
        for k in ('by', 'insample', 'raw_by', 'half_by', 'share', 'ntl_share'):
            a = get(lambda p: p['horizons'][h][k]); o[k] = a.mean(0).tolist(); o[k+'_ci'] = [day_ci(a[:, i], rng) for i in range(6)]
        for k in ('raw_all', 'half_all', 'quoted_all', 'n_ranked', 'n_both', 'n_present', 'n_addr', 'orders2', 'blocks2', 'tau', 'reliability'):
            o[k] = float(get(lambda p: p['horizons'][h][k]).mean())
        out['horizons'][h] = o
    for h in ('book_1m', 'book_5m'):
        out['horizons'][h] = {k: dict(mean=float((x := get(lambda p: p['horizons'][h][k])).mean()), ci=day_ci(x, rng), positive=int((x > 0).sum())) for k in KEYS}
    for k in ('side_time_effect', 'no_twap'):
        out['robust'][k] = {q: dict(mean=float((x := get(lambda p: p['robust'][k][q])).mean()), ci=day_ci(x, rng), positive=int((x > 0).sum())) for q in KEYS}
    x = get(lambda p: p['robust']['worst_single_address']); out['robust']['worst_single_address'] = dict(mean=float(x.mean()), ci=day_ci(x, rng), positive=int((x > 0).sum()))
    x = get(lambda p: p['robust']['per_contract_unit']); out['robust']['per_contract_unit'] = dict(mean=float(x.mean()), ci=day_ci(x, rng), positive=int((x > 0).sum()))
    x = get(lambda p: p['horizons'][C.MAIN]['widen']); i = int(np.argmax(x)); out['robust']['without_best_pair'] = dict(day=D[i], mean=float(np.delete(x, i).mean()), ci=day_ci(np.delete(x, i), rng))
    for c in P[0]['coins']:
        out['coins'][c] = {}
        for h in C.HORIZONS:
            q = [p['coins'][c][h] for p in P if c in p['coins']]
            g = lambda k: np.array([z[k] for z in q], float)
            out['coins'][c][h] = {k: dict(mean=float(np.nanmean(g(k))), ci=day_ci(g(k), rng), positive=int((g(k) > 0).sum()), n=len(q)) for k in KEYS} | {
                k: np.nanmean(g(k), 0).tolist() for k in ('by', 'insample', 'raw_by', 'half_by', 'share')} | {k: float(np.nanmean(g(k))) for k in ('n_ranked', 'n_both', 'raw_all', 'half_all', 'quoted_all', 'orders2')}
    for h in (C.MAIN, '1m'):
        out['lags'][h] = {1: out['horizons'][h]['widen'] | {'rho': out['horizons'][h]['rho']['mean']}}
        for L in LAGS:
            q = [p['lags'][str(L)][h] for p in P if str(L) in p['lags']]; x = np.array([z['widen'] for z in q])
            out['lags'][h][L] = dict(mean=float(x.mean()), ci=day_ci(x, rng), n=len(x), rho=float(np.mean([z['rho'] for z in q])), present=float(np.mean([z['n_present']/z['n_ranked'] for z in q])))
    v = {k: np.array([p['visible'][k] for p in P]) for k in ('identity', 'visible', 'both')}
    out['visible'] = {'shares': P[0]['visible']['shares']} | {k: dict(mean=a.mean(0).tolist(), ci=[day_ci(a[:, i], rng) for i in range(a.shape[1])]) for k, a in v.items()}
    out['visible']['both_minus_visible'] = dict(mean=(v['both']-v['visible']).mean(0).tolist(), ci=[day_ci((v['both']-v['visible'])[:, i], rng) for i in range(v['both'].shape[1])])
    for k in ('share5', 'visible_at_share5', 'identity_at_share5', 'rho_addr', 'widen', 'widen_residual', 'r2'):
        x = get(lambda p: p['visible'][k]); out['visible'][k] = dict(mean=float(x.mean()), ci=day_ci(x, rng))
    out['visible']['coef'] = {k: float(np.mean([p['visible']['coef'][k] for p in P])) for k in P[0]['visible']['coef']}
    (C.OUT/'archive_results.json').write_text(json.dumps(out, indent=1))
    M = out['horizons'][C.MAIN]
    for k in KEYS:
        print(k, {a: np.round(M[k][a], 3).tolist() for a in ('mean', 'ci', 'ci_blocks_rerank', 'ci_days', 'p_placebo', 'positive', 'min')})
    print('by', np.round(M['by'], 2), 'raw', np.round(M['raw_by'], 2), 'half', np.round(M['half_by'], 2), 'share', np.round(M['share'], 3), 'ranked', M['n_ranked'], M['n_both'])
    return out


if __name__ == '__main__':
    PAIRS.mkdir(parents=True, exist_ok=True)
    for a in sys.argv[1:] or ('orders', 'pairs', 'pool'):
        if a == 'orders': make_orders()
        elif a == 'pool': pool()
        else:
            D = days(); k = [i for i in range(len(D)-1)]
            if ':' in a: s, n = map(int, a.split(':')[1].split('/')); k = k[s::n]     # pairs:0/2 and pairs:1/2 share the work
            for i in k: pair(i, D)
