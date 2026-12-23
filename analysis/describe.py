"""Who is in the costliest fifth: concentration, and what liquidations, TWAP slices and vaults cost, over the whole archive."""
import json
import numpy as np, pandas as pd
import config as C
from analysis import core
from analysis.archive import addr_id, days
from analysis.run import PAIRS, day_ci, load


def opening(o, gap=10_000):
    """Orders that open a sequence: no order by the same address on the same contract in the ten seconds before."""
    o = o.sort_values(['coin', 'addr', 'time'], kind='stable')
    t = o.groupby(['coin', 'addr'], sort=False).time.diff()
    return o[t.isna() | (t > gap)].sort_values('time', kind='stable')


def main():
    D, rng = days(), np.random.default_rng(C.SEED)
    vault = set(addr_id(json.loads((C.HIST/'vaults.json').read_text())).tolist())
    kinds, conc, trans, burst = [], [], [], []
    for i, d in enumerate(D):
        o = pd.read_parquet(C.DB/f'orders_{d}.parquet', columns=['coin', 'addr', 'ntl', 'liq', 'twap', 'm_10s', 'm_1m', 'half', 'burst10']); o = o[o.m_1m.notna()]
        w, _ = core.weights(o); k = np.where(o.liq, 'liquidation', np.where(o.twap, 'twap', np.where(o.addr.isin(vault), 'vault', 'other')))
        kinds.append({a: dict(share=w[k == a].sum()/w.sum(), orders=int((k == a).sum()), ntl=float(o.ntl[k == a].sum()/o.ntl.sum()), m10=float(np.average(o.m_10s[k == a], weights=w[k == a])), m60=float(np.average(o.m_1m[k == a], weights=w[k == a])), half=float(np.average(o.half[k == a], weights=w[k == a])))
                      for a in ('other', 'twap', 'vault', 'liquidation') if (k == a).any()})
        if i < len(D)-1:
            z = pd.read_parquet(PAIRS/f'detail_{d}.parquet'); q = z[z.q == 5].w2.sort_values(ascending=False)
            conc.append(dict(n=int((q > 0).sum()), top1=q.iloc[0]/q.sum(), top10=q.iloc[:10].sum()/q.sum(), effective=q.sum()**2/(q**2).sum()))
        if 0 < i < len(D)-1:
            a, b = (pd.read_parquet(PAIRS/f'detail_{x}.parquet', columns=['addr', 'q']).query('q>0').set_index('addr').q for x in (D[i-1], d)); j = a.index.intersection(b.index)
            trans.append((pd.crosstab(a[j], b[j], normalize='index')).reindex(index=range(1, 6), columns=range(1, 6)).to_numpy())
    cols = ['coin', 'time', 'addr', 'ntl', 'liq', 'm_10s']; prev, op = opening(load(D[0], cols)), []
    for d in D[1:]:
        nxt = opening(load(d, cols)); z = core.evaluate(prev, nxt, 'm_10s', full=False)[0]
        op.append((z['widen'], z['refuse'], z['rho'], len(nxt))); prev = nxt
    op = np.array(op)
    # is it only activity? rank by day-1 volume alone, then compare fifths by cost inside groups of similar volume
    act = []
    for d in D[:-1]:
        z = pd.read_parquet(PAIRS/f'detail_{d}.parquet'); z = z[z.q > 0]; z = z.assign(v=pd.qcut(z.w1.rank(method='first'), 5, labels=False)+1, raw2=z.raw2.fillna(0))
        m = lambda k: (z.raw2*z.w2)[k].sum()/z.w2[k].sum()
        z['q_in'] = z.groupby('v').score.transform(lambda x: pd.qcut((-x).rank(method='first'), 5, labels=False))+1
        g = [(m((z.v == a) & (z.q_in < 5))-m((z.v == a) & (z.q_in == 5)), z.w2[z.v == a].sum()) for a in range(1, 6)]
        act.append([m(z.v < 5)-m(z.v == 5), np.average([x for x, _ in g], weights=[y for _, y in g]), m((z.q_in < 5))-m(z.q_in == 5), core.spearman(z.w1, -z.score), *[x for x, _ in g]])
    act = np.array(act)
    # how many names carry the result: remove the largest of the costliest fifth over the whole period, then resample addresses instead of time
    Z = pd.concat([pd.read_parquet(PAIRS/f'detail_{d}.parquet', columns=['addr', 'q', 'w2', 'raw2']).assign(p=i) for i, d in enumerate(D[:-1])], ignore_index=True)
    Z = Z[(Z.q > 0) & (Z.w2 > 0)]; Z['bad'] = Z.q == 5; big = Z[Z.bad].groupby('addr').w2.sum().nlargest(100).index
    ids, code = np.unique(Z.addr, return_inverse=True); cell = Z.p.to_numpy()*2+Z.bad.to_numpy(); w, wy = Z.w2.to_numpy(), (Z.w2*Z.raw2).to_numpy(); nc = 2*(len(D)-1)
    def wid(mult):
        W, S = np.bincount(cell, mult*w, nc), np.bincount(cell, mult*wy, nc); m = (S/W).reshape(-1, 2); return m[:, 0]-m[:, 1]
    names = {k: (lambda x: dict(mean=float(x.mean()), positive=int((x > 0).sum())))(wid((~Z.addr.isin(big[:k])).to_numpy(float))) for k in (0, 1, 10, 100)}
    bs = [wid(np.bincount(rng.integers(0, len(ids), len(ids)), minlength=len(ids))[code]).mean() for _ in range(1000)]
    names['address_bootstrap_ci'] = [float(x) for x in np.percentile(bs, [2.5, 97.5])]
    f = lambda x: dict(mean=float(np.mean(x)), ci=day_ci(x, rng))
    out = dict(kinds={a: {m: f([k[a][m] for k in kinds if a in k]) for m in ('share', 'ntl', 'm10', 'm60', 'half')} for a in kinds[0]},
               activity=dict(volume_only=f(act[:, 0]), volume_only_positive=int((act[:, 0] > 0).sum()), within_volume=f(act[:, 1]), within_volume_positive=int((act[:, 1] > 0).sum()), rho_volume_cost=f(act[:, 3]), by_volume_group=[f(act[:, 4+i]) for i in range(5)]), without_largest=names, opening_orders=dict(widen=f(op[:, 0]), refuse=f(op[:, 1]), rho=f(op[:, 2]), positive=int((op[:, 0] > 0).sum()), orders=float(op[:, 3].mean())), toxic_fifth={m: f([c[m] for c in conc]) for m in conc[0]}, transition=np.nanmean(trans, 0).tolist())
    (C.OUT/'description.json').write_text(json.dumps(out, indent=1))
    for a, z in out['kinds'].items(): print(a, {m: round(v['mean'], 3) for m, v in z.items()}, [round(t, 2) for t in z['m10']['ci']])
    print('activity', json.dumps(out['activity']))
    print('without largest', names)
    print('opening orders', out['opening_orders'])
    print({m: round(v['mean'], 3) for m, v in out['toxic_fifth'].items()}); print(np.round(out['transition'], 2))


if __name__ == '__main__':
    main()
