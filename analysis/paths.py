"""Average cost to the maker as time passes after the trade, by fifth of the previous day's ranking; one file per pair, then the mean of the pairs."""
import json, time
import numpy as np, pandas as pd
import config as C
from analysis import core, tape
from analysis.archive import days
from analysis.run import PAIRS, load, day_ci, save

SEC = np.array([0, .25, .5, 1, 1.5, 2, 3, 4, 5, 7, 10, 15, 20, 30, 45, 60, 90, 120, 180, 240, 300])


def one(D, i, v):
    """{'All': fifths x seconds, contract: fifths x seconds}. `All` uses the pooled ranking, a contract uses its own."""
    f = PAIRS/f'path_{D[i]}.json'
    if f.exists():
        return json.loads(f.read_text())
    m = f'm_{C.MAIN}'
    det = pd.read_parquet(PAIRS/f'detail_{D[i]}.parquet').set_index('addr').q
    p = load(D[i], ['coin', 'time', 'addr', 'ntl', 'liq', m])
    o, F, B = load(D[i+1]), pd.read_parquet(C.DB/f'fills_{D[i+1]}.parquet'), pd.read_parquet(C.DB/f'book_{D[i+1]}.parquet')
    o = o[o.m_5m.notna()].reset_index(drop=True)
    _, caps = core.weights(p); w, _ = core.weights(o, caps)
    Q = {'All': o.addr.map(det).fillna(0).to_numpy(int)}
    Y = np.full((len(o), len(SEC)), np.nan)
    for c, g in F.groupby('coin', observed=True):
        k = np.flatnonzero(o.coin == c)
        if not len(k):
            continue
        own = core.evaluate(p[p.coin == c], o[o.coin == c], m, full=False)[1].set_index('addr').q
        Q[c] = np.zeros(len(o), int)-1; Q[c][k] = o.addr.iloc[k].map(own).fillna(0)
        b = B[B.coin == c]; g = g.sort_values('time', kind='stable')
        T = tape.Tape(g.time.to_numpy(), g.px.to_numpy(), g.s.to_numpy(), np.median(b.ask-b.bid)/2, v)
        x, s, px = (o[z].to_numpy()[k] for z in ('time', 's', 'px')); m0 = T.before(x)
        for j, h in enumerate(SEC):
            Y[k, j] = s*(T.upto(x+int(h*1000))-px)/m0*1e4
    ok = np.isfinite(Y).all(1)
    def f1(q, a):
        z = ok & (q == a)
        return (w[z]@Y[z]/w[z].sum() if z.any() else np.full(len(SEC), np.nan)).tolist()
    out = {c: [f1(q, a) for a in range(6)] for c, q in Q.items()}
    save(f, lambda t: t.write_text(json.dumps(out))); print(time.strftime('%T'), D[i], np.round(out['All'], 2)[[1, 5]][:, [0, 3, 10, 15, 20]].tolist(), flush=True)
    return out


def main():
    D = days(); v = json.loads((C.OUT/'mid_reconstruction.json').read_text())['chosen']
    R = [one(D, i, v) for i in range(len(D)-1)]; rng = np.random.default_rng(C.SEED); out = dict(seconds=SEC.tolist())
    for c in R[0]:
        a = np.array([r[c] for r in R if c in r], float)
        out[c] = dict(mean=np.nanmean(a, 0).tolist())
        if c == 'All':
            out[c]['ci'] = [[day_ci(a[:, q, j], rng) for j in range(len(SEC))] for q in range(6)]
    (C.OUT/'paths.json').write_text(json.dumps(out))


if __name__ == '__main__':
    main()
