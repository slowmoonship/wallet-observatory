# Wallet Observatory

Independent on-chain research of Web3 wallet trading services.

**Site:** https://slowmoonship.github.io/wallet-observatory/  
**Version:** 0.1.0  
**Author:** slowmoonship

Wallet Observatory counts public router activity that can be tied to a wallet service with a stated rule. V0.1 measures Bitget Wallet’s DEX aggregator on BNB Chain. It is not a Bitget product, not an exchange-reserve dashboard, and not a wallet ranking.

## What is measured

- Wallet service: Bitget Wallet DEX aggregator v2, `0xbc1d9760bd6ca468ca9fb5ff2cfbeac35d86c973`
- Chain: BNB Chain (chain id 56)
- Router transactions: successful transactions that emit topic `0x89a885b6…57b3`
- Transaction senders: distinct `transaction.from` values
- Windows: complete UTC hours inside the public RPC log horizon, after 1,200 blocks of confirmation. Empty historical `eth_getLogs` responses are not stored as zero.

USD volume is not published. Other wallets are not ranked. The first published window is 19 complete UTC hours, from 2026-12-07 18:00 through 2026-12-08 13:00: 6,648 router transactions and 2,361 transaction senders. Later refreshes extend that window. Current counts are in [`data/latest/manifest.json`](data/latest/manifest.json).

Version 1 of the aggregator is scanned and shown separately. It is not part of the headline. Legacy BKSwap and Bitget Exchange wallets are out of scope.

## Data

Counts are read from BNB Chain JSON-RPC. Dune Spellbook commit `0bade2a` is the attribution reference, not the data feed. DefiLlama figures are not copied; their terms do not allow republication.

The site refreshes from GitHub Actions at 00:17, 06:17, 12:17, and 18:17 UTC. The schedule can lag. A snapshot is current for 18 hours after a successful collection, delayed until 36 hours, and expired after that.

Homepage downloads:

- `data/daily_activity.csv`
- `data/daily_activity.json`
- `data/overview.json`
- `data/manifest.json`

## Run locally

Python 3.12. No third-party Python packages.

```bash
python -m unittest discover -s tests -v
python scripts/update.py
python scripts/update.py --recollect 2026-12-08T05
cd site && python -m http.server 8765
```

`python scripts/update.py` scans the verified log horizon, keeps already stored hours, audits sample transactions, and writes `data/latest` plus `site/data` only if the checks pass.

## Method

See `methodology/`. Short version: one event on one verified contract, deduplicated by transaction hash, senders taken from `transaction.from`, and no zero-filled gaps.

## License

Code written for this project is MIT. See `LICENSE` and `THIRD_PARTY_NOTICES.md`. Chain data and Bitget Wallet names are not covered by that license.

Wallet Observatory is an independent, open-source research project by slowmoonship. It is not affiliated with, endorsed by, or operated by Bitget Wallet or any other wallet provider.
