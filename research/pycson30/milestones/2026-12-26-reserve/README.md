# PYCSON 3.15 · 四站采购与两套补料

2026-12-26 · 美元 / 炉 · 只读、异时回算。未找到在同一时段经逐件库存、实际费用及第三笔买单确认的正期望。

## 比较基准

先按未打折逐件价格最大化第三笔净期望。固定这炉的系列数量与产物档位，用 Waxpeer 单站另选最便宜的合格十件。节省率的分母为单站完整成本减去固定提现费。最后两列从四站可选池出发，另假设整笔含费采购额下降 4% 或 6%，每列重新选择十件，保留单炉 0.99 美元。四站可选不要求每站采购。

| 搜索范围 | 按同配比比单站省 | 原价第三笔 | 整炉另省 4% | 整炉另省 6% | 亏 1 美元所需降幅 | 保本所需降幅 |
|---|---:|---:|---:|---:|---:|---:|
| 开放八系列 | 0.84% | −3.281 | −0.631 | +0.693 | 3.443% | 4.953% |
| 排除手套、梦魇、蛇噬 | 8.21% | −4.055 | −2.115 | −1.054 | 6.097% | 7.886% |
| 限梦魇和蛇噬 | 1.14% | −3.774 | −2.272 | −1.518 | 7.341% | 9.791% |

开放线选中手套六件、梦魇四件，分别对应六件久经 StatTrak P90 Shallow Grave，三件久经双持 Melondrama 和一件久经 MP7 Abyssal Apparition。单站含费总成本 67.782，四站择优 67.220。只开放 Waxpeer、Market 和 LIS-SKINS，第三笔为 −3.637。第四站加入后改善约 0.356。分别移走两件选中的 Skin.Land 材料及其同磨损报价再重配，结果为 −3.468 与 −3.335，均改为手套六件、梦魇三件、蛇噬一件。整炉额外省 6% 的情景下第四笔为 −0.201，第三笔回款再跌 1% 只剩 +0.054。该情景单炉亏损概率为 40%，最差亏 22.89。

与上面三系列不重叠的独立线从七件 CS20、两件初代 Prisma 和一件 Chroma 2 起步。原价第二笔为 +1.997，第三笔降为 −4.055，其中约 5.20 的损失由破损 AWP Wildfire 一项贡献。在整炉额外省 6% 时改为七件 CS20 和三件 Chroma 2。两种方案均无 Falak 或 Prisma 2，仍受 Wildfire 的深度影响。

## 先攒八件，再选两件

从四站为第一阶段固定八件。给第二阶段保留两套互不重复的选择，一套只取 Waxpeer 和 Market，另一套只取 LIS-SKINS 和 Skin.Land。只结算采用的那套。两套可以使用不同材料，每套分别验证十件、磨损边界、第三笔深度和最大回款贡献。两套都必须可配，目标是较差一套的第三笔期望尽量高。这个要求只防某一组补料不可用，不防市场整体下跌或库存消失。两套渠道不保证独立。

| 搜索范围 | 原价只留一套 | 原价留两套 | 前八件省 4% | 前八件省 6% | 只靠前八件压到 −1 | 只靠前八件保本 |
|---|---:|---:|---:|---:|---:|---:|
| 开放八系列 | −3.334 | −3.682 | −1.432 | −0.305 | 4.767% | 6.541% |
| 排除手套、梦魇、蛇噬 | −4.089 | −4.762 | −3.173 | −2.379 | 9.473% | 11.991% |
| 限梦魇和蛇噬 | −3.801 | −4.015 | −2.809 | −2.202 | 9.961% | 12.817% |

## 反推最后两件

加入第二笔至少 +1 美元的要求，在两组渠道中采用相同的补料降幅，重新搜索前八件和两套补料，使较差渠道也能第三笔保本。每条路线每档都重新优化。下表价格为两件合计含费上限，向下截到美分。仅对该次选中的八件和磨损、该档产物及买单有效。正期望要求严格越过第三笔保本线。第二笔和第三笔均为期望值。

| 前八件假设 | 两组补料分别需要的材料 | 两组通用降幅临界值 | 两组价格上限 |
|---|---|---:|---:|
| 开放线省 4% | 两件 P90 ／ P90 与 Fowl Play | 10.49% | 13.98 ／ 18.50 |
| 开放线省 6% | 两件 MP7 ／ Rapid Eye Movement 与 Melondrama | 2.97% | 9.97 ／ 9.97 |
| 独立线省 4% | 两组都用相柳和 Djinn | 21.46% | 18.77 ／ 18.77 |
| 独立线省 6% | 两组都用两件 Djinn | 17.95% | 14.24 ／ 14.24 |
| 梦魇和蛇噬省 6% | 两件 Melondrama ／ Melondrama 与 MP7 | 31.08% | 6.56 ／ 6.56 |

开放线前八件省 6% 时，选中六件 P90 和两件 Melondrama，均为久经 StatTrak。前八件参考 56.357，降价后 52.975。两件久经 MP7 参考 10.280，需要再省 0.305 以上。另一边两件参考 10.271。两件的归一化磨损之和要严格小于约 0.447598，按本组材料等于两件原始磨损之和。第四笔也要求保本时，两件预算降至 9.08。同一组补料的磨损余量可能极小。给所有产物对应的平均归一化磨损窗口额外留出 0.001，前八件省 6% 且补料不降时，较差一套由 −0.305 降为 −0.407。临界值与可持续利润之间仍有距离。

## 数据和成本口径

- 延用 [三站采购](../2026-12-26-supply/README.md) 的 12 月 23 日 D 批两站逐件数据和 12 月 26 日产物两次共同买单。未使用新的 Fowl Play 完整复核。每种产物取第三张合格买单，不能保证是三个不同买家。未验证解锁时的回款、成交或七天内到货频率。仅覆盖已有买单的 8 系列、16 个产物档。按系列件数分配概率，系列内等分，单产物第三笔回款贡献不超过 45%，沿用此前单项回款底线。
- 加入本次公开网页中显示价格、磨损的美元挂牌，逐页最多 50 条，排除检索标记陈旧的页面，未计贴纸报价或推广返利。检索标注日期不能证明同步。总共 12,591 行，其中 Waxpeer 7,804，Market 2,514，LIS-SKINS 1,092，Skin.Land 1,181。两公开站共同覆盖 21 个品名档位，各 1,042 行。Skin.Land 有 951 行在 LIS-SKINS 有近似磨损，双向唯一配对 949 行，其中 109 行价格更低。同品名原始磨损区间相交者不允许同时采用，公开站各留 ±0.00000012，原始两站沿用二进制单精度值。仅为疑似重叠。表中每列均为单独情景，不得相加。
- 每阶段每个钱包站各计 3.9% 加 0.35，最低入金 5 及余额损耗，未假设不同时段共用充值。两个公开站均假设另收 2% 支付费，另测每阶段每站再收 0.35 的情景，开放线原价分批变为 −4.105。按 5% 年化占资，一次配齐或补料计 14 天，预留八件计 21 天。卖出、提现和换汇按 0.98 × 0.985 × 0.99 折算，每炉再扣 0.99，其余额外支出假设为零。费率沿用研究假设，未确认个人结算条件。降幅只用于指定阶段的含费账单，不改固定提现。没有把前八件折扣重复用到后两件。
- [研究代码](../../lab/reserve315.py) 依赖 NumPy 和 SciPy。运行 `python lab/reserve315.py ARCHIVE DEPTH_JSON LIS_JSON LAND_JSON`。档案与深度格式沿用三站采购，两个公开站各为完整英文品名到磨损字符串与美元单价二元组列表的映射。可加 `--route open`、`--route apart`、`--route quiet` 或 `--overlap-only`。原始报价不随代码公开。
- [汇总](aggregate.json) 保留不同运行的代表配方。同一最优值下，较好渠道可能选中不同方案。single 中 0.04 和 0.06 两项为重新选择的配方，net 列为应用额外节省前的净值，需加降幅乘以 cost 减 0.99 后的采购额。分段结果中 adjusted 是折扣后的各档净值，loss3 与 worst3 是折扣前的风险。pair4 和 pair6 的 late_cap 分别给出守住第二笔时按第三及第四笔推算的补料预算。优化前按磨损斜率放宽库存与固定费用计算上界，再做整数求解和独立核账。小规模穷举用例见 [测试](../../lab/test_reserve315.py)。

## 公开页面与采纳行数

全部为 StatTrak。网页会变化，链接用于说明来源。

| 品名与档位 | LIS-SKINS | Skin.Land |
|---|---:|---:|
| AUG · Death by Puppy (Field-Tested) | [50](https://lis-skins.com/market/csgo/stattrak-aug-death-by-puppy-field-tested/) | [50](https://skin.land/market/cs2/stattrak-aug-death-by-puppy-field-tested/) |
| AUG · Momentum (Battle-Scarred) | [50](https://lis-skins.com/market/csgo/stattrak-aug-momentum-battle-scarred/) | [50](https://skin.land/market/cs2/stattrak-aug-momentum-battle-scarred/) |
| CZ75-Auto · Xiangliu (Field-Tested) | [50](https://lis-skins.com/market/csgo/stattrak-cz75-auto-xiangliu-field-tested/) | [50](https://skin.land/market/cs2/stattrak-cz75-auto-xiangliu-field-tested/) |
| Dual Berettas · Melondrama (Field-Tested) | [50](https://lis-skins.com/market/csgo/stattrak-dual-berettas-melondrama-field-tested/) | [50](https://skin.land/market/cs2/stattrak-dual-berettas-melondrama-field-tested/) |
| Dual Berettas · Melondrama (Well-Worn) | [50](https://lis-skins.com/market/csgo/stattrak-dual-berettas-melondrama-well-worn/) | [50](https://skin.land/market/cs2/stattrak-dual-berettas-melondrama-well-worn/) |
| FAMAS · Djinn (Field-Tested) | [50](https://lis-skins.com/market/csgo/stattrak-famas-djinn-field-tested/) | [50](https://skin.land/market/cs2/stattrak-famas-djinn-field-tested/) |
| FAMAS · Djinn (Well-Worn) | [50](https://lis-skins.com/market/csgo/stattrak-famas-djinn-well-worn/) | [50](https://skin.land/market/cs2/stattrak-famas-djinn-well-worn/) |
| FAMAS · Rapid Eye Movement (Field-Tested) | [50](https://lis-skins.com/market/csgo/stattrak-famas-rapid-eye-movement-field-tested/) | [50](https://skin.land/market/cs2/stattrak-famas-rapid-eye-movement-field-tested/) |
| FAMAS · Rapid Eye Movement (Well-Worn) | [50](https://lis-skins.com/market/csgo/stattrak-famas-rapid-eye-movement-well-worn/) | [50](https://skin.land/market/cs2/stattrak-famas-rapid-eye-movement-well-worn/) |
| Five-SeveN · Fowl Play (Field-Tested) | [50](https://lis-skins.com/market/csgo/stattrak-five-seven-fowl-play-field-tested/) | [50](https://skin.land/market/cs2/stattrak-five-seven-fowl-play-field-tested/) |
| Five-SeveN · Fowl Play (Well-Worn) | [50](https://lis-skins.com/market/csgo/stattrak-five-seven-fowl-play-well-worn/) | [50](https://skin.land/market/cs2/stattrak-five-seven-fowl-play-well-worn/) |
| MP7 · Abyssal Apparition (Battle-Scarred) | — | [50](https://skin.land/market/cs2/stattrak-mp7-abyssal-apparition-battle-scarred/) |
| MP7 · Abyssal Apparition (Field-Tested) | [50](https://lis-skins.com/market/csgo/stattrak-mp7-abyssal-apparition-field-tested/) | [50](https://skin.land/market/cs2/stattrak-mp7-abyssal-apparition-field-tested/) |
| MP7 · Abyssal Apparition (Minimal Wear) | [50](https://lis-skins.com/market/csgo/stattrak-mp7-abyssal-apparition-minimal-wear/) | — |
| MP7 · Abyssal Apparition (Well-Worn) | [50](https://lis-skins.com/market/csgo/stattrak-mp7-abyssal-apparition-well-worn/) | [50](https://skin.land/market/cs2/stattrak-mp7-abyssal-apparition-well-worn/) |
| MP9 · Food Chain (Well-Worn) | [50](https://lis-skins.com/market/csgo/stattrak-mp9-food-chain-well-worn/) | [50](https://skin.land/market/cs2/stattrak-mp9-food-chain-well-worn/) |
| P90 · Shallow Grave (Battle-Scarred) | [50](https://lis-skins.com/market/csgo/stattrak-p90-shallow-grave-battle-scarred/) | [50](https://skin.land/market/cs2/stattrak-p90-shallow-grave-battle-scarred/) |
| P90 · Shallow Grave (Field-Tested) | [50](https://lis-skins.com/market/csgo/stattrak-p90-shallow-grave-field-tested/) | [50](https://skin.land/market/cs2/stattrak-p90-shallow-grave-field-tested/) |
| P90 · Shallow Grave (Well-Worn) | — | [39](https://skin.land/market/cs2/stattrak-p90-shallow-grave-well-worn/) |
| R8 Revolver · Skull Crusher (Battle-Scarred) | [44](https://lis-skins.com/market/csgo/stattrak-r8-revolver-skull-crusher-battle-scarred/) | [44](https://skin.land/market/cs2/stattrak-r8-revolver-skull-crusher-battle-scarred/) |
| Sawed-Off · Wasteland Princess (Field-Tested) | [50](https://lis-skins.com/market/csgo/stattrak-sawed-off-wasteland-princess-field-tested/) | [50](https://skin.land/market/cs2/stattrak-sawed-off-wasteland-princess-field-tested/) |
| XM1014 · Incinegator (Battle-Scarred) | [50](https://lis-skins.com/market/csgo/stattrak-xm1014-incinegator-battle-scarred/) | [50](https://skin.land/market/cs2/stattrak-xm1014-incinegator-battle-scarred/) |
| XM1014 · Incinegator (Field-Tested) | — | [50](https://skin.land/market/cs2/stattrak-xm1014-incinegator-field-tested/) |
| XM1014 · XOXO (Field-Tested) | [50](https://lis-skins.com/market/csgo/stattrak-xm1014-xoxo-field-tested/) | [50](https://skin.land/market/cs2/stattrak-xm1014-xoxo-field-tested/) |
| XM1014 · XOXO (Well-Worn) | [48](https://lis-skins.com/market/csgo/stattrak-xm1014-xoxo-well-worn/) | [48](https://skin.land/market/cs2/stattrak-xm1014-xoxo-well-worn/) |
