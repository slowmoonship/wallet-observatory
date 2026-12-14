# Changelog

## Archived — 2026-12-14

- Automated data collection stopped. The last successful collection remains 2026-12-14 08:04:45 UTC.
- Day-to-day maintenance and further development stopped.
- The last quality-checked snapshot is preserved: 95 complete UTC hours, 2026-12-07 18:00 UTC through 2026-12-14 07:00 UTC, 38,990 router transactions, 9,590 transaction senders.
- The website is a historical snapshot. It no longer describes itself as live or on a six-hour refresh.
- Source, methodology, and the v0.1.0 release remain.
- The GitHub repository is archived after the final static deploy.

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
