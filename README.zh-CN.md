# Wallet Observatory

Web3 钱包交易服务的独立链上研究。

**网站：** https://slowmoonship.github.io/wallet-observatory/  
**版本：** 0.1.0  
**作者：** slowmoonship

Wallet Observatory 统计能够用明确规则归因的钱包路由活动。V0.1 测量 BNB Chain 上的 Bitget Wallet DEX 聚合器 v2。它不是 Bitget 的产品，不是交易所储备站，也不是钱包排名。

## 测量范围

- 服务：Bitget Wallet DEX 聚合器 v2，`0xbc1d9760bd6ca468ca9fb5ff2cfbeac35d86c973`
- 公链：BNB Chain（链 ID 56）
- 路由交易：发出主题 `0x89a885b6…57b3` 的成功交易
- 交易发起地址：去重后的 `transaction.from`
- 窗口：公共 RPC 日志视野内的完整 UTC 小时，并等待 1,200 个确认区块。历史区间返回的空日志不会记成零。

不公布美元交易额，也不给其他钱包排名。首份快照是 19 个完整 UTC 小时，从 2026-12-07 18:00 到 2026-12-08 13:00，共 6,648 笔路由交易、2,361 个交易发起地址。之后的刷新会延长这个窗口。当前数字见 [`data/latest/manifest.json`](data/latest/manifest.json)。

聚合器 v1 会扫描并单独展示，不进入核心指标。旧版 BKSwap 和 Bitget 交易所地址不在范围内。

## 数据

数字来自 BNB Chain JSON-RPC。Dune Spellbook 提交 `0bade2a` 只作为归因依据。不使用 DefiLlama 数据，因其条款不允许再发布。

GitHub Actions 在 UTC 00:17、06:17、12:17、18:17 刷新。调度可能推迟。成功采集后 18 小时内为正常，18 至 36 小时为延迟，超过 36 小时为过期。

## 本地运行

需要 Python 3.12，没有第三方 Python 依赖。

```bash
python -m unittest discover -s tests -v
python scripts/update.py
python scripts/update.py --recollect 2026-12-08T05
cd site && python -m http.server 8765
```

检查失败时不会覆盖上一份合格快照。

## 许可

项目自有代码使用 MIT。见 `LICENSE` 与 `THIRD_PARTY_NOTICES.md`。链上数据和 Bitget Wallet 名称不在该许可内。

Wallet Observatory 是由 slowmoonship 独立维护的开源研究项目，与 Bitget Wallet 及其他钱包服务提供商不存在官方隶属、授权或背书关系。
