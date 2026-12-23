# 版本记录与复核入口

[3.13 第三笔重配、七天积料和跨平台补位](milestones/2026-12-23-pycson-3.13/README.md) · [离线比价页](reports/PYCSON_313.html) · [使用说明](app/README313.txt)

[3.12 跨平台同件比价与分批库存](milestones/2026-12-23-pycson-3.12/README.md) · [交互报告](reports/PYCSON_312.html) · [离线说明](app/README312.txt)

[3.11 移除 Prisma 2、跨系列补料与合并费用](milestones/2026-12-23-pycson-3.11/README.md) · [交互报告](reports/PYCSON_311.html) · [离线说明](app/README311.txt)

[3.10 联合配料与撞款上界](milestones/2026-12-23-pycson-3.10/README.md) · [交互报告](reports/PYCSON_310.html) · [离线说明](app/README310.txt)

[3.9 独立混搭、动态补料与多炉上限](milestones/2026-12-23-pycson-3.9/README.md) · [3.9 离线报告](reports/PYCSON_39.html)

从 12 月 21 日的逐件去重和报价刷新，到 12 月 23 日的跨系列重配与资金循环。原有 16 次提交的最终文档取自 pycson-footprints 的 c8fe7204。保留当时的限定条件与修正记录。3.2.1 的更新写在 3.2 记录内。更早的 V 系列仍可在[旧库历史版本](https://github.com/PYCSON/pycson-footprints/tree/e8e021669071e5bdfff69565ec84c6fbfb83dd4a)回看。

| 阶段 | 主要问题 | 记录 |
|---|---|---|
| 01–02 | 跨快照逐件去重、报价时序和断点恢复 | [源码索引](history/SOURCE_INDEX.tsv) |
| 2.0–2.1 | 跨系列合同、真实挂牌和磨损范围 | [还原旧版](history/restore.py) |
| 2.2–2.5.3 | 31 条匿名订单被误删，分离价格和买家证据 | [README](milestones/2026-12-22-pycson-2.5.3/README.md) · [README.zh-CN](milestones/2026-12-22-pycson-2.5.3/README.zh-CN.md) · [REPLAY](milestones/2026-12-22-pycson-2.5.3/REPLAY.md) · [evidence](milestones/2026-12-22-pycson-2.5.3/evidence.json) |
| 2.8 | 2.6–2.8 逐笔深度、补料、恢复时间与 7 天盲测 | [METHOD](milestones/2026-12-22-pycson-2.8/METHOD.md) · [README](milestones/2026-12-22-pycson-2.8/README.md) |
| 2.9 | 独立炉次与多笔买单同时丢失 | [DEPTH](milestones/2026-12-22-pycson-2.9/DEPTH.md) · [README](milestones/2026-12-22-pycson-2.9/README.md) |
| 3.0 | 扩大混搭范围与逆向压力测试 | [README](milestones/2026-12-22-pycson-3.0/README.md) |
| 3.1 | 逐笔验证与材料重用对上界的影响 | [README](milestones/2026-12-22-pycson-3.1/README.md) · [VERIFICATION](milestones/2026-12-22-pycson-3.1/VERIFICATION.md) |
| 3.2 | 3.2 与 3.2.1 去除核心产物和隔夜物料失效 | [README](milestones/2026-12-22-pycson-3.2/README.md) |
| 3.3 | 跨等级搜索与缺料证明 | [README](milestones/2026-12-23-pycson-3.3/README.md) |
| 3.4 | 产物冲击、失败信号与保本线 | [README](milestones/2026-12-23-pycson-3.4/README.md) |
| 3.5 | 独立配方和分散化代价 | [README](milestones/2026-12-23-pycson-3.5/README.md) |
| 3.6 | 逆向预算、补缺和退出容量 | [README](milestones/2026-12-23-pycson-3.6/README.md) |
| 3.7 | 材料深度与资金循环 | [README](milestones/2026-12-23-pycson-3.7/README.md) |
| 3.7.1 | 搜索深度和共享稀缺输入 | [README](milestones/2026-12-23-pycson-3.7.1/README.md) |
| 3.8 | 去除单件、同款和整系列并量化降价缺口 | [README](milestones/2026-12-23-pycson-3.8/README.md) |
| 3.8.1 | 实际产物分支、静态库存上限与补货要求 | [资金实验](milestones/2026-12-23-pycson-3.8.1/README.md) · [交互报告](reports/PYCSON_381.html) |

## 原始提交索引

[旧版首页](footprints-overview.md)保留迁移前的仓库说明。以下链接用于追溯旧记录，后续以 core 提交为准。

- [baca22bd](https://github.com/PYCSON/pycson-footprints/commit/baca22bdbfa79e578f60c9d34b3f7f4d20824f57)　Record PYCSON 2.2–2.5.3 research milestone and the 31-of-32 bid filter regression
- [23b4d137](https://github.com/PYCSON/pycson-footprints/commit/23b4d1371ad52f93024349e90ea23cd8aa35221a)　Document PYCSON 2.6–2.7 replay and 2.8 recovery protocol
- [012981a4](https://github.com/PYCSON/pycson-footprints/commit/012981a4e410aa502f71753d0df9aad5ce163222)　Record PYCSON 2.8 recovery evidence and seven-day validation limits
- [28232f49](https://github.com/PYCSON/pycson-footprints/commit/28232f4938b462d881f3cc610ef656b70d550928)　Record 2.9 disjoint rotation, stop rule, and failed forecast calibration
- [0b3b2e08](https://github.com/PYCSON/pycson-footprints/commit/0b3b2e082211013ad91a45bd77d7a57005dcce07)　Document distinct versus concentrated bid losses and joint allocation in 2.9
- [007dc550](https://github.com/PYCSON/pycson-footprints/commit/007dc55069da8a3c5423a89045dd04832025fd0e)　Document PYCSON 3.0 bounded mixture search, depth stress and adverse evidence
- [37753e5d](https://github.com/PYCSON/pycson-footprints/commit/37753e5d1361182de7c89f8cb707c9599e7dfb1a)　Record PYCSON 3.1 recovery limits and disjoint allocation stress tests
- [66a1e556](https://github.com/PYCSON/pycson-footprints/commit/66a1e556e9d48a7ddac8221dec56b1ac66103042)　Record PYCSON 3.1 eligible-book validation and allocation ceiling
- [69613014](https://github.com/PYCSON/pycson-footprints/commit/69613014fb50321059d66d41250254905227d928)　Record PYCSON 3.2 zero-Tec-9 search, distinct batches and replenishment tests
- [a3941ad7](https://github.com/PYCSON/pycson-footprints/commit/a3941ad7c97302ad63473e375228d0dc46c93ca4)　Record 3.2.1 next-day input attrition and disjoint capacity bounds, correct D fee entry
- [5f87496d](https://github.com/PYCSON/pycson-footprints/commit/5f87496d7a774abe55709cade76c530d5202a3e6)　Document PYCSON 3.3 search bounds, material dropout certificates and disjoint capacity
- [e8505b6a](https://github.com/PYCSON/pycson-footprints/commit/e8505b6a2dbb3948d0a7cc333751154abad0261f)　Document PYCSON 3.4 outcome shocks, order-depth falsification and conditional breakpoints
- [01874f13](https://github.com/PYCSON/pycson-footprints/commit/01874f13d1c4102fe761135553249179646f6110)　Record PYCSON 3.5 diversification trade-offs, independent capacity bounds and replenishment controls
- [66c0e0bb](https://github.com/PYCSON/pycson-footprints/commit/66c0e0bb6fd18c04e018acf80e658a28b39998f9)　Document PYCSON 3.6 inverse budgets, replenishment replay and exit capacity
- [56fae126](https://github.com/PYCSON/pycson-footprints/commit/56fae1262af935207d18b1e294cacf3e003f7d71)　Document 3.7 material depth, frozen-basket failure and funding risk
- [c8fe7204](https://github.com/PYCSON/pycson-footprints/commit/c8fe72047a2a0f6dbb63fda630c0871e0991194d)　Record PYCSON 3.7.1 search-depth comparison and shared-inventory capacity bounds
