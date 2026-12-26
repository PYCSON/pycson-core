# PYCSON 3.15 · 三站补料与两件低价材料的条件

**2026-12-26　离线研究，尚无通过同一时段核验的正期望组合。** 搜索不使用 Falak 或 Prisma 2。以下为美元期望值，未发生交易。固定买单，先比较原价，再测试一两件异常低价对整炉的作用。另做买单变动测试，两种好处不相加。

## 最值得关注的两个变化

在 8 个系列中排除手套、梦魇和蛇噬，得到与原 P90 主线无共同系列的组合。原价最优为 CS20 六件加初代 Prisma 四件。只有两件可降价时，最有效的配比变成 CS20 八件加 Spectrum 两件。放开系列限制后，Fowl Play 的门槛较低，但仍要五件 P90。

| 原买单不变，限两件各降 20% | 两件参考合计 | 第三笔净期望 | 第四笔净期望 | 额外支付和持有后第三笔 | 同条件第四笔 |
|---|---:|---:|---:|---:|---:|
| 相柳两件 ＋ AUG 八件 | 28.92 | −0.141 | −1.740 | −1.367 | −2.967 |
| Fowl Play 两件 ＋ P90 五件、双持两件、MP7 一件 | 26.13 | +1.048 | −0.120 | +0.506 | −0.661 |

全部为久经 StatTrak。AUG 为 Death by Puppy，P90 为 Shallow Grave，双持为 Melondrama，MP7 为 Abyssal Apparition。额外条件对 LIS-SKINS 所有材料加收假设的 2% 并多计七天资金占用。不假定旧报价保留七天，未观测到上述两件同时打折。每一笔按同一产物档从高到低排序。第四笔作为额外压力情景。这里没有证明不同买单来自不同买家。

### 固定上述八件补料时的预警条件

以下均为两件合计挂牌价上限，向下取到美分。第三笔保本同时要求第二笔净期望至少 1 美元。第三笔、第四笔严格为正需要低于各自未取整的阈值。磨损范围向内取整，两件物品仍需分别属于久经档并去重。其他八件改变时必须重算。

| 材料 | 两件原始磨损之和 | 第三笔保本 | 加费及持有后第三笔 | 加费及持有后第四笔 |
|---|---:|---:|---:|---:|
| 相柳 | 0.47735 至 0.50638 | 22.99 | 21.79 | 20.23 |
| Fowl Play | 0.30001 至 0.59017 | 21.95 | 21.39 | 20.25 |

允许重配全炉时，相柳两件同时降约 17.03% 可触及第三笔亏 1 美元，降约 20.49% 可保本，加费及持有后需约 24.62%。只允许一件降价时，独立组合变为七件 AUG、两件战痕 Incinegator 和一件相柳，保本需约 32.10%。不限系列，两件 Fowl Play 的相应保本降幅约 16.00%，加费及持有后约 18.11%。这些都是相对被选挂牌的假设降幅，不代表价格出现的频率。

## 换采购来源本身有多少用

| 固定产物概率与档位 | Waxpeer 第三笔 | 三站择优第三笔 | 采购节省 | 三站择优第四笔 |
|---|---:|---:|---:|---:|
| CS20 六件、初代 Prisma 四件 | −8.35 | −3.86 | 9.20% | −5.30 |
| 梦魇三件、蛇噬七件 | −4.21 | −3.16 | 2.76% | −4.13 |
| 手套六件、梦魇三件、蛇噬一件 | −3.83 | −3.53 | 0.46% | −4.46 |

节省按扣除固定提现 0.99 美元后的两份成本比较。在这些异时样本中，只有第一行超过 4% 至 6% 目标。第二行每投入 100 美元预期亏 8.32，第三行亏 5.31。若三站择优后还能统一降低含费采购成本，允许重新选择全部配比，第三笔到亏 1 美元还需约 3.78%，保本还需约 5.11%。这部分没有实现。

## 单独改变买单

在单项期望回款占比不超过 45% 的条件下，增加一笔 76.621 美元的破损 StatTrak AWP Wildfire 买单并重配为六件 AUG、三件 XM1014 和一件 FAMAS Djinn，第三笔约 +0.055，第四笔 −5.332。若同时提高 The Emperor 的第三笔，第三笔可到 +0.679。单独为 Wildfire 增加两笔 80.392 美元的假想订单并重配，第三笔 +0.844，第四笔 −1.341。额外支付费 2% 足以吃掉这个优势。

## 数据和复核

- 12 月 23 日 D 批 Waxpeer 7,804 行、Market 2,514 行。12 月 26 日双次观察的产物买单覆盖 16 档。公开页面补入 698 行。共 11,016 个来源报价，包含跨站重叠。只在这些来源和已经观察到的档位上优化。
- 由同品名磨损误差区间消除重复，公开磨损保留至少七位小数，容差 0.00000012，不能证明实际物品身份。按各自上下限归一化磨损，再核对产物档。按系列件数分摊概率，同系列同权。保留原第三笔最低回款筛选和单一产物 45% 上限。
- Waxpeer 和 Market 延用原支付模型，每站 3.9% 与 0.35 美元，最低入金及未花余额按原模型。LIS-SKINS 先假设标价即实付，另测加费。年化占用 5%，基准 14 天。卖出、提现、汇兑合计按 0.98 × 0.985 × 0.99，另扣 0.99 美元。每炉其他费用设为 0。真实支付、交割和七天后售价都未得到确认。
- [研究程序](../../lab/sourcing315.py) 使用 Python、NumPy 和 SciPy。命令为 `python sourcing315.py ARCHIVE DEPTH_JSON PUBLIC_JSON`。前两个参数是项目私有档案根目录和 check315 深度报告，第三个是精确品名映射到一组磨损字符串与美元价格二元组。程序只读本地文件，不含账户接口。[测试](../../lab/test_sourcing315.py) 使用合成数据，包括小规模穷举对照、跨站重复、最低入金和磨损预算。
- [聚合结果](aggregate.json) 中的 discount_cases 每次都重新配十件，pair_windows 固定在 20% 情景下选出的八件。events 只模拟买单。removals 逐炉移除原料，并未扣减买单，不可当作连续成交能力。hypothesis 是单独的历史统一折扣假设。eligible_for_review 始终为 false。
- 只在出现价差、足够的有效买单或实际费用信息时复核。没有把历史和当期报价拼成可以成交的订单。

## 公开报价来源

[支付与服务条款](https://lis-skins.com/zh/user-agreement/)　以下为动态页面，价格会改变，不能据此复原采样时点。

- [StatTrak™ MP7 · Abyssal Apparition (Field-Tested)](https://lis-skins.com/market/csgo/stattrak-mp7-abyssal-apparition-field-tested/)　50 行
- [StatTrak™ XM1014 · XOXO (Field-Tested)](https://lis-skins.com/market/csgo/stattrak-xm1014-xoxo-field-tested/)　50 行
- [StatTrak™ P90 · Shallow Grave (Field-Tested)](https://lis-skins.com/market/csgo/stattrak-p90-shallow-grave-field-tested/)　50 行
- [StatTrak™ Five-SeveN · Fowl Play (Field-Tested)](https://lis-skins.com/market/csgo/stattrak-five-seven-fowl-play-field-tested/)　50 行
- [StatTrak™ Dual Berettas · Melondrama (Field-Tested)](https://lis-skins.com/market/csgo/stattrak-dual-berettas-melondrama-field-tested/)　50 行
- [StatTrak™ XM1014 · XOXO (Well-Worn)](https://lis-skins.com/market/csgo/stattrak-xm1014-xoxo-well-worn/)　48 行
- [StatTrak™ MP7 · Abyssal Apparition (Well-Worn)](https://lis-skins.com/market/csgo/stattrak-mp7-abyssal-apparition-well-worn/)　50 行
- [StatTrak™ Five-SeveN · Fowl Play (Well-Worn)](https://lis-skins.com/market/csgo/stattrak-five-seven-fowl-play-well-worn/)　50 行
- [StatTrak™ CZ75-Auto · Xiangliu (Field-Tested)](https://lis-skins.com/market/csgo/stattrak-cz75-auto-xiangliu-field-tested/)　50 行
- [StatTrak™ AUG · Death by Puppy (Field-Tested)](https://lis-skins.com/market/csgo/stattrak-aug-death-by-puppy-field-tested/)　50 行
- [StatTrak™ XM1014 · Incinegator (Battle-Scarred)](https://lis-skins.com/market/csgo/stattrak-xm1014-incinegator-battle-scarred/)　50 行
- [StatTrak™ FAMAS · Rapid Eye Movement (Well-Worn)](https://lis-skins.com/market/csgo/stattrak-famas-rapid-eye-movement-well-worn/)　50 行
- [StatTrak™ MP9 · Food Chain (Well-Worn)](https://lis-skins.com/market/csgo/stattrak-mp9-food-chain-well-worn/)　50 行
- [StatTrak™ MP7 · Abyssal Apparition (Minimal Wear)](https://lis-skins.com/market/csgo/stattrak-mp7-abyssal-apparition-minimal-wear/)　50 行
