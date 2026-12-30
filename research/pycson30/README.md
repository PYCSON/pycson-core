# PYCSON 市场研究与同窗核验

**当前目标 · 2026-12-31**　[四品真实求购与首炉验收](same_window/README.md#下一轮先查四品真实求购)

先回答同一批底料可见时，画廊与 CS20 四种产物能否在共同磨损下各找到五个有时间依据、字段合格、可按账号去重的买家。旧包的“只看 B”可在十件未齐时先读四页。此前已验证入口，仍缺真实同窗记录，未锁炉。暂停备用单追因、索引扩展与无新证据的版本迭代。

达标后立即核算原十件与撤首后的净回款。固定首个候选，用紧邻 C、D 核对。下文历史建议与当前目标冲突时以此处为准。

**2026-12-31 · [按当批十件的磨损范围重查买单](same_window/FOCUS319.md#按当批十件的磨损范围重查买单)**　真实合格窗口新增零。合并首页满百、四品各有五名买家但共同磨损与本批任何两系列十件组合都不相交时，下一轮按缺买家的品种分组重查。14 组合成桌面对照中，三组从只支持八件加两个未知槽位，推进到原十件与四品各五张原单复见。一组本已相容，十组负例均未获双读估值。上轮仅决定查询分组，不贡献订单、价格或可成交证明。[穷举对照](same_window/QA/test_focusrange.py) · [完整包对照](same_window/QA/range_offline.py)。下一项只看真实 material_short 触发后能否在 30 秒内补齐原十件共同磨损下的四品原单。

**2026-12-31 · [分组复读时核验短时补料](same_window/FOCUS319.md#分组复读时核验短时补料)**　新增真实合格窗口零。过去分组轮只查原批编号，即使四品复见五名，刚出现且能配平磨损的补料也可能查不到。现在把现有公开流在 A 后、B 前的新挂牌编号放入同一次逐件查询，不挤掉原件。价格与磨损取 B 返回值，中点重查原十件。14 组合成对照中，两组由八件外界推进到 8+2、9+1 各一组，十二组负例均未获双读估值。均不代表真实盈利。[边界测试](same_window/QA/test_focusarrival.py) · [完整包对照](same_window/QA/arrival_offline.py)。下一项只核对真实分组轮中新增补料是否能与原八件、同磨损四品各五名原买家及原单一起复见。任何路径真实达标即转首炉。

**2026-12-31 · [满页时按有效买家缺口分组](same_window/FOCUS319.md#满页时按有效买家缺口分组)**　真实合格窗口新增零。修复每品有五行但合格账号不足时不分组的漏采。18 组合成桌面对照中，九种遮挡均由第四品只有四名变为四品各复见五名，原八件中点复见。第六单匿名、消失或中途缺件仍不通过。沿用 30 秒上限，分组轮没有新挂牌发现。[分组穷举](same_window/QA/test_focussplit.py) · [新旧桌面包对照](same_window/QA/split_offline.py)。下一项只看真实 eligible_short 分组轮能否在原八件留存时取得四品各五名同磨损原买家与原单。

**2026-12-31 · [原单部分成交后仍有余量](same_window/FOCUS319.md#原单部分成交后仍有余量)**　保留原五单字段完全相同的判断。另在同一批原件和同一磨损下按买家复核原单的已购计数与剩余数量。12 组合成对照均未改变原判定。四品第五名计数增加且尚余一件时，各有五名原买家，排除最高价后各有一名计数增加。仅最高价变化则撤首后全零。新增真实合格窗口零。[逐单测试](same_window/QA/test_focusflow.py) · [完整包对照](same_window/QA/flow_offline.py)。下一项只查原八件中点仍在的真实双读中，四品是否各保有五名合格原买家，且每品最高价以下至少一名原买家已购计数增加并仍有余量。变化只是补充证据，不加设锁炉条件或放宽原门槛。

**2026-12-31 · [分组轮内复用连接](same_window/FOCUS319.md#分组轮内复用连接)**　保持八次读取、四秒间隔、30 秒截止和原件中途复查。每次建连 200 毫秒、读响应 100 毫秒的模拟下，整轮建连从八次降至两次，约 30.4 秒超时变为 29.2 秒，四品原五单和八件原料均复见。每次关闭连接或耗时过长仍拒绝。新增真实窗口零。[连接异常测试](observer/test_readwindow.py) · [完整包对照](same_window/QA/link_offline.py)。下一项只验真实 last_grouped 中复用能否让原八件及四品各五名合格原买家和原单在 30 秒内全部复见。

**2026-12-31 · [满页遮挡时分组复读](same_window/FOCUS319.md#满页遮挡时分组复读)**　四品合并首页满百且个别品种少于五行时，下一轮重查原批材料并按预定两组分别双读。只借用上一轮编号定位，不继承价格或买单。每组保留起止时间，仍限 30 秒。合成对照中 100/0/0/0 变为 100/5/5/5，原八件中途复见，七种负对照均未产生双读估值。分组轮缺新挂牌发现，理想耗时 28 秒，未证明连续可成交。真实合格窗口新增零。[分组测试](same_window/QA/test_focusgroups.py) · [完整包对照](same_window/QA/grouped_offline.py)。下一项只验真实满页后分组能否在 30 秒内保住原八件并复见四品各五名合格原买家与原单。

**2026-12-31 · [在两遍买单之间实查原件](same_window/FOCUS319.md#在两遍买单之间实查原件)**　沿用 FocusPair.cmd。两次读取四品合并首页之间，按本轮挂牌编号回查原件，仍须满足前后留存和撤单检查。原八件或已选补料失效时禁止双读估值。合成对照拦住七种动态流未报告的异常。满页时仅验首页，不跨页拼接。未新增真实合格窗口，不能证明连续可买或未来可卖。[判定测试](same_window/QA/test_focusmid.py) · [完整包复核](same_window/QA/focus319_offline.py)。下一项只查真实报告中，原八件中途仍在锁定价以内时，四品是否各复见五名合格买家与原单。

**2026-12-30 · [Waxpeer 四品同窗双读](same_window/FOCUS319.md#四品同窗双读)**　新增可选本机入口，在同一批材料的 30 秒上限内再次读取四品首页并复核自单。按首遍相同磨损逐品核对原前五名及原单，禁止跨分钟拼接。合成对照中即使次遍仍有五人，换掉一人后原账号从五降至四，同账号换单只剩四张原单。原件撤回时不换料。价格只作压力估值。新增真实窗口零。[判定测试](same_window/QA/test_focuspair.py) · [完整包合成验证](same_window/QA/focus319_offline.py)。下一项只查最新真实 focus4 报告中，八件留存时四品原五名及原单能否全部复见。真实深度达到后立即检查同轮十件和净差，保留首次候选复核。

**2026-12-30 · [八件复读避免漏判整秒时间](same_window/LIVE8.md#为秒级订单留出完整一秒)**　只调整已获准的八件诊断第二遍发起时间，最多多等一秒，保留原 30 秒上限。合成同单源对照中四品各一名原买家换单，合格的间隔内活动从 0/0/0/0 变为 1/1/1/1。冻结表依旧全零，等待中一件撤单时仅剩七件，拒绝联合核验。自动识别范围含 Market325。十件决策和 C、D 时序不变。[复核入口](same_window/QA/test_slot8.py)。新增真实合格窗口为零。下一项只验证真实八件留存、四品各复见五名合格买家且共同间隔容纳完整秒时，能否每品至少观察到一名原买家有间隔内活动。此项独立于盈利判定。

**2026-12-30 · [原账号复见与间隔内订单变化分开计数](same_window/LIVE8.md#区分原账号复见与间隔内的订单变化)**　同样复见五组时，检查前五组的同买家新单创建或原单余量变化及更新时间。只承认时间完全落在四品共同间隔内的证据。合成重复显示得到 0/0/0/0，单品无变化得到 5/5/0/5，正常新单得到 5/5/5/5。B 的变化不沿用到 C。没有新增市场请求或真实合格窗口。[复核入口](same_window/QA/test_gap8.py)。下一项只查原八件留存、四品各复见五组的真实 B 双读中，是否每品至少一名原买家有上述变化证据。该项用于排查冻结表，不修改原盈利标准。

**2026-12-30 · [首读亏损仍核对原八件的四品深度](same_window/LIVE8.md#首读收益不够时仍核对原八件)**　原十件因成本过高未过线时，按首读确定的真实材料磨损均值尝试复读 B。保留原收益判定，不重选、不进 C、D。合成对照两档成本均从四页止步变成八页复核，换号只复见四名，换料只剩七件。[复核入口](same_window/QA/test_price_depth.py)。新增真实合格窗口 0。下一项只验证在首读因成本被否决的真实窗口，原八件留存时四品能否各复见五名合格买方。

**2026-12-30 · [固定八件后在同一次操作中跟踪原十件](same_window/LIVE8.md#一次核对-bcd)**　Live8 连续入口固定开页前的八件和第一批可行补料，先核 B 两遍原账号交集，再按后续 C、D 各自买单重算原十件。合成换号对照中，旧入口两遍各有五组仍读至 D，新入口识别首品仅四名原账号复见，在 B2 停止。补料不足仅查 B，原件失效不重选。[合成对照与兼容复核](same_window/QA/test_bridge8.py)。新增真实合格窗口 0。下一项只验证八件留存期间，四品能否各有五个通过字段核查且在 B 双读复见的买方组。

**2026-12-30 · [开页前固定八件，自动等候可核验的 BUFF 窗口](same_window/LIVE8.md)**　新入口只读唯一活跃采集库，支持 Market316 和 Market319 至 Market322。合成对照中首轮仅留七件时旧入口即停，新入口等到下一对有八件才放行。120 件池撤去原件仍只剩七件，补料晚到或与首页请求同毫秒都不能凑成十件。[复核入口](same_window/QA/test_live8.py)。真实合格窗口新增 0。下一项只检验 BUFF 四品在预先固定的八件留存期内能否两遍各有五组并复见原账号。

**2026-12-30 · [固定四品首页的限磨买单与原十件初筛](same_window/FOCUS319.md#限磨买单与十件初筛)**　将 observer 的磨损交集和费用模型接到固定四品入口，保留原无条件基准。合成 4/5/5/5 在同一组八件加两件现价降价料时升至 5/5/5/5，错开磨损或补料撤走均拦截。[桌面三轮对照](same_window/QA/focus319_offline.py)与[边界测试](same_window/QA/test_focuswear.py)可复核。真实合格窗口新增 0。下一项只验证新首屏限磨单能否在原八件留存时补上缺席的第五账号，并在相邻轮复见。

**2026-12-30 · [专门采四品和原八件](same_window/FOCUS319.md)**　3.19 的采集库和普通轮换与旧同窗入口不同。新增可选固定观察，原单不足时仍在下一轮读取原四品。后台按同一公开首页核对余量、账号、原八件与读后流量。合成三轮中，第五人换号后当前仍五名，原账号复见只剩四名。[验证入口](same_window/QA/focus319_offline.py)。真实合格窗口新增 0。下一轮只看原八件在场时四品实际 by 覆盖及同账号复见。

**2026-12-30 · [从十件以上的留存池先固定八件](same_window/REPEAT8.md)**　只看 B 的可选复读入口现在覆盖无新补料的情形。合成 120 件留存、四页各五组、缺新增补料时，普通入口读四页，Run8 读完第二遍。换号重挂、涨后回落均只剩七件，撤掉未选材料仍保留八件。两套写入器的[对照与穷举测试](same_window/QA/test_pool8.py)可复核。真实合格窗口新增 0。下一步只检验真实八件和四页五组能否同窗复现。

**同窗核查 · 2026-12-30**　[缺快照时的八件动态复报价界限](same_window/TAPE_BRACKET.md)

检查同一组八件的前后报价是否能夹住一遍或两遍四页读取，并计算共同磨损下的十件成本下界。仅用于排除，不能把静默或更新当作快照。新增真实合格窗口 0。下一项检验恢复的双边快照与四页求购能否落在同一批材料上。

**同窗核查 · 2026-12-30**　[末件报价与四页求购的先后顺序](same_window/TENWINDOW.md)

只看 B 现可识别十件凑齐前已读的页面，逐遍重算四品需求。两版原写入器各 14 个合成对照，首遍早读一页时，即使两遍均显示各五组，也只保留第二遍估值。复读买价变化可使第三笔由正转负。无新真实窗口。下一步核对补料及时出现时，原十件在场的复读能否保持各五组。

**同窗核查 · 2026-12-30**　[未凑齐十件时复读原四页](same_window/REPEAT8.md)

可选 Run8.cmd 让八九件原料在场时也能核对同一批原账号和原单。两版写入器各 17 个合成场景。同价换单和换买家在复读时均有五组，原账号分别保留五组和四组。原件不补换。新增真实窗口 0，未锁炉。下一步检验真实两遍原账号深度。若直接取得合格十件及同期退出，立即验炉。

**同窗核查 · 2026-12-30**　[四页读完时的八件留存和共同磨损](same_window/SOURCE8.md)

只看 B 在首遍结束时增加读后留存核对。合成同一组 5/5/5/5，迟写撤单将原八件降至七件，第五人只收不相容磨损时降为 4/5/5/5。两版写入器、11 种对照。真实窗口新增 0。下一步用真实同窗记录检验同一批底料和四页账号能否同时过筛。

**渠道核查 · 2026-12-30**　[C5GAME 买方证据和同价换渠道的上界](audits/c5/README.md) · [复核数值](audits/c5/bound.json)

求购详情和自有单文档示例的 21 个共有字段全部相同，未证实能读取外部买家。按列明的基础费率和同一换汇模型，全成本不超过 167.47 美元、原撤首第三档净期望不高于 −1 美元时，同档加权毛买价不提高就无法转正。仅为排除界限，新增真实窗口 0。继续优先查四品同窗首读。

**上一阶段 · 2026-12-30**　[本机报告去重与逐页费用对照](same_window/REPORTS.md) · [离线核查](same_window/ReviewReports.py)

合成四品两组均有一条费用异常，落在不同产物时首读合格账号为 4/6/6/6 和 5/5/6/6。按原材料到复读区间合并，重复、冲突不增样本。旧报告缺少费用分布时不补填。新增真实合格窗口 0。

**上一阶段 · 2026-12-30**　[同一账号的备用低价单与撤首后回款](same_window/STANDING.md) · [18 组合成对照](same_window/QA/standing_result.json)

按每遍可见报价通过阶段线的 18 组，限定只用首读同账号、全程复核的原单后，7 组仍通过，其中 5 组依赖首读备用单。9 组缺席，2 组有足够账号但回款不足。真实合格窗口新增 0，原有锁价、材料、面板和复核逻辑不变。

**上一阶段 · 2026-12-30**　[逐单核对显示余量与第五名账号](same_window/QUANTITY.md) · [14 组合成对照](same_window/QA/qty_result.json)

沿用已装面板，比较同一批原十件可达磨损下的账号深度。14 组合成对照从 104 页降至 95 页，四组完成 D，其中一组只有四个账号通过费用等字段筛选，未通过字段阶段。80 个材料池另做逐十件穷举。真实合格窗口新增 0，未锁新炉。

**上一阶段 · 2026-12-30**　[首读缺五名买家的原因](same_window/DEPTHLOSS.md) · [十一组合成对照](same_window/QA/depthloss_result.json)

上轮能判断首读何时停止。这轮用放行时的原材料核算各产物至少缺几名买家。两页各自满五时，共同磨损仍可能缺五席。也有补齐标识后共同磨损满员、十件可达范围仍缺五席的反例。未增加读页或放宽准入，真实合格窗口新增 0。

**上一阶段 · 2026-12-30**　[原件降价后逐页排除无效核验](same_window/PREFIX.md) · [四品对照和停止依据](same_window/QA/prefix_result.json)

同样降价 0.001 美元的十组合成输入，首遍用账号、磨损和集中度推算整炉第三笔上界。总读页从 64 降到 51，两组仍完成 D 且锁价不变。没有按降价幅度拒绝首炉，真实合格窗口新增 0。

**上一阶段 · 2026-12-30**　[BUFF 原件降价与四品同窗核验](same_window/PRICECUT.md) · [两版写入器前后对照](same_window/QA/cut_result.json)

十件均留存也能触发四品求购核验，真实降价与新料共用一至两个补料位。11 组合成对照从 1 组到 5 组走完 D，换号重挂提前排除。真实合格窗口新增 0。保留原十件、原价和 16 页上限。

**上一阶段 · 2026-12-30**　[DMarket 求购字段与费率审查](audits/dmarket/README.md) · [六读反例](audits/dmarket/synthetic.json)

排除 DMarket 已核对的汇总接口用于确认同一批买家。即使每遍每品各有五名且所有价格、条件和数量完全相同，六次共同原单仍可能为零。未新增真实合格窗口，保留 TapeProof 桌面包。

**上一阶段 · 2026-12-30**　[按首张表截止前的动态补料复查四品](observer/TAPEPROOF.md) · [十组前包对照及强制误触发测试](observer/tapeproof_synthetic.json)

两件补料在理论上可行时，用本地接收进度和动态挂牌核对能否配出十件。六组合成漏查在复读后通过原件和六读同单检查，四组保留直接路径。真实合格窗口新增 0。缺少接收证据、存在可行组合或求解超时均放弃新分支。

**上一阶段 · 2026-12-30**　[给两件补料留足范围后检验买单限磨](observer/REACHPAIR.md) · [前版对照与 8,800 组边界枚举](observer/reachpair_synthetic.json)

四品各五名买家有共同限磨时，先核对八件底料能否进入该段。两件补料取任意磨损仍无法进入时，才允许按原额度复查。五组合成漏查得到补足，原表可用及补料仍可能救回的两组均保留原路径。真实合格窗口新增 0。

**上一阶段 · 2026-12-30**　[四品各有五名却没有共同磨损](observer/WEARGAP.md) · [原包对照与 25 组限磨边界](observer/weargap_synthetic.json)

原表逐品总数够，但五名买家不能同时匹配同一炉磨损时，现在可以用共享额度复查。合成样例在原十件处只剩 4、5、5、4，增加一次目标调用后在 28.2 秒内取得两张具名表。保留原表可直接使用的路径，匿名报价不计人数或回款。新增真实合格窗口为零。

**上一阶段 · 2026-12-30**　[同炉分开核对普通挂牌与锁定挂牌](observer/ROUTE.md) · [合成反例和磨损界限](observer/route_synthetic.json)

不增加请求。先按订单是否接受锁定挂牌过滤，再按账号去重。合成反例中四品各五账号保持不变，采购上浮 1% 后的撤首第四笔从 +2.515155 降至 −1.296238 美元。未锁炉也可判断仅补匿名标识是否有可能补齐深度。新增真实合格窗口为零。

**上一阶段 · 2026-12-29**　[只缺一个产物的第五名账号](observer/SINGLE.md) · [恢复与换号合成对照](observer/single_synthetic.json)

前轮两遍均具名、选料时单个账号字段缺失，现可用一次共享额度重读四品两遍。按新表锁炉，前轮仅核实原单。新见料合成对照从 32.8 秒缩至 28.2 秒，纯降价对照多用三次目标调用。两遍同时换成同一个新账号也拒绝。新增真实合格窗口为零。

**上一阶段 · 2026-12-29**　[首遍具名买单已齐时如何选料](observer/DIRECT.md) · [六次降价与两组误通过反例](observer/direct_synthetic.json)

旧桌面直接路径只要能选出带新料的十件，就可能漏掉更便宜的留存降价组合。现在先分配一至两个补料位，再按第一张完整表锁定。六遍买价下跌的合成对照中，面价从 34.30 降至 30.00 美元。同时拒绝七件底料配三件补料及疑似同物换号。新增真实合格窗口为零。

**上一阶段 · 2026-12-29**　[出现新料时复查四品买家](observer/ARRIVAL.md) · [有无新料、换单和换料对照](observer/arrival_synthetic.json)

之前一件新挂牌就会阻止多品复查。现在 B 新出现的料与留存降价件合计最多两件，按 W1 具名买单选定原炉，加算去掉新料后的留存第三笔上界。合成对照中目标调用从 8 次降至 7 次，32.8 秒降至 28.2 秒。模拟出现更便宜的替补也不换料。新增真实窗口为零。

**上一阶段 · 2026-12-29**　[多个产物同时缺买家时的整组复查](observer/REFRESH.md) · [计时和换单对照](observer/refresh_synthetic.json)

留存原件降价时，若至少两个产物缺买家字段且价格有复查价值，可用一次共享机会重新读四品。最初的匿名报价不计收入。合成对照中，原 4 / 5 / 5 / 4 在后两遍分别达到各五，B 全程 28.2 秒。两遍换单、本人单、超时都无法通过。新增真实窗口为零。

**上一阶段 · 2026-12-29**　[六次都在的买单能否按当时价格支撑整炉](observer/COMMON.md) · [换单与涨价反例](observer/common_synthetic.json)

旧的同单指标在 B、C、D 使用了逐轮缩小的订单集合。现在等 D 结束再用六次共同出现的订单分别核对每次报价，不用后来的涨价补 B。合成反例里，各品始终有五个可识别账号，采购上浮后第三笔从 +3.422630 修正为 −10.189489 美元。新增真实窗口为零。

**上一阶段 · 2026-12-29**　[第五个账号能否在两次四品合查中复现](observer/RETURN.md) · [计时与换单反例](observer/return_synthetic.json)

相邻 A 缺一个账号时，若 B 原件降价且两遍合查自身各品达标，在第二遍之后单查一次。单品不增加买家。C、D 逐轮分别记下原账号、原单、原买价的连续性。合成对照发现三者可以分离，新增真实窗口为零。

**上一阶段 · 2026-12-29**　[原件降价时的买家核验](observer/CUT_SCOPE.md) · [合成对照与时限](observer/cut_scope_synthetic.json)

十件都出现过时，桌面采集能针对真实报价变化启动一次缺买家字段的核验。单查与合查不相加。只有四产物合查自身具备足够账号证据，才可能锁定降价原件并进入 C、D。新增真实同窗证据为零。复核入口见上方说明。

**上一阶段 · 2026-12-29**　[原件降价能否补齐一炉](reprice/README.md) · [同一写入器的合成对照](reprice/comparison.json)

原件仍在、报价突然下降时，先前要求至少一个新物件的搜索可能返回无解。新离线试验允许把一至两件降价原件作为补料，再用紧邻的 C、D 检查十件原价和新买单。老库只给匿名上界，只有带专项时钟和账户证据的记录才走双读复核。真实确认增量为零。

**上一阶段 · 2026-12-29**　[研究进度与复核方法](milestones/2026-12-29-clock-pair/README.md)

本阶段只回答一个问题。十件材料仍可见时，两个系列的四种产物，能否在同一磨损条件下各找到至少五组有时间依据的合格买单。第二遍现在能报告这个判断需要多精确的时钟。合成对照已通过，尚无新增经确认的真实整炉。

| 从这里开始 | 作用 |
|---|---|
| [持续采集和恢复](observer/README327.txt) · [买家统计](observer/buyer327.py) | 保留 316 格式，追踪买家字段在筛选前后如何变化 |
| [本机同窗核验](same_window/README.md) · [离线入口](same_window/QA/run_offline.py) | 固定 B1 十件，B2 检查同单，紧邻 C、D 逐次检查原件和退出价 |
| [两遍时差边界](same_window/calibration.py) · [合成结果](same_window/QA/calibration_result.json) | 同一批合格单在时差变化下能否维持每品五组，明确期限单独计数 |
| [备用渠道字段核验](audits/README.md) | 单独评估 CSFloat、悠悠有品、C5GAME 和 DMarket 的求购证据，禁止跨站直接拼接 |

以下保留既有研究记录。历史限价、回放和跨时对照均不代表当前可交易的报价。

## 2.0–3.19 研究归档

[3.19　八九件起配、全池动态补料和两件折扣边界](milestones/2026-12-27-support319/README.md) · [启动说明](app/README319.txt) · [逐条事件](app/pulse319.py) · [折扣实验](lab/discount319.py) · [去货源对照](lab/venue319.py)

[3.18　画廊与梦魇配平、跨周检验和快照之间的换料](milestones/2026-12-27-capture318/README.md) · [运行方法](app/README318.txt) · [逐条事件复核](app/pulse318.py) · [样本汇总](milestones/2026-12-27-capture318/aggregate.json)

[3.17　十三系列逆向配平与一两件低价料的实际门槛](milestones/2026-12-27-reverse317/README.md) · [启动说明](app/README317.txt) · [实时配平模型](app/fit317.py) · [跨平台研究](lab/reverse317.py) · [单件与双件限价](lab/limit317.py)

[3.16.1　六系列自动配平、下一轮同炉检验和两件降价门槛](milestones/2026-12-27-replay3161/README.md) · [启动说明](app/README3161.txt) · [计算程序](app/study316.py) · [折扣试验](lab/repricing316.py)

[3.16　Waxpeer 持续只读观察与本地归档](app/README316.txt) · [订阅](app/stream316.py) · [快照](app/feed316.py) · [数据库](app/journal316.py) · [运行与重连](app/monitor316.py) · [窗口](app/window316.py) · [构建](app/build316.py)

13 个系列的公开行情按事件保存。可选材料与买单快照，分别统计第三、第四笔订单深度和不同买家数。模拟服务验收不代表实盘覆盖率。

[画廊 5 ＋ CS20 5　十三系列配平、产物限磨求购与八件采购上限](milestones/2026-12-27-conditional315/README.md) · [研究程序](lab/conditional315.py) · [汇总](milestones/2026-12-27-conditional315/aggregate.json)

[3.15.4　四系列同轮补料、七天库存和时间截断检验](milestones/2026-12-27-desk3154/README.md) · [程序说明](app/README3154.txt) · [脱敏结果](milestones/2026-12-27-desk3154/aggregate.json)

[3.15.3　双件价格和磨损筛选、七天累积与两炉互斥检验](milestones/2026-12-27-frontier315/README.md) · [离线研究](lab/frontier315.py) · [脱敏结果](milestones/2026-12-27-frontier315/aggregate.json)

[3.15.3　CS20 与光谱 8＋2 的两件求购条件、两炉联合配料与三炉成本下界](milestones/2026-12-27-reverse82/README.md) · [离线重配](lab/reverse82.py) · [脱敏汇总](milestones/2026-12-27-reverse82/aggregate.json)

[3.15.3　只捡漏一两件的价格门槛与 0802 直接卖料对照](milestones/2026-12-27-spot315/README.md) · [离线逆算](lab/spot315.py) · [脱敏汇总](milestones/2026-12-27-spot315/aggregate.json)

[3.15.3　1612 与 3610 的低磨双件限价、求购缺口和撤单压力](milestones/2026-12-27-capture1612/README.md) · [反向配料](lab/capture1612.py) · [脱敏结果](milestones/2026-12-27-capture1612/aggregate.json)

[3.15.3　1612 的采购门槛与 7＋3 的买单深度](milestones/2026-12-27-eco73/README.md) · [撤单与反向配料](lab/eco73.py) · [脱敏汇总](milestones/2026-12-27-eco73/aggregate.json)

[3.15.3　CS20 七件配幻彩二号三件，野火买单与第二炉](milestones/2026-12-27-backup73/README.md) · [退出测算](lab/backup73.py) · [脱敏汇总](milestones/2026-12-27-backup73/aggregate.json)

[3.15.3　1612 公开逐件报价、单件限价与缺货压力](milestones/2026-12-27-reverse1612/README.md) · [逆向配平](lab/reverse1612.py) · [脱敏汇总](milestones/2026-12-27-reverse1612/aggregate.json)

[3.15.2　双次实测与 6,555 对突围材料的八件补料预算](milestones/2026-12-27-pulse-actual/README.md) · [逐对配料](lab/pulse_audit315.py) · [脱敏汇总](milestones/2026-12-27-pulse-actual/aggregate.json)

[3.15.3　独立路线 7＋3、原价替补与双件捡漏下限](milestones/2026-12-27-independent73/README.md) · [同轮重配](lab/independent73.py) · [脱敏汇总](milestones/2026-12-27-independent73/aggregate.json)

[3.15.3　3322 逐件补料和缺货压力](milestones/2026-12-27-cross3322/README.md) · [复算与替补](lab/cross3322.py) · [脱敏汇总](milestones/2026-12-27-cross3322/aggregate.json)

[3.15.3　跨日留料与双件预算](milestones/2026-12-27-timing/README.md) · [回放和逆向配料](lab/timing315.py) · [脱敏汇总](milestones/2026-12-27-timing/aggregate.json)

[3.15.3　八件降本、两件折扣与五条候选的共同依赖](milestones/2026-12-27-capacity/README.md) · [窗口](app/README3153.txt) · [后组重配](milestones/2026-12-27-capacity/later.json)

[3.15.2　跨站卖出和八件补料](milestones/2026-12-27-venue/README.md) · [分开核算买单深度和卖场排名](lab/venue315.py) · [汇总](milestones/2026-12-27-venue/aggregate.json)

[3.15.2　梦魇 5、突围 3、手套 2 的八件预算与产物深度](milestones/2026-12-26-focus532/README.md) · [专线核算](lab/focus315.py) · [汇总](milestones/2026-12-26-focus532/aggregate.json)

[3.15.2　低价捕获与动态补料](milestones/2026-12-26-capture/README.md) · [实时筛选](app/pulse315.py) · [按日回放](lab/capture315.py) · [汇总](milestones/2026-12-26-capture/aggregate.json)

[3.15　挂牌去重、成交回放与两件补料](milestones/2026-12-26-intake/README.md) · [货源核算](lab/intake315.py) · [补料界限](lab/refill315.py) · [汇总](milestones/2026-12-26-intake/aggregate.json)

[3.15　四站采购与两套补料](milestones/2026-12-26-reserve/README.md) · [反向配平](lab/reserve315.py) · [样本汇总](milestones/2026-12-26-reserve/aggregate.json)

[3.15　跨时库存与梦魇八加二](milestones/2026-12-26-inventory/README.md) · [研究程序](lab/inventory315.py) · [汇总](milestones/2026-12-26-inventory/aggregate.json)

[3.15　三站采购、两件低价材料与第三笔买单](milestones/2026-12-26-supply/README.md) · [反向配料](lab/sourcing315.py) · [汇总](milestones/2026-12-26-supply/aggregate.json)

[3.15.1　定向扩搜、八件预算与第二炉](milestones/2026-12-26-width/README.md) · [库存补位](lab/basket315.py) · [容量测算](lab/coverage315.py) · [汇总](milestones/2026-12-26-width/aggregate.json)

[3.15　跨站采购与分批库存](milestones/2026-12-26-stock/README.md) · [六件 P90 反推补料](lab/p90_315.py) · [汇总](milestones/2026-12-26-stock/aggregate.json)

[3.15　第三笔买单反向配平、独立双路线和采购预算](milestones/2026-12-26-reverse/README.md) · [单份复核文件离线求解](lab/reverse315.py) · [汇总](milestones/2026-12-26-reverse/aggregate.json)

[3.15　独立路线、逆向配料与合并查单](milestones/2026-12-26-pycson-3.15/README.md) · [操作说明](app/README315.txt) · [复核数据](milestones/2026-12-26-pycson-3.15/aggregate.json)

[独立路线 · Spy Tech 动态配平、第一笔与第三笔的落差](milestones/2026-12-25-independent/README.md) · [配料与报价界限](lab/spy_pairs.py) · [研究汇总](milestones/2026-12-25-independent/aggregate.json)

[审核与快速筛选 · 共同出口风险、两件折扣及回归基准](milestones/2026-12-25-review-loop/README.md) · [离线检查入口](lab/reviewcheck.py) · [审核汇总](milestones/2026-12-25-review-loop/aggregate.json)

[成本与资金循环审计 · 19 次逐笔观察、八类材料及跨炉库存](milestones/2026-12-24-cost-audit/README.md) · [复核汇总](milestones/2026-12-24-cost-audit/aggregate.json)

[3.14.11　43 个受限 ST 系列与 Spectrum / Wildfire 专项](milestones/2026-12-24-pycson-3.14.11/README.md) · [全磨损档核验说明](app/README31411.txt) · [汇总](milestones/2026-12-24-pycson-3.14.11/aggregate.json)

[3.14.10 十系列基线、买单逐笔损失与降价后重新配料](milestones/2026-12-24-pycson-3.14.10/README.md) · [逐件断线重采和十系列轮查](app/README31410.txt) · [汇总](milestones/2026-12-24-pycson-3.14.10/aggregate.json)

[3.14.9 第三笔深度、跨系列重配和双件降价反算](milestones/2026-12-24-pycson-3.14.9/README.md) · [连接排查与运行](app/README3149.txt) · [汇总](milestones/2026-12-24-pycson-3.14.9/aggregate.json)

[3.14.8 跨系列、产物磨损档与双站采购](milestones/2026-12-24-pycson-3.14.8/README.md) · [定向复核](app/README3148.txt) · [汇总](milestones/2026-12-24-pycson-3.14.8/aggregate.json)

[3.14.7 排除 Falak、锁定一至三件和双平台同步](milestones/2026-12-24-pycson-3.14.7/README.md) · [使用说明](app/README3147.txt) · [汇总](milestones/2026-12-24-pycson-3.14.7/aggregate.json)

[3.14.6 材料轮换、跨站对照与净额分解](milestones/2026-12-24-pycson-3.14.6/README.md) · [使用说明](app/README3146.txt) · [跨站双读模板](app/market3146.csv)

[3.14.5 跨轮跟踪、降价对照和补查收益](milestones/2026-12-24-pycson-3.14.5/README.md) · [使用说明](app/README3145.txt)

[3.14.4 第三笔重估、跨批材料与两炉联合配料](milestones/2026-12-24-pycson-3.14.4/README.md) · [离线复算](lab/bridge314.py)

[3.14.3 第十件反算与八组库存的独立路线筛选](milestones/2026-12-23-pycson-3.14.3/README.md) · [反算使用说明](app/README3143.txt)

[3.14.2 补料、逐件剔除与第三笔压力](milestones/2026-12-23-pycson-3.14.2/README.md) · [扩展复算说明](app/README3142.txt)

[3.14.1 合并预搜与分段计时](milestones/2026-12-23-pycson-3.14.1/README.md) · [单轮试通](app/README3141.txt)

[3.14 六系列候选、同件跨站去重和当轮第三笔](milestones/2026-12-23-pycson-3.14/README.md) · [采集说明](app/README314.txt)

[3.13 补充实验 · 多平台同件去重、整炉重配与晚一批复验](milestones/2026-12-23-venue-replay/README.md)

[3.13 第三笔重配、七天积料和跨平台补位](milestones/2026-12-23-pycson-3.13/README.md) · [离线比价页](reports/PYCSON_313.html) · [使用说明](app/README313.txt)

[3.12 跨平台同件比价与分批库存](milestones/2026-12-23-pycson-3.12/README.md) · [交互报告](reports/PYCSON_312.html) · [离线说明](app/README312.txt)

[3.11 移除 Prisma 2、跨系列补料与合并费用](milestones/2026-12-23-pycson-3.11/README.md) · [交互报告](reports/PYCSON_311.html) · [离线说明](app/README311.txt)

[3.10 联合配料与撞款上界](milestones/2026-12-23-pycson-3.10/README.md) · [交互报告](reports/PYCSON_310.html) · [离线说明](app/README310.txt)

[3.9 跨系列材料与现金上限](milestones/2026-12-23-pycson-3.9/README.md) · [3.9 交互报告](reports/PYCSON_39.html) · [3.8.1 资金循环](milestones/2026-12-23-pycson-3.8.1/README.md) · [交互报告](reports/PYCSON_381.html) · [3.8 results](milestones/2026-12-23-pycson-3.8/README.md) · [中文离线报告](reports/PYCSON_38.html) · [历史版本与证据](HISTORY.md) · [Repository decision](../../docs/adr/0004-december-research-in-core.md)

**主库为 pycson-core。** 这里维护公开研究源代码、测试、方法和结果。下一轮先更新此目录及当前进度。前期 Steam 管线和 351 天历史研究保留各自的校验范围。

## 先看结论

本次审计分离余额、单次资金进出和压力模型。排除 Arabesque 与 Prisma 2 后，19 次有第三笔买单的观察均未通过只扣 2% 卖费的乐观测试。新购材料要待交易保护期结束，当前买价不能锁定。暂停重复轮跑，先检验实际资金路径及材料是否足够。只改离线研究工具，Windows 采集器不变。

3.14.11 扩至 43 个受限 ST 系列。四批原价最优均为 6 Spectrum + 4 Wildfire，第一笔净额为 −4.089 至 −4.009 美元。加入 eSports 2013 并假设两件半价后，第一笔仍亏 0.43 至 0.49 美元。缺第三笔，未确认正期望。新增 StartSpectrum31411.cmd，第一组查六款产物共 30 档，另两组可核对 eSports 2013 与 Bravo。

3.14.10 在十个系列四批数据中比较了分站与混采。按第一笔的最好结果仍亏 4.009 美元。旧 3.9 七轮能复核其中三个系列，按新清单重配，第三笔最接近时亏 11.611 美元。没有观察到一两件实际低价材料带来双门槛通过的机会。新版增加十系列三组轮查、按产物分解回款下滑、降价情景反算与逐件断线整轮重采。

3.14.6 在同一份普通保密买单下，四组早期供给的双站重配比 Waxpeer 全范围改善 3.00–3.64 美元，仍未过线。国内截图中的低磨损 MP9 值得同步复查。Windows 可轮换三组材料、读入双币种双读表、按同一炉拆解毛利与净额。Market 仍为离线数据源。优先用新轮次验证供给和第三笔是否同时存在。

3.14.5 回放历史 StatTrak 七轮。九次至少 5% 的降价均未改善最优第三笔。新增材料在两轮分别改善 0.287 和 0.206 美元，仍亏损。3.14 普通保密单轮有毛差，完整成本下仍为负。新采集器记录旧编号补回材料的实际贡献。

3.14.4 用 12 月 23 日稍晚的第三笔买单重估，过去 13 组纸面微利全部转负。新一轮 400 件材料重配后第三笔最佳 −7.788 美元。联合分配能在假设折价下找出两炉不重叠的组合，两炉总期望低于只取最好的一炉。实际挂单下无通过方案。

3.14.1 在单页买单情景把八种材料的预搜合并，整轮预设等待从 157 秒降至 41 秒。真实接口耗时待测。历史同样本复算中，合查与分查得到相同的 138 种可估值配比，第三笔最优仍亏。3.14 六系列近保本案例需要独立的同轮深度与库存证据。

3.13 把旧组历史第三笔缺口缩至 0.057 美元。约 28 分钟后，旧六件低磨损 Falak 未能再次匹配，重新选料仍差 2.396 美元。新组禁用 Falak 后差 7.164 美元。八个不重叠的采购周中，七天积料降低了部分采购成本，但在可复核的到期价格下没有正值。尚无持续盈利证据。

3.12 对照 W 与 M 两个平台。同十件挂牌总价下降约 14%，三组普通保密候选在公开买价情景下转正，但 30 个材料位置仅对应 12 件不同物品。撤去 M 的低价 Falak 或采用历史第三笔后均未验证盈利。固定分批与动态补位均没有超过末轮直接重配。

3.10 已能找出两炉不共用材料的低费正期望示例，但仍都依赖 Prisma 2。末组两炉合计低费 +$0.381，标准 −$6.040。撞款时仅第二件降 5% 就可令这组微利转负。3.9 仍为采集入口，3.10 只需离线导入一份累计 JSON。

3.9 从 8 组配对快照重配十件，排除整个 Arabesque 和可能产出 Tec-9 的系列。最新观察的三套 StatTrak 保密级配方可用 30 件不同材料，按平台计算有正增量，加入进出金和时间成本后仍亏。跨批次材料合并和资金循环上限见 3.9 节点。未使用用户仍在采集的 74 轮数据。

3.8.1 追踪每个产物实际能接上的下一炉。在同一批挂单中，即使允许换配方和买单恢复，按本轮费用仍未找到可提现的正期望方案。去掉原件后首炉只备足一次配料款，能继续正期望第二炉的模型概率为 15%。复核步骤和条件见[资金实验](milestones/2026-12-23-pycson-3.8.1/README.md)。现有 3.7 日观察不需升级。

在 12 月 23 日的单轮逐笔观测中，去掉原来那件 Falak 后，平台余额期望仍有 +$5.28。去掉所有 Falak 后为 −$1.37。把采购、回款、入金、提现、换汇和占资一起考虑后，去掉原件并重新选十件的期望约为 −$3.04。短时间内没有验证到可持续的独立利润。详细对照见上方 3.8 结果。

## 离线运行

在此目录使用 Python 3.10 以上版本。示例中的目标目录位于仓库外且需要尚不存在。Windows 可把 python 改为 py -3，并使用自己的空闲路径。

    python workspace.py ~/pycson-lab38
    cd ~/pycson-lab38/app
    python -m unittest test310 test39 test381 test38 testfull38 test37
    cd ../lab
    python report310.py ../aggregate310.json rebuilt310.html
    python report38.py --summary reproduced.html

3.9 报告也可在 app 目录用 `python report39.py ../aggregate39.json report39.html` 重建。默认使用替换过编号的输入样本，禁用实际 HTTP。43 项测试覆盖上限、跨轮预留、重复编号、双件补料、不同档位和模拟查询。汇总模式重建报告，适用于核对结果与交互计算器。重新求解完整市场需要下方资料。HTML 应下载后在本机浏览器打开。

## 原版数据与完整重放

    python workspace.py ~/pycson-full38 --windows /path/PYCSON_3_8_Windows.zip --replay /path/PYCSON_38_replay.zip
    cd ~/pycson-full38/app
    python -m unittest test381 test38 testfull38 test37 test36
    cd ../lab
    python report310.py ../aggregate310.json rebuilt310.html
    python report38.py reproduced.html

两个参数可独立使用。加载前先检查整包 SHA-256。原始输入池仅在提供 Windows 压缩包时启用。单独提供 replay 也可完成市场研究重放。原版 37 项测试包括前述 19 项。全池搜索顺序见 [重放说明](lab/REPLAY.md)，在生成的 lab 目录运行其中的研究脚本。verify38.py 和随包 SHA256SUMS 在单独解压的原重放包内运行。容量优化另需 SciPy 和 NumPy。原始挂单映射和个人采集不进入 Git。

- [app](app) 包含只读采集、磨损分区、逆向预算、费用拆解、窗口和测试。请在外部工作区运行。使用原始 Windows 包时从 Start38.cmd 启动。第 1 项离线导入单个累计报告。第 3、6、9 项分别试采普通保密、军规、受限。不要同时运行多个采集器。
- [lab](lab) 包含公开报价实验、双件补位、缺口证明与多炉上界，另保留早期 3.7.1 辅助模块。源码中的旧独立入口可能依赖旧版本输入，仅按对应版本说明使用。
- [history](history) 收纳 44 个开发包的代码、测试及配套说明，提供 81 份原始交付物的 [摘要清单](history/deliverables.sha256)。大体积快照、账户采集、终端日志和密钥不随代码发布。
- [第一轮修复](../pycson-scan/pycson_scan/listings.py) 和 [第二轮修复](../pycson-scan/pycson_scan/steamdt.py) 已合入 pycson-scan，不要重复应用历史补丁。

### 取回旧版实现

    python history/restore.py
    python history/restore.py PYCSON_2_5_3_Windows.zip ~/pycson-history-253

第一条核验归档并列出可选名称。第二条按历史路径恢复源码，不运行旧程序。需要复原当时行情或原版运行数据时，用对应私有包和摘要表核对。不要把旧包或 Reports 复制到仓库中。

## 研究口径

本项目仅做纸面估算。平台余额、可提现净期望、跨轮确认和实际成交分别记录。公开最高报价缺少逐笔条件。匿名买单无法证明不同买家。候选窗口有重复材料，不能汇总为独立交易。回款时间与真实手续费必须在后续观测中独立验证。
