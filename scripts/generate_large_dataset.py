"""Generate the Milestone 4 scale dataset: 100,000+ marketplace transactions.

Usage: python -m scripts.generate_large_dataset [--customers 4300] [--out data/large]

Same simulation as the Milestone 2 data (personas, seasonality, trend, real
order baskets, browsing), only with more customers, so every analytics
pipeline sees realistic structure at scale. The plan's sample generator drew
independent random numbers, which no forecasting or recommendation model can
learn from. Files go to data/large/ (not committed; about 40 MB).
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

from scripts.generate_milestone2_data import build


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--customers', type=int, default=4300)
    parser.add_argument('--seed', type=int, default=2026)
    parser.add_argument('--out', default='data/large')
    args = parser.parse_args()
    started = time.time()
    tables = build(seed=args.seed, n_customers=args.customers)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for name, frame in tables.items():
        frame.to_csv(out / f'{name}.csv', index=False)
    tx = tables['transactions']
    print(f"{len(tx):,} transactions, {tx['order_id'].nunique():,} orders, {len(tables['customers']):,} customers, "
          f"{len(tables['interactions']):,} browsing events -> {out} ({time.time() - started:.0f} s)")
    if len(tx) < 100_000:
        print('WARNING: fewer than 100,000 transactions; raise --customers')


if __name__ == '__main__':
    main()
