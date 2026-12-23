"""Assemble the self-contained page: numbers come from output/*.json, never typed by hand."""
import base64, datetime as dt, json
import numpy as np
import config as C

V = C.ROOT/'visualization'
js = lambda o: json.dumps(o, separators=(',', ':'), ensure_ascii=False).replace('NaN', 'null')
rd = lambda n: json.loads((C.OUT/n).read_text())
s = lambda v, d=1: ('\u2212' if round(v, d) < 0 else '')+f'{abs(v):.{d}f}'
rng = lambda c, d=1: f'{s(c[0], d)} to {s(c[1], d)}'
day = lambda x: f'{dt.date.fromisoformat(x).day} {dt.date.fromisoformat(x):%B}'


def main():
    A, L, K, B, X, U, W = (rd(f) for f in ('archive_results.json', 'live_results.json', 'verdict.json', 'description.json', 'mid_reconstruction.json', 'universe.json', 'archive_check.json'))
    P, F = rd('paths.json'), json.loads((C.DB/'payload.json').read_text())
    for k, z in P.items():                      # stored as cost; the page works with the maker's result, like every other table
        if k != 'seconds':
            z['mean'] = [[-x for x in q] for q in z['mean']]
            if 'ci' in z: z['ci'] = [[[-x[1], -x[0]] for x in q] for q in z['ci']]
    H = A['horizons']; M, m1, m5 = H['10s'], H['1m'], H['5m']; n = A['n_pairs']; vis, rob = A['visible'], A['robust']; ar, cr = L['archive_rank'], K['criteria']
    wd, rf, rh = M['widen'], M['refuse'], M['rho']; i30 = vis['shares'].index(.3); T = B['toxic_fifth']; G = B['kinds']
    fee = 1.5; prov = 'Provisional: ' if K['provisional'] else ''
    vw = {'GO': 'GO', 'CONDITIONAL': 'CONDITIONAL', 'KILL': 'KILL'}[K['verdict']]
    lw = ar['10s']; lci = lw['ci']['widen']; ins = L['within']['10s'][-1]; ici = ins['ci']['widen']; l5 = ar['5m']; l5c = l5['ci']['widen']
    act, nl = B['activity'], B['without_largest']; sh, rw = np.array(M['share']), np.array(M['raw_by']); ex = float((sh*rw)[:5].sum()/sh[:5].sum())
    res = {r['coin']: r for r in X['table'] if r['variant'] == X['chosen']}; liq4 = [c['coin'] for c in U['coins'] if c['group'] == 'liquid']; thin = [c['coin'] for c in U['coins'] if c['group'] == 'thin']
    cc = [res[c]['corr_10s'] for c in liq4]; ct = [res[c]['corr_10s'] for c in thin]
    coinrow = lambda c: (lambda z: f"<tr><td>{c}</td><td class=\"n\">{s(z['half_all'], 2)}</td><td class=\"n\">{s(-z['raw_all'], 1)}</td><td class=\"n\">{s(z['widen']['mean'])}<i>{rng(z['widen']['ci'])}</i></td><td class=\"n\">{z['widen']['positive']} of {z['widen']['n']}</td><td class=\"n\">{z['rho']['mean']:.2f}</td></tr>")(A['coins'][c]['10s'])
    ok = lambda b: 'Pass' if b else 'Fail'
    top = f"""<h1>Who costs the market maker money, and do they do it again tomorrow?</h1>
<p class="lede">On Hyperliquid every trade shows both addresses. Each day, counterparties are ranked by what the maker loses ten seconds after trading with them. The next day, over {n} pairs of days, <b>the costliest fifth costs {s(wd['mean'])} bp more than the others</b> (95% interval {rng(wd['ci'])}).</p>
<div class="stage"><div class="panel" id="slot"><div class="ctl"><button class="play" id="play" aria-label="Play"></button><input type="range" id="time" min="0" max="1000" value="0" aria-label="Position"></div></div>
<div class="side"><div><p class="big">{s(wd['mean'])} bp</p><p class="sub">extra cost of yesterday's costliest fifth, ten seconds after the trade</p>
<table><tbody>
<tr><td>Days on which it costs more</td><td class="n">{wd['positive']} of {n}</td></tr>
<tr><td>Half-spread paid, average</td><td class="n">{s(M['half_all'], 2)} bp</td></tr>
<tr><td>Maker fee, first tier</td><td class="n">{fee} bp</td></tr>
<tr><td>Rank correlation, day to day</td><td class="n">{rh['mean']:.2f}</td></tr></tbody></table></div>
<div><h2>Those fifths, next day</h2><p class="sub">Cost to the maker after 10 s, bp, half-spread included. Mean of {n} days.</p><table><tbody>
{''.join(f'<tr><td><span class="dot" style="background:{c}"></span>{nme}</td><td class="n">{s(-M["raw_by"][q])}</td></tr>' for q, c, nme in ((5, '#f4513f', 'Costliest fifth'), (4, '#f0a074', 'Fourth'), (3, '#8a91a3', 'Middle'), (2, '#8db9ea', 'Second'), (1, '#3987e5', 'Cheapest fifth'), (0, '#566079', 'Unranked')))}</tbody></table></div></div></div>"""
    body = f"""<div class="wide"><h2>By contract and by horizon</h2><p class="sub">{day(F['day1'])} and {day(F['day2'])}, the pair of days whose result is the median of the {n}. Each point is a counterparty with at least {C.MIN_ORDERS} orders on the ranking day. Curves and table use all {n} pairs; the curves use the 10-second ranking.</p>
<div class="bar"><label>Contract<select id="coin"></select></label><fieldset><legend>Cost measured after</legend><div class="seg" id="hz"></div></fieldset><fieldset><legend>Points</legend><div class="seg" id="dy"></div></fieldset></div>
<div class="legend">{''.join(f'<span><span class="dot" style="background:{c}"></span>{t}</span>' for c, t in (('#3987e5', 'Cheapest fifth'), ('#8db9ea', 'Second'), ('#8a91a3', 'Middle'), ('#f0a074', 'Fourth'), ('#f4513f', 'Costliest fifth')))}</div>
<div class="panel"><canvas id="x" role="img" aria-label="Counterparties by volume and cost, and average cost over time by fifth"></canvas></div>
<div class="tablewrap" id="tab" style="max-width:720px;margin-top:20px"></div></div>

<section><h2>The question</h2><div><p>A maker quotes the same price to everyone and pays for it when the other side knows more. A desk that recognises its clients can quote each one a different price, if yesterday's ranking still means something today. The question has two parts: does the ranking hold, and how many basis points is it worth?</p></div></section>

<section><h2>The method</h2><div>
<p>Every aggressive order on eight perpetual contracts, {day(A['first'])} to {day(A['last'])} 2026: {', '.join(liq4)} (ranks 1 to 4 by volume) and {', '.join(thin)} (ranks 15, 20, 25 and 30). About {round(M['orders2'], -4):,.0f} orders a day, from {round(M['n_addr'], -3):,.0f} addresses over each pair of days.</p>
<p>The cost is the move of the mid against the maker from the traded price, at 1 s, 10 s, 1 min and 5 min. Ten seconds was fixed in advance as the main horizon. Size weights are capped at the 90th percentile of each contract. Costs are taken relative to the contract's average that day.</p>
<p>An address needs {C.MIN_ORDERS} orders over {C.MIN_MINUTES} separate minutes to be ranked: about {round(M['n_ranked'], -2):,.0f} a day qualify. Their averages are shrunk towards the common mean by empirical Bayes. At the median address, {100*M['reliability']:.0f}% of the deviation is kept; the rest is noise.</p>
<p>The ranking of one day is measured on every order of the next. Intervals take the wider of two bootstraps, ten-minute blocks and whole days. The placebo shuffles the ranking between addresses.</p></div></section>

<section><h2>The result</h2><div>
<figure><figcaption>The costliest fifth costs more on {wd['positive']} days out of {n}</figcaption><p class="sub">Extra cost against the other ranked counterparties on the following day, bp after 10 s. Bars are 95% intervals for the day; the line is the mean.</p><div class="plot" id="c1"></div></figure>
<p>Shuffled rankings give {rng(wd['placebo_band'], 2)} bp on average over the {n} pairs. At one minute the extra cost is {s(m1['widen']['mean'])} bp ({rng(m1['widen']['ci'])}); at five minutes, {s(m5['widen']['mean'])} bp ({rng(m5['widen']['ci'])}). For the order of individual names the ranking is weak, with a rank correlation of {rh['mean']:.2f} ({rng(rh['ci'], 2)}). It separates groups.</p>
<p>Comparing only orders on the same side in the same ten minutes leaves {s(rob['side_time_effect']['widen']['mean'])} bp ({rng(rob['side_time_effect']['widen']['ci'])}): little of the cost comes from the market's direction. Keeping only orders that open a sequence, with none from the same address in the ten seconds before, gives {s(B['opening_orders']['widen']['mean'])} bp.</p>
<figure><figcaption>The signal sits in the large accounts</figcaption><p class="sub">Extra cost of the costliest fifth among addresses of similar volume on the ranking day, bp after 10 s, with 95% intervals.</p><div class="plot" id="c4"></div></figure>
<p>The costliest fifth brings {100*M['share'][5]:.0f}% of the flow, and its ten largest addresses make up {100*T['top10']['mean']:.0f}% of that. Volume alone is a decent guide: ranking by yesterday's volume gives {s(act['volume_only']['mean'])} bp. Among addresses of similar volume, the cost ranking still separates {s(act['within_volume']['mean'])} bp ({rng(act['within_volume']['ci'])}). It says nothing useful about small accounts.</p>
<p>Without the ten largest addresses of the period, the extra cost is {s(nl['10']['mean'])} bp; without the hundred largest, {s(nl['100']['mean'])} bp, still positive on {nl['100']['positive']} days of {n}.</p>
<figure><figcaption>The ranking still works ten days later</figcaption><p class="sub">Same measure, ranking left unchanged for one to ten days.</p><div class="plot" id="c2"></div></figure>
<p>Ten days later the extra cost is {s(A['lags']['10s']['10']['mean'])} bp ({rng(A['lags']['10s']['10']['ci'])}), and {100*A['lags']['10s']['10']['present']:.0f}% of the ranked addresses still trade.</p>
<figure><figcaption>What it is worth, and what is left when names are hidden</figcaption><p class="sub">Gain in bp on the flow that remains when the worst share is refused. The visible features are order size, levels swept, bursts, recent returns, book imbalance, spread and hour.</p><div class="plot" id="c3"></div></figure>
<p>Refusing the costliest fifth improves the average result on the remaining flow by {s(rf['mean'], 2)} bp ({rng(rf['ci'], 2)}). The average trade costs the maker {s(-M['raw_all'], 2)} bp after ten seconds, half-spread of {s(M['half_all'], 2)} bp included. Without the costliest fifth the maker {'earns' if ex > 0 else 'loses'} {s(abs(ex), 2)} bp. The maker fee is {fee} bp on the first tier and zero on the top ones: only makers who pay no fee break even.</p>
<p>At the same share of flow refused, a regression on visible features gains {s(vis['visible_at_share5']['mean'], 2)} bp ({rng(vis['visible_at_share5']['ci'], 2)}). __VIS__</p>
<figure><figcaption>Contract by contract</figcaption><p class="sub">Each contract ranked on its own orders, 10 s. Average half-spread, average cost to the maker, extra cost of the costliest fifth with its 95% interval.</p><div class="tablewrap"><table style="min-width:560px"><thead><tr><th></th><th class="n">Half-spread</th><th class="n">Cost, all</th><th class="n">Extra cost</th><th class="n">Days above 0</th><th class="n">Rank corr.</th></tr></thead><tbody>{''.join(coinrow(c) for c in liq4+thin)}</tbody></table></div></figure>
<figure><figcaption>Other kinds of flow</figcaption><p class="sub">Cost to the maker, bp, same weights. Liquidations are left out of the ranking.</p><div class="tablewrap"><table style="max-width:560px"><thead><tr><th></th><th class="n">Volume</th><th class="n">After 10 s</th><th class="n">After 1 min</th></tr></thead><tbody>{''.join(f'<tr><td>{t}</td><td class="n">{100*G[k]["ntl"]["mean"]:.1f}%</td><td class="n">{s(-G[k]["m10"]["mean"])}</td><td class="n">{s(-G[k]["m60"]["mean"])}</td></tr>' for k, t in (('other', 'Ordinary orders'), ('twap', 'TWAP slices'), ('vault', 'Vaults'), ('liquidation', 'Liquidations')))}</tbody></table></div></figure>
</div></section>

<section><h2>The verdict</h2><div>
<p class="verdict"><b>{prov}{vw}.</b> __VERDICT__</p>
<div class="tablewrap crit"><table><thead><tr><th>Criterion written before the data</th><th class="n">Obtained</th><th class="n">Outcome</th></tr></thead><tbody>
<tr><td>Rank correlation of at least 0.10, interval above zero, placebo below 1%</td><td class="n">{rh['mean']:.2f}<i>{rng(rh['ci'], 2)}</i></td><td class="n">{ok(cr['K1']['passed'])}</td></tr>
<tr><td>Extra cost of the costliest fifth of at least 1 bp, interval above zero</td><td class="n">{s(wd['mean'])} bp<i>{rng(wd['ci'])}</i></td><td class="n">{ok(cr['K2']['passed'])}</td></tr>
<tr><td>Gain of at least 0.25 bp on the remaining flow, interval above zero</td><td class="n">{s(rf['mean'], 2)} bp<i>{rng(rf['ci'], 2)}</i></td><td class="n">{ok(cr['K3']['passed'])}</td></tr>
<tr><td>Still there at 1 min (interval above zero) and at 5 min</td><td class="n">{s(m1['widen']['mean'])} and {s(m5['widen']['mean'])} bp</td><td class="n">{ok(cr['K4']['passed'])}</td></tr>
<tr><td>Positive on every pair of days</td><td class="n">{wd['positive']} of {n}</td><td class="n">{ok(cr['K5']['passed'])}</td></tr>
<tr><td>Five pairs of days recorded live</td><td class="n">{K['live_pairs']}</td><td class="n">{'Pass' if K['live_pairs'] >= 5 else 'Pending'}</td></tr></tbody></table></div>
<p style="margin-top:24px">The live recording started on 23 December 2026 with the true best bid and offer. After {L['hours']:.1f} recorded hours and {L['orders']:,} orders, the archive ranking of 18 to 20 December gives {s(lw['widen'])} bp ({rng(lci)}), and the ranking of the {'first half of the session on the second' if not L['live_pairs'] else 'previous live day'} gives {s(ins['widen'])} bp ({rng(ici)}). At five minutes the archive ranking gives {s(l5['widen'])} bp ({rng(l5c)}){', too wide to say anything' if l5c[0] < 0 < l5c[1] else ''}. __LIVE__</p>
</div></section>

<section><h2>Limits and sources</h2><div><ul>
<li>On this exchange the address appears after the trade. The value measured here belongs to someone who knows the client before quoting: a request for quote, a block, an internal desk.</li>
<li>Refusing or repricing a client changes the rest of the flow. The gain assumes that everything else stays as it was.</li>
<li>The archive has no best bid and offer. The mid is rebuilt from the last trade. On live data its ten-second costs correlate at {min(cc):.2f} to {max(cc):.2f} with the true ones on the four liquid contracts and at {min(ct):.2f} to {max(ct):.2f} on the thin ones, whose individual results are fragile.</li>
<li>One person can hold several addresses, and an address can change use. Addresses are public pseudonyms, shown truncated.</li>
<li>Four weeks, one exchange, one market regime. The eight contracts were chosen by their volume on 23 December, after the archive window.</li>
<li>A crypto venue shows names that an equity exchange hides. For equities, only the visible-feature result carries over as a method; the figures have to be measured again.</li></ul>
<p class="sub" style="margin-top:24px">Fills, liquidations, TWAP orders and minute books: <a href="https://huggingface.co/datasets/Hydromancer/hyperliquid-reservoir">Hyperliquid Market Data, Hydromancer Reservoir</a> (CC BY 4.0). Live trades and quotes, fee schedule: <a href="https://hyperliquid.gitbook.io/hyperliquid-docs">Hyperliquid public API and documentation</a>, read on 23 December 2026. Archive and exchange API agree on every fill of {W['identical']} addresses out of {W['addresses']} drawn for 20 December; the last one trades more than the API keeps.</p></div></section>"""
    texts = json.loads((V/'texts.json').read_text())
    for k, t in texts['blocks'].items(): body = body.replace(k, eval('f'+repr(t), {}, dict(vis=vis, s=s, rf=rf)))
    D = [p for p in range(n)]
    dates = [str(dt.date.fromisoformat(A['first'])+dt.timedelta(i)) for i in D]
    pr = [json.loads((C.DB/f'pairs/{d}.json').read_text())['horizons']['10s'] for d in dates]
    R = dict(n=n, title=texts['title'], titleSize=texts['size'], stripMean=wd['mean'], strip=[dict(d=d, v=p['widen'], ci=p['ci_fixed_ranking']['widen']) for d, p in zip(dates, pr)],
             lags=[dict(lag=int(k), v=z['mean'], ci=z['ci'], n=z.get('n', n), present=z.get('present')) for k, z in A['lags']['10s'].items()], volume=[dict(v=z['mean'], ci=z['ci']) for z in act['by_volume_group']], visible={k: vis[k] for k in ('shares', 'identity', 'visible', 'both')},
             coins={c: {h: {k: z[h][k] for k in ('widen', 'rho', 'insample', 'by', 'share')} for h in C.HORIZONS} for c, z in [('All', H), *A['coins'].items()]})
    for c in R['coins'].values():
        for h in c.values():
            h['widen'] = {k: v for k, v in h['widen'].items() if k in ('mean', 'ci', 'positive', 'n')}; h['rho'] = dict(mean=h['rho']['mean'])
    font = base64.b64encode((V/'fonts/latin.woff2').read_bytes()).decode()
    h = (V/'template.html').read_text()
    for k, v in {'__FONTS__': f"@font-face{{font-family:Inter;font-weight:100 900;src:url(data:font/woff2;base64,{font}) format('woff2')}}", '__TOP__': top, '__BODY__': body,
                 '__FEATURE__': js(F), '__PATHS__': js(P), '__RESULTS__': js(R)}.items():
        h = h.replace(k, v)
    (V/'index.html').write_text(h); print('index.html', round(len(h.encode())/1e6, 2), 'MB')


if __name__ == '__main__':
    main()
