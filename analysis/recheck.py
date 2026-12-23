"""The headline number for one pair of days, recomputed from the raw fills with other code: pandas merge_asof and group tables, no shared function."""
import json, sys
import numpy as np, pandas as pd
import config as C


def orders(day):
    f = pd.read_parquet(C.DB/f'fills_{day}.parquet'); f['n'] = f.px*f.sz
    o = f.groupby(['coin', 'time', 'addr', 's'], observed=True).agg(n=('n', 'sum'), z=('sz', 'sum'), liq=('liq', 'max')).reset_index(); o['px'] = o.n/o.z
    last = f.drop_duplicates(['coin', 'time'], keep='last')[['coin', 'time', 'px']].sort_values('time'); end = f.groupby('coin', observed=True).time.max()
    o = o.sort_values('time')
    o = pd.merge_asof(o, last.rename(columns={'px': 'm0'}), on='time', by='coin', allow_exact_matches=False)
    o['t2'] = o.time+10_000
    o = pd.merge_asof(o.sort_values('t2'), last.rename(columns={'px': 'm1', 'time': 't2'}), on='t2', by='coin')
    o = o[(o.t2 <= o.coin.map(end).astype('int64')) & o.m0.notna() & ~o.liq]
    return o.assign(m=-o.s*(o.m1-o.px)/o.m0*1e4)


def main(a, b):
    x, y = orders(a), orders(b); cap = x.groupby('coin', observed=True).n.quantile(.9)
    for d in (x, y):
        d['w'] = np.minimum(d.n, d.coin.map(cap).astype(float)); d['wm'] = d.w*d.m
        g = d.groupby('coin', observed=True)[['wm', 'w']].transform('sum'); d['e'] = d.m-g.wm/g.w; d['we'] = d.w*d.e; d['minute'] = d.time//60_000
    c = x.groupby(['addr', 'coin', 'minute'], observed=True).agg(W=('w', 'sum'), S=('we', 'sum')).reset_index(); c['v'] = c.S**2/c.W
    q = c.groupby('coin', observed=True)[['v', 'W']].sum(); c['sig'] = c.coin.map(q.v/q.W).astype(float)
    t = c.groupby('addr').agg(W=('W', 'sum'), S=('S', 'sum'), K=('W', 'size')); t['y'] = t.S/t.W
    c = c.join(t.y, on='addr'); c['r2'] = (c.S-c.W*c.y)**2; c['p'] = c.W**2*c.sig
    t = t.join(c.groupby('addr')[['r2', 'p']].sum()); t['v'] = (10*t.p/t.W**2+(t.K-1)*(t.r2/t.W**2*t.K/(t.K-1)).fillna(0))/(9+t.K)
    e = x.groupby('addr').agg(n=('m', 'size'), k=('minute', 'nunique')); t = t[(e.n >= 10) & (e.k >= 5)]
    p = 1/t.v; mu = (p*t.y).sum()/p.sum(); tau = max(0, ((p*(t.y-mu)**2).sum()-(len(t)-1))/(p.sum()-(p**2).sum()/p.sum())); k = 1/(t.v+tau); mu = (k*t.y).sum()/k.sum()
    score = mu+tau/(tau+t.v)*(t.y-mu); r = score.rank(method='first', ascending=False); worst = set(r.index[r > 4*len(r)/5])
    z = y[y.addr.isin(t.index)]; bad = z.addr.isin(worst)
    return z.we[~bad].sum()/z.w[~bad].sum()-z.we[bad].sum()/z.w[bad].sum()


if __name__ == '__main__':
    out = []
    for a, b in (('2026-12-10', '2026-12-11'), ('2026-12-19', '2026-12-20'), ('2026-11-28', '2026-11-29')):
        ref = json.loads((C.DB/f'pairs/{a}.json').read_text())['horizons']['10s']['widen']; v = main(a, b); out.append(dict(day=a, pipeline=ref, independent=float(v))); print(a, round(ref, 4), round(v, 4))
    (C.OUT/'recheck.json').write_text(json.dumps(out, indent=1))
