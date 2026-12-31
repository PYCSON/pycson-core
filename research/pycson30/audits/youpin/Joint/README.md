# 八件挂牌与四品原单一次联查

2026-12-31。上一轮四品面板缺少与材料一起起止的记录。本轮公开页实测在 30 秒内完成五段，八件均复见，阶段边界仅有同毫秒记录。未见对应原单响应，新增确认窗口 0。新入口要求严格时间分隔，绝不回填该实测。

## 使用

独立可选，不更换 3.17R，不连接原库。完整解压，保留 Joint 与 Panel 相邻。使用 Python 3.10+、本机 Edge 或 Chrome 及免费 Python 包 Playwright。无需安装面板扩展，也无需四个手动开发者窗口。一次运行只读一批，最多 14 次商品页导航。网页自身还会加载资源。不要同时开其他采集。遇访问限制、登录或验证立即关窗，不重试或改变访问方式。

1. 在 Joint 目录打开终端。已有依赖可跳过安装。缺少时运行 `python -m pip install playwright`。程序不自动安装软件。
2. Windows 已装 Edge 可双击 Observe.cmd 或运行 `python -B observe.py`。已有 Chrome 可用 `python -B observe.py --browser chrome`。不用已有登录状态，临时浏览器只打开固定公开页，不自动登录、下单、点击供应或请求密钥。
3. 自动关闭后在 Joint 查看 eight_four_*.json。只需保留这一份脱敏统计。不提交原始响应、身份信息或网络日志。单批复读不累加为两个样本。

## 审核口径

- 首查 [AUG](https://waxpeer.com/stattrak-aug-death-by-puppy-field-tested/item) 和 [UMP-45](https://waxpeer.com/stattrak-ump-45-neo-noir-well-worn/item) 的桌面出售行。仅选显示 1m、加购按钮可用、同品显示磨损唯一的行，按磨损取前 2 和前 6 件。挂牌号、价格、磨损、标签在内存中固定。中查和末查均不允许替换、改价或标签变化。标签及按钮无法证明实际交付。
- 顺序为两种材料首查、[四品](../VISIBLE.md#只读入口)首读、原件中查、四品复读、原件末查。同阶段并行，阶段之间等待 25 毫秒后再起读，仍要求后段最早文档时间严格晚于前段末次读取。30 秒内完成，遮挡、漏行、跨批或超时时不得用其他记录补齐。三点复见不能证明持续在售。材料仅有浏览器时间，不能排除上游陈旧数据。
- 仅监听网页自然发出的指定 PC 求购响应，不直接重发请求。绑定模板与第一页，等待真实表格。通过 [Playwright 请求计时](https://playwright.dev/python/docs/api/class-request#request-timing) 和 [响应来源](https://playwright.dev/python/docs/api/class-response#response-from-service-worker) 核对结束时间、Date、Age、服务工作线程。HTTP Date 不等于订单更新时间。原单内容仅交给本机隔离的离线空白页，复用[四品核验](../FOUR.md)，不把原单或账号写入文件。此入口的缓存识别受浏览器接口所限。
- reads 记录各品行数、账号字段形态、余量及磨损字段计数。four 是单独退出诊断。outer_unique、outer_grouped 将其交集再限制于本批八件可达的宽松外界。假设显示磨损误差不超过 0.0001，AUG 除以 0.4、UMP 除以 1，补料每件归一化磨损放宽到 [0.375,1]。这不是两个真实补料。四品沿用两侧 0.0005 保护。
- conditional_candidates 只说明逐行可对应的候选账号与八件外界有交集。ties_only 依赖同价同量组。no_numeric_overlap 仅对已读取的候选数值区间成立。originals_changed 表示原件未全部按首读条件复见。其他拒绝状态和未完成均为证据不足。费用、有效条件、买家身份和资金仍需独立核实，不能锁炉或计算净值。

## 测试与下一步

从本目录执行 `python -B exercise.py`，需要 Node 22+。使用模拟浏览器事件与表格，执行实际 Python 调度和 JavaScript 判定。9 组流程及 3 项边界通过，含原号替换、改价、末查交付变化、匿名、重复账号、同价同量、四品有交集但八件不相容、陈旧响应。上级目录 `node --test QA/*.test.cjs` 73 项通过。

另备 `python -B offline.py --browser msedge` 供具备浏览器程序时测试，页面与响应均由本地合成拦截。当前运行环境缺少 Chromium 可执行文件，未完成该项及桌面真行情联调。实页记录来自独立的可见页面观察。下一项只查一次真实批次能否在固定八件的磨损外界内取得四品各五个可复见的原单账号及正余量。

## Chrome 浏览器级联调

2027-01-01。仓库 tests/test_pycson30_joint.py 调用 `python -B offline.py --browser chrome`。开发依赖包含 Playwright，核心运行依赖不变。Linux GitHub Actions 的常规测试要求预装 Chrome 并且不得跳过。本地无 Chrome 时该测试会明示跳过。测试不安装浏览器，不用真实页面、账号、凭据或旧行情。已阻断 Service Worker，浏览器上下文设为离线，请求只能匹配本地模拟或中止。

复用桌面采集代码，从导航、表格渲染、页面发出的求购响应到隔离页判定走全程。正例强制要求五段、三次原八件、八份响应、四品各五个可复见账号、可达磨损交集以及零确认。负例覆盖替换、改价、交付变化、同价同量、重复账号、匿名、八件不可达与陈旧响应。只在离线测试暴露异常细节，实页诊断仍不保存异常正文。通过测试不能证明真实市场按假定字段返回。结论以该提交的测试记录为准。
