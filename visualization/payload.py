"""Everything the page draws, computed from the stored orders. The featured pair of days is the one whose result is the median of all pairs."""
import base64, json, sys
import numpy as np, pandas as pd
import config as C
from analysis import core
from analysis.archive import days, short
from analysis.run import load

STEPS = 48                                    # half-hours


def b64(a, scale, lo=-32000, hi=32000):
    return base64.b64encode(np.clip(np.round(np.nan_to_num(np.asarray(a, float), nan=0)*scale), lo, hi).astype('<i2').tobytes()).decode()


def cumulative(d, idx, n, w):
    """Running volume and running mean cost of each address through the day, contracts pooled, not centred."""
    k = d.addr.map(idx); ok = k.notna().to_numpy() & d.m_10s.notna().to_numpy()
    k, t = k[ok].astype(int).to_numpy(), (d.time.to_numpy()[ok] % 86_400_000)*STEPS//86_400_000
    f = lambda x: np.cumsum(np.bincount(k*STEPS+t, x[ok], n*STEPS).reshape(n, STEPS), 1)
    W, S, N = f(w), f(-w*np.nan_to_num(d.m_10s.to_numpy(float))), f(d.ntl.to_numpy(float))
    with np.errstate(all='ignore'):
        return np.where(N > 0, np.log10(N), 0), np.where(W > 0, S/W, 0)


def main():
    A, P, D = json.loads((C.OUT/'archive_results.json').read_text()), json.loads((C.OUT/'paths.json').read_text()), days()
    x = np.array(A['horizons'][C.MAIN]['widen']['by_pair']); i = int(np.argsort(x)[len(x)//2])
    d1, d2 = load(D[i]), load(D[i+1]); w1, caps = core.weights(d1); w2, _ = core.weights(d2, caps)
    _, det = core.evaluate(d1, d2, f'm_{C.MAIN}', full=False)
    det = det[(det.q > 0) & (det.n2 > 0)].reset_index(drop=True)
    idx, n = dict(zip(det.addr, range(len(det)))), len(det)
    v1, c1 = cumulative(d1, idx, n, w1); v2, c2 = cumulative(d2, idx, n, w2)
    q1 = det.q.to_numpy(int)
    # raw mean cost of each fifth on both days, every order of the ranked addresses present on both days
    f = lambda d, w: [float((w*-np.nan_to_num(d.m_10s))[k].sum()/w[k].sum()) for a in range(1, 6) for k in [(d.addr.map(dict(zip(det.addr, q1))).fillna(0).to_numpy() == a) & d.m_10s.notna().to_numpy()]]
    out = dict(day1=D[i], day2=D[i+1], n=n, steps=STEPS, widen=float(x[i]), q=base64.b64encode(q1.astype(np.uint8).tobytes()).decode(),
               v1=b64(v1, 2000), c1=b64(c1, 100), v2=b64(v2, 2000), c2=b64(c2, 100), mean1=f(d1, w1), mean2=f(d2, w2), clouds={})
    for c in ['All']+sorted(d2.coin.unique()):
        a, b = (d if c == 'All' else d[d.coin == c] for d in (d1, d2)); out['clouds'][c] = {}
        for h in C.HORIZONS:
            _, z = core.evaluate(a, b, f'm_{h}', full=False); z = z[(z.q > 0) & (z.n2 > 0)]
            V = [d[d[f'm_{h}'].notna()].groupby('addr').ntl.sum().reindex(z.addr).to_numpy() for d in (a, b)]
            k = z.addr.to_numpy()
            out['clouds'][c][h] = dict(n=len(z), q=z.q.astype(int).tolist(), a=[short(t)[2:8] for t in k], v1=b64(np.log10(V[0]), 2000), v2=b64(np.log10(V[1]), 2000), c1=b64(-z.raw1, 50), c2=b64(-z.raw2, 50), o1=b64(z.n1, 1), o2=b64(z.n2, 1))
    (C.DB/'payload.json').write_text(json.dumps(out)); print(D[i], n, round((C.DB/'payload.json').stat().st_size/1e6, 2), 'MB', np.round(out['mean1'], 2), np.round(out['mean2'], 2))


if __name__ == '__main__':
    main()
