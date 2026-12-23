"""Mid price rebuilt from the tape, for days where the best bid and offer were not recorded, and orders built from it.

The version used on the archive is chosen by its error against recorded mids on the live feed (choose()), before any ranking is computed.
"""
import json, sys, time
import numpy as np, pandas as pd
import config as C

HZ = list(C.HORIZONS.items())
VARIANTS = ('last', 'last_centred', 'two_sided', 'hybrid')


class Tape:
    """px, s, time in tape order for one contract; half is a typical half-spread in price units (scalar or one value per row)."""
    def __init__(s, time, px, sg, half, variant):
        s.t = time
        if variant == 'last':
            s.m = px.astype(float); return
        cen = px-sg*half
        if variant == 'last_centred':
            s.m = cen; return
        i = np.arange(len(px))
        lb, ls = (np.maximum.accumulate(np.where(sg == k, i, -1)) for k in (1, -1))
        ok = (lb >= 0) & (ls >= 0) & (px[lb] > px[ls])
        two = (px[lb]+px[ls])/2
        if variant == 'hybrid':
            ok &= (time-time[lb] <= 2000) & (time-time[ls] <= 2000) & (px[lb]-px[ls] <= 6*half)
        s.m = np.where(ok, two, cen)

    def before(s, q): return s._at(np.searchsorted(s.t, q, 'left')-1)
    def upto(s, q): return s._at(np.searchsorted(s.t, q, 'right')-1)
    def _at(s, i): return np.where(i >= 0, s.m[np.maximum(i, 0)], np.nan)


def group_orders(d):
    """Fills of one contract in tape order to aggressive orders (block, address, side)."""
    o = np.lexsort((np.arange(len(d)), d.s, d.addr, d.time))
    t, a, s, px, sz = (d[c].to_numpy()[o] for c in ('time', 'addr', 's', 'px', 'sz'))
    new = np.r_[True, (t[1:] != t[:-1]) | (a[1:] != a[:-1]) | (s[1:] != s[:-1])]
    i = np.flatnonzero(new); f = lambda x: np.add.reduceat(x, i)
    ntl, q = f(px*sz), f(sz)
    lev = f((np.r_[True, px[1:] != px[:-1]] | new).astype(float))
    r = pd.DataFrame({'time': t[i], 'addr': a[i], 's': s[i], 'ntl': ntl, 'sz': q, 'px': ntl/q, 'fills': f(np.ones(len(px))), 'levels': np.log(lev)})
    for c in ('liq', 'twap'):
        if c in d:
            r[c] = f(d[c].to_numpy()[o].astype(float)) > 0
    return r


def counts(x, s, d):
    for n, h, sg in (('burst1', 1000, 1), ('burst10', 10_000, 1), ('opp10', 10_000, -1)):
        c = np.zeros(len(x))
        for k in (1, -1):
            z = x[s == k]; w = s == k*sg
            c[w] = np.searchsorted(z, x[w], 'left')-np.searchsorted(z, x[w]-h, 'left')
        d[n] = np.log1p(c)


def day_orders(fills, book, variant, end=None):
    """Archive day to orders with tape markouts at four horizons, snapshot markouts at 1 and 5 minutes, and what a maker could see."""
    out = []
    for coin, d in fills.groupby('coin', sort=False, observed=True):
        d = d.sort_values('time', kind='stable')
        b = book[book.coin == coin]
        if len(d) < 50 or len(b) < 50:
            continue
        bt, bid, ask, bs, as_ = (b[c].to_numpy() for c in ('time', 'bid', 'ask', 'bsz', 'asz'))
        half = np.median(ask-bid)/2
        T = Tape(d.time.to_numpy(), d.px.to_numpy(), d.s.to_numpy(), half, variant)
        o = group_orders(d); x, s = o.time.to_numpy(), o.s.to_numpy().astype(float)
        m0, px, last = T.before(x), o.px.to_numpy(), d.time.iloc[-1] if end is None else end
        for k, h in HZ:
            o[f'm_{k}'] = np.where(x+h <= last, -s*(T.upto(x+h)-px)/m0*1e4, np.nan)
        o['half'] = s*(px-m0)/m0*1e4
        for k, h in (('1m', 60_000), ('5m', 300_000)):           # first book snapshot at or after T+h, at most a minute later
            j = np.searchsorted(bt, x+h, 'left'); g = j < len(bt); j = np.minimum(j, len(bt)-1)
            o[f'book_{k}'] = np.where(g & (bt[j]-x-h <= 61_000), -s*((bid[j]+ask[j])/2-px)/m0*1e4, np.nan)
        for n, h in (('ret1', 1000), ('ret10', 10_000)):
            o[n] = s*(m0/T.upto(x-h)-1)*1e4
        counts(x, s, o)
        j = np.searchsorted(bt, x, 'left')-1; g = j >= 0; j = np.maximum(j, 0)
        o['imb'] = np.where(g, s*(bs[j]-as_[j])/(bs[j]+as_[j]), 0)
        o['size_depth'] = np.where(g, np.log(o.sz/np.where(s > 0, as_[j], bs[j])), 0)
        o['spread'] = np.log(np.maximum((ask[j]-bid[j])/bid[j]*1e4, 1e-3))
        o['quoted'] = half/m0*1e4
        o.insert(0, 'coin', coin); out.append(o)
    return pd.concat(out, ignore_index=True)


def choose():
    """Error of each reconstruction against recorded mids, contract by contract, on live data only. No address is used."""
    from analysis import orders
    t, b, gaps = orders.load_raw()
    o = orders.build(t, b, gaps)
    t = t.assign(s=np.where(t.side == 'B', 1, -1)).sort_values(['coin', 'time'], kind='stable')
    rows = []
    for coin, d in t.groupby('coin'):
        q, g = o[o.coin == coin], b[b.coin == coin]
        half = ((g.ask-g.bid)/2).median(); x, s, px = q.time.to_numpy(), q.s.to_numpy(), q.px.to_numpy()
        for v in VARIANTS:
            T = Tape(d.time.to_numpy(), d.px.to_numpy(), d.s.to_numpy(), half, v)
            r = dict(coin=coin, variant=v)
            for k, h in HZ:
                est = -s*(T.upto(x+h)-px)/T.before(x)*1e4; tru = q[f'm_{k}'].to_numpy(); ok = np.isfinite(est) & np.isfinite(tru)
                e = est[ok]-tru[ok]
                r |= {'n': int(ok.sum()), f'rmse_{k}': float(np.sqrt(np.mean(e**2))), f'bias_{k}': float(e.mean()), f'sd_true_{k}': float(tru[ok].std()), f'corr_{k}': float(np.corrcoef(est[ok], tru[ok])[0, 1])}
            rows.append(r)
    r = pd.DataFrame(rows)
    r['score'] = r.rmse_10s/r.sd_true_10s
    best = r.groupby('variant').score.mean().idxmin()
    out = dict(chosen=best, live_minutes=float((t.time.max()-t.time.min())/6e4), mean_score=r.groupby('variant').score.mean().to_dict(), table=r.to_dict('records'))
    return out, r


if __name__ == '__main__':
    out, r = choose()
    f = C.OUT/'mid_reconstruction.json'
    pd.set_option('display.width', 220); print(r.round(3).to_string()); print(out['mean_score'], out['chosen'])
    if '--save' in sys.argv:
        f.write_text(json.dumps(out, indent=1))
