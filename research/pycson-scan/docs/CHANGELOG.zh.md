# 版本记录（中文）

逐版本的改动说明，从 v0.7.3 往回到 v0.1。脚本现在位于 `scripts/`；结果默认导出到 `~/pycson_prices/export`（可用环境变量 `PYCSON_EXPORT_DIR` 修改）。总览见仓库根目录的 README。

## v0.7.1（2026-11-29）实测之后：材料行情表和一条命令跑完真实挂单
**11/29 在 BUFF 手工实测的结论**（4 个物品，普通和 StatTrak 都有）：磨损门槛已经被市场定价。门槛以下最便宜的挂单，要价约为本程序算出的"保本单价"的 1.2 倍（石雕 16.81÷13.86，StatTrak 车王 50÷40.65，StatTrak 焚烬之鳄 144.28÷117.85）；门槛上方紧邻的只卖地板价（StatTrak 车王 0.2586 成交 8.2，0.2502 成交 29.58）。合格品的高价有真实成交（石雕一天 4 笔，19.7–19.94）。所以按市价买合格材料去炼是亏的，能赚的只剩例外和混搭。

- **`pycson_scan.fodder` 材料行情表**：对拉到逐件挂单的每个物品、每个磨损门槛，列出该档最低价、合格品最低价 / 第 3 低 / 第 10 低、保本单价、比值，并标出两类例外：合格品低于保本单价（可炼），最便宜的合格品远低于其余合格品（低于材料市价）。
- **`listings.sh`**：一条命令跑完：试探一个物品 → 采集全部目标的逐件挂单（默认每个物品最便宜的 400 件，可续跑）→ 用真实挂单全局求解（混搭由求解器决定）→ 材料行情表 → 复制到 导出目录。只读，不下单。
  ```bash
  setsid nohup bash scripts/listings.sh > ~/pycson_prices/listings_run.log 2>&1 < /dev/null &
  bash scripts/listings.sh progress
  ```
- 采集连续失败 10 次会自动停下（`STOPPED_errors.txt`），不会把整张名单空跑一遍；错误日志里不会出现 key。
- 性能：9.3 万条逐件挂单，全局求解 40 秒（2 核），行情表不到 1 秒。
- v0.7.3：`watch.sh start / stop / 不带参数看进度`，一条命令启动看板；看板启动时清掉比起点快照更旧的缓存报价，某一轮求解出错会记录并继续（连续 5 轮才停）。测试 79 项。
- v0.7.2：对照 C5 官方文档核对了两个只读接口；查最低价的接口在中英文文档里路径不同，程序两个都会试，字段名两种都认。C5 接口仍未用真实 key 调用过，`listings.sh` 的第一步就是为此设的。


## v0.7（2026-11-29）逐件浮漂、提速、自定义条件、自动记账、全天候看板
这一版围绕一个判断：档位最低价说明不了浮漂，真正的机会在"哪 10 件挂单"这一层。

- **提速（结果不变）**：求解器加了三步精确剪枝（拉格朗日约简、核心子问题、动态规划内的上界剪枝）。同一份快照：全市场求解 114 秒 → 19 秒（单核），多核再按比例缩短；带 1.3 万条逐件挂单时 380 秒 → 13 秒；目标清单 7 分钟 → 47 秒。有测试保证和原算法逐项相同。
  `--workers N` 按稀有度分组并行。
- **自定义条件**（`--filters 文件`，样例见 `filters_example.json`）：成本上下限、稀有度、要不要 StatTrak / 纪念品 / 普通、只看或排除哪些收藏品、最多混几个收藏品、最多跨几个平台、最低赚钱概率、最坏结果下限、最低评分、只要逐件挂单组成的合同。条件直接缩小搜索范围，所以也省时间。写错的条件名会报错，不会被悄悄忽略。
- **逐件挂单数据（`pycson_scan.listings`）**：从 C5GAME 开放平台（国内、人民币、官方接口）或 CSFloat（美元）拉取指定物品最便宜的若干件挂单，每件带精确浮漂和价格，存盘、可续跑、只读（没有任何下单调用）。`solve --listings-dir 目录` 把它们交给求解器：有了某件物品在某个平台的真实挂单，就不再用"最低价 + 估计深度"去猜它（不重复计算）。
  这两个接口的文档我读过，但没有用真实 key 调用过；第一次运行先用 `probe` 看一条原始返回。
  ```bash
  read -rs K && printf '%s' "$K" > ~/.c5_key && unset K && wc -c ~/.c5_key      # key 只存在你电脑上
  python3 -m pycson_scan.listings probe --source c5 --name "AUG | Fleet Flock (Field-Tested)"
  python3 -m pycson_scan.listings collect --source c5 --targets ~/pycson_prices/targets.csv --out ~/pycson_prices/listings_c5
  python3 -m pycson_scan.solve --steamdt ~/pycson_prices/snap4,~/pycson_prices/snap4_refresh --listings-dir ~/pycson_prices/listings_c5 --out ~/pycson_prices/solve_listings.csv --buylist ~/pycson_prices/buylist_listings.csv
  ```
- **目标清单和手工核对单（`pycson_scan.targets`）**：
  - `targets.csv`：值得拉逐件挂单的物品（约 450 个名字）；
  - `checklist.csv`：**不需要任何 key 的验证**。30 个单一材料合同，分冷门、小额、热门三组各 10 个，每行给出：在平台把磨损筛到多少以下、该档最低价、保本单价、余量、大约要翻到第几件。到平台上按磨损筛选，把"第 10 件合格品的价格"填进最后一栏：低于保本单价，这个合同就是真的。
- **逐件买入清单**：`solve --buylist 文件`，前 20 个合同逐件列出：买什么、在哪家、磨损、单价、是指定某一件还是该档任意一件。
- **自动记账（`pycson_scan.ledger`）**：每次求解的信号自动写入账本（每个家族一条，6 小时内不重复写），之后每来一份新快照就按新价格重算一次：当时预测多少、按后来价格值多少、现在按最低价重做还成不成立。`report` 按家族和信号年龄汇总。不涉及任何真实交易。
- **全天候看板（`pycson_scan.watch`，原型）**：每分钟 1 次调用的额度分成两部分，热点名单（最好的和接近保本的合同涉及的约 300 个名字）反复刷新，其余全市场轮流刷新。每轮结束立刻重新求解，只显示变化：新出现、变强、变弱、消失，分强 / 中 / 弱三档（显示用的档位，不是合格线）。信号自动进账本；经常出现在好合同里的名字会积累权重，留在热点名单里。`LIVE.html` 是当前看板（用浏览器打开，每 30 秒自动刷新），`LIVE.txt` 是文字版。只读价格，不买不卖。
  ```bash
  setsid nohup python3 -m pycson_scan.watch --base ~/pycson_prices/snap4,~/pycson_prices/snap4_refresh --mirror ~/pycson_prices/watch_board > ~/pycson_prices/watch.log 2>&1 < /dev/null &
  tail -f ~/pycson_prices/watch.log          # 看实时信号；停止：touch ~/pycson_prices/watch/STOP
  ```
  它和 `daily.sh` 共用 SteamDT 每分钟 1 次的额度，两者不要同时跑。
- **验证合同预测（`pycson_scan.predict`）**：输入 10 件材料的名字和磨损，输出每个可能产物的概率和**精确磨损**。先在游戏里炼一次，对照产物磨损是否和预测一致（到小数第 6 位左右）；不一致就说明磨损模型有误，所有卡磨结果都不能用。名字可以写中文。
  ```bash
  python3 -m pycson_scan.predict "双持贝瑞塔 | 瓜瓜:0.52" "双持贝瑞塔 | 瓜瓜:0.47" ...（共 10 个） --steamdt ~/pycson_prices/snap4,~/pycson_prices/snap4_refresh --cost 250
  ```
- **`after.sh`**：一份快照采完之后的全部后续（求解、买入清单、记账、目标清单、核对单），不联网，约 1 分钟。`daily.sh` 末尾会自动调用。
  ```bash
  bash scripts/after.sh            # 最新一份采完的快照
  FILTERS=~/my_filters.json bash scripts/after.sh
  ```
- 局限：逐件挂单的两个接口未经真实调用验证；C5 接口的排序方式和频率限制没有公开说明（程序会检查拉到的挂单里是否包含最低价，不包含就不替换档位报价）；看板只在模拟接口上测试过。

## v0.6.2（2026-11-28）真实波动、统一评分、回测第二版
- **真实波动**：`fees.json` 的持有模型改用实测值（BUFF 日线，12,162 件物品，最近 180 天）：每天趋势 −0.06%，每天波动 3.15%；并按物品价位分档（7 天波动：¥10 以下 12.0%，¥10–100 7.7%，¥100–1000 4.8%，¥1000 以上 3.3%）。
- **统一评分**：`solve` 的结果按"期望利润 ÷ 总波动"排序。总波动 = 抽到哪个产物的不确定性 + 持有期间的价格波动（按产物价位分档）。挂单深度已经算在成本里。另加一栏"每 100 元每天期望收益"。评分小于 1 表示期望利润还不到一个标准差。
- **回测第二版（`bt2.sh`）**：
  - 用每天的收盘价（K 线每行是：时间、开盘、收盘、最高、最低）；
  - 纪念品只从 2026-05-22 起算作材料（游戏在 2026-05-21 的更新才允许）；
  - 每天算两种深度情景：`floor`（10 件都按当天价格）和 `ladder3`（3 件按当天价格，其余贵 15%）；
  - 产物按"当天收盘价和最近 5 天中位数的较小值"估值，避免单日尖峰；
  - 多核并行，只读本地 K 线，不联网，可以和 `daily.sh` 同时跑。
  ```bash
  setsid nohup bash scripts/bt2.sh > ~/pycson_prices/bt2.log 2>&1 < /dev/null &
  bash scripts/bt2.sh progress
  ```
  输出：`bt2_summary.json`、`bt2_days.csv`、`bt2_families.csv`（按主要材料归类）、`bt2_months.csv`（按月份和类型）。
  局限：回测只有 BUFF 一个平台的每日价格，没有求购和在售件数，所以比每晚的 `solve`（三个平台、求购价封顶、扣最贵手续费）乐观。

## v0.6.1（2026-11-28）挂单深度
- 第一次实盘核对（StatTrak AUG｜燕群 久经）：在售 33 件，接近最低价的只有 3 件，第 4 件贵 18%。快照只给"最低价 + 在售件数"，原来默认 10 件都按最低价买，太乐观。
- `solve` 默认改为**阶梯深度**：每个平台只有约 10% 的在售件数（至少 1 件）按报价计算，再多的按"最低价 × 1.15"估计并标注。这两个数是占位值，要用更多实盘核对来校准。`--depth floor` 可以切回原来的算法。
- 结果表新增四栏：能否下单（是否含估计价）、保本平均买价、下单前要核对什么、若 10 件都按最低价的利润（乐观值）。

## v0.6（2026-11-28）全局求解 + 历史回测 + 期望和风险分开
- **全局求解（`solve`）**：新规则下每件材料的贡献是独立的（它所属收藏"每个格子的价值"减去它的价格），10 件之间只共用一个"浮漂预算"。所以把同一品质的**所有**挂单放进一个池子，一次求出最优的 10 件，任意多个收藏混合都算。算法：剔除被支配的挂单 → 不考虑浮漂时的最优 10 件 → 影子价格上界 → 精确求解。全市场约 40 秒。结果与原有的校验引擎逐项核对一致。
  ```bash
  cd ~/pycson_scan && python3 -m pycson_scan.solve --steamdt ~/pycson_prices/snap3,~/pycson_prices/snap3_refresh --out ~/pycson_prices/solve_snap3.csv
  ```
  - 档位报价默认按"该档最差浮漂"计算，所以"不用挑浮漂"的合同买该档任意一件都成立。
  - `--listings 文件.csv`：加入带准确浮漂的真实挂单（列：skin, float, price，可选 stattrak, souvenir, src），和档位报价一起求解。
- **期望和风险分开**：`fees.json` 里 `k` 改为 0。期望利润只扣价格趋势（10 天约 1%）；波动不再从每个合同里直接扣掉，而是单独列出：赚钱概率、最坏结果、最好结果、价格跌 1 个标准差后的期望利润。原来的做法（直接扣约 4.7%）把回报 6% 以下的合同全部藏掉了。
- **历史回测（`hist.sh`）**：拉全部武器皮肤的 K 线（约 3.5 小时，可断点续跑），重建过去 365 天每一天的合同，统计"合格合同多久出现一次、同一个合同连续存在几天、10 天后实际值多少"。
  ```bash
  setsid nohup bash scripts/hist.sh > ~/pycson_prices/hist.log 2>&1 < /dev/null &
  bash scripts/hist.sh progress
  ```
  局限：K 线只有档位价格，所以回测的是"不挑浮漂"的合同；历史上没有求购和挂单深度，冷门物品会显得比实际好，所以同时给出 10 天后的实际价值。
- `daily.sh` 每晚额外生成 `solve_snapN.csv`，并自动把当晚的原始价格打包成 `pycson_snapN_data.zip`。
- "立刻卖给求购的期望利润"一列只作参考：C5 和悠悠的求购可能带浮漂或图案条件。

## v0.5（2026-11-27）全量配方图 + 单件挂单判断
- **新公式为默认**：CS2 从 2025-10-23 起，每件材料先按自己的浮漂范围换算，再求平均（用户已确认）。
- **全量配方图**（`lookup build`）：对所有材料（普通版和 StatTrak）、所有会让产物升档的浮漂点，算出"浮漂上限 → 炼出哪些产物、什么磨损 → 每件材料值多少钱"，约 2 万行，1 秒算完。这一步**不需要材料价格**，只用产物价格。
- **单件判断**（`lookup check`）：看到任何一件挂单，输入名称、浮漂、价格，直接告诉你值不值得买、能凑哪个合同。
  ```bash
  cd ~/pycson_scan && python3 -m pycson_scan.lookup check "XM1014 | 焚烬之鳄" 0.1748 94.79
  cd ~/pycson_scan && python3 -m pycson_scan.lookup check "XM1014 | 焚烬之鳄" 0.1748 94.79 --st
  ```
  名称用中文或英文都可以；加 `--st` 表示 StatTrak 版。
- `floatcraft.py`：卡磨合同搜索（混合不同磨损档和收藏、带浮漂预算）。
- `daily.sh` 每天额外生成 `float_map_snapN.csv`，复制到"导出目录"。
- 局限：材料"在某个浮漂下的实际价格"需要单件挂单数据（下一步接 CSFloat）；目前的配方图按"同一收藏 10 件"计算。


## v0.4.4（2026-11-27）第一张真实快照之后的修正
- **卖出估价改为"真实可卖价"（默认 `--valuation real`）**：
  - 取所有平台中**最便宜**的挂单，而不是最贵的那个；
  - 不超过最高真实求购价的 1.1 倍；没有求购的按最低挂单的 85% 算；
  - 按三个平台里**最高**的手续费扣；
  - 磨损差的不会估得比磨损好的更贵。
  - 原因：旧算法会挑到极端挂单（例如 StatTrak 印花集"破损不堪"在悠悠挂 16887 元，而"久经沙场"只卖 1500 元），算出了 470% 的假回报率。
- **排除 "Limited Edition Item"（限定版）**：这不是一个真实的收藏。沙鹰｜热处理（保密级）久经只要 5.5 元，而 AK｜阿佛洛狄忒（隐秘级）久经要 78 元；如果能炼，早就被套利光了，所以按不能炼处理。请在游戏里确认一下。
- 汇总里新增 `strong_candidates_roi8_instant_pos`：回报率 ≥ 8%、并且直接卖给求购也不亏的组合数。
- 新增 `daily.sh`：一行命令完成"新快照 → 采集 → 扫描 → 刷新 → 再扫描 → 复制到导出目录"，修掉了 v0.4.3 自动任务一直等待的 bug。

### 每日一次（睡前粘一行）
```bash
setsid nohup bash scripts/daily.sh > ~/pycson_prices/daily_$(date +%m%d).log 2>&1 < /dev/null &
```
第二天查看：`tail -n 3 ~/pycson_prices/daily_*.log`。看到 `ALL DONE` 后，把"导出目录"里最新的 3 个文件留作复核。


## v0.4.3（2026-11-26）解决"数据过期"
- 全量快照要拉 3.5 小时，最早拉到的价格到最后已经过去几个小时。现在扫描结果里多了一列 `item_names`，记录每个候选组合涉及的全部物品（材料加所有可能的产物）。
- 新命令 `steamdt refresh`：只把排名前 N 的候选涉及的物品**重新拉一遍**，通常几百件，几分钟就够。
- 扫描时 `--steamdt` 可以填多个文件夹，用逗号分开；**后面的文件夹覆盖前面的**，所以刷新过的物品一定用最新价格。


## v0.4.2（2026-11-26）真实数据核对
- SteamDT 首次真实请求成功：价格单位是**人民币**；平台名称 BUFF、YOUPIN、C5、STEAM、HALOSKINS 与程序一致；CSMONEY、DMARKET、SKINPORT、WAXPEER 返回 0，自动忽略。
- **修正**：C5 和悠悠的"最高求购价"经常远高于最低在售价（例如 AK 红线久经：在售 145、求购 293），这是指定磨损或图案的条件求购，不是普通货能卖到的价。现在只保留**不高于在售价**的求购价，被剔除的数量显示在扫描汇总的 `bids_dropped_above_ask`。


## v0.4.1（2026-11-26）规则确认
- **磨损分界线确认为 0.07 / 0.15 / 0.38 / 0.45**：用户 BUFF 截图显示，久经沙场的筛选区间到 0.38 为止，浮漂 0.381 的挂单标为"破损不堪"。程序原本就按这组数，无需改动。
- **消费级（白色）可以炼**：只要所在收藏有工业级就行（用户确认）。现在默认扫描，加 `--no-consumer` 可以关闭。
- 新增 `crosscheck`：用 48 小时的 CSPriceAPI key 和 SteamDT 价格做交叉核对（见下文）。
- **持有期按用户实操确认（G11 结案）**：
  - 在国内平台买的材料要等 7 天才能炼，炼出来的产物马上能卖；
  - 在 Steam 市场买的材料马上能炼，但炼出来的产物要等 7 天才能卖。
  - 所以两条路线从买到卖都是约 10 天，**Steam 线没有时间优势，只剩价格差别**。默认只扫国内平台；想比较 Steam，就在 `--buy` 里加上 `steam_cny`。


**状态**：原型。只用假数据和模拟接口测过（46 项测试）。还没有接触过真实价格。结果不构成交易建议。

## v0.4 新增
1. **两条路线分开算**：
   - **等 7 天线**：在 BUFF、悠悠、C5 买的材料是通过交易收到的，要等 7 天交易保护结束才能拿去炼；
   - **Steam 立刻炼线**（`steam_cny`）：用 Steam 钱包在 Steam 市场买材料，可以马上炼。现金成本按"价格 × 挂刀比例"算，默认 0.80，用 `--wallet-ratio` 改成你实际的比例。
2. **持有期风险按天数算**，不再是固定 5%：
   - 天数 = 材料等待天数 + 产物交易限制天数 + 卖出天数（挂单卖 3 天，卖给求购 0 天）；
   - 风险折扣 = 跌价漂移 × 天数 + 波动 × √天数；
   - 产物交易限制天数默认 7 天（G11，还没确认）。你确认刚炼出的产物能马上卖，就加 `--output-hold-days 0`。
3. **五隐秘换刀和手套**（`--knives`）：
   - 输入隐秘品所属箱子的刀和手套池（43 个收藏）；
   - 四种公式都算，取最保守的；
   - 原厂刀（没有磨损）按单一价格；Doppler 这类有"阶段"的皮肤按不分阶段的价格，并标注"价格不可靠"。
4. **SteamDT**：
   - `sample`：一次请求查 5 件常见物品，核对平台名称和价格单位；
   - `kline`：拉历史 K 线（官方限速每分钟 120 次）；
   - `calibrate`：用历史 K 线算真实的 7 天涨跌分布，替换默认的风险参数。
5. 采集范围加入了刀和手套：共 20,815 个物品，209 批，约 3.5 小时。加 `--no-knives` 会回到 170 批。

## 在你电脑上运行（拿到 SteamDT key 之后）
先在 PowerShell 输入 `wsl`，然后**每次只粘一行**：

```bash
# 0) 安装或更新程序（把新 zip 放到 Windows 的"下载"文件夹；下一行的文件名要和 zip 一致）
cd ~ && rm -rf ~/pycson_scan_old && { [ -d ~/pycson_scan ] && mv ~/pycson_scan ~/pycson_scan_old; true; } && python3 -m zipfile -e <导出目录>/PYCSON_SCAN_v0.5_2026-11-27.zip ~ && head -1 ~/pycson_scan/README.md

# 1) 保存 SteamDT key（把 这里换成你的key 换掉；开头的空格保留）
 printf '%s' '这里换成你的key' > ~/.steamdt_key && chmod 600 ~/.steamdt_key && wc -c ~/.steamdt_key

# 2) 核对：查 5 件常见物品，把屏幕输出留作复核
cd ~/pycson_scan && python3 -m pycson_scan.steamdt sample --out ~/pycson_prices/check

# 3) 小规模试跑：只拉 2 批（约 2 分钟）
cd ~/pycson_scan && mkdir -p ~/pycson_prices && python3 -m pycson_scan.steamdt collect --out ~/pycson_prices/snap1 --max-batches 2 && python3 -m pycson_scan.steamdt progress --out ~/pycson_prices/snap1

# 4) 后台全量采集（约 3.5 小时，可以关掉窗口；中断后再运行同一行会接着拉）
cd ~/pycson_scan && setsid nohup python3 -m pycson_scan.steamdt collect --out ~/pycson_prices/snap1 > ~/pycson_prices/snap1_log.txt 2>&1 < /dev/null &

# 5) 随时查看进度
cd ~/pycson_scan && python3 -m pycson_scan.steamdt progress --out ~/pycson_prices/snap1

# 6) 采集完成后扫描：国内三个平台 + 刀（想顺便比较 Steam，就在 --buy 后面加 ,steam_cny）
cd ~/pycson_scan && python3 -m pycson_scan.cli --steamdt ~/pycson_prices/snap1 --buy buff163,youpin,c5game --sell buff163,youpin,c5game --knives --out ~/pycson_prices/results_snap1.csv
```

历史数据（可以和第 4 步同时做，接口限速是分开算的）：
```bash
# 7) 看 K 线格式（3 种 type 各请求 1 次），把输出留作复核
cd ~/pycson_scan && python3 -m pycson_scan.steamdt kline-sample --out ~/pycson_prices/hist1

# 8) 后台拉 600 件物品的 K 线（约 10 分钟）；--type 用第 7 步里点数最多、按天的那个
cd ~/pycson_scan && setsid nohup python3 -m pycson_scan.steamdt kline --type 1 --n 600 --out ~/pycson_prices/hist1 > ~/pycson_prices/hist1_log.txt 2>&1 < /dev/null &

# 9) 计算真实的风险参数，然后扫描时加 --hold-model ~/pycson_prices/hold_model.json
cd ~/pycson_scan && python3 -m pycson_scan.calibrate --kline-dir ~/pycson_prices/hist1/kline/t1_BUFF --out ~/pycson_prices/hold_model.json
```

- 下一次快照把 `snap1` 换成 `snap2`、`snap3`……每次的数据分开保存，可以比较机会持续了多久。
- 第 3 步如果出现 `STOPPED_auth.txt`，说明 key 不对。
- `errors` 数字一直涨，说明在被限速，程序会自动放慢。
- 把屏幕上的汇总和 results 文件（刀的结果在 `results_snap1_knives.csv`）发回来。**不要把 key 发给任何人或写进任何文件。**

## 扫描之后：刷新候选组合的价格再扫一次（全量采集结束后再做，两者共用每分钟 1 次的额度）
```bash
# R1) 把前 30 个普通候选和前 30 个刀候选涉及的物品重新拉一遍（屏幕会显示需要几分钟）
cd ~/pycson_scan && python3 -m pycson_scan.steamdt refresh --results ~/pycson_prices/results_snap1.csv,~/pycson_prices/results_snap1_knives.csv --top 30 --out ~/pycson_prices/snap1_refresh

# R2) 用"全量快照 + 刷新"再扫描一次，结果复制到"下载"文件夹
cd ~/pycson_scan && python3 -m pycson_scan.cli --steamdt ~/pycson_prices/snap1,~/pycson_prices/snap1_refresh --buy buff163,youpin,c5game --sell buff163,youpin,c5game --knives --out ~/pycson_prices/results_snap1b.csv && cp ~/pycson_prices/results_snap1b*.csv <导出目录>/
```
- 两次结果都还在前面的组合才可信；刷新后就消失的，多半是价格已经变了。
- **真正下单前**，还要在 App 里按候选清单人工看一遍价格。

## 48 小时 CSPriceAPI key：交叉核对（等 SteamDT 快照采完再领）
领 key 之后，48 小时内只需要下面三行，一共约 2 分钟：
```bash
# A) 保存 CSPriceAPI key（开头的空格保留）
 printf '%s' '这里换成你的key' > ~/.cspriceapi_key && chmod 600 ~/.cspriceapi_key && wc -c ~/.cspriceapi_key

# B) 拉一份全量价格（一次请求）
cd ~/pycson_scan && python3 -m pycson_scan.crosscheck fetch --out ~/pycson_prices/cspriceapi_1.json

# C) 和 SteamDT 快照对比，把屏幕输出留作复核
cd ~/pycson_scan && python3 -m pycson_scan.crosscheck compare --steamdt ~/pycson_prices/snap1 --cspriceapi ~/pycson_prices/cspriceapi_1.json
```
- 两家价格大多在 2% 以内一致，说明数据可信；差得多的物品会列在 `crosscheck_worst.csv`，扫描结果里遇到这些物品要人工看价。
- 有时间的话，第二天再跑一次 B 和 C（文件名改成 `cspriceapi_2.json`），多一份对照。

## 已知局限
- **手续费**按台账 v2（`fees.json`）。各平台的买家费没有公开数字，暂按 0；每次提现的最低手续费没有计入（分批提现时影响很小）。
- 输入价格用的是"该磨损最低价"，不是"该浮漂的价格"。卡磨提示里要求更低浮漂时，真实成本会更高，要你在 App 里看价。
- **Steam 价格单位假定是人民币**，第 2 步核对后才能确认；挂刀比例 0.80 只是占位。
- 风险参数（每天 −0.1% 漂移、1.5% 波动）是占位值，第 9 步之后会换成真实数据。
- 刀：Doppler 等阶段皮肤的价格不可靠；StatTrak 合同如果池子里有手套，结果未知，已跳过。
- 汇率层：Steam 美元价格不能和国内平台混算（`steam_cny` 用的是 SteamDT 的人民币价格）。
- 还没有库存和时间规划，也就是"手里已有的材料 + 新买的材料"一起怎么组合最优。

## 测试
- `python3 -m pytest -q tests`：75 项（v0.7 新增 16 项：逐件挂单采集与续跑、真实挂单替换估计深度、并行与单核结果一致、自定义条件、买入清单、账本、看板、合同预测、剪枝与原算法逐项相同），包括 v0.4 的路线与天数、挂刀成本、刀合同手算对照、K 线解析与校准、SteamDT 核对和断点续拉。
- 计算引擎回归测试另有 78 项（参考模型 v0.3）。
