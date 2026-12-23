"""The five criteria of initial_plan.md, read mechanically."""
import json
import config as C


def main():
    A = json.loads((C.OUT/'archive_results.json').read_text()); L = json.loads((C.OUT/'live_results.json').read_text())
    M, m1, m5 = (A['horizons'][h] for h in (C.MAIN, '1m', '5m'))
    lp = L['within'][C.MAIN] if L['live_pairs'] else []
    k = {
        'K1': dict(rule='Spearman >= 0.10, lower bound > 0, placebo p < 0.01', value=M['rho']['mean'], ci=M['rho']['ci'], p=M['rho']['p_placebo'],
                   passed=M['rho']['mean'] >= .10 and M['rho']['ci'][0] > 0 and M['rho']['p_placebo'] < .01),
        'K2': dict(rule='widening >= 1.0 bp, lower bound > 0', value=M['widen']['mean'], ci=M['widen']['ci'], passed=M['widen']['mean'] >= 1 and M['widen']['ci'][0] > 0),
        'K3': dict(rule='refusal gains >= 0.25 bp, lower bound > 0', value=M['refuse']['mean'], ci=M['refuse']['ci'], passed=M['refuse']['mean'] >= .25 and M['refuse']['ci'][0] > 0),
        'K4': dict(rule='widening > 0 at 1 min (lower bound too) and > 0 at 5 min', value=[m1['widen']['mean'], m5['widen']['mean']], ci=[m1['widen']['ci'], m5['widen']['ci']], passed=m1['widen']['ci'][0] > 0 and m5['widen']['mean'] > 0),
        'K5': dict(rule='widening > 0 on every pair of days, lower bound of the mean > 0', value=[M['widen']['positive'], A['n_pairs']], live=[z['widen'] for z in lp], ci=M['widen']['ci'],
                   passed=M['widen']['positive'] == A['n_pairs'] and M['widen']['ci'][0] > 0 and all(z['widen'] > 0 for z in lp))}
    k = {a: b | {'passed': bool(b['passed'])} for a, b in k.items()}
    if not (k['K1']['passed'] and k['K2']['passed']): v = 'KILL'
    elif all(z['passed'] for z in k.values()) and L['live_pairs'] >= 5: v = 'GO'
    else: v = 'CONDITIONAL'
    out = dict(verdict=v, provisional=L['live_pairs'] < 5, archive_pairs=A['n_pairs'], live_pairs=L['live_pairs'], live_hours=L['hours'], criteria=k,
               minimum_detectable_widening=2.8*M['widen']['se_days'])
    (C.OUT/'verdict.json').write_text(json.dumps(out, indent=1))
    print(v, '(provisional)' if out['provisional'] else '', f"{A['n_pairs']} archive pairs, {L['live_pairs']} live pairs, {L['hours']:.1f} live hours")
    for a, b in k.items(): print(a, 'pass' if b['passed'] else 'FAIL', b['rule'], '|', b['value'], b['ci'])


if __name__ == '__main__':
    main()
