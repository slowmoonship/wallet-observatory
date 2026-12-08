# Attribution

V0.1 publishes one high-confidence rule.

| Field | Value |
| --- | --- |
| Rule | `bitget_bsc_aggregator_v2_event` |
| Chain | BNB Chain, chain id 56 |
| Contract | `0xbc1d9760bd6ca468ca9fb5ff2cfbeac35d86c973` |
| Event topic0 | `0x89a885b6900024aaed2c0845aad74f2204445bf00ac135917c70f57540e557b3` |
| Version label | 2, from Dune Spellbook |
| Confidence | high |

A transaction is counted once when that contract emits the topic. The sender is `transaction.from`.

## Why this contract

- `eth_getCode` on BNB Chain returned bytecode on 2026-12-08.
- [Dune Spellbook commit 0bade2a](https://github.com/duneanalytics/spellbook/blob/0bade2a32cce12c6abe59230a09c1648ce1c280b/dbt_subprojects/dex/macros/models/_project/bitget_dex_aggregator_trades.sql) maps the address to Bitget’s DEX aggregator, version 2, and uses the same event topic for routed or sponsored flow.
- The [Bitget Wallet X Dune dashboard](https://dune.com/bitgetwallet/bitget-wallet-x) lists the address.
- BscScan labels it `Bitget: DEX Aggregator`.

Spellbook is an attribution reference. These counts are not queried from Dune.

## Sample review before release

Twelve recent head transactions were read on 2026-12-08. All had receipt status `0x1`. Six were direct calls to the aggregator with selector `0xd984396a`, and in those six the event topic3 equalled `transaction.from`. The other six were internal calls from a different `to` address. Topic3 matched `from` in only two of those six. Eleven of the twelve receipts also contained a recognized AMM swap log (`Uniswap V2` topic `0xd78ad95f…` or `Uniswap V3` topic `0xc42079f9…`). One receipt did not.

That is why the metric is named router activity. It is not named successful swaps, and topic3 is not named the transaction sender.

Each production refresh audits at least ten transactions inside the published UTC hours. The audit requires a successful receipt, the aggregator event, a block inside that hour, and `from` present in that hour’s sender set.

## Scanned but not in the headline

`0xe17162b840cb9a8f6d9920e5832d58f6461cace8` is Spellbook’s version 1. It is scanned with the same topic. Until an in-window transaction is sampled, its counts stay out of the headline and are marked medium confidence.

## Not measured

- `0x6752b178e2ed13bcee6951cef907b44c95c5d630`: Spellbook lists it as a possible `tx.to`. Bytecode exists on BNB Chain. The measured event was absent in an 8,000-block probe. Confidence: low.
- `0x704de6944de10b69a5357b9cb976dbe89d6ea414`: Spellbook lists it. `eth_getCode` on BNB Chain was empty. Confidence: low.
- `0xd1ca1f4dbb645710f5d5a9917aa984a47524f49a`: BitKeep BKSwap v2 router from the public `bkswapv2` repository. Historical BitKeep flow is out of scope.

Bitget Exchange deposit, withdrawal, and reserve addresses are not part of this project.
