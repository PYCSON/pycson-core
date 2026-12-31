# 纪念碑求购原单与账号字段核验

最新四品流程见[四品联查](FOUR.md)。以下保留单品用法和历史验证范围。

2026-12-31。新增真实合格窗口 0。本次任务是核对同一条订单能否同时给出买家标识、剩余件数、价格和条件。独立使用本目录的 Panel，不改桌面采集器与旧库。

## 如何使用

1. 用桌面 Chrome 或 Edge 打开扩展管理页，启用开发者模式，加载已解压的 Panel 文件夹。若已装旧面板，先停用旧副本。只使用本来就有权正常查看的页面，不必登录。遇登录要求、验证或限制即停止。
2. 打开[计数器久经纪念碑的当前求购页](https://www.youpin898.com/market/goods-list?gameId=730&listType=20&templateId=2137)，核对品名和页签。按 F12，在开发者工具的更多面板中点 PYCSON PC。只打开这一个面板，默认选纪念碑。旧 PYCSON UU 仍可单独使用。
3. 保持面板打开，正常刷新商品页，等逐行买价和数量出现。面板显示 1/2 后间隔约两秒再刷新一次。第一遍请求开始到第二遍结束须在 30 秒内。不反复尝试。若没有命中，点停止。点保存脱敏统计，输出 uu_pc_pair_*.json。无需提供抓包、请求内容、账户信息或凭据。停用时可直接移除扩展。
4. 只读取 Chrome 已收到的两个匹配响应。首遍后不能换品种，第二遍时间无效也不拿第三遍补救。面板 120 秒自行停止。无主机权限，不主动请求市场，不读取令牌、请求头或其他路径响应，不下单。纪念碑还在本地对照同页可见数量与单价。只在内存内比较候选字段，导出计数、固定字段名、时间和诊断状态。只在本地保存结果。

## 证据与限制

[第三方价格工具的字段读取](https://github.com/yhkl-dev/csgo-price-helper/blob/ddcd43405b531f98fb1cafa8238e35ae522238e1/utils/goods.ts#L257-L288) 和 [另一份实现的模板参数](https://github.com/Steamauto/Steamauto/blob/3191e35c7372c6fd9597b82e970f78891be33276/uuyoupinapi/__init__.py#L1160-L1174) 都指向电脑端 getTemplatePurchaseOrderListPC。前者检查 purchaseOrderResponseList 或 response 以及 purchasePrice 或 unitPrice。旧面板的路径和列表两层检查都不支持该结构。这是第三方实现线索，未证明线上字段。仅按公开格式编写接收逻辑，没有运行第三方工具，也没有调用市场接口。时间和响应读取机制见 [Chrome 文档](https://developer.chrome.com/docs/extensions/reference/api/devtools/network)。

只匹配指定 HTTPS 主机和路径的无查询参数 POST。只解析该请求的 JSON 正文以核对四个模板之一、页码、页长与筛选状态。响应里的模板或英文品名如有冲突即拒绝。没有模板正文就报 request_unbound。没有命中或 unsupported_or_error 不能证明零买家。模板对应关系见 [四品观察说明](VISIBLE.md)。

- pages 中 shapes 区分缺失、空、空白、异常、正整数代号和订单号回显。present、quantity、wear 和 priced 仅说明候选字段形状。没有明确剩余量时，即使有总量及供应量也仅报 difference_only。不确定的磨损区间、额外过滤、同页重复订单号不能贡献齐全计数。
- pair.links 按订单字段与买家字段的组合分别统计。matched 为两遍同号且均有候选账号的原单数。rebound 为同号换账号数。repeat_codes 统计两遍同号同账号后去重的候选数。repeat_with_fields 还要两遍都有正价、显式正余量、可读磨损上下限、已检查字段不变且请求不带额外过滤。多条路径不能相加。字段含义未确认，未识别条款可能存在，不能由此认定无条件、资金充足或买家独立。数字编号以外的标识暂不接受。
- 时间要求两遍请求不重叠，HTTP Date 前进且能容纳共同的时钟偏差，缓存标志或正 Age 阻断比较。time_unproven 不能推断撤单。timed_fields_only 不能排除上游缓存。两遍表格仍只有一项诊断。没有材料时序、跨品联合磨损或费用验证，永不自动锁炉。

## 复核

运行 `node --test QA/*.test.cjs`，建议 Node.js 24。旧面板 31 项与新增 14 项均通过。合成对照包括已公开的仅价格结构，旧面板未识别，新面板可读价格但产生零条账号关联。另有 256 组两遍记录与独立逐行匹配对照，包含重复账号、同号换人、改单、缺余量和重复订单号。模拟网络事件与导出通过，不代表实际 Chrome 已交付请求正文，也不代表线上买单满足条件。

下一项只查一次新的纪念碑正常双读是否存在同一路径上至少五个原单绑定的候选账号，逐行核实余量与限制含义后才进入四品联查。

## 纪念碑页面与订单数量对照

2026-12-31。新增真实合格同窗 0。一次新的公开页面检查确认买家列内的收货提示样文字占据与昵称同一位置，没有独立标志佐证，不能解释为订单条件。只查了单品显示，没有取得对应原响应，未核实余量、账号或费用。桌面采集、旧库和原双读入口保留。

面板用 [Chrome inspectedWindow](https://developer.chrome.com/docs/extensions/reference/api/devtools/inspectedWindow) 在两个已匹配的纪念碑响应之后分别执行固定只读表达式。限定原站、参数、页签、五列表头和每行完整品名。跳过买家列，只返回显示价、数量和文档时间供本地比较。页面结果不可信，必须再校验类型、长度及范围。没有新增主机权限、自动刷新、请求或上传。看不到表格时只在本页短等，最迟 2.4 秒结束等待。缺少显示对照时仍保留原字段诊断。

uu_pc_pair_2 新增以下结果。

- pages[].table 要求新文档在上次读表完成后、本次请求开始前或开始时建立。首遍须在打开面板后。响应结束到读表不超过三秒。unbound 表示缺表或时序不足，row_mismatch 表示数量或结构不符。网络和页面时间只能限制对应范围，不能证明上游实时。
- models 依次检验 purchaseNum、quantity、difference 即 purchaseNum 减 supplyQuantity、explicit 即一致的显式余量。整页的单价和件数多重集必须完全一致，行的顺序可变。每种模型独立检验，禁止逐行选择。no_model 表示没有整页相符的解释。partial_rows 仅统计差值可算且供应字段为正的行，不能据此断言已成交。若无部分供应，通常不能区分总量和余量。
- pair.table_models 只保留两遍一致的模型，首请求到第二次读表不超过 30 秒。pair.links[].unique_display_by_model 从原 repeat_with_fields 再剔除任一遍同价同量有歧义的行，再按候选账号去重。仅有推算余量仍不能计入。若模型互相冲突或无结果，不能采用旧计数兜底。不同模型和不同路径不能相加。任何计数都不能证明账号独立、订单条件通过、余额充足或可按显示价结算。
- 本目录运行 `node --test QA/*.test.cjs`。53 项离线通过。合成双读中六个原单账号均复见，两单同价同量时仅四个可唯一对齐。相同价格不同数量可以区分，换人、替单、旧页面、拼模型、缺行及停用后的回调均不能补位。浏览器页面脚本和事件为离线模拟，未在真实 Chrome 扩展内取得原站响应。

下一项只验证一组新纪念碑双读在出现部分供应时，能否排除总量解释，并让同一账号字段下至少五张不同买家的原单逐行对应显式正余量。未通过前不计算十件收益。

## 电脑端求购的 surplusQuantity 与原单

2026-12-31。新增真实合格窗口 0。针对上一版把数量判成缺失的具体结构，入口仍是 PYCSON PC。保持原采集器与旧库。仅检查已获正常查看权限的响应，遇验证或权限提示立即停止。

### 字段依据与边界

- [公开读取实现的请求与列表](https://github.com/Bowen389/fable-ML/blob/9d2df555e5317bba2a31400f4ca19a55161293a9/integrations/up/monitor.py#L106-L119) 使用相同电脑端路径和 purchaseOrderResponseList。[逐行读取](https://github.com/Bowen389/fable-ML/blob/9d2df555e5317bba2a31400f4ca19a55161293a9/integrations/up/monitor.py#L179-L187) 将 purchaseNo、userId、purchasePrice、surplusQuantity、可选 abradeText 关联。[按账号分组](https://github.com/Bowen389/fable-ML/blob/9d2df555e5317bba2a31400f4ca19a55161293a9/integrations/up/monitor.py#L217-L220) 支持把 userId 当作待验买家字段。该工具的价格门槛不用于认定有效买家。
- 另一份[电脑端读取实现](https://github.com/i4cobus/cs2-cross-market-arbitrage-analyzer/blob/28f07b51bb3e75d4a6a18f87bc0a12e27aa34021/app/uu_client.py#L242-L260)也用 [surplusQuantity 统计报价数量](https://github.com/i4cobus/cs2-cross-market-arbitrage-analyzer/blob/28f07b51bb3e75d4a6a18f87bc0a12e27aa34021/app/uu_client.py#L369-L388)。[其测试](https://github.com/i4cobus/cs2-cross-market-arbitrage-analyzer/blob/28f07b51bb3e75d4a6a18f87bc0a12e27aa34021/tests/test_uu_client.py#L50-L64)只有价量，不提供买家证据。
- 两处都是实现线索，未运行第三方软件，未取得原站字段契约。没有证据说明电脑端列表必给 purchaseNum、supplyQuantity、数值磨损上下限或任何实收保证。不得把其他接口的字段补进来。求购数量下降也可能是改量。没有推出卖方费用、资金或可成交性。

### 如何判读 uu_pc_pair_3

1. pages[].pc_source 仅对应 purchaseOrderResponseList。positive_rows 要求 purchasePrice 有效且 surplusQuantity 为 1 至 999 的整数或规范整数字符串。多个余量字段、与已给总量或已供量矛盾时拒绝。partial_rows 还要求同一行有正的已供量且加余量等于总量。text_only_rows 指缺少两个数值磨损字段但有非空磨损文字的行。原 shapes、quantity、wear 统计仍保留。
2. pair.pc_surplus 只在两遍时间检查通过、请求未附加过滤且均为上述列表时生成。只取 purchaseNo/userId，沿用正整数字段、长号字符串保护、重复单号与单号回显排除。stable_positive_codes 统计同单同号、价量未变的去重账号候选。除显示名外其他字段有变化也排除，易变的附加字段可能导致少计。lower_rows 与 higher_rows 只诊断余量方向，不能算成交。该统计与旧的通用路径分别看，不能相加。
3. 纪念碑两遍显示全表均与 surplusQuantity 对齐时才计 unique_display_codes。无从对照时为 null。两遍都需要价量组合各自唯一。partial_display_codes 还须两遍都满足部分供应算式。numeric_range_codes 和 text_without_range_codes 是可重叠的账号集合，仅说明字段覆盖。文字不是无限制的证明。explicit 与 surplusQuantity 可能引用同一个字段，不能当两份证据。
4. display_rejects_purchaseNum 只在两遍满足显示对照且至少一遍整页有总量、存在部分供应算式、整页总量模型不符合时为真。只排除这两页采用同一 purchaseNum 显示模型。false 也可能是缺字段。不能因此证明真实余量或验收五名买家。费用未知、未见原件时序、没有共同磨损与后续复核，一律不锁炉。

### 复核入口

在本目录运行 `node --test QA/*.test.cjs` 和 `node QA/compare-surplus.cjs`。复现旧版时以仓库根目录执行以下命令，只读取本项目固定历史版本。

```sh
previous=$(mktemp) || exit 1
git show 1a9b6e7a0195e5f6d1af6e3af41def4158cbd7f4:research/pycson30/audits/youpin/Panel/pc.js > "$previous"
node research/pycson30/audits/youpin/QA/compare-surplus.cjs "$previous"
rm -f "$previous"
```

62 项离线通过，新增 128 组独立逐行枚举。合成六行五账号，旧版六行余量缺失，新版六行读到正值，五账号可唯一对照。仅有磨损文字时两版均零确认。仅在另加完整部分供应字段的合成对照中排除了总量模型。未用旧行情，未在真实扩展联调。

下一项只验真实纪念碑双读，确认同一路径有无五个可复见且与页面正余量一一对应的候选账号，并分清磨损是数值区间还是仅文字。
