"""From raw feed to aggressive orders, with the passive side's markout and what a maker could see without the identity.

Block time is used throughout. The mid before an order is the last one strictly before its block; the mid at T+h is the last one known at T+h.
"""
import zlib
import numpy as np, pandas as pd
import config as C

GRID = np.array([0, 250, 500, 1000, 2000, 5000, 10000, 20000, 30000, 60000, 120000, 180000, 240000, 300000])
KEEP = {'1s': 3, '10s': 6, '1m': 9, '5m': 13}      # position of the four horizons in GRID
FEATURES = ['size_rel', 'size_depth', 'levels', 'burst1', 'burst10', 'opp10', 'ret1', 'ret10', 'imb', 'spread']


def read_open_gzip(path):
    """Decode a gzip file still being written: everything up to the last complete line."""
    raw, out = path.read_bytes(), []
    while raw:
        d = zlib.decompressobj(31)
        try:
            out.append(d.decompress(raw))
        except zlib.error:
            break
        raw = d.unused_data
    s = b''.join(out)
    return s[:s.rfind(b'\n')+1]


def load_raw(end_ms=None):
    """Hour files are parsed once and cached as parquet when they are closed."""
    import io
    C.DB.mkdir(exist_ok=True)
    cols = {'t': (['coin', 'time', 'recv', 'side', 'px', 'sz', 'tid', 'hash8', 'buyer', 'seller'], {'coin': str, 'side': str, 'hash8': str}),
            'b': (['coin', 'time', 'bid', 'bsz', 'bn', 'ask', 'asz', 'an'], {'coin': str})}
    res = {}
    for k, (names, ty) in cols.items():
        fs, parts = sorted(C.LIVE.glob(f'{k}_*.csv.gz')), []
        for i, f in enumerate(fs):
            q = C.DB/f'{f.name[:-7]}.parquet'
            if q.exists():
                parts.append(pd.read_parquet(q)); continue
            d = pd.read_csv(io.BytesIO(read_open_gzip(f)), header=None, names=names, dtype=ty)
            if i < len(fs)-1:
                d.to_parquet(q)
            parts.append(d)
        d = pd.concat(parts, ignore_index=True)
        res[k] = d[d.time <= end_ms] if end_ms else d
    from analysis.archive import addr_id
    names = addr_id((C.LIVE/'addresses.csv').read_text().split())
    t = res['t'].drop_duplicates(['coin', 'time', 'tid'])
    t = t[np.maximum(t.buyer, t.seller) < len(names)]               # the address book is flushed with the tape
    t = t.assign(buyer=names[t.buyer], seller=names[t.seller])
    g = C.LIVE/'gaps.csv'
    gaps = pd.read_csv(g, header=None, names=['a', 'b', 'why'])[['a', 'b']].to_numpy() if g.exists() and g.stat().st_size else np.zeros((0, 2))
    return t, res['b'], gaps


def touches_gap(t0, t1, gaps):
    bad = np.zeros(len(t0), bool)
    for a, b in gaps:
        bad |= (t0 <= b) & (t1 >= a)
    return bad


def build(t, b, gaps):
    """One row per aggressive order: same contract, block, aggressor and side."""
    t = t.assign(addr=np.where(t.side == 'B', t.buyer, t.seller), ntl=t.px*t.sz)
    # px from the maker's side is the size-weighted average over the makers hit
    o = t.groupby(['coin', 'time', 'addr', 'side'], sort=False).agg(
        ntl=('ntl', 'sum'), sz=('sz', 'sum'), fills=('tid', 'size'), levels=('px', 'nunique'), twap=('hash8', lambda x: (x == '0').all())).reset_index()
    o['px'], o['s'] = o.ntl/o.sz, np.where(o.side == 'B', 1, -1)
    out = []
    for coin, d in o.groupby('coin', sort=False):
        q = b[(b.coin == coin) & b.bid.notna() & b.ask.notna()].sort_values('time', kind='stable')
        q = q.drop_duplicates('time', keep='last')
        T, mid = q.time.to_numpy(), ((q.bid+q.ask)/2).to_numpy()
        d = d.sort_values('time', kind='stable').reset_index(drop=True)
        x, s = d.time.to_numpy(), d.s.to_numpy()
        i0 = np.searchsorted(T, x, 'left')-1                      # strictly before the block
        ok = (i0 >= 0) & (x-10_000 >= T[0]); i0 = np.maximum(i0, 0)
        m0, end = mid[i0], T[-1]
        path = np.empty((len(d), len(GRID)), np.float32)
        for j, h in enumerate(GRID):
            v = -s*(mid[np.searchsorted(T, x+h, 'right')-1]-d.px.to_numpy())/m0*1e4
            path[:, j] = np.where(ok & (x+h <= end) & ~touches_gap(x-10_000, x+h, gaps), v, np.nan)
        for j, h in enumerate(GRID):
            d[f'g{j}'] = path[:, j]
        d['half'] = s*(d.px-m0)/m0*1e4                            # half-spread paid by the aggressor
        bid, ask, bs, as_ = (q[c].to_numpy()[i0] for c in ('bid', 'ask', 'bsz', 'asz'))
        d['quoted'] = (ask-bid)/2/m0*1e4
        d['size_depth'] = np.log(d.sz/np.where(s > 0, as_, bs))
        d['imb'] = s*(bs-as_)/(bs+as_)
        d['spread'] = np.log(np.maximum((ask-bid)/m0*1e4, 1e-3))
        for n, h in (('ret1', 1000), ('ret10', 10_000)):
            d[n] = s*(m0/mid[np.maximum(np.searchsorted(T, x-h, 'right')-1, 0)]-1)*1e4
        for n, h, sg in (('burst1', 1000, 1), ('burst10', 10_000, 1), ('opp10', 10_000, -1)):
            c = np.zeros(len(d))
            for k in (1, -1):                                     # earlier blocks only
                z = x[s == k]; w = s == k*sg
                c[w] = np.searchsorted(z, x[w], 'left')-np.searchsorted(z, x[w]-h, 'left')
            d[n] = np.log1p(c)
        d['levels'] = np.log(d.levels)
        out.append(d)
    o = pd.concat(out, ignore_index=True).sort_values('time', kind='stable').reset_index(drop=True)
    for k, j in KEEP.items():
        o[f'm_{k}'] = o[f'g{j}'].astype(float)
    return o


def live(end_ms=None):
    t, b, gaps = load_raw(end_ms)
    return build(t, b, gaps), gaps, b
