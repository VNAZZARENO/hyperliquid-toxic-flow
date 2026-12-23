"""Independent check of the aggressor rule: for real trades, the address we call aggressor must carry crossed = true in userFills."""
import json, sys, time
import config as C
from analysis.universe import info

ok = bad = miss = 0; rows = []
for coin in ('BTC', 'HYPE', 'AAVE'):
    tr = info({'type': 'recentTrades', 'coin': coin}); time.sleep(2)
    seen = set()
    for t in tr:
        buyer, seller = t['users']
        for who, addr, side in (('aggressor', buyer if t['side'] == 'B' else seller, t['side']), ('passive', seller if t['side'] == 'B' else buyer, 'A' if t['side'] == 'B' else 'B')):
            if addr in seen or len(seen) >= 6:
                continue
            seen.add(addr)
            f = [x for x in info({'type': 'userFillsByTime', 'user': addr, 'startTime': t['time']-1, 'endTime': t['time']+1}) if x['tid'] == t['tid'] and x['coin'] == coin]
            time.sleep(1)
            if not f:
                miss += 1; continue
            good = f[0]['crossed'] == (who == 'aggressor') and f[0]['side'] == side
            ok += good; bad += not good
            rows.append(dict(coin=coin, tid=t['tid'], role=who, crossed=f[0]['crossed'], side=f[0]['side'], hash_zero=int(t['hash'], 16) == 0, dir=f[0]['dir'], twapId=f[0].get('twapId'), liquidation='liquidation' in f[0]))
res = dict(agree=ok, disagree=bad, not_found=miss, rows=rows)
(C.OUT/'side_check.json').write_text(json.dumps(res, indent=1)); print(ok, bad, miss); print(*rows, sep='\n')
