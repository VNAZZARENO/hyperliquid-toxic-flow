"""Archive against the exchange's own API: every aggressive fill of twelve mid-sized addresses on 20 December 2026."""
import json, time
import numpy as np, pandas as pd
import config as C
from analysis.archive import addr_id, opened
from analysis.universe import info, pick
import pyarrow.parquet as pq, pyarrow.compute as pc

if __name__ == '__main__':
    day, coins = '2026-12-20', {c['coin'] for c in pick()['coins']}
    a = pd.read_parquet(C.DB/f'fills_{day}.parquet')
    n = a[~a.twap].groupby('addr').size(); pool = np.sort(n.index[(n >= 50) & (n <= 800)])
    with opened(f'fills_perp/hyperliquid/fills_perp_hyperliquid_{day}.parquet') as f:
        names = np.unique(pq.ParquetFile(f).read_row_group(0, columns=['address'])['address'].combine_chunks().dictionary_encode().dictionary.to_pylist())
    full = dict(zip(addr_id(names), names)); rng = np.random.default_rng(C.SEED); rows = []
    t0 = int(pd.Timestamp(day, tz='UTC').timestamp()*1000)
    for i in rng.permutation([p for p in pool if p in full])[:12]:
        got = info({'type': 'userFillsByTime', 'user': full[i], 'startTime': t0, 'endTime': t0+86_400_000-1}); time.sleep(12)
        if len(got) >= 2000: continue
        if not got:                                        # the API only keeps the 10 000 latest records of an address
            r = info({'type': 'userFillsByTime', 'user': full[i], 'startTime': t0}); time.sleep(12)
            if r and r[0]['time'] > t0+86_400_000:
                rows.append(dict(api=0, archive=int(((a.addr == i) & ~a.twap).sum()), identical=None, earliest_served=r[0]['time'])); continue
        g = pd.DataFrame([(x['coin'], x['time'], 1 if x['side'] == 'B' else -1, float(x['px']), float(x['sz'])) for x in got if x['crossed'] and x['coin'] in coins], columns=['coin', 'time', 's', 'px', 'sz'])
        b = a[(a.addr == i) & ~a.twap]
        k = ['coin', 'time', 's', 'px', 'sz']
        same = len(g) == len(b) and np.allclose(g.sort_values(k)[k[1:]].to_numpy(float), b.sort_values(k)[k[1:]].to_numpy(float), rtol=1e-9)
        rows.append(dict(api=len(g), archive=len(b), identical=bool(same)))
    print(rows); (C.OUT/'archive_check.json').write_text(json.dumps(dict(day=day, addresses=len(rows), fills=sum(r['archive'] for r in rows), identical=sum(r['identical'] is True for r in rows), beyond_api_depth=sum(r['identical'] is None for r in rows), rows=rows), indent=1))
