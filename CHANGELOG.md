# Changelog

## 0.1.0

- Public site for Wallet Observatory.
- Measures Bitget Wallet DEX aggregator v2 on BNB Chain.
- Metrics are attributed router transactions, distinct transaction senders, tracked chains, and verified contracts.
- Version 1 of the aggregator is scanned and kept out of the headline.
- USD volume, wallet rankings, and cross-chain volume are not published.
- First snapshot: 19 complete UTC hours, 2026-12-07 18:00 UTC through 2026-12-08 13:00 UTC, 6,648 router transactions and 2,361 transaction senders. Later runs append hours. This is not a 7-day or 30-day history.
- Missing hours are not filled with zero. An empty `eth_getLogs` array outside the public node's log horizon is rejected.
- GitHub Actions refreshes the snapshot every six hours and deploys GitHub Pages.
- A failed collection does not replace the last passing snapshot.
