"""One-minute candles of the same venue: at most 5000 are served, so they are saved early and merged at each call."""
import json, time
import config as C
from analysis.universe import info, pick


def fetch():
    C.HIST.mkdir(parents=True, exist_ok=True)
    for c in pick()['coins']:
        f = C.HIST/f"candles_{c['coin']}.json"
        old = {int(k): v for k, v in json.loads(f.read_text()).items()} if f.exists() else {}
        now = int(time.time()*1000)
        for r in info({'type': 'candleSnapshot', 'req': {'coin': c['coin'], 'interval': '1m', 'startTime': now-5000*60000, 'endTime': now}}):
            if r['T'] < now:
                old[r['t']] = [float(r[k]) for k in 'ohlcv']+[r['n']]
        f.write_text(json.dumps(old))
        print(c['coin'], len(old), time.strftime('%F %H:%M', time.gmtime(min(old)/1000)), time.strftime('%F %H:%M', time.gmtime(max(old)/1000)))
        time.sleep(1)


if __name__ == '__main__':
    fetch()
