# Wallet Observatory

> 项目状态：已归档
>
> Wallet Observatory 是由 slowmoonship 独立开发的开源研究项目。目前已停止后续开发、自动数据采集及日常维护。
>
> 本仓库、研究方法、历史数据和最终网站将继续保留，作为项目历史记录。
>
> 所有公开指标均为历史观测数据，不代表实时市场情况。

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

不公布美元交易额，也不给其他钱包排名。保留的快照从 2026-12-07 18:00 UTC 到 2026-12-14 07:00 UTC：95 个完整 UTC 小时、38,990 笔路由交易、9,590 个交易发起地址。该跨度内有未采集的小时，图表中保持空白。最后一次成功采集是 2026-12-14 08:04:45 UTC。数字见 [`data/latest/manifest.json`](data/latest/manifest.json)。

聚合器 v1 会扫描并单独展示，不进入核心指标。旧版 BKSwap 和 Bitget 交易所地址不在范围内。

## 数据

数字来自 BNB Chain JSON-RPC。Dune Spellbook 提交 `0bade2a` 只作为归因依据。不使用 DefiLlama 数据，因其条款不允许再发布。

项目运行期间，GitHub Actions 曾在 UTC 00:17、06:17、12:17、18:17 刷新。该调度已经停止。网站是静态历史快照。

## 本地查看快照

需要 Python 3.12，没有第三方 Python 依赖。下面的命令只用于查看已保存的数据。它们不是正在运行的服务，也不应用于恢复公开更新。

```bash
python -m unittest discover -s tests -v
mkdir -p site/data
cp data/latest/*.json data/latest/*.csv site/data/
cd site && python -m http.server 8765
```

原先的采集入口 `python scripts/update.py` 仍留在仓库中，但不再定时执行。

## 许可

项目自有代码使用 MIT。见 `LICENSE` 与 `THIRD_PARTY_NOTICES.md`。链上数据和 Bitget Wallet 名称不在该许可内。

Wallet Observatory 是由 slowmoonship 独立维护的开源研究项目，与 Bitget Wallet 及其他钱包服务提供商不存在官方隶属、授权或背书关系。
