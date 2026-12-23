# Toxic Flow Ranking

Can a market maker rank its counterparties by what they cost after the trade, and does the ranking hold the next day? Hyperliquid publishes
both addresses of every trade, which makes the question measurable.

<p align="center"><a href="output/clip.mp4"><img src="output/clip.gif" width="640" alt="Counterparties ranked by yesterday's cost, measured the next day"></a></p>

**Verdict: CONDITIONAL, provisional.** All five criteria pass on 28 pairs of days from a public archive. GO also requires five pairs of days
recorded live with the true best bid and offer; that recording ends on 28 December 2026.

| Criterion written before the data (10 s after the trade) | Obtained on 28 pairs | 95% interval | Outcome |
|---|---|---|---|
| K1 rank correlation of at least 0.10, placebo p < 0.01 | 0.115, p = 0.002 | 0.093 to 0.130 | Pass |
| K2 extra cost of the costliest fifth of at least 1 bp | 1.61 bp | 1.46 to 1.73 | Pass |
| K3 refusing that fifth gains at least 0.25 bp on the rest | 0.70 bp | 0.63 to 0.75 | Pass |
| K4 still there at 1 min and 5 min | 1.42 and 1.14 bp | 1.31 to 1.57, 0.82 to 1.46 | Pass |
| K5 positive on every pair of days | 28 of 28 | lowest day 1.03 bp | Pass |
| Five pairs of days recorded live | 0 so far | | Pending |

- The average trade costs the maker 0.64 bp after ten seconds, half-spread of 0.51 bp included. Without the costliest fifth the maker earns
  0.08 bp. The maker fee is 1.5 bp on the first tier and zero on the top ones (`output/archive_results.json`).
- With names hidden, a regression on visible order and book features keeps 53% of the value: 0.37 bp against 0.70 bp at the same share of flow.
- The signal sits in the large accounts. Ranking by volume alone gives 1.08 bp; among addresses of similar volume the cost ranking still gives
  1.51 bp, and about zero for the smallest accounts (`output/description.json`).
- The ranking still separates 1.58 bp ten days later.

## Run

```
python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
source .venv/bin/activate
python3 main.py init       # contracts by the written rule, check of the aggressor field
python3 main.py fetch      # public archive, column reads, about 50 MB per day; the database takes 1.3 GB
python3 main.py analyze    # tests, archive, independent recomputation, live, verdict
python3 main.py viz        # page, clip, poster
```

## Live recorder

`toxic-flow-collector` is a transient user service: public trades and best bid/offer on eight contracts, 400 MB of memory, 1.5 GB of disk at
most. It stops by itself on 28 December 2026 at 10:40 Paris time, a date kept in `data/live/deadline`. It does not survive a reboot.

```
./start_collector.sh                                          # start, or restart after a reboot (same end date, gap logged)
systemctl --user status toxic-flow-collector                  # state
systemctl --user stop toxic-flow-collector                    # stop
source .venv/bin/activate && python3 main.py live && python3 main.py viz    # refresh the verdict and the page
```

The full command behind `start_collector.sh`, from this folder:

```
systemd-run --user --unit=toxic-flow-collector -p MemoryMax=400M -p CPUWeight=20 -p RuntimeMaxSec=432000 -p Restart=on-failure -p RestartSec=10 -p WorkingDirectory="$PWD" "$PWD/.venv/bin/python" -u "$PWD/collector.py"
```

`data/live/gaps.csv` lists the periods without data. One so far: 12:08 to 13:01 on 23 December, after the machine crashed.

## How it works

- `analysis/archive.py` reads the archive column by column and keeps the aggressor's side of eight contracts.
- `analysis/tape.py` groups fills into orders and rebuilds the mid from the last trade. That choice was made on live data, against recorded mids,
  before any ranking (`output/mid_reconstruction.json`).
- `analysis/core.py` shrinks each address's average by empirical Bayes, forms fifths, measures them on the next day, and runs the block
  bootstrap and the placebo.
- `analysis/visible.py` fits the regression on what a maker can see without the name.
- `analysis/live.py` repeats the test on the recorded feed. `analysis/verdict.py` reads the criteria.
- `analysis/recheck.py` recomputes the headline number of three days from raw fills with separate code: largest gap 0.0014 bp.

## Limits

- The address appears after the trade. The value belongs to someone who knows the client before quoting.
- The gain assumes that the rest of the flow stays as it was.
- The rebuilt mid is precise on BTC, ETH, HYPE and ZEC (correlation 0.96 to 0.99 with true ten-second costs) and rough on the thin contracts (0.37 to 0.89).
- Four weeks, one exchange. The eight contracts were chosen by their volume on 23 December, after the archive window.

## Published files

Code, tests, result files, clip, poster and the interactive page `visualization/index.html` (download it and open it in a browser).
Recorded and archived trades stay local; `main.py fetch` downloads the archive again.

## Sources

[Hyperliquid Market Data, Hydromancer Reservoir](https://huggingface.co/datasets/Hydromancer/hyperliquid-reservoir), CC BY 4.0.
[Hyperliquid public API and fee schedule](https://hyperliquid.gitbook.io/hyperliquid-docs), read on 23 December 2026. Addresses are public
pseudonyms, shown truncated.

The plan (`initial_plan.md`) and the dated deviations (`CHANGELOG.md`) are in French.

---

One of fifteen projects on public data. The others: [vincent.nazzareno.fr](https://vincent.nazzareno.fr/en/#numbers).
