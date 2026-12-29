# 2026-12-30　DMarket 求购能否支持四品六次同单核验

**结论**　排除下列汇总接口作为具名退出证据。即使能正常使用签名接口，公开契约仍不足以跨轮识别原买家和原单。不能据此推断市场没有买家。本次查阅公开文档及展开后的 200 响应定义，没有请求账户数据、真实买单或任何交易。新增真实窗口 0。桌面采集器不变。

## 官方字段复核

进入 [Trading API v2.0.0](https://docs.dmarket.com/v1/swagger.html)，展开 Buy items 各操作下 Responses 的 200、orders 和 attributes。文档可公开阅读，交易 API 要求账户签名。以下为接口能力核对，不假定有免签入口。

| 入口 | 已核对的范围 | 对首炉的限制 |
|---|---|---|
| [按品名查询](https://docs.dmarket.com/v1/swagger.html#/buy-items/marketapi_gettargetsbytitle) | 汇总行的 amount 为需求件数，price 为相应品名和属性的最佳美元分报价，另有 title、attributes。两个数值字段均为字符串 | 未列买家标识、逐单标识、单笔未填余额或组内每一价位的时间。不能把需求件数复制成同价买家 |
| [批量报价](https://docs.dmarket.com/v1/swagger.html#/buy-items/marketapi_listaggregatedprices) | orderBestPrice、orderCount 等最佳价与计数 | 未提供撤首后余下第 2、3、4 名买家的报价。合并上述两处也不能补出归属 |
| [当前用户求购](https://docs.dmarket.com/v1/swagger.html#/buy-items/getusertargetsv2) | 仅调用者自己的订单 | 不能推导其他买家的账号或存续 |
| [优惠物品列表](https://docs.dmarket.com/v1/swagger.html#/inventoryitems/getcustomizeditems) | 按游戏与 dmarket 或 p2p 渠道区分，每日更新优惠清单 | 清单之外不默认最低费率。不能拿另一渠道的费率计算净回款 |

分组属性列出了 floatPartValue、paintSeed、phase，any 表示该项不限制。分段代码不直接当精确磨损上下限。参考[求购条件](https://support.dmarket.com/hc/en-us/articles/25239408327057-Targeting-advanced-parameters-of-the-item)和[匹配时余额要求](https://support.dmarket.com/hc/en-us/articles/25235390455825-What-is-target)。请求签名时间和本地读取时间都不能确认某一订单已保留到下一轮。

[官方费表](https://support.dmarket.com/hc/en-us/articles/25141430592401-DMarket-Fees)列出 CS2 出售通常为 2% 至 10%，可能另有优惠。Trade 的 2.5% 不套用于 Sell。[即时出售](https://support.dmarket.com/hc/en-us/articles/43415249131665-Sell-an-item-instantly)涉及存入和保护期，[提现](https://support.dmarket.com/hc/en-us/articles/43442787170065-How-to-withdraw-funds-from-DMarket)还要单独核实渠道。未取得逐品实扣、提现和汇兑依据，净回款留空。

## 可复核反例

[生成器](witness.py)故意给出比汇总接口更强的信息。假设四品每品每次肯定有五名不同的买家，每人一张余量一件的单。公开每笔准确报价、条件、数量，甚至可以给出六个精确读取时刻。仅隐去订单与账号归属。每轮的两遍均保持相同，B 到 C 之间允许撤单和同价新单，D 保持 C。所有情形下六次逐笔可见信息完全一致，因而所核查的按品名分组、最佳价与总数也相同。

对每品任选 0 至 5 个原单保留，其余位置由新账号新单替代。四品可独立选择，共 6⁴ = 1,296 种六读共同深度向量。调用[原核验器](../../observer/waxscan.py)的 ranked、match 与 seatkey 验证。最弱一品恰好保留 k 名的向量数为 (6−k)⁴−(5−k)⁴。另构造原账号全部保留但全部撤单重挂，账号交集每品五名，原单交集每品零张。原单换绑其他账号仍拒绝。

[合成结果](synthetic.json)给出可以保证的共同买家与共同原单下界均为零。1,296 是可区分的隐藏情况数，没有概率权重。该反例不声称平台真实发生过这些变化，也不要求同一买家可以挂多单。即使加密采样，若相邻两次间允许无标识的替换，同一反例依旧成立。只有出现能稳定连接买家、原单、余量、条件和时点的独立证据，才重开这条路线。

在此目录执行，使用同库 observer 与 Python 标准库，未发起网络请求。

```sh
python -B -m unittest -v
python -B witness.py > reproduced.json
python -B -c "import json; assert json.load(open('reproduced.json')) == json.load(open('synthetic.json'))"
```

下一项假设仅核实 [BUFF 采集准入](../../same_window/ready.py) 对全部留存、其中一至两件当窗真实降价的处理。若仅因没有新编号就漏掉可配十件，检查能否在原有四品采集预算和首炉规则内补回机会。
