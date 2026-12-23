"""Confirmation on the live feed, where the best bid and offer are recorded.

(a) rank on the last three archive days, measure on every live order since collection began;
(b) rank and measure inside the live feed: day J to J+1 when two usable UTC days exist, first half to second half before that.
"""
import json, sys, time
import numpy as np, pandas as pd
import config as C
from analysis import core, orders, visible
from analysis.run import load, raw_levels
from analysis.archive import days

COLS = ['coin', 'time', 'addr', 's', 'ntl', 'liq', 'half', 'quoted', 'm_10s', 'm_1m', 'm_5m', 'm_1s']


def usable(o):
    d = pd.to_datetime(o.time, unit='ms').dt.strftime('%Y-%m-%d')
    n = o.groupby(d).time.agg(lambda x: (x//600_000).nunique()/6)
    return d, [k for k, v in n.items() if v >= C.MIN_LIVE_HOURS]


def split(o):
    d, u = usable(o)
    if len(u) >= 2:
        return [(a, b, o[d == a], o[d == b]) for a, b in zip(u, u[1:])]
    m = (o.time.min()+o.time.max())//2//C.BLOCK_MS*C.BLOCK_MS
    f = lambda t: time.strftime('%H:%M', time.gmtime(t/1000))
    return [(f'{f(o.time.min())} to {f(m-C.EMBARGO_MS)}', f'{f(m)} to {f(o.time.max())}', o[o.time < m-C.EMBARGO_MS], o[o.time >= m])]


def main(end=None):
    o, gaps, b = orders.live(end)
    o = o[o.m_1s.notna()].reset_index(drop=True); o.to_parquet(C.DB/'live_orders.parquet')
    past = pd.concat([load(x, COLS) for x in days()[-3:]], ignore_index=True)
    _, u = usable(o)
    out = dict(first_ms=int(o.time.min()), last_ms=int(o.time.max()), hours=float((o.time.max()-o.time.min()-sum(max(0, min(y, o.time.max())-max(x, o.time.min())) for x, y in gaps))/3.6e6), orders=len(o), addresses=int(o.addr.nunique()),
               usable_days=u, live_pairs=max(0, len(u)-1), gaps=len(gaps), gap_seconds=float(sum(y-x for x, y in gaps)/1e3), quotes=len(b), twap_share_orders=float(o.twap.mean()),
               twap_share_notional=float(o.ntl[o.twap].sum()/o.ntl.sum()), latency_ms=None, archive_rank={}, within={})
    for h in C.HORIZONS:
        z, det = core.evaluate(past, o, f'm_{h}', draws=C.DRAWS if h == C.MAIN else 500)
        out['archive_rank'][h] = z | raw_levels(past, o, det, f'm_{h}')
        if h == C.MAIN: det.to_parquet(C.DB/'live_detail.parquet')
        ev = []
        for a, b_, d1, d2 in split(o):
            z, det = core.evaluate(d1, d2, f'm_{h}', draws=C.DRAWS if h == C.MAIN else 500); ev.append(z | raw_levels(d1, d2, det, f'm_{h}') | dict(rank_on=a, measured_on=b_))
        out['within'][h] = ev
    a, b_, d1, d2 = split(o)[-1]
    out['visible'] = visible.compare(d1, d2, f'm_{C.MAIN}', hour=len(u) >= 2)
    (C.OUT/'live_results.json').write_text(json.dumps(out, indent=1))
    print({k: v for k, v in out.items() if not isinstance(v, dict)})
    for n, z in [('archive rank', out['archive_rank'])]+[(f'within {k}', {h: out['within'][h][k] for h in C.HORIZONS}) for k in range(len(out['within'][C.MAIN]))]:
        for h in C.HORIZONS:
            r = z[h]; print(n, h, 'ranked', r['n_ranked'], 'both', r['n_both'], *[f"{k} {r[k]:.3f} [{r['ci_fixed_ranking'][k][0]:.3f},{r['ci_fixed_ranking'][k][1]:.3f}] p={r['p_placebo'][k]:.3f}" for k in ('widen', 'refuse', 'rho')])
    print(json.dumps(out['visible'], indent=0)[:1500])


if __name__ == '__main__':
    main()
