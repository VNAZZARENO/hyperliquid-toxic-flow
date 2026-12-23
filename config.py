"""Frozen parameters. Everything here was fixed in initial_plan.md before collection."""
from pathlib import Path
ROOT = Path(__file__).resolve().parent
LIVE, HIST, DB, OUT = ROOT/'data/live', ROOT/'data/history', ROOT/'db', ROOT/'output'
INFO, WS = 'https://api.hyperliquid.xyz/info', 'wss://api.hyperliquid.xyz/ws'
LIQUID, THIN = (1, 2, 3, 4), (15, 20, 25, 30)     # ranks by 24 h notional at launch
HORIZONS = {'1s': 1_000, '10s': 10_000, '1m': 60_000, '5m': 300_000}
MAIN = '10s'
MIN_ORDERS, MIN_MINUTES, Q = 10, 5, 5
CAP_Q, BLOCK_MS, EMBARGO_MS, DRAWS, SEED = .90, 600_000, 300_000, 2000, 20261223
WEIGHT_PER_MIN = 700                              # shared quota is 1200 per minute and per IP
COLLECT_S, MAX_BYTES = 431_000, 1_500_000_000
UA = {'User-Agent': 'research-client/1.0'}
HF = 'https://huggingface.co/datasets/Hydromancer/hyperliquid-reservoir/resolve/main'
ARCHIVE_DAYS = ('2026-11-22', '2026-12-20')       # 29 days, 28 pairs
MIN_LIVE_HOURS = 8                                # a live UTC day counts from 8 recorded hours
