# Data sources

## Used

BNB Chain JSON-RPC.

Default endpoints:

- `https://bsc.publicnode.com`
- `https://bsc-rpc.publicnode.com`

Override them with `BSC_RPC_URLS` if needed. The collector reads logs with `eth_getLogs`, block times with `eth_getBlockByNumber`, and senders with `eth_getTransactionByHash`.

Before a block range is trusted, the collector checks that PancakeSwap V2 WBNB-USDT (`0x16b9a82891338f9ba80e2d6970fdda79d1eb0dae`, swap topic `0xd78ad95f…`) still returns logs there. That pair is an activity canary. Its swaps are not counted in the Bitget metric. An empty Bitget result is stored only when the canary is non-empty. An empty canary aborts the range.

The chain data are public. Derived hourly aggregates are republished. Sender address sets stay in the repository so the window's unique counts can be recomputed. They are not part of the website download bundle. Raw logs are not retained.

## Used only as attribution evidence

- Dune Spellbook macro `bitget_dex_aggregator_trades`, commit `0bade2a32cce12c6abe59230a09c1648ce1c280b`.
- Bitget Wallet X Dune dashboard: `https://dune.com/bitgetwallet/bitget-wallet-x`.
- Explorer contract pages for bytecode and public name tags.
- BitKeep `bkswapv2` repository, used to keep the legacy router out of scope.

No Dune query results are copied into the site.

## Reviewed and not used

DefiLlama shows Bitget Wallet aggregator volume. Its terms, clause 8, prohibit republishing the data without permission. Wallet Observatory does not copy DefiLlama values.

No paid data subscription is required.
