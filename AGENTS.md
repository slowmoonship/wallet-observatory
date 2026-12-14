# AGENTS.md

本项目已经正式归档。

未经项目所有者重新明确授权，任何 AI Agent 不得恢复数据采集、重新启用 GitHub Actions、继续开发新版本或解除仓库归档状态。

Wallet Observatory is archived. It measured public on-chain wallet trading services and published a static site. V0.1 measured Bitget Wallet router activity on BNB Chain. Do not collect new chain data.

## Do not break

- Do not call router events “users”, “USD volume”, “market share”, or “all wallet transactions”.
- Do not fill a missing hour with zero. A real zero is allowed only when the activity canary still returns logs for that range.
- Do not replace `data/latest` when collection or quality checks fail.
- Do not add DefiLlama values. Their terms forbid republication.
- Do not mix Bitget Exchange wallets or legacy BKSwap into the headline.
- Do not enable a low-confidence rule.
- Keep `slowmoonship` lowercase.
- Keep the site working at `/wallet-observatory/`. Use relative asset paths.

## Layout

- `registry/` attribution rules and contracts.
- `observatory/` collection, metrics, and publication.
- `scripts/update.py` production entrypoint.
- `data/historical/hours/` per-hour counts inside the verified log window.
- `data/historical/hour_senders/` sender sets used for unique counts. Not copied to the website.
- `data/latest/` published aggregates.
- `site/` static dashboard. `site/data/` is generated.
- `methodology/` the method that the site must match.
- `tests/test_core.py` offline metric tests.

## Commands

```bash
python -m unittest discover -s tests -v
python scripts/update.py
python scripts/update.py --recollect 2026-12-08T05
python scripts/update.py --skip-collect
```

Serve the site locally from `site/` after a successful publish. `site/data/` must exist.

## Deploy

The former workflow `refresh-and-deploy` collected on `17 */6 * * *` and deployed Pages. That schedule is removed and the workflow is disabled. Do not enable it. A one-time static publish may copy `data/latest` into `site/data` without calling `scripts/update.py`.

## Current V0.1 scope

Implemented: BNB Chain, Bitget Wallet aggregator v2 event counts, transaction senders, complete UTC hours inside the public RPC log horizon, contract table, data health, English and Chinese UI.

Not a full UTC day. Free BSC `eth_getLogs` endpoints return empty arrays beyond a short horizon. Do not backfill those ranges as zero.

Not implemented: USD volume, other wallet rankings, cross-chain routes, Ethereum and other chains, legacy BKSwap.
