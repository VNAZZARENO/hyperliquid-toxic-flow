"""Contract choice by the written rule: ranks of 24 h notional on the main perpetual venue, once."""
import json, time, urllib.request
import config as C


def info(body):
    r = urllib.request.Request(C.INFO, json.dumps(body).encode(), {'Content-Type': 'application/json', **C.UA})
    return json.load(urllib.request.urlopen(r, timeout=30))


def pick():
    f = C.OUT/'universe.json'
    if f.exists():
        return json.loads(f.read_text())
    meta, ctx = info({'type': 'metaAndAssetCtxs'})
    rows = sorted(((float(c['dayNtlVlm']), m['name'], m['maxLeverage']) for m, c in zip(meta['universe'], ctx)
                   if not m.get('isDelisted')), reverse=True)
    out = {'asof_ms': int(time.time()*1000), 'rule': 'ranks by 24 h notional', 'n_listed': len(rows), 'coins': [
        {'coin': rows[k-1][1], 'rank': k, 'day_ntl_usd': round(rows[k-1][0]), 'group': 'liquid' if k in C.LIQUID else 'thin'}
        for k in C.LIQUID+C.THIN]}
    f.write_text(json.dumps(out, indent=1))
    return out


if __name__ == '__main__':
    print(json.dumps(pick(), indent=1))
