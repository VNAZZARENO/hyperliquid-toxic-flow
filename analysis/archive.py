"""Public fill archive, read column by column over HTTP and reduced to the aggressor's side of eight contracts.

db/fills_<day>.parquet : coin, time (ms), addr (first 16 hex digits of the address as int64), s (+1 aggressor buys), px, sz, liq, twap, in tape order
db/book_<day>.parquet  : coin, time (ms), bid, bsz, ask, asz, one row a minute
"""
import datetime as dt, sys, time
import fsspec, numpy as np, pandas as pd, pyarrow as pa, pyarrow.compute as pc, pyarrow.parquet as pq
import config as C
from analysis.universe import pick


def days():
    a, b = (dt.date.fromisoformat(x) for x in C.ARCHIVE_DAYS)
    return [str(a+dt.timedelta(i)) for i in range((b-a).days+1)]


def addr_id(a):
    return np.array([int(x[2:18], 16) for x in a], np.uint64).astype(np.int64)


def short(i):
    h = f'{int(np.uint64(np.int64(i))):016x}'
    return f'0x{h[:6]}\u2026'


def opened(path):
    fs = fsspec.filesystem('http', client_kwargs={'headers': C.UA})
    return fs.open(f'{C.HF}/{path}', block_size=2**20, cache_type='none')


def fills(day):
    q = C.DB/f'fills_{day}.parquet'
    if q.exists():
        return
    coins = pa.array([c['coin'] for c in pick()['coins']]); parts = []
    with opened(f'fills_perp/hyperliquid/fills_perp_hyperliquid_{day}.parquet') as f:
        p = pq.ParquetFile(f, pre_buffer=True)
        for g in range(p.num_row_groups):
            t = p.read_row_group(g, columns=['coin', 'price', 'size', 'side', 'timestamp', 'address', 'crossed', 'twap_id', 'is_liquidation'])
            t = t.filter(pc.and_(t['crossed'], pc.is_in(t['coin'], coins)))
            ad = t['address'].combine_chunks().dictionary_encode()
            parts.append(pd.DataFrame({
                'coin': t['coin'].to_pandas().astype('category'), 'time': pc.cast(t['timestamp'], pa.timestamp('ms', 'UTC')).cast(pa.int64()).to_numpy(),
                'addr': addr_id(ad.dictionary.to_pylist())[ad.indices.to_numpy()], 's': np.where(pc.equal(t['side'], 'buy').to_numpy(), 1, -1).astype(np.int8),
                'px': pc.cast(t['price'], pa.float64()).to_numpy(), 'sz': pc.cast(t['size'], pa.float64()).to_numpy(),
                'liq': pc.fill_null(t['is_liquidation'], False).to_numpy(), 'twap': pc.is_valid(t['twap_id']).to_numpy()}))
    d = pd.concat([x.assign(coin=x.coin.astype(str)) for x in parts], ignore_index=True)
    d.sort_values('time', kind='stable').to_parquet(q, compression='zstd')
    print(time.strftime('%T'), day, 'fills', len(d), flush=True)


def book(day):
    q = C.DB/f'book_{day}.parquet'
    if q.exists():
        return
    coins = {c['coin'] for c in pick()['coins']}; parts = []
    with opened(f'orderbooks_perps/orderbooks_perps_{day}.parquet') as f:
        p = pq.ParquetFile(f, pre_buffer=True)
        ic = p.schema_arrow.names.index('coin')
        for g in range(p.num_row_groups):
            st = p.metadata.row_group(g).column(ic).statistics
            if st and st.has_min_max and not any(st.min <= c <= st.max for c in coins):
                continue
            t = p.read_row_group(g, columns=['coin', 'dex', 'block_time_ms', 'bids', 'asks'])
            t = t.filter(pc.and_(pc.is_in(t['coin'], pa.array(sorted(coins))), pc.equal(t['dex'], 'hyperliquid')))
            for c, ms, b, a in zip(t['coin'].to_pylist(), t['block_time_ms'].to_pylist(), pc.list_slice(t['bids'], 0, 1).to_pylist(), pc.list_slice(t['asks'], 0, 1).to_pylist()):
                if b and a:
                    parts.append((c, ms, float(b[0]['px']), float(b[0]['sz']), float(a[0]['px']), float(a[0]['sz'])))
    d = pd.DataFrame(parts, columns=['coin', 'time', 'bid', 'bsz', 'ask', 'asz']).sort_values(['coin', 'time'])
    d.to_parquet(q); print(time.strftime('%T'), day, 'book', len(d), flush=True)


def fetch():
    C.DB.mkdir(exist_ok=True)
    for day in days()[::-1]:
        for f in (fills, book):
            for k in range(4):
                try:
                    f(day); break
                except (OSError, pa.ArrowException, TimeoutError) as e:
                    print(day, f.__name__, repr(e)[:160], flush=True); time.sleep(10*(k+1))
            else:
                raise SystemExit(f'{day} {f.__name__} unavailable')


if __name__ == '__main__':
    fetch()
