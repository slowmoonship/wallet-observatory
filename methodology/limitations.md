# Limitations

- One chain and one headline contract. Activity on other chains, version-1 flow, legacy BKSwap, and routers that do not emit the measured event is outside the headline.
- The event is evidence of aggregator execution, not a fully decoded swap. In the 10 in-window audits from 2026-12-08 12:00 UTC, every receipt was successful and contained the aggregator event. Several did not contain the Uniswap V2 or V3 swap topics this project recognizes. The published count stays router transactions.
- Some transactions reach the contract through another caller. `transaction.from` can be a router, relayer, paymaster, or smart account.
- Topic3 is not a reliable sender.
- Token amounts, decimals, and historical prices are not applied. There is no USD volume.
- No second wallet is measured, so there is no ranking and no share.
- Public BSC `eth_getLogs` endpoints keep only a short recent window. Past that window they often return an empty array instead of an error. V0.1 does not treat that empty array as zero activity. The published history is the complete UTC hours that still fall inside a canary-checked window, so it is shorter than 7 days.
- A failed run keeps the previous snapshot and does not move the last successful collection time.
- Reorg protection is a 1,200-block delay. The newest complete hour is scanned again on each run. An older hour can be rebuilt with `--recollect YYYY-MM-DDTHH`.
- The 6-hour GitHub Actions schedule can start late. The site does not claim to be real time.
- Collection age, not the age of the last complete day, decides current / delayed / expired. A healthy snapshot can still end at the previous midnight.
