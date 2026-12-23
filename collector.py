"""Public WebSocket recorder: trades and best bid/offer, hourly gzip files, gaps logged, stops by itself.

Files in data/live:
  t_<start>.csv.gz   coin,time,recv,side,px,sz,tid,hash8,buyer,seller   (addresses are integer ids, hash8 = 0 for a null hash)
  b_<start>.csv.gz   coin,time,bid,bid_size,bid_orders,ask,ask_size,ask_orders
  addresses.csv      one address per line, id = line number from 0
  gaps.csv           from_ms,to_ms,reason : period without a trusted feed
  deadline           end of collection, epoch seconds, written at the first start
"""
import asyncio, gzip, json, os, signal, sys, time
import websockets
import config as C

D = C.LIVE
now = lambda: int(time.time()*1000)


class Store:
    def __init__(s):
        D.mkdir(parents=True, exist_ok=True)
        f = D/'addresses.csv'
        s.ids = {a: i for i, a in enumerate(f.read_text().split())} if f.exists() else {}
        s.fa, s.hour, s.fh = open(f, 'a'), None, {}
        s.seen, s.lastflush = {}, time.time()

    def rotate(s):
        h = int(time.time()//3600)
        if h != s.hour:
            s.close(); s.hour = h
            tag = time.strftime('%Y%m%dT%H%M%S', time.gmtime())
            s.fh = {k: gzip.open(D/f'{k}_{tag}.csv.gz', 'at', compresslevel=9) for k in 'tb'}

    def aid(s, a):
        if a not in s.ids:
            s.ids[a] = len(s.ids); s.fa.write(a+'\n')
        return s.ids[a]

    def trades(s, rows):
        r, w = now(), s.fh['t']
        for x in rows:
            k = (x['coin'], x['time'], x['tid'])
            if k in s.seen:
                continue
            s.seen[k] = 1
            h = x['hash'][2:10] if int(x['hash'], 16) else '0'
            b, a = x['users']
            w.write(f"{x['coin']},{x['time']},{r},{x['side']},{x['px']},{x['sz']},{x['tid']},{h},{s.aid(b)},{s.aid(a)}\n")
        if len(s.seen) > 200_000:
            s.seen = dict.fromkeys(list(s.seen)[-50_000:], 1)

    def bbo(s, x):
        b, a = x['bbo']
        f = lambda q: f"{q['px']},{q['sz']},{q['n']}" if q else ',,'
        s.fh['b'].write(f"{x['coin']},{x['time']},{f(b)},{f(a)}\n")

    def flush(s, force=False):
        if force or time.time()-s.lastflush > 30:
            s.fa.flush(); os.fsync(s.fa.fileno())
            for f in s.fh.values():
                f.flush(); os.fsync(f.fileno())
            s.lastflush = time.time()
            return True

    def close(s):
        for f in s.fh.values():
            f.close()
        s.fa.flush()

    @staticmethod
    def gap(a, b, why):
        with open(D/'gaps.csv', 'a') as f:
            f.write(f'{a},{b},{why}\n')


def size():
    return sum(f.stat().st_size for f in D.iterdir())


async def run(coins, stop):
    st, last, wait, why = Store(), None, 1, 'start'
    beat = D/'last_message'                       # survives a crash, so the gap is measured from the true last message
    if beat.exists():
        last, why = int(beat.read_text() or 0), 'restart'
    try:
        while time.time() < stop:
            if size() > C.MAX_BYTES:
                print('size cap reached'); return
            try:
                async with websockets.connect(C.WS, ping_interval=None, max_queue=4096, user_agent_header=C.UA['User-Agent'], open_timeout=15) as ws:
                    for c in coins:
                        for k in ('trades', 'bbo'):
                            await ws.send(json.dumps({'method': 'subscribe', 'subscription': {'type': k, 'coin': c}}))
                    fresh, tping, tchk = set(), time.time(), time.time()
                    while time.time() < stop:
                        m = json.loads(await asyncio.wait_for(ws.recv(), 20))
                        st.rotate()
                        t = now()
                        if m['channel'] == 'trades':
                            st.trades(m['data'])
                        elif m['channel'] == 'bbo':
                            st.bbo(m['data']); fresh.add(m['data']['coin'])
                            if fresh is not None and len(fresh) == len(coins) and why:
                                if last:
                                    st.gap(last, t+1000, why)
                                why, wait = None, 1
                        if why is None:
                            last = t
                        if st.flush() and last:           # written after the data it vouches for, so a power cut cannot hide a gap
                            tmp = beat.with_suffix('.tmp'); tmp.write_text(str(last)); os.replace(tmp, beat)
                        if t/1000-tping > 25:
                            tping = t/1000; await ws.send('{"method":"ping"}')
                        if t/1000-tchk > 600:
                            tchk = t/1000
                            if size() > C.MAX_BYTES:
                                print('size cap reached'); return
            except (OSError, asyncio.TimeoutError, websockets.WebSocketException, KeyError, ValueError) as e:
                why = why or type(e).__name__
                print(time.strftime('%F %T'), 'reconnect after', repr(e)[:200], flush=True)
                st.flush(True)
                await asyncio.sleep(wait); wait = min(60, wait*2)
    finally:
        st.close()
        if last:
            beat.write_text(str(last))


def main():
    from analysis.universe import pick
    coins = [c['coin'] for c in pick()['coins']]
    D.mkdir(parents=True, exist_ok=True)
    f = D/'deadline'
    if not f.exists():
        f.write_text(str(time.time()+C.COLLECT_S))
    stop = float(f.read_text())
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    print('recording', coins, 'until', time.strftime('%F %T', time.localtime(stop)), flush=True)
    asyncio.run(run(coins, stop))


if __name__ == '__main__':
    main()
