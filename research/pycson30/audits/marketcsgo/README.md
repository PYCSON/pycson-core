# Market.CSGO 公开求购三档能证明什么

2026-12-31。只检查与两系列四品同窗直接相关的退出来源。当前公开展示不足以按买家去重。增加查询次数无法从同一组档位恢复账号。保留筛除工具，不接入桌面求解，不把该站行情填到其他站的材料窗口。合格同窗增量为零。

## 渠道核查

- [公开美元汇总](https://market.csgo.com/api/v2/prices/orders/USD.json)与[说明](https://market.csgo.com/en/api/content/start#prices)按品名返回 price、volume，整表带 time。没有逐笔时钟，不能把 volume 当作最高价的买家数。网页 Auto-buy requests 下的分价请求与末行总数须分开，末行不能再加一次。卖家栏也不能关联到买家。
- [按品名的 bid-ask](https://market.csgo.com/en/api/content/sell_buy#bid-ask)文档示例按价格给 total，未显示买家。[get-orders](https://market.csgo.com/en/api/content/orders#orders)查自己的订单，count 可多件，收货方也不证明是付款方。仅核对这两处文档，没有访问授权接口。
- 官方 [销售佣金](https://market.csgo.com/en/faq/selling%20items/what%20is%20the%20commission%20on%20sales%3f%20can%20it%20be%20reduced%3f?id=121)和[提现说明](https://market.csgo.com/en/faq/withdrawals/what%20is%20the%20commission%20for%20withdrawing%20money%3f?id=136)各列 5%。若连续按比例扣除，未计取整、小额渠道固定费及换汇前系数为 0.9025。实际费率、资格和到账未核实。程序只算毛价条件界。

## 算法和复核

在本目录运行 `python -B -m unittest -v test_ceiling.py`。合成测试含 500 组档量和隐藏量的逐份展开对照。用 `python -B ceiling.py observation.json` 本地核对转录。输入示例见 test_ceiling.sample。usd 的 rows 逐品存最高价和总量，read_ms 是开始打开与读到表头的毫秒时间。pages 各品记录开始导航、提取开始、提取结束的毫秒时间，total 及按毛价从高到低排列的 levels。每档依次为美元千分数、显示数量。表与网页的数值是否相同仅作对照。表的时间不能代替网页的订单时钟。

假设显示覆盖连续最高价档，且每份至多支持一个账号。去重和排除不适用订单只会使第 k 名的价格不升。撤首后余下第 2、3、4 名对应原第 3、4、5 名。在累计首次达 k 的档位上，超出 k 的数量为同价或更优范围所容许的最多损失。若前五份中至少一份重复或失效，第五席至多为原第六份的价格。没有证据时不假设实际损失。若前三档仍不足，输出还需多少份，禁止用末档或总数补价。页面隐藏更高价、计量口径不一致或快照陈旧时，不能外推到真实盘口。

与显示量相符的买家数可能不同。即使所有档位都有价格，也须从真实响应取得原单、稳定账号、余额、适用条件和时间。输出固定禁止锁炉。下一项只查已有授权的 Waxpeer 四品复读能否在原八件前后均可见时保住纪念碑第五名，并同时满足其余三品。该站的档位不带入下一轮。
