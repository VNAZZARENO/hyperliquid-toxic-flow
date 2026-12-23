import numpy as np, pandas as pd, pytest
import config as C
from analysis import core, orders


def book(rows, coin='X'):
    return pd.DataFrame([dict(coin=coin, time=t, bid=b, bsz=5., bn=1, ask=a, asz=10., an=1) for t, b, a in rows])


def tape(rows):
    return pd.DataFrame([dict(coin='X', time=t, recv=t, side=s, px=p, sz=z, tid=i, hash8=h, buyer=b, seller=a) for i, (t, s, p, z, h, b, a) in enumerate(rows)])


NOGAP = np.zeros((0, 2))


def test_markout_known_case():
    # mid 100 before the block, buyer lifts 100.1, mid is 100.3 one second later: the seller lost 20 bp and had earned 10 bp
    b = book([(0, 99.9, 100.1), (20_000, 100.0, 100.2), (20_900, 100.2, 100.4), (400_000, 99.9, 100.1)])
    o = orders.build(tape([(20_000, 'B', 100.1, 1., 'a', 7, 8)]), b, NOGAP)
    assert o.addr[0] == 7 and o.half[0] == pytest.approx(10)
    assert o.m_1s[0] == pytest.approx(-20) and o.m_10s[0] == pytest.approx(-20)


def test_sell_is_mirror_and_uses_seller():
    b = book([(0, 99.9, 100.1), (20_500, 99.7, 99.9), (400_000, 99.9, 100.1)])
    o = orders.build(tape([(20_000, 'A', 99.9, 1., '0', 7, 8)]), b, NOGAP)
    assert o.addr[0] == 8 and o.m_1s[0] == pytest.approx(-10) and bool(o.twap[0])


def test_fills_of_one_block_are_one_order():
    b = book([(0, 99.9, 100.1), (400_000, 99.9, 100.1)])
    o = orders.build(tape([(20_000, 'B', 100.1, 1., 'a', 7, 8), (20_000, 'B', 100.3, 3., 'a', 7, 9)]), b, NOGAP)
    assert len(o) == 1 and o.px[0] == pytest.approx(100.25) and o.levels[0] == pytest.approx(np.log(2))


def test_future_book_does_not_change_features_or_shorter_markouts():
    r = [(0, 99.9, 100.1), (15_000, 100., 100.2), (21_000, 100.1, 100.3), (400_000, 99.9, 100.1)]
    t = tape([(20_000, 'B', 100.2, 1., 'a', 7, 8)])
    a = orders.build(t, book(r), NOGAP); r[2] = (21_001, 150., 151.)
    z = orders.build(t, book(r), NOGAP)
    assert (a[orders.FEATURES if 'size_rel' in a else orders.FEATURES[1:]].iloc[0] == z[orders.FEATURES[1:]].iloc[0]).all()
    assert z.m_1s[0] == pytest.approx(-1e4*(100.1-100.2)/100.1)


def test_gap_and_end_of_data_void_the_markout():
    b = book([(0, 99.9, 100.1), (60_000, 99.9, 100.1)])
    o = orders.build(tape([(20_000, 'B', 100.1, 1., 'a', 7, 8)]), b, np.array([[25_000, 26_000]]))
    assert np.isfinite(o.m_1s[0]) and np.isnan(o.m_10s[0]) and np.isnan(o.m_5m[0])


def test_shrinkage_recovers_prior_variance():
    rng = np.random.default_rng(1); n = 20_000
    v = rng.uniform(.5, 4, n); th = rng.normal(-1, 1.5, n)
    s, mu, t2 = core.shrink(th+rng.normal(0, np.sqrt(v)), v)
    assert mu == pytest.approx(-1, abs=.05) and t2 == pytest.approx(2.25, rel=.06)
    assert np.mean((s-th)**2) == pytest.approx(np.mean(2.25*v/(2.25+v)), rel=.04)


def flow(rng, effect, minutes=(0, 240), n_addr=60, per=60):
    a = np.repeat(np.arange(n_addr), per)
    t = np.sort(rng.integers(minutes[0]*60_000, minutes[1]*60_000, len(a)))
    a = rng.permutation(a)
    y = rng.normal(0, 3, len(a))-effect*(a >= .8*n_addr)
    return pd.DataFrame({'addr': a, 'coin': 'X', 'time': t, 'ntl': 1000., 'm': y})


def test_planted_effect_is_found_at_its_size():
    rng = np.random.default_rng(2)
    r, d = core.evaluate(flow(rng, 3), flow(rng, 3, (245, 485)), 'm', draws=200)
    assert r['widen'] == pytest.approx(3, abs=.5) and r['p_placebo']['rho'] < .01 and r['ci']['widen'][0] > 0


def test_no_effect_is_rejected_at_the_nominal_rate():
    hits = 0
    for k in range(60):
        rng = np.random.default_rng(100+k)
        r, _ = core.evaluate(flow(rng, 0, n_addr=40, per=30), flow(rng, 0, (245, 485), 40, 30), 'm', draws=99, seed=k)
        hits += r['p_placebo']['widen'] < .05
    assert hits <= 8
