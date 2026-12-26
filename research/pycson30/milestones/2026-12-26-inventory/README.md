# PYCSON 3.15 · 跨时库存和低成本配料

2026 年 12 月 26 日。全部金额为美元。没有收集密钥或执行交易。**尚无经同一时段材料、完整费用和第三笔买单证实的正期望。**

## 先判断该不该等

12 月 23 日的四次双站材料观察合计约 45 分钟。以末次 D 批替代即时采购，A 至 C 批每个物品每站只保留较低的早期报价。选择时允许事后知道最低价、共用已充值钱包，不计短时额外占资。旧批报价只参与反事实测算。产物采用 12 月 26 日的两次共同买单，不能解释为 12 月 23 日可成交的利润。

| 搜索范围 | 末批第三笔 | 允许提前一件 | 提前两件 | 提前任意件 |
|---|---:|---:|---:|---:|
| 全部八系列 | −3.830 | −3.753 | −3.753 | −3.753 |
| 不用 P90 Shallow Grave | −4.208 | −4.200 | −4.200 | −4.200 |
| 同时排除手套、梦魇、蛇噬 | −8.349 | −8.349 | −8.349 | −8.349 |

按第二笔减 1 和第三笔净期望中较低者排序。跨站、跨时间重复材料以品名与磨损误差去重，未能确认真实资产身份。A 批以后 Waxpeer 增加的久经 Fowl Play 和相柳磨损签名分别为 1 和 2 个。不能从 45 分钟样本推算七天机会频率。

## 新的待检验组合

固定梦魇 8 件和蛇噬 2 件，均为 StatTrak。绕开了 P90、Falak、Prisma 2、Fowl Play 和 Wildfire，但仍与旧路线共享两个系列。产物均为久经档，Nightwish 和 Starlight Protector 各占 40%，In Living Color 和 The Traitor 各占 10%。平均归一化磨损至少为 0.1505 / 0.79，严格小于 0.3795。按模型，第三笔扣比例费后的期望回款为 39.6380，实际物品和解锁日价格未知。

在 D 批与上次 LIS-SKINS 样本的逐件磨损上，用各品名和档位的外部七日低价参考对降价幅度另设限制。最多降 15%，价格不会被压到参考价之下。缺少参考的物品、已经低于参考的报价维持原价。每档都重新配齐。注意限价是假设，跨站参考价不能证明原站卖家会降价，也不能证明能连续取得同档多件。所有情景都额外计七天占资。

| 可降价件数 | 选中组合完整成本 | 第二笔 | 第三笔 | 第四笔 |
|---|---:|---:|---:|---:|
| 0 | 43.876 | −3.791 | −4.238 | −5.031 |
| 5 | 40.814 | −0.730 | −1.176 | −1.969 |
| 6 | 40.312 | −0.227 | −0.674 | −1.467 |
| 7 | 39.774 | +0.311 | −0.136 | −0.929 |
| 8 | 39.405 | +0.679 | +0.233 | −0.560 |
| 9 | 38.983 | +1.102 | +0.655 | −0.138 |
| 10 | 38.614 | +1.470 | +1.024 | +0.231 |

求解器省略钱包材料额外七天占资得到乐观上限，再从选中组合扣除这部分费用。固定 8 加 2 时回款不变，两个结果分别给出最优利润的上、下界。两端算出的跨线件数一致。首个满足原第三笔亏损不超过 1 美元要求的档位是 6 件，首个同时满足第二笔至少 1 美元及第三笔为正的档位是 9 件。

- 固定提现费用不随采购改变，采购降幅以完整成本扣除 0.99 为分母。基准采购减 6% 时第三笔仍亏约 1.66。到亏 1 美元需减约 7.55%，第三笔保本约 9.88%，第二和第三笔同时达标约 11.17%，第四笔保本约 11.73%。
- 十件情景的配比为久经双持 Melondrama 两件、破损同款三件、破损 MP7 Abyssal Apparition 三件、破损 XOXO 两件。第四笔回款统一再降 1% 时约为 −0.158。第三笔口径下抽中 In Living Color 约亏 15.55，模型概率 10%。
- 继续保留只用不重合系列的对照。加上各档外部参考低价限制，即使允许每件降至该参考，保留实际观察磨损并计额外支付和持有压力，独立线选中组合第三笔约 −1.86。不要把相柳和 AUG 的无参考折扣试算当作实单。

## 数据与方法

前一轮的 [三站材料来源与费用](../2026-12-26-supply/README.md) 延用不变。额外压力包括 LIS-SKINS 2% 支付费用，以及所有资金按年化 5% 在 14 天基础上多计七天。钱包站沿用 3.9% 加每站 0.35 美元、5 美元最低入金与余额损耗。每炉固定 0.99 美元，卖出、提现和换汇依次乘 0.98、0.985、0.99。额外支出设为零。单项第三笔回款底线和 45% 集中度上限仍有效，订单数不等于不同买家数。

[汇总结果](aggregate.json) 分开记录不同证据，不能将其相加。

- earlier 是四批回顾。held 只是假定指定件数按同一比例降价，不设七日参考。新旧材料的同一磨损签名只能使用一次。
- price 与 support 是宽松筛选，允许价格与磨损分开配对。后者额外要求各档总磨损落在去重样本中相应件数的最小和最大总磨损之间。中间值未必能由具体物品组成。once 每种品名档位一次，spread 每站每个品名档位一次，repeat 极度乐观地重复各站最低价至可见总数量，week 允许反复使用七日参考价。它们均不代表足量库存。spread_fee 另加每站 0.35 美元，所有带 fee 的情景均加 2% 及七天占资。
- reprice 把参考价与观察磨损绑定后重新求解，100 表示允许降至参考价，未允许免费材料。ladder 是上表固定配比，upper 为暂时忽略钱包增量占资的净值，net 是选中组合计足占资后的净值。不得依据模型直接成交。
- 公开参考覆盖 19 个品名档位、35 个站点标识、569 条站点档位摘要。按各页磨损分档表显示的日期保留 12 月 24 至 26 日的页面。该日期只用于过滤过旧页面，无法作为逐站同步时间。没有把跨平台的最低价相加作为利润证据。

[程序](../../lab/inventory315.py) 需要 Python、NumPy、SciPy。运行命令为 `python lab/inventory315.py ARCHIVE DEPTH_JSON PUBLIC_JSON INDICATORS_JSON`。前三项沿用上一轮的私有档案、深度报告和 LIS-SKINS 报价格式。最后一项按网页名以武器和皮肤名的小写连字符形式为键，非久经档追加斜线与档位。每项包含 date、week 两个端点和 entries 站点、最低美元价、数量说明三元组列表。原始报价不进入仓库。[测试](../../lab/test_inventory315.py) 使用合成样本。快照缺失时无法据此复原当期市场。

## SteamAnalyst 参考页

- [five seven fowl play · ST field tested](https://www.steamanalyst.com/skin/five-seven-fowl-play/stattrak-field-tested)
- [cz75 auto xiangliu · ST field tested](https://www.steamanalyst.com/skin/cz75-auto-xiangliu/stattrak-field-tested)
- [p90 shallow grave · ST field tested](https://www.steamanalyst.com/skin/p90-shallow-grave/stattrak-field-tested)
- [aug death by puppy · ST field tested](https://www.steamanalyst.com/skin/aug-death-by-puppy/stattrak-field-tested)
- [dual berettas melondrama · ST field tested](https://www.steamanalyst.com/skin/dual-berettas-melondrama/stattrak-field-tested)
- [xm1014 xoxo · ST field tested](https://www.steamanalyst.com/skin/xm1014-xoxo/stattrak-field-tested)
- [famas djinn · ST field tested](https://www.steamanalyst.com/skin/famas-djinn/stattrak-field-tested)
- [mp9 food chain · ST field tested](https://www.steamanalyst.com/skin/mp9-food-chain/stattrak-field-tested)
- [famas rapid eye movement · ST field tested](https://www.steamanalyst.com/skin/famas-rapid-eye-movement/stattrak-field-tested)
- [sawed off wasteland princess · ST field tested](https://www.steamanalyst.com/skin/sawed-off-wasteland-princess/stattrak-field-tested)
- [dual berettas melondrama · ST well worn](https://www.steamanalyst.com/skin/dual-berettas-melondrama/stattrak-well-worn)
- [famas rapid eye movement · ST well worn](https://www.steamanalyst.com/skin/famas-rapid-eye-movement/stattrak-well-worn)
- [mp7 abyssal apparition · ST well worn](https://www.steamanalyst.com/skin/mp7-abyssal-apparition/stattrak-well-worn)
- [xm1014 xoxo · ST well worn](https://www.steamanalyst.com/skin/xm1014-xoxo/stattrak-well-worn)
- [mp9 food chain · ST well worn](https://www.steamanalyst.com/skin/mp9-food-chain/stattrak-well-worn)
- [xm1014 incinegator · ST battle scarred](https://www.steamanalyst.com/skin/xm1014-incinegator/stattrak-battle-scarred)
- [cz75 auto xiangliu · ST battle scarred](https://www.steamanalyst.com/skin/cz75-auto-xiangliu/stattrak-battle-scarred)
- [famas djinn · ST well worn](https://www.steamanalyst.com/skin/famas-djinn/stattrak-well-worn)
- [five seven fowl play · ST well worn](https://www.steamanalyst.com/skin/five-seven-fowl-play/stattrak-well-worn)
