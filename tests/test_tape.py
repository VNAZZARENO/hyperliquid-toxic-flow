import numpy as np, pandas as pd, pytest
from analysis import tape, visible, core
from analysis.archive import addr_id, short


def test_centred_mid_on_a_known_tape():
    t, px, s = np.array([0, 1000, 2000]), np.array([100.1, 99.9, 100.3]), np.array([1, -1, 1])
    T = tape.Tape(t, px, s, .1, 'last_centred')
    assert T.before(np.array([1000]))[0] == pytest.approx(100.0) and T.upto(np.array([1000]))[0] == pytest.approx(100.0)
    assert T.upto(np.array([2500]))[0] == pytest.approx(100.2) and np.isnan(T.before(np.array([0]))[0])
    assert tape.Tape(t, px, s, .1, 'two_sided').upto(np.array([1500]))[0] == pytest.approx(100.0)


def test_grouping_keeps_sides_and_levels():
    d = pd.DataFrame(dict(time=[5, 5, 5, 5], addr=[1, 1, 2, 1], s=[1, 1, 1, -1], px=[10., 11., 10., 9.], sz=[1., 1., 2., 1.]))
    o = tape.group_orders(d).sort_values(['addr', 's'])
    assert len(o) == 3 and o.ntl.tolist() == [9., 21., 20.] and o.levels.tolist() == pytest.approx([0, np.log(2), 0])


def test_future_trades_leave_features_and_past_markouts_unchanged():
    rng = np.random.default_rng(0); n = 400
    F = pd.DataFrame(dict(coin='X', time=np.sort(rng.integers(0, 3_000_000, n)), addr=rng.integers(0, 9, n), s=rng.choice([-1, 1], n), px=100+rng.normal(0, .1, n), sz=1.))
    B = pd.DataFrame(dict(coin='X', time=np.arange(0, 3_600_000, 60_000), bid=99.95, bsz=3., ask=100.05, asz=2.))
    cut = 2_000_000; G = F.copy(); G.loc[G.time > cut, 'px'] *= 1.5
    a, b = (tape.day_orders(x, B, 'last_centred') for x in (F, G))
    k = a.time <= cut-10_000
    cols = ['m_1s', 'm_10s', 'half', *[f for f in visible.BASE if f != 'size_rel']]
    pd.testing.assert_frame_equal(a.loc[k, cols], b.loc[k, cols])


def test_frontier_with_perfect_foresight():
    y = np.array([-4., 0., 1., 3.]); w = np.ones(4)
    assert visible.frontier(y, y, w, (.25,))[0] == pytest.approx(4/3)


def test_visible_model_removes_a_visible_cause():
    rng = np.random.default_rng(3); n = 12_000
    def day(k):
        d = pd.DataFrame({f: rng.normal(0, 1, n) for f in visible.BASE if f != 'size_rel'})
        d['addr'] = rng.integers(0, 100, n); d['imb'] += (d.addr >= 80)*1.5
        d['coin'], d['ntl'], d['time'] = 'X', np.exp(rng.normal(0, 1, n)), np.sort(rng.integers(0, 86_400_000, n))+k*86_400_000
        d['m'] = -2*d.imb+rng.normal(0, 2, n)
        return d
    r = visible.compare(day(0), day(1), 'm')
    assert r['widen'] == pytest.approx(3, abs=.5) and abs(r['widen_residual']) < .3 and r['rho_addr'] > .5


def test_address_code_round_trip():
    a = '0xfedcba9876543210aaaaaaaaaaaaaaaaaaaaaaaa'
    assert short(addr_id([a])[0]) == '0xfedcba…'
