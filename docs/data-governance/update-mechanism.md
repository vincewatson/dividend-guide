# 数据更新机制（data-governance）

> 来源：《网站更新与数据管理对照文档》（2026-08-22 拆分；原件归档为 `docs/_archived_网站更新与数据管理对照文档.md`）**流程篇**「三条铁律」「标准流程」「新 ETF / 新指数自动发现规则」「数据更新机制」。
---

> 本文档内容迁移自《网站更新与数据管理对照文档》（2026-08-22 docs 重组）。
> 当前唯一权威规范以 `reference/` 与 `data-governance/` 下的文件为准；`changelog/` 只是历史记录，不代表当前状态。

## 三条铁律（所有数据更新必须遵守）

1. **写回绝不删除旧数据**：拉取失败/跳过/无新增 → 一律保留旧值。删除是显式操作且仅在全量成功替换时发生。
2. **历史序列起点必须早于所有图表数据起点**：yuebaoHistory 起点 ≤ divHistory 起点（差额 180 天余量）；前端对早于起点的日期返回 null（无数据不画，禁止假填充）。
3. **部署前 check_data.py 必须全部 ✅**：含数据覆盖范围检查（起点/最新日期/条数）；脚本改动后必须语法预检（流水线步骤 3）。

### 跨市场日历（2026-09-26 新增）
站点同时覆盖 **A股与港股**指数，两市场交易日历可不同（如 A股中秋休市、港股照常开市），此时「最新交易日」**分市场**——港股指数领先 A股/REITs/余额宝 1 天属正常，非数据滞后。
- `check_data.py` 的 `divHistory 全覆盖` / `dailyChange 全覆盖` / `reitsDaily 全覆盖` **一律按「允许滞后 ≤2 天」容差**判定（**禁止**用单一 `latest ==` 判等），各指数/REITs 以各自市场的最新交易日推进。
- `sync_daily_change.py` 对 Wind 截面缺失的指数（「最新交易日」返回 `0` / 涨跌幅为空）自动**单只重查 + K 线兜底**；解析前校验日期为 8 位数字，**绝不写入畸形日期**。
- 交易日历以根目录 `market_calendar.json` 为准（CN/HK 各年『工作日休市』清单；周末由脚本自动排除），`preflight.py` 据此计算各市场「最近交易日」；每年官方发布次年休市安排后更新该文件（沪深北交易所公告 / 港交所通告）。

## 开跑前必读：2026-10-10 中央复盘要点

> 来源：`D:\CloudDrive\Codes\projects_center\projects\website-updates-review\dividend-guide\dividend-guide-update-report-20261010.md`（当天 3 次部署、4 轮返工）。下列①–③已由中央维护直接改好，④–⑦是执行时要遵守的做法。

1. ✅ **已修 · preflight 误判“最新”**：货基/余额宝/宏观/REITs 原先套用 2 天跨市场容差，落后 1 个交易日也显示 ✅，被建议跳过（10-10 漏更 10-09 余额宝的真正根因）。现在这些单一市场数据必须到 A 股最近交易日才算最新（`preflight.py` 的 `strict`）。
2. ✅ **已修 · 食息资讯上游检查**：preflight 会检查坚果云目录里的 `digest-db.json`，`meta.updatedAt` 早于昨天就告警“坚果云未开启或未同步完”。**2026-11-08 用户确立：看到这条直接忽略，继续整跑；不等待坚果云、不因此停跑或推迟部署。** 步骤 16 会按 digest-db 现有最新日期写入，`dailyData` 停在上游最后日期即可。
3. ✅ **已修 · 报告里星期显示 `??`**：`auto_sync_deploy.sh` 开头统一设 UTF-8。
4. **不要手写 `SKIP_STEPS`**：让流水线按 preflight 自动判断（**2026-10-25 起默认开启**，`PREFLIGHT_AUTO` 未设为 0 即生效；显式 `PREFLIGHT_AUTO=0` 可关闭）。周末不等于“没有新数据”：货基、余额宝是自然日口径，周五晚上就有新值。
5. **一次运行只部署一次**：开跑前先过 preflight 的告警（尤其是 digest-db 和 Wind 探活）。如需补跑单项，用 `SX_NO_DEPLOY=1` 补完所有项，最后统一部署一次。
6. **Wind 返回的列名和单位会漂移**：凡是从 `get_fund_financials` 这类自然语言查询取数的脚本，一律“多候选列名 + 按 unit 归一 + unit 不明就不写”；命中 0 条或覆盖率比上次明显下降时，要当作失败处理，不能当成“无变化”。
7. **`index.html.bak-*` 别堆在根目录**：根目录已有 10 份；以后备份请写到 `backup/`（部署已排除，但堆积会干扰查找）。**已修（2026-10-12）**：`embed_data.py` 的内嵌备份改写到 `backup/index.html.bak-<时间>`，并把根目录已堆积的 12 份移入 `backup/`。
8. **整跑不要用「后台 + 免审批」方式启动（2026-10-12 新增）**：部署脚本的组装目录在项目目录之外
   （Windows：`C:\Users\<用户名>\.trae\work\...\deploy-cf`；Git Bash 里写 `$HOME/.trae/work/.../deploy-cf`），沙箱会拒绝其 `rm/mkdir`，导致 `deploy_cloudflare.sh` 在组装处中止、
   **wrangler 根本没跑**（且旧版脚本仍打印「✅ 已部署」造成假成功）。整跑须**带审批**（或在非沙箱环境）启动；
   `deploy_cloudflare.sh` 已加 `set -o pipefail`，部署失败会正确返回非 0。Cloudflare 偶发
   `Failed to publish your Function / Unknown internal error` 属瞬时错误，**重试 1–2 次**即可。
9. ✅ **已修（2026-10-17，中央维护）· 周更完成记录的时机**：`auto_sync_deploy.sh` 改为**部署成功后**才记 `.run_state.json:lastWeekly`（部署失败不记，同一周末再点会重跑周更）；`SX_NO_DEPLOY=1`（只跑数据、稍后统一部署）时也记。
10. ✅ **已修（2026-10-17，中央维护）· 季度租金率提醒**：`preflight.py` 在 4/7/10/12 月 20 日之后（或租金率已超过 120 天没更新），且还缺最近一季的值时告警，提醒用户按 `runbooks/quarterly-rent-sop.md` 提供。
11. ✅ **已修（2026-10-25，中央维护）· 运行报告星期 `??` 的真正原因**：Mac 自带 bash 3.2 会把紧跟在 `$变量` 后面的中文（如全角括号）当成变量名的一部分，`"$WD_CN（北京）"` 因此取不到值。`auto_sync_deploy.sh` 里 12 处 `$变量` 后紧跟中文的写法已全部改成 `${变量}`；**以后写 shell 时，`$变量` 后面紧跟中文一律加花括号**（Windows Git Bash 为 bash 4.x/5.x 虽不复现，但脚本仍按此规则写，保持跨机一致）。
11. ✅ **已修（2026-10-17）· 线上验证假绿**：步骤 21 原抓页面文案「数据更新于」，而该文案早已改成运行时拼的「数据截至」→ 永远抓不到却仍记 ✅。现改为**结构化核对**：线上 `data/opportunity.json` 的 `asof` 与本地一致才算通过；取不到或不一致记 fail 并提示手动确认。
12. ✅ **已修（2026-10-17）· 报告里星期显示 `??`**：档位判定的 python 改为只输出星期**序号**，中文由 bash 数组映射，避开跨进程编码；实测输出「本次档位：**日更+周更**（周六（北京）…）」，不再出现 `??`。仅影响报告文字，不影响数据与部署。
13. ⚠️ **digest-db 就绪时间（2026-10-17）**：上游每日约 **08:44–08:50** 才同步完（`mtime` / `meta.updatedAt` 同步变化）。08:30 前体检会误报「落后于昨天」；建议默认 **09:30 之后**再整跑。**若届时仍无更新，按上一条直接忽略继续，不再等待。**
14. ✅ **已修（2026-10-25）· 积分耗尽「0 行也算成功」**：① `wind_client.py` 新增 `--probe` —— **1 次真实取数 + 检查返回体**（`ok:false`、`backend_error`、「积分余额不足」、0 行都判故障），开跑前探活一律用它；② `fetch_opportunity_inputs.py` 遇返回体报错抛 `BackendError`、写入 `.wind_pending.json` 并以 **rc=2** 退出，不再拿 0 行当「无变化」；某序列**该有数据却取到 0 行**同样记待补并非 0 退出（已取到的点照常保存）。
15. ⚠️ **指数股息率的 Wind 发布有延迟，补跑前先单只探针（2026-11-11）**：当晚补 11-10/11-11 时，`sync_div_history` 20 个批次全部「无新增」，随后 42 只滞后指数逐只单查也全部「无新增」，两轮共 **261 次调用、写入 0 只**。该字段（`get_index_fundamentals` 自然语言问股息率）在收盘后不一定当天落地，脚本又无法区分「服务端没数据」和「本就不每日更新」。**做法：先对 1 只（如 000922.CSI）问目标日 1 次，取不到就直接退出并记 `pending`，不要跑完整批次 + 滞后单查。** 同理，`sync_daily_change` 批量失败后退化为逐只查询也要立刻熔断。
16. ⚠️ **REITs 日频的「盘前快照」要过滤（2026-11-11，连续两天复现）**：上午 07:37 和晚间重跑都把 Wind 返回的当日行写进 `reitsDaily` 缓存，90 只里 84 只的值与前一交易日完全相同，聚合序列因此出现当日假点。处理办法是删掉缓存里当日的行、再删 `assetHistory` 两条 REITs 序列的当日点；根治要等 `sync_reits_daily` 增加「日期 == 今天且当前 < 15:30 不写」的过滤（待办）。
17. ✅ **已固化进脚本（2026-11-15 中央复盘）· 上面 14–16 条与 11-08~11-15 复盘反复点名的加固**，不再靠人工记得：
    - **Wind 熔断**（`wind_client.py`）：遇「短时间内异常调用次数过多」立即熔断，连续 8 次失败也熔断；熔断状态 15 分钟内跨步骤生效，期间任何步骤一调 Wind 就记 pending 并立即失败退出（不写半截数据），流水线照常走「保留旧值、下次补」。覆盖产品行情、涨跌幅、REITs、股息率等全部脚本。`python3 wind_client.py` 可看熔断状态，`--clear-breaker` 手动解除。`SX_WIND_BREAK_N`、`SX_WIND_BREAK_COOLDOWN` 可调。
    - **股息率单只探针**（`sync_div_history.py`）：000922.CSI 还没拿到 A 股最新交易日的值就跳过整批与滞后单查、记 pending；日志提示「可能未发布，也可能账号限流」。`SX_DIV_PROBE=0` 关闭。
    - **REITs 未落定日闸门**（`sync_reits_daily.py`）：只收已收盘交易日的点；尾部某天覆盖只数不到前一日 90%，或 ≥80% 数值与前一日相同（快照未更新），就从缓存删掉该日、不进中位数、记 pending 下次重取。
    - **preflight 指数判定改 strict**：指数股息率 / 涨跌幅必须到最近交易日才算最新（原 2 天容差在 11-11、11-15 两次让步骤 5、6 被建议跳过）。`check_data.py` 的校验容差不变。
    - **`.run_state.json` 读取兼容 BOM**（`run_gate.py`、`auto_sync_deploy.sh`）：PowerShell 写入的 BOM 不会再让周更状态被重置；写状态文件仍建议用 Python。
18. ⚠️ **股息率自然语言查询必须带指数简称（2026-11-19）**：只给代码（`000922.CSI 2026-11-16至2026-11-19的股息率历史数据…`）时，Wind 会把代码解析成**成分股股息率**、返回一堆股票，解析后为空 → 单只探针误判「没有新值」，整批 + 滞后单查全被跳过（当天步骤 5 空跑、步骤 18 `check_data` 报 dailyChange 领先 divHistory）。已修：`sync_div_history.py` 的批次查询与单只单查都带指数简称；简称不足以让 Wind 认出指数时（如「中证红利质量」），再追加「指数」重试一次。**判断「无新增」前先看原始返回体是不是一堆股票代码。**
19. ⚠️ **10 年期国债债券层选券：僵尸券不只「多日完全不变」（2026-11-19 复发）**：07国债06（2007 年发的 30 年期，Wind 标剩余 10.49 年）31 个交易日只有 2 个不同值（4.2665 / 4.2686），旧的「多日数值完全相同」判据漏掉它，`sync_asset_macro` 因此把 11-17~11-19 写成 **4.27%**（正确值 1.57%）。已改为按**不同值个数**排序、并要求不同值不少于覆盖点数的一半；`fetch_opportunity_inputs.py` 的债券层查询起点至少往前取 30 天以便判断活跃度；`check_data.py` 新增「10 年期国债日变动 > 30bp」硬拦截。`sync_asset_macro.py` 写 `assetHistory.json` 同时改为紧凑单行（原 indent=1 每次日更产生 3.6 万行差异）。
20. ⚠️ **非交易日会拿到「沿用上一交易日」的快照行（2026-11-21）**：债券层查询的结束日写「今天」，周六/节假日 Wind 会补一行当日收盘价收益率、值与前一交易日完全相同 → 11-21（周六）被写成 1.5787 并与 11-20 重复，`assetData` 更新日期显示周六。已修：`sync_asset_macro` / `fetch_opportunity_inputs` 的债券分支**只收 A 股交易日**，`check_data` 新增「10 年期国债无周末点」。**排查同类问题的通用判据：某序列末尾出现非交易日日期、且值与前一点完全相同 → 视为快照行，不要写入。**
21. ℹ️ **「短时间内异常调用次数过多」的触发条件（2026-11-21 实测 + 历史样本）**：不是按当日次数，而是按**同一账号短时间内的调用密度**。
    - 本次实测（会员、746 次 / 12.6 分钟、平均 59 次/分）：峰值 **184 次/60 秒**、260 次/120 秒、519 次/300 秒，**全程未限流** → 当前安全区间至少到 184 次/分钟。
    - 历史触发：① 同接口背靠背突发（资管棱镜 76 批排名一次性发出，当日仅成功 30 次也被整批拒）；② 跨接口持续高负载（约 500 次集中在一小时内；11-08 的 1129 次重试风暴）。
    - 触发后**持续 10 分钟以上**（11-08 约 2 小时），期间重试只会加重；表现为显式报错，或**静默返回空**（老账号 11-15，极易误判为「数据没发布」）。
    - 因此保留：熔断（遇文案立即停 15 分钟）、大批量分块加间隔、三站不同时跑大批量、开跑前探针。明细见 `wind-quota/README.md` 第二节与 `dividend-guide-update-report-20261121.md` 第 5 节。
22. ⚠️ **交易日收盘前跑日更，债券层也会补一行「今天」（2026-11-25）**：07:20 跑日更时 A 股未收盘，Wind 债券层仍返回「今天」、值＝上一交易日收盘 → 10Y 被写成 11-25（1.582，与 11-24 同值），`assetData` 更新日期显示成还没收盘的今天；按「交易日」过滤拦不住（今天本来就是交易日）。已修：`fetch_bond_yield_10y()` 出口统一裁到 `trade_calendar.latest_trading_day('CN')`（已按 15:30 判收盘，中央库/债券层/increments 三来源一并生效），`check_data` 新增「不晚于最近已收盘交易日」。**通用判据：序列末尾出现「日期＝今天、值＝上一交易日」且当前未收盘 → 快照行，删掉。**
23. ⚠️ **REITs「派息率」是相对字段，Wind 会追溯重算（2026-11-25）**：同一只 REIT 的同一天（11-19），11-21 取到 5.94%、11-25 取到 11.65%；本次 52/90 只在 11-20 集体翻倍，尾部增量 + 全区间重算中位数就撞出一个台阶（特许 9.99→11.82、产权 4.94→5.37）。**处理：发现中位数单日跳变 >10% 时先抽 1~2 只复测同日历史值；确认是口径漂移后，经用户同意执行 `sync_reits_daily.py --full`（103 只全量，约 1133 次调用）统一口径。** 遗留建议：长期可考虑中位数剔除上市未满 12 个月的 REITs（年化放大会失真，如 508020 口径改后 28%）。
24. ⚠️ **Wind 当日部分指数会延迟发布 / 偶发脏值，覆盖率要按「交易日」判（2026-11-30）**：11-30 收盘后 16:50 跑日更，932584、932309、H00922 的当日值 Wind 仍未发布，HSSSCHD 与 931157 则返回脏值（38.92% / 9.28%，前日 5.54% / 4.55%）。做法：① 覆盖率校验用**交易日**计落后（`check_data._behind_td`），周五数据周一跑只算落后 1 天；② 当日未发布的留 pending、下次补；③ 脏值先复测一次，稳定的离群值（如近 3 年唯一 >7%）按脏值剔除并记 known-issues。
25. ⚠️ **股息率尾部护栏必须覆盖「单查补齐」路径（2026-11-30）**：3x 护栏原来只写在批次合并分支，滞后指数走 `fill_laggards` 单查时绕过 → HSSSCHD 当天再次写入 7 倍尖峰。已抽成 `_guard_tail()` 两条路径共用。2 倍级离群（如 931157 的 2.04x）仍在门槛下，需人工核实后剔除。
26. ⚠️ **债券层自然语言窗口会改变返回的券集（2026-11-30）**：「自今天-30天至今天」只返回 260016.IB（当日无成交 → 序列止于前一交易日），同一问题改成回看 45 天则返回 019849 且带当日值；且 Wind 可能把不同活跃券分进多张表。做法：`fetch_opportunity_inputs` 与 `sync_asset_macro` 统一回看 **45 天**，解析一律 `bond10y.pick_from_tables` 遍历全部表。
27. ⚠️ **步骤 21 线上验证要先破 CDN 缓存（2026-12-09）**：部署成功后立即抓 `data/opportunity.json` 可能仍是旧内容（12-09 实测拿到 12-04 的 asof，误报 ❌）。核对一律加 `?v=<时间戳>`；脚本待改为自带缓存戳（known-issues #55）。
28. ⚠️ **wind-mcp-skill 4.0.0 兼容适配层（2026-12-19，known-issues #58）**：4.0.0 起 CLI 只认 `call <toolName>`（旧式 `call <server_type> <tool>` 报 `LEGACY_USAGE`），且 stdout 不再包 `{"content":[{"text":…}]}` 信封。`wind_client.run()` 已内置翻译 + 回包（index 4 个 JSON 工具直连；fund/bond 的自然语言问法改走 `general_query_data`；EDB 改 `economic_query_indicator_series`；基金行情快照用 NL 问句并归一回旧列名）——**新增取数脚本仍照旧用 `['node', CLI, 'call', server, tool, json]` 写法即可**；`wind_guard_cli.mjs` 已设 `WIND_SKILL_AUTO_UPDATE=0` 禁止运行中途自动升级。注意新引擎的**问句/列名漂移**：`sync_fund_divdate` 主措辞是 `{code} 基金红利发放日`、`sync_asset_macro` 储蓄国债主措辞是 `储蓄国债发行记录 票面利率 3年期 5年期`；返回列名可能出现 `管理费率_支持历史`/`基金份额_合计`/`成立以来分红次数`/`基金管理人`（`sync_wind_fields` 已加子串兜底）。开跑前仍必须 `wind_client.py --probe` 返回 0。
29. ⚠️ **Wind 快照收益未落定时返回 `null`，不能当 0 写（2026-12-29，known-issues #59）**：12-29 日更 `sync_money_fund` 取到 `000198.OF 万份基金收益=null / 最新交易日=20261228 / 七日年化收益率=null`，旧代码把 `null` 当 0 写入 → `yield7dNum=0` → `build_lists` 的 `if mf.get('yield7dNum')` 跳过余额宝 → `assetData` 回退 Excel 旧值 0.83%@2026-07-31 → `check_data` 报「assetData 余额宝 date == yieldDate」并在步骤 18 中止。已修：`sync_money_fund.call_wind_price` 对 `null`/≤0 的七日年化或万份收益 `sleep(4)` 重试，3 次仍空返回 None（保留旧值）；被污染的 `moneyFundData.json` 从 `HEAD` 恢复后重跑 `build_lists`。**通用判据：Wind 快照出现「日期已推进、核心数值为 null」＝当日值未落定，按“未知不写”保留旧值，绝不写 0。** 当天 `yuebaoHistory`（日频历史接口）已到 12-28=0.742，但 `assetData` 以 `moneyFundData.yieldDate` 为准（12-25），两者不同源属正常。
30. ⚠️ **货基快照问句的日期列漂移（2027-01-01，known-issues #60）**：`wind_client._legacy_plan` 的货基问句原为 `{code} 最新净值日期 …`，当天被 Wind 解析成「净值披露首日」（=成立日 2013-05-29），`sync_money_fund` 拿到新收益却没有日期，`yieldDate` 停在 12-25（值与日期错配；`check_data` 两端同为旧日期反而查不出）。已改问句为 `{code} 最新七日年化收益率 最新万份基金收益 最新交易日是哪天`（返回 `基金净值日期` → 归一 `最新交易日`）。**排查同类现象看 `sync_money_fund` 日志的「数据日期 ?」：出现 `?` 说明日期列没取到，不要只看收益写进去了。**
31. ⚠️ **日频 NL 表的日期列名会漂移成「…时间」，且发布有延迟（2027-01-01，known-issues #61）**：① Wind 返回的日期列可能是 `…每日换手率时间 / …每日股息率时间`（不含「日期」二字）→ 只匹配 `'日期' in n` 的解析会返回空、表现为「未解析到数据」。`fetch_opportunity_inputs.parse_nl` 与 `sync_div_history.call_wind` 已加 `'时间' in n and '发布' not in n` 兜底；以后新增 NL 解析一律按「日期/时间」双候选。② 元旦假期 Wind 的指数股息率、换手率、万得全A股息率对 12-30/12-31 到 11:10–11:14 仍未发布，11:20 后才可取 → 整跑记 pending 属正常，**补跑前先单只探针确认可取再跑批量**（当天两轮共 144 次调用）。③ 新的一年记得先补 `market_calendar.json` 次年的 CN/HK 工作日休市日（2027-01-01 已补 2027：CN 18 天 / HK 13 天，来源上交所 2026-12-23 公告、GovHK 2027 公眾假期）。

## 跑完之后必做：更新复盘（update-review，2026-10-10 用户确立）

**每次跑完数据更新（日更 / 周更，含当天所有补跑），都要写一份复盘笔记并落到跨项目复盘目录：**

- **路径**：`Codes/projects_center/projects/website-updates-review/dividend-guide/dividend-guide-update-report-<YYYYMMDD>.md`
  （Windows：`D:\CloudDrive\Codes\projects_center\projects\website-updates-review\dividend-guide\`；2026-11-08 起只在 Windows 上跑）
- **命名**：`dividend-guide-update-report-YYYYMMDD.md`（用运行日）。**同一天只保留一份**——当天多次运行/补跑就更新同一份，不要另起名字。
- **参考样例**：`dividend-guide-update-report-20261010.md`（当天 3 次部署、4 轮返工）。
- **固定结构（9 节，保持口径一致）**：
  1. 一句话结论
  2. 时间线（表）
  3. 流程（开工前 → 整跑 → 收尾）
  4. 当天结果（最终态：档位 / 耗时 / Wind 用量 / 清单变动 / check_data / 部署 ID / 提交）
  5. **遇到的问题与处理**（现象 → 根因 → 修复 → 验证）
  6. **主要耗时**（整跑各步 + 返工耗时）
  7. 额度账（**2026-11-15 起次数上限已取消**，此节只记录当日实际调用次数与分步明细，供容量观察）
  8. **经验与改进项**（做对的 / 要改的 / 已知未做）
  9. 当日线上产物（部署 ID、提交号、运行报告路径）
- **配套**：本文件开头的「开跑前必读」即从复盘里提炼；复盘里出现的新教训，下次开跑前应回填进「开跑前必读」。

## 数据更新收尾必做：同步腾讯文档（2026-10-25 用户确立）

**每次数据更新（日更 / 周更，含补跑）部署完成、线上核对通过之后，必须接着同步腾讯文档「食息指南」智能表格**——站点 `data/*.json` 变了，文档不会自己跟。

- **执行方式**：调用 skill `div-tencent-docs-update`（`.trae/skills/div-tencent-docs-update/SKILL.md`，工作区根目录才可被 TRAE 加载）。用户说“同步腾讯文档 / 更新腾讯文档”时也走它。
- **同步范围**：6 张表——主流资产食息率（`assetData`）、红利指数（`indexData`，只同步可见 50 个）、月月分红ETF（`etfData`）、月月分红指数基金（`fundData`）、港交所红利ETF（`hkEtfData`）、首页（内容表，不动）。
- **硬性要求**：写完必须**回读校验**（行数、关键数值、日期、公式列是否「计算错误」）；不要在文档里用旧的 Excel 或 `sync_engine.py`。
- **不建定时任务**（用户 2026-10-25 决定）：不做每周自动跑，改为「数据更新收尾固定执行 + 用户随时用 skill 手动吊起」两种方式。
- **产物位置**：同步脚本 / 差异清单 / 日志一律写到同级目录（Windows：`D:\CloudDrive\Codes\trae\dividend-guide-tencent-docs`），不写进本站仓库。

---

## 标准流程（21 步：步骤 1–2 任务准备 + 步骤 3–21 脚本流水线）

> 编号自 2026-09-19 起统一为**连续 1..20**（原 `0`/`0.1`/`6.5`/`7.5` 与 `0a/0b/0c` 已废除）；**2026-09-26 起新增步骤 13（sync_new_reits 新 REITs 自动发现），编号顺延为连续 1..21**（原 13–20 步整体 +1）。`auto_sync_deploy.sh` 从**步骤 3** 开始打印（步骤 1–2 由任务层在上游完成）。
>
> ⚠️ **2026-10-07 重构阶段 3/4 起的两处变化（此处为现行说法，`[N/21]` 为历史编号，连续重编号见 backlog B-5）**：① **`build_lists` 由原来的「步骤 4 + 步骤 11」两次重建合并为「只跑一次」**（置于原第 11 步位置——即 `div_history/daily_change` 之后，assetData 才能取到当日最新 divHistory）；脚本中打印为**无编号的 `[重建]`**，原「步骤 4」「步骤 11」编号已不再出现。② **`fix_laggard_indexes.py` 已删除**，逻辑并入 `sync_div_history.py`（步骤 5 只剩 `sync_div_history`）。

1 修订文档（读 docs/README.md 索引 → 更新 `reference/` 或 `data-governance/`，冲突以用户最新指令为准）→ 2 确认任务逻辑（核对「食息指南网站数据更新」定时任务 / `auto_sync_deploy.sh` / 本文件三者步骤数·顺序·脚本清单一致）→ 3 脚本语法预检（全部 .py）→ 5 div_history → 6 daily_change → 7 money_fund → 8 yuebao_history → 9 asset_macro → 10 **sync_reits_daily（REITs 日频增量，asset_macro 不覆盖 REITs）** → **重建 build_lists（唯一一次，原第 11 步位置；assetData 取最新）** → 12 **sync_new_etf（新 ETF/新指数自动发现）** → 13 **sync_new_reits（新 REITs 自动发现，2026-09-26 起）** → **（2026-10-06 起）步骤 13 之后插入一个编号外步骤 `sync_new_monthly`（月月分红名单自动补入：全市场「近 1 年分红次数 ≥ 11」的指数产品，A 类去重）** → 14 fund_divdate（恢复 divDate + 月月名单剔除超期成员）→ 15 **sync_wind_fields（字段级 Wind 化：fundCount/ETF 字段/月月分红字段/股息率口径/N 前缀检查，2026-08-16 起）** → 16 **sync_daily（食息资讯日报；只读 digest-db.json；2026-09-20 起取代原 weekly）** → 17 backup → 18 **check_data（硬门槛）** → 19 embed → 20 部署 → 21 线上验证。（**2026-10-05 起**在步骤 12 之后插入一个**编号外**步骤 `sync_product_quotes`（产品行情快照入库），不计入 1..21；详见下方「产品行情快照库 productQuotes」。**2026-10-06 起**在步骤 13 之后插入编号外步骤 `sync_new_monthly`，详见「月月分红名单『自动补入 + 自动移出』规则」。**2026-10-08 起**在步骤 14 之后插入**编号外·仅日更**步骤 `sync_fund_divdate --monthly-empty`（只补查月月名单中 `divDate` 为空的成员）。**2026-10-17 起**：步骤 15 `sync_wind_fields all` 改挂**周更**；其 A 行情层字段单拆为 `sync_wind_fields quotes`，在步骤 15 之后插入**编号外·仅日更**步骤（详见「更新频次总表」说明）。）

> **更新前体检（preflight，2026-10-04 新增；不计入 21 步编号）**：`py -3 preflight.py` 读取交易日历（根目录 `market_calendar.json`）与本地各 JSON 最新日期，判断 **A股/港股今天是否开盘、各数据域是否已覆盖到最新交易日、建议跑/跳过哪些步骤**，并给出耗时粗估。`auto_sync_deploy.sh` 在步骤 3 前自动执行并打印；按建议跳过：`SKIP_STEPS="5 6 7 8 9 10 16" bash auto_sync_deploy.sh` 或 `PREFLIGHT_AUTO=1 bash auto_sync_deploy.sh`（保守：仅跳过纯 Wind 日频 5–10 + 资讯 16，`build_lists`/校验/部署一律保留）。目的：假期/休市日不空跑全量（如国庆 A股多日休市，多数日频域无新点，可省去一半步骤）。以上命令均在 **Git Bash** 里执行，项目根 `D:\CloudDrive\Codes\trae\dividend-guide-website`。

> **博客文章（2026-11-11 起纳入流水线，编号外·仅日更）**：`export_curation.py --blog` 读 `blog/mp-bullettrain/博客文章标注表*.xlsx` → 刷新 `data/curation/blog_articles.json` + `blog_annotations.json`，再由 `sync_blog.py` 生成 `data/blogData.json`。纯本地读写、0 次 Wind，排在步骤 16（食息资讯）之后、机会值之前；失败只告警、保留旧数据。此前为纯手工，导致站点博客列表长期滞后（10-17 之后的新文未上线）。

## 更新频次总表（数据 → 来源 → 脚本 → 频次）

> 「要更新什么、多久一次、由谁触发」一表看全。步骤号对应上节「标准流程」；「每次」= 每次执行流水线都刷新（至少覆盖最新交易日）。

| 更新对象（文件 · 字段）| 数据来源 | 更新脚本 | 频次 | 触发 / 步骤 |
|---|---|---|---|---|
| indexData · divHistory | Wind 指数股息率（日频）| sync_div_history | **每次**（增量补最新交易日；2026-10-07 起 `fix_laggard_indexes` 已并入本脚本、脚本已删除）| 步骤 5 |
| indexData · dailyChange / yrChange | Wind 涨跌幅 | sync_daily_change | **每次** | 步骤 6 |
| productQuotes · 产品行情快照（当日涨跌幅/今年以来回报）| Wind `fund_data.get_fund_price_indicators` | sync_product_quotes | **每次**（按日期【追加】，同日仅补空值、绝不覆盖旧值）| 「月月名单自动补入」之后（**编号外**步骤）|
| moneyFundData · 头部 7 日年化 | Wind 实时 | sync_money_fund | **每次** | 步骤 7 |
| yuebaoHistory | Wind 日频 | sync_yuebao_history | **每次**（动态 180 天）| 步骤 8 |
| assetHistory · 宏观序列（LPR/存款/国债/预定利率/存单/**10年期国债收益率**）| Wind EDB（储蓄国债=Wind 债券发行记录；**10年期国债=中央库 rates 导出 ∪ Wind 债券层活跃券收盘 YTM ∪ 本地 `inputs/opportunity/increments.csv`（RATES），按日期去重**，后者最新——EDB `S0059749` 本账号无权限，2026-11-15 起改用活跃 10 年期国债收盘价收益率，基差约 −1bp；**同业存单=931059.CSI 日收盘按 30 自然日滚动复利年化**，2026-10-17 起日频，原「月度年化」口径停用）| sync_asset_macro | **每次** | 步骤 9 |
| assetHistory · REITs 两类日频 | Wind 日频中位数 | sync_reits_daily | **每次**（增量；**2026-09-26 起覆盖 reitsData.json 全量**，分组由 projectType 推导）| 步骤 10 |
| cnEtfData / hkEtfData / etfData / fundData / moneyFundData / reitsData / assetData | **`data/curation/*.json` 清单 + 标注**（2026-10-06 excel-exit P2 起；原用户 Excel 快照已弃用）| build_lists（**只跑一次**，2026-10-07 阶段 3 由原「两次」合并）| **每周**（`data/curation/` 变更时才变化）| 重建（唯一一次，原第 11 步位置）；「出」由编号外 `sync_lifecycle.py` → `_retired.json` 负责 |
| cnEtfData · 新 ETF、indexData · 新指数 | Wind 自动发现 | sync_new_etf | **每周**（2026-10-07 起归周更；检索近 30 天）| 步骤 12 |
| reitsData · 新 REITs + 空字段补齐 | Wind 自动发现 / 补齐 | sync_new_reits | **每周**（2026-10-07 起归周更；全量检索已上市 REITs；并为字段为空的 REITs 补 分红次数·年化派息率·累计/年化派息额·收盘价，取不到留空不写 0；2026-09-26 起）| 步骤 13 |
| divDate（fund / etf / cnEtf）**＋ 月月名单剔除超期成员** | Wind 最近分红 | sync_fund_divdate | **每周**（2026-10-07 起归周更；全量重拉；顺带把最近分红早于「上一个月」的 etfData/fundData 成员移出，2026-10-06）| 步骤 14 |
| ETF 成立/上市/费率/规模/份额/持有人/分红次数、fundCount、N 前缀、**fundData 分红金额补空白**（B/C 属性·规模层）| Wind；**境内红利ETF 先读中央库**（见下方「说明」）| sync_wind_fields `all` | **每周**（2026-10-17 起由「每次」改周更，backlog B-4 / 跨站总规则 §三）| 步骤 15 |
| etfData·`price` / fundData·`nav` / `divYieldNum`（**A 行情层**）| Wind | sync_wind_fields `quotes` | **每次**（日更）| 步骤 15 之后（**编号外**·仅日更）|
| dailyData / dailyTagColors | `digest-db.json`（生成端）| sync_daily | **每次**（数据源每日更新）| 步骤 16 |
| blogData（子弹列车公众号文章列表）| `blog/mp-bullettrain/博客文章标注表*.xlsx`（用户维护）| export_curation `--blog` + sync_blog（0 次 Wind）| **每次**（2026-11-11 起纳入）| 步骤 16 之后（**编号外·仅日更**）|
| assetHistory · 重点50城租金率 | 中指研究院季度报告 | 用户手动给值 + sync_asset_macro **保留** | **季度**（4/7/10/12 月下旬）| B2（`runbooks/quarterly-rent-sop.md`）|
| 月月分红清单**新增**成员（etfData/fundData）| Wind 全市场检索`search_funds`（近 1 年分红次数 ≥ 11；A 类去重；限指数产品）| **sync_new_monthly** | **每周**（2026-10-07 起归周更）| 步骤 13 之后（**编号外**）|
| 港交所跟踪指数 / 租金率列表值 | 用户业务判断 | 手动 | **不定期** | B3 |
| 港交所 ETF 港股通资格（`hkEtfData.connect`）| 中央库 `hk-etf-list.json` 的 `hk_connect`（2026-11-02 起，本站不再维护）| build_lists | **每周**（随重建）| 步骤 11 |
| 月月分红清单**移出**已停止月月分红的成员 | 自动（最近分红 < 上月初）| sync_fund_divdate（步骤 14）| **每周**（随步骤 14 归周更）| 步骤 14 |

**说明**：
- **「每次」类**脚本均**增量 + 失败不破坏**（拉不到就保留旧值），可在任意时点安全重跑。
- **「每周」**现由入口自动判档在**周末**执行（周六/周日首次运行时，同一次运行含周更、只部署一次；同一个周末只跑一次周更）；清单/标注类只有在 `data/curation/` 变更时数值才变化。
- **「季度 / 不定期」**由用户在对应节点手动提供，脚本侧一律「保留现有值不覆盖」。
- **境内红利ETF 只取一遍（2026-10-17）**：跨站总规则 §六/§七——本表与资管棱镜「红利ETF列表及字段」是同一份数据，**周末谁先跑谁从 Wind 取数并写入中央库，后跑的站从中央库读**。`sync_wind_fields.py cn` 取数前先读中央库导出 `data_center/exports/dividend/dividend-etf.json`：若中央库 `fund_size_date` 比本地 `sizeDate` 新（说明资管棱镜本周已取过）→ 沿用中央库值并**跳过对应 Wind 调用**；否则本站自取（结果经快照同步回中央库）。中央库只缺个别代码（如新上市 ETF）→ 仅对这几只调 Wind。运行报告须写明本次是「读中央库（省 N 次 Wind）」还是「自己取」。
- **属性层改周更后，A 行情层单拆日更（2026-10-17 · backlog B-4）**：步骤 15 的 B/C 层字段（费率、成立日、上市日、持有人、分红次数、规模、fundCount 等）挂**周更**；其中 `etfData.price`（月月分红 ETF 最新收盘价）、`fundData.nav`（场外基金最新单位净值）、`divYieldNum` 属 **A 行情层**（跨站总规则 §三），仍须每天更新 → 单拆为 `sync_wind_fields.py quotes`，在步骤 15 之后作为**编号外·仅日更**步骤执行（十数次 Wind）。配套：`build_lists.py` 重建时对 `_WIND_ATTR_FIELDS` 里这些 Wind 字段「旧值非空则保留」，避免日更重建把周更写入的值冲回 curation 的 Excel 旧快照。

### 产品行情快照库 productQuotes（2026-10-05 确立·日期标签 + 只追加不覆盖）

**用户约定（原话）**：每次取特定日期的行情，下次更新**不要把之前的数据冲毁掉**——每次取完数据要**给数据打上日期标签**，数据库才能越来越丰富。

- **文件**：`data/productQuotes.json`（结构 `{schema, note, updatedAt, quotes:{ <code>: [ {date, dailyChange, yrChange, source}, ... ] }}`，每码按日期**升序**）。
- **两条铁律**：① **只追加不覆盖**——新交易日**追加**一条快照，历史快照永久保留；**同一天**再次写入时**只补空值（null→有值），绝不改写已有非空值**。② **产品绝不跨取跟踪指数**——产品回报已扣费且含分红，与指数口径不同；缺数据**从 Wind 补**，取不到写 `null`（前端显「—」，**不臆造、不借用挂钩指数**）。
- **来源**：Wind `fund_data.get_fund_price_indicators`（`indexes=最新交易日,涨跌幅,年初至今涨跌幅`）；12 只/批、失败重试 4 次 + 单只回退；日期须 8 位数字，**绝不写入畸形日期**。
- **独立于重建**：`productQuotes.json` **不在** `build_lists.py` 的整表重建清单内 → 每周重建产品列表**不会**冲掉行情快照（这也是把它做成独立文件、而非写回产品字段的原因）。
- **前端读取**：`/data/productQuotes.json` 运行时加载 → `productQuoteLatest`（各产品**最新日期**快照）；`embed_data.py` 额外内嵌 `productQuoteLatest` 作离线兜底。详情页「当日涨跌幅 / 今年以来回报」只读它。
- **脚本**：`sync_product_quotes.py`（`--dry-run` 只打印不写、`--codes a,b` 调试单批）；已挂到 `auto_sync_deploy.sh`（**「月月名单自动补入」之后**、**编号外**、失败不阻断）。⚠️ 位置 **2026-10-06 由「步骤 12 后」后移**至此 —— 使当轮「月月名单自动补入」的新产品**同轮即可取到行情快照**（否则新加产品要等下一周才有「当日涨跌幅/今年以来回报」）。

### 港股代码约定（站点 5 位 / Wind 4 位 · 2026-10-08）

- **站点存储 = 5 位 + `.HK`**（与中央库 `fund.product.sec_code` 对齐，如 `03070.HK`）。
- **调用 Wind = 4 位 + `.HK`**（`03070.HK` → `3070.HK`）：凡把站内 `hkEtfData` 的 `code` 拿去查 Wind 的地方，一律先经 **`lifecycle_common.hk_wind()`** 转换；Wind 返回码再按**数字归一**映射回站点码（4/5 位互通）。**写回站点数据时用 `hk_site()`** 转回 5 位。
- **涉及脚本**：`sync_wind_fields.update_hk_etf`（问句拼接 + 返回码比对）、`sync_product_quotes`（`windcode` 参数 + 返回码映射）；`sync_new_hk_etf` 的数据源来自中央库导出（**已是 4 位**），写入用 `hk_site()` 转 5 位。
- ⚠️ **中央库**在**入库**时已自动把 5 位港股代码转 4 位（Claude 侧处理）——本站无需改中央库。
- 运行报告新增「**港ETF 行情快照覆盖**」小节，供每次日更确认 14 只港ETF 是否都取到行情。

## 新 ETF / 新指数自动发现规则（2026-08-15 固化）

**这是"列表页变化"的官方机制——判断新产品不再依赖用户 Excel：**

1. **新 ETF 发现**：Wind `search_funds` 检索近 30 天成立的红利类 ETF（名称含 红利/高股息/股东回报/央企回报）→ 对照 cnEtfData.json → 新标的自动补入（含跟踪指数/管理人/费率/规模/成立/上市日）。
2. **新指数纳入**：新 ETF 的跟踪指数若在 indexData.json 匹配不到 → 该指数为新指数，自动补入指数浏览器（基础信息 + 2023 年以来股息率历史 divHistory）。
3. **联动**：build_lists.py 重建 cnEtfData 时保留 Wind 自动补充的标的（不删 curation 清单外条目）；auto_sync_deploy.sh 在第二次 build_lists（步骤 11）后挂载 sync_new_etf.py（步骤 12）。
4. 示例：159083 嘉实中证红利低波动100ETF（08-05 成立/08-13 上市）按此规则补入；其跟踪指数 930955.CSI 已在浏览器，不重复添加。

## 新 REITs 自动发现规则（2026-09-26 固化）

**REITs 列表补全的官方机制**（参照新 ETF 规则，脚本 `sync_new_reits.py`）：

1. **新 REITs 发现**：Wind `search_funds` 检索**全部已上市公募 REITs**（代码 508xxx.SH / 180xxx.SZ）→ 对照 `reitsData.json` → 新标的自动补入。核心字段（名称 / 资产类型 / 上市日 / 项目类型＝产权类·特许经营权类）取自 Wind **基金级档案** `get_fund_info`（须用「含项目类型列」的表，排除底层资产明细表）。
2. **留空不填 0**：新标的的明细字段（分红次数 totalDiv、年化派息率 annualDiv、累计/年化派息额、yield/yieldNum、volatility、prevClose…）本次取不到 → **数值型写 `null`、字符串型写 `''`（不写 0）**，待后续人工/其它脚本补齐。
3. **联动**：`build_lists.py` 重建 reitsData 时保留 Wind 自动补充的标的（不删 curation 清单外条目）；`auto_sync_deploy.sh` 在 sync_new_etf（步骤 12）后挂载 `sync_new_reits.py`（步骤 13）。
4. **代码范围**：沪市 `508xxx.SH`、深市 `18xxxx.SZ`（**含 `180xxx` / `181xxx`**，2026-09-26 用户放开，`ALLOWED_PREFIX = (('SH','508'), ('SZ','18'))`）。范围外的**其它**代码仍会被单独打印、**不自动纳入**（需人工确认后放开 `ALLOWED_PREFIX`）。
5. **先跑 --dry-run**：`py -3 sync_new_reits.py --dry-run` 只打印不写入，核对无误后再正式运行。
6. **日频覆盖 + 空字段补齐（2026-09-26）**：`sync_reits_daily.py` 的日频覆盖以 `reitsData.json` **全量**为准（分组由 `projectType` 推导，新标的从上市日做基线拉取、之后增量）；`sync_new_reits.py` 会对**字段为空**的 REITs 用 Wind 补齐 累计分红次数 / 年化分红次数 / 单位累计分红 / 单位年化分红 / 年化派息率 / 前收盘价——**只补空值、绝不覆盖；取不到继续留空、不写 0**。`build_lists.py` 已加 reitsData 非 Excel 行保留（同 cnEtfData），避免 Excel 重建清掉自动发现标的。

## 月月分红名单「自动补入 + 自动移出」规则（2026-10-06 固化）

**这是「月月分红」两个板块（ETF 月月分红 `etfData` / 指数基金月月分红 `fundData`）成员进出的官方机制**（脚本 `sync_new_monthly.py` + `sync_fund_divdate.prune_stale_monthly`；用户 2026-10-06 确认）：

1. **进入（自动补入）** —— 用户口径 **「≥11 次 / 全市场口径 / 直接自动加」**：
   - **范围**：Wind `search_funds` **全市场**检索（不预设「红利主题」白名单）。
   - **阈值**：Wind「近 1 年分红次数」**≥ 11 次**。
   - **份额去重**：同一产品的多个份额类别（A/C/E/I/Y）**只保留 A 类**（无 A 类则保留检出的一个）。
   - **限指数产品**：仅纳入 ETF（Wind 代码 .SH/.SZ）与指数基金（Wind 返回「跟踪指数代码」）；主动管理产品（超短债、量化选股等无跟踪指数者）**不纳入** —— 名单两板块固有语义为「ETF / 指数基金 月月分红」。
   - **最近分红 ≤ 45 天（2026-12-05 用户要求）**：补入前查一次「最近分红情况」，最近一次分红早于 45 天视为已停发、不纳入（防止「近 1 年次数达标但已停发」的产品反复进出，known-issues #52）；查不到日期不拦截，交给步骤 14 按 `divDate` 判定。
   - **近 12 个月分红次数复核（2026-12-12）**：检索口径「近 1 年分红次数」与出榜口径「近 12 个月分红次数」可能差 1（520810.OF 检索 11 次、站点 10 次，刚移出又被补回）。补入前逐只用 `get_fund_financials` 问「近12个月分红次数」，< 11 次不纳入；查不到不拦截。两种停用原因（停止月月分红 / 近12个月分红不足11次）均可由 `sync_new_monthly` 自动恢复。
   - **写入**：ETF → `etfData.json`；场外 → `fundData.json`；`code` 一律 `base + '.OF'`。仅写身份/结构字段，数值与跟踪指数规范名由步骤 15 `sync_wind_fields` 补齐，`divDate` 由步骤 14 刷新。
   - **无人工确认**（用户 2026-10-06：「直接自动加吧，不要人工确认了」）；`py -3 sync_new_monthly.py --dry-run` 可先只读核对。
   - **首轮落地（2026-10-06）**：补入 `021583.OF 中欧中证港股通央企红利指数A`、`022325.OF 长城中证港股通高股息投资指数A`、`021375.OF 中欧中证红利低波动100指数A`（fundData 25 → 28）；同轮排除 `012773.OF 嘉实超短债A`、`021814.OF 华泰柏瑞红利量化选股A`（非指数产品）。
2. **调出（自动移出）**：`sync_fund_divdate.prune_stale_monthly`（步骤 14；2026-10-08 起亦在**编号外·仅日更**步骤 `--monthly-empty` 里跑），两条判据任一命中即移出 etfData/fundData，并**同时写入停用名单 `data/curation/_retired.json`**（原因「停止月月分红」或「近12个月分红不足11次」、附 `lastDivDate`）：
   - **最近一次分红早于「上一个月」**（如 2026-10 运行要求 ≥ 2026-09-01）；`divDate` 为空者不动（防误删）。
   - **近 12 个月分红次数（`annualDiv`）< 11 次**（2026-12-05 用户要求；`annualDiv` 为 0/缺失的新补入行不动，等步骤 15 刷新后再判）。
   - **作用域（2026-12-05）**：停用名单按 `lists` 判定 —— 只在月月名单停用的 code（如 520810.OF 同时属红利ETF栏目）**不会**从 `cnEtfData` 等栏目连带剔除（`lifecycle_common.retired_applies()`，`build_lists` 与 `check_data` 7d 共用）。
   - `build_lists` 在**所有**表外行护栏之后按 code 统一剔除，**重建不再带回**。**恢复**：`sync_new_monthly` 发现其重新满足「近 1 年分红 ≥ 11 次 + 最近分红 ≤ 45 天」时，自动从停用名单移除并恢复入列。
   - 两个月月名单中 **`divDate` 为空的成员**会在运行报告「清单变动」小节列出；**日更**时对它们各补查一次最近分红日期（`sync_fund_divdate --monthly-empty`，计入日更 Wind 额度）。
3. **防回退**：`build_lists.py` 重建 etfData/fundData 时**保留 curation 清单外的行**（新增表外行护栏，2026-10-06）—— 否则每周整表重建会冲掉自动补入成员；`check_data.py` 第 7b（无超期成员）/ 7c（行结构完整）为部署硬门槛。
4. **顺序不可调**：`sync_new_monthly` 必须在**重建（`build_lists`，唯一一次；原第 11 步位置）之后**（产物是表外行，靠护栏保留）、step 14 之前（同轮紧接刷 divDate 并做连续性剔除）。
5. **金额字段补空白（2026-10-06）**：自动补入的场外基金**不在 curation 清单内**，其 `annualDivAmt`/`monthlyDivAmt`/`divTotalAmt` 由步骤 15 `sync_wind_fields` **仅在为空/0 时**用 Wind「最新单位年度分红」「最新年度分红总额（亿元）」补齐（**清单行已有值 → 不动**）；口径 `monthlyDivAmt = 年度单位分红 ÷ 年度分红次数(annualDiv)`。此前缺失表现为「有最近分红日、但月均分红 = 0」。

## 数据更新机制

### 增量优先（2026-08-04 确立）
1. **增量优先**：已有数据只补"最后日期之后"的新段，旧数据保留，绝不重复全量（sync_div_history 增量、asset_macro 只刷新最新、yuebao 只补新段）。
2. **强制全量例外**：数据源口径变更/结构升级/数据损坏才允许 `SX_FULL_REFRESH=1` 全量重拉，执行前说明理由。
3. **已有数据不动**：前端已正常显示的字段，同步以"保留 + 补新"为默认。
4. **拉取前先读现有 JSON** 确定增量起点。
5. **失败不破坏**：拉取失败保留旧数据（不 pop）。

### 防回退机制（在线口径取代清单旧值）
- **divDate**：build_lists 之后必须重跑 `sync_fund_divdate.py all --force`。
- **余额宝 7 日年化**：build_asset_data 从 moneyFundData（含 yieldDate）覆盖；sync_money_fund 必须早于重建（build_lists）。
- **国债**：`BOND_OVERRIDE` 从 assetHistory（Wind 债券发行记录的储蓄国债票面利率）取最新，清单储蓄国债旧值不覆盖。
- **REITs 两类**：build_lists 特判从 assetHistory 最新日频中位数覆盖。
- **红利指数**：yield/date 从 divHistory 最新值覆盖（build_lists 跑两次的顺序约束）。
- 通用原则：任何"清单旧口径 vs 在线新口径"冲突字段，加 `XXX_OVERRIDE` 优先在线。

### 重建型写入的「保留白名单 + 表外行护栏」（2026-09-27 审计固化；2026-10-06 excel-exit P2 更新）
`build_lists.py` 对 8 个文件（`assetData/indexData/cnEtfData/hkEtfData/etfData/fundData/moneyFundData/reitsData`）是**整表重建**（从 `data/curation/` 清单 + 标注 builder 重新生成），因此任何「先前脚本/人工写入、但不属于 curation 清单」的内容都必须显式保留，否则每周被冲掉。既有护栏：

- **表外行（不在 curation 清单里的条目）**：`cnEtfData`（新 ETF）、`reitsData`（新 REITs）、`indexData`（新指数，2026-09-27 补；`trackOnly` 详情页补充指数，2026-10-06 补）、`hkEtfData`（人工补充的港股 ETF，如主动管理ETF `3555.HK`，2026-10-05 补）、`assetData`（手工补加资产，如「红利低波」，2026-10-06 补，见 `EXTRA_ASSETS`）、`etfData`/`fundData`（月月名单自动补入的成员，2026-10-06 补，见 `sync_new_monthly.py`）→ 重建后按 code 追加保留。
- **字段级**：
  - `indexData`：`divHistory`/`dailyChange`/`dailyDate`/`yrChange` + `MANUAL_FIELDS`（publisher/listedDate/weight/weightExtra/yield/yieldNum/components/market/currency/fullReturn）+ `AUTHORITATIVE_MANUAL`。
  - `moneyFundData`：**有 `yieldDate` 即整组保留 Wind 实时值**（`yield7d/yield7dNum/dailyWan/yieldDate`，2026-09-27 修复——此前只保日期、值被清单覆盖）。
    - `hkEtfData`：人工补充字段 `active`（主动管理ETF 标记）/`shares`/`sharesUnit` 旧值非空则保留（curation 清单无此列，2026-10-05）。
  - 规模类（cnEtf/hkEtf 的 `size`、etf/fund 的 `fundSize`、moneyFund 的 `size`）：旧文件 `sizeDate` 比 curation 清单快照新 → 保留 Wind 值与日期。
- **「重建 → 重放」顺序（不可调整）**：`etfData/fundData/cnEtfData/hkEtfData` 的 Wind 字段依赖 step 15 `sync_wind_fields`、`divDate` 依赖 step 14 `sync_fund_divdate`；`reitsData.shortName`（扩位简称）依赖 step 13 `sync_new_reits`——均在 step 11 的第二次 `build_lists` 之后。
- **手工修订通道（2026-09-27 用户约定；2026-10-06 excel-exit P1/P2 升级）**：手工修订**在对话里告知 AI**，由 AI 落到 `data/*.json` 并登记到 `manual-overrides.md` 台账，同时确保该项能扛住 rebuild（落到 `MANUAL_FIELDS` / `AUTHORITATIVE_MANUAL` / 专用护栏）。**不要直接改最终 JSON 了事**（非白名单字段会被下轮重建覆盖）。**「标注」类现统一来源 = `data/curation/*.json`**（指数详情页/加权附加条件/调整周期/调整生效日、港ETF详情页、港股红利税系数、每月千元投入、博客内容标签/相关指数）；**例外：港交所 ETF 的港股通资格（`connect`）自 2026-11-02 起唯一来源 = 中央库 `hk-etf-list.json` 的 `hk_connect`**（curation 的「是否互联互通ETF」列已停用，`build_lists.py` 不再读它）；P1 后 `build_lists.py`/`sync_blog.py` **只读 curation、不再读飞书表/标注 Excel**；**清单**亦于 P2 改读 curation（`build_lists.py` 已不读任何 xlsx）—— 至此彻底脱离 Excel（见 `excel-exit-plan.md`）。
- **新增 Wind 自动字段时的检查清单**：① 写入方在 step 11 之前还是之后？② 之前 → 必须在 `build_lists` 加保留护栏或在 step 11 之后重放；③ 之后 → 确认该文件不被后续步骤重建。

### 清单「出」机制 · 停用名单 `_retired.json`（2026-10-06 新增；2026-10-07 判据升级）
- **范围**：境内红利ETF / 港交所红利ETF / REITs / 月月分红ETF（etfData）/ 指数基金月月分红（fundData）/ 货币基金 六类清单。
- **① 清盘名单（中央数据库导出）＝ 境内红利ETF / 货币基金 / 月月分红ETF / 指数基金月月分红 的判据**：数据源 `../../data_center/exports/common/fund-liquidated.json`（全市场已清盘名单，用户在 data_center 点「更新数据库」生成；2026-10-07 21:01 已到位）。**按代码前 6 位比对**，命中 ⇒ 已清盘 ⇒ **立即移出**（reason=「已清盘（中央数据库）」、source=`central-db-liquidated`）。文件缺失 ⇒ 该项跳过并打印（绝不误判）。
- **② 港交所红利ETF 的判据 = 中央数据库「港交所上市 ETF」全量名单**（与「策略魔方」同源）：优先读 `../../data_center/exports/common/hk-etf-list.json`；缺失时**回退**本地冻结副本 `data/curation/_hk_etf_universe.json`（451 只，由**会话内 MCP** 从中央库 `fund.product` 导出）；再缺则退回抓 aastocks 港股 ETF 列表（`default.aspx`）。标的**不在**名单 ⇒ 退市/终止 ⇒ 停用。两路都失败则跳过，绝不误判。
同文件的 **`hk_connect` 也是 `hkEtfData.connect`（港股通/互联互通资格）的唯一来源**（2026-11-02 起由策略魔方港交所数据集统一维护，本站不再手工标注；已生效的 4 只新增 3031/3190/3466/3488 由中央库带出，3116 为不可）。
- **③ REITs 仍用 Wind「基金到期日」≤ 今天** ⇒ 已结束 ⇒ 移出。⚠️ **不可**按「非空即出」——公募 REITs 运作中也有**未来**的「到期日」（成立日 + 合约存续期，实测 `180101.SZ`=2071-06-07、`508000.SH`=2056-06-07），按「非空」判定会**误杀全部 REITs**。约 28 天节流（`SX_LIFECYCLE_DAYS`）。
- **安全阀**：清盘名单命中 ⇒ **立即**移出；其它判据（REITs 到期日已过、港股不在名单）需**连续两次运行都命中**才真正移出，第一次仅在运行报告「清单变动」标「待观察」（观察计数存仓库根 `.lifecycle_state.json`，不入库）。
- **实现**：编号外步骤 `sync_lifecycle.py`（置于**步骤 3 之后、流水线首个取数步骤之前**）；命中即写入 `data/curation/_retired.json`；`build_lists.py` 重建时**在全部「表外行护栏」之后**统一剔除该名单的 code（确保停用标的不会被重新并入）。**历史数据不删**，仅移出展示清单；**删条目即恢复**。
- **月月分红「停止」语义**：步骤 14 `sync_fund_divdate.prune_stale_monthly`（及编号外·仅日更的 `--monthly-empty`）判定停止月月分红者（最近分红早于上月，或近 12 个月分红 < 11 次），也写入本名单（reason=「停止月月分红」/「近12个月分红不足11次」、附 `lastDivDate`）；`sync_new_monthly` 发现其恢复满足「近 1 年分红 ≥ 11 次 + 最近分红 ≤ 45 天」时自动从名单删除并复列。停用**按 `lists` 作用域**生效（只在月月名单停用不影响其他栏目，`lifecycle_common.retired_applies()`）。
- **说明**：港交所 ETF 之所以不走 Wind，是因为 Wind 未返回其「到期日」（仅「存续期」）——故改用中央库 / aastocks 列表比对。

### 清单「进」机制 · 新上市红利港ETF 发现 `sync_new_hk_etf.py`（2026-10-06 新增）
- **范围**：港交所红利ETF 清单（`hkEtfData`）的「进」= 新上市的**红利类**港 ETF。
- **判据 = 中央数据库全量名单 + 关键词筛选**：数据源 = `data/curation/_hk_etf_universe.json` 的 **`dividend_funds`**（与「出」同一中央数据库文件）：从 451 只港交所上市 ETF 中按名称关键词「**红利 / 高息 / 高股息 / 股息率 / 股东回报 / 央企回报**」筛出、并**排除 REIT**（房托/房地产/REIT，属 reitsData 数据域）的红利类基金（含简称/全称/互联互通，含 -R/-U 多柜台）。
- **多柜台/多份额类别归并**：同一基金在中央库有多个柜台（港元主柜台 + `-R` 人民币 8xxxx + `-U` 美元 4xxxx/9xxx）或多份额类别（`A` 类等），脚本先**剥离全称中的「(上市类别)」后缀**再按 **ETF 全称归并**，每只基金只保留**主柜台（港元，代码最小）**一条，避免重复收录。
- **与现状对照**：归并后的主柜台 code 与 `hkEtfData.json` 现有成员 + `data/curation/_retired.json`（停用名单）对照 → 得「新标的」。
- **实现**：编号外步骤 `sync_new_hk_etf.py`（置于**步骤 12 之后**）。**流水线默认 `--add`**：拉 Wind 详情（跟踪指数/管理人/费率/成立日/规模）**自动补入** `hkEtfData.json`——与 cnEtfData 同机制，靠 `build_lists` 的**表外行护栏**在重建时保留；不带 `--add`（或 `--dry-run`）则仅报告、不改数据。⚠️ 自动补入的行可能缺 `trackCode`/`detailUrl`（Wind 对部分新港ETF 不返回跟踪指数代码，如已补入的 `3590.HK 华夏港高息`），须人工补。
- **刷新**：`dividend_funds` 由**会话内 MCP** 从中央库刷新（SQL 见 `_hk_etf_universe.json` 的 `note`）；随「出」的全量名单一起更新。

### 本地数据库与离线保障
1. `data/*.json` = 本地数据库（断源后继续可用）。
2. `backup_db.py`：每次同步后快照 + `offline-db-<日期>.json` 离线归档 + 保留 30 天 + `--check` 校验；恢复 = 快照拷回 data/。
3. `embed_data.py`：刷新 index.html 内嵌数组（9 个，indexData 内嵌去 divHistory），data/*.json 加载失败时兜底；替换前备份、替换后 node 语法验证失败回滚。
4. 脚本类文件用 `cat heredoc` 或先备份再重写（坚果云写保护）；JSON 写入临时文件 + os.replace。

### 用户上传区 data/user/（2026-10-06 excel-exit P3 后已清空）
- 原用户上传 Excel 放 `data/user/`、由 `find_snapshot` 取最新 —— **P2 起已无脚本读取**（`find_snapshot` 已删除）；**P3（2026-10-06）起 xlsx 已移入 `archive/excel-baseline-20261006/`（不入库），`data/user/` 随之清空**。
- 数值字段由 AI 用 Wind MCP 更新到最新；产品/指数**清单 + 标注**由 `data/curation/*.json` 提供（`sync_new_etf` 等 Wind 自动发现为补充）。
- （历史流程）放文件 → 检查字段映射 → 跑流水线 → 备份/embed/部署。

### 目录结构规范
运行必需留根目录（index.html/package.json/auto_sync_deploy.sh/**deploy_cloudflare.sh**/**preflight.py**/**market_calendar.json**/**functions/**（Pages Functions）/**\_redirects**/**\_headers**/api/studio/blog/data/sync_*.py/**opportunity_engine.py**/**build_lists.py**/backup_db.py/embed_data.py/extract_digests.js/**opportunity-page.js**）；数据 JSON 在 data/；**原用户 Excel 已归档 `archive/excel-baseline-*/`（不入库）**；备份产物进 backup/；历史演示进 archive/；勿删脚本间互相引用（archive/weekly-feed-2026-09/ 内的 extract_digests.js 被 sync_weekly.py 引用，属归档件；现行日报链路为 sync_daily.py）。
>
> **A股红利机会值（2026-10-08 并入主站）**：已由独立子页改为**内联进主站**——DOM 在 `index.html` 的 `#subOpportunity`，渲染/图表在 `opportunity-page.js`；路由 `#/index/opportunity`，旧地址 `/dividend-opportunity`、`/红利机会值/` 由 `_redirects` 302 到新路由。**数据**：`data/opportunity.json`（+ 历史 csv）由仓库根 `opportunity_engine.py` 生成，`index.html` 有内嵌兜底（`embed_data.py` 刷新）；**引擎输入** `inputs/opportunity/`（Wind 导出）**不入库、不部署**（根 `.gitignore` + `deploy_cloudflare.sh` 排除 `/inputs`）。算法与数字由引擎生成，**网页侧不改**；周更档已接入引擎（见 `auto_sync_deploy.sh`）。

### 部署（2026-10-03 起：Cloudflare Pages，取代 Vercel）

> 用户要求：项目改部署到 **Cloudflare Pages**，绑定自有域名 **divlab.net**；**不再同步到 Vercel**。

- **平台**：Cloudflare Pages（直传 Direct Upload，非 Git 集成——本仓库 git 与工作目录已脱节，仍沿用「本地同步 → 直传」模式）。
- **命令**：在 Git Bash 里执行 `bash deploy_cloudflare.sh`（`auto_sync_deploy.sh` 第 20 步已改为调用它；原 Vercel 直传逻辑已移除）。
- **凭据**（脚本开头校验，均放项目外，勿写入仓库；按优先级）：
  - 环境变量 `CLOUDFLARE_API_TOKEN` / `CLOUDFLARE_ACCOUNT_ID`（Windows 当前用这一方式，已设为用户级环境变量）
  - 文件 `~/.config/dividend-guide/cloudflare-token`（一行 API token；需权限 `Account → Cloudflare Pages → Edit`、`Zone → DNS → Edit`（divlab.net））
  - 文件 `~/.config/dividend-guide/cloudflare-account`（一行 Account ID）
  - 上述 `~/` 在 Windows Git Bash 下即 `C:\Users\<用户名>\.config\dividend-guide\`
- **Pages 特定文件**（替代原 `vercel.json`）：
  - `functions/api/studio/*.js`：4 个接口（auth/list/save/delete）由 Vercel Serverless (`module.exports=async(req,res)`) 改写为 Pages Functions (`export async function onRequest(context)`)；`save/delete` 的 `node:https`+`Buffer` 改为 `fetch`+UTF-8 安全 base64；`list` 由读文件系统改为经 `env.ASSETS` 读取静态 `blog/posts.json`。**需在 Pages 项目设置环境变量 `STUDIO_PASSWORD`、`GITHUB_PAT`。**
  - `_redirects`：`/studio` → `/studio/index.html`（hash 路由 SPA 无需兜底 rewrite）。
  - `_headers`：HTML 不缓存、`/blog/*` 与 `/data/*` 协商缓存（与 Vercel 版一致）。
- **域名**（2026-10-03 已绑定并上线）：Pages 项目 `dividend-guide` 新增自定义域 **`divlab.net`** 与 **`www.divlab.net`**；DNS 托管在同一 Cloudflare 账户，两条 **CNAME → `dividend-guide-5km.pages.dev`（proxied）**（根域走 CNAME 扁平化）。线上实测 `https://divlab.net/`（200）、`http → https`（301）、`https://www.divlab.net/`（200）。
- **收尾**：Cloudflare 上线验证通过后，**已删除 `vercel.json` / `.vercelignore`**（2026-10-03）；Vercel 侧项目 `dividend-guide`（`prj_ci9SSB1opXOx8912PjiqMauOiaQ8`）不再接收部署，可按需在 Vercel 面板归档/删除。
- **环境变量（2026-10-03 已配置）**：Pages 项目 `dividend-guide` 的 **Production 与 Preview** 均已设 `STUDIO_PASSWORD`（plain_text，值为后台登录口令）与 `GITHUB_PAT`（secret_text；为**细粒度 token**，仅授权 `vincewatson/dividend-guide` 一个仓库、权限 `Contents: Read and write` + `Metadata: Read-only`、无到期日）。配置后需**重新部署**一次才被 Functions 读取。线上实测：`POST /api/studio/auth`（正确口令）返回 `token`、（错误口令）`密码错误`；`/api/studio/list`（带 token）`{posts:[]}`、无 token `未授权`。⚠️ 口令/PAT 值不写入仓库，仅存于 Cloudflare Pages 环境变量与 `~/.config/dividend-guide/`（Windows：`C:\Users\<用户名>\.config\dividend-guide\`）。

### Wind 额度保护（2026-10-06 新增；2026-11-15 取消次数上限）

> **2026-11-15 用户确立：Wind 调整订阅策略，不再有「每天 2000 次」取数上限，本站同步取消 2000 / 1600 / 日更 800 / 周更 650 全部次数限制。** 保留下来的只有「计数 + 连续失败熔断 + 并发控制」；真正要防的是**调用频次**（多项目同时取数时容易被提示「短时间内异常调用次数过多」）。

> 背景：原 Wind 每日额度约 2000 次。2026-10-06 因**同日多轮整跑** `auto_sync_deploy.sh`（外加零散单项验证）把当日额度耗尽，故曾加两层防护；现按下述保留：

1. **调用级计数 —— `wind_guard_cli.mjs`（包装器）**
   - 全部 sync/fix 脚本的 `CLI` 指向本包装器；每次真实调用前向 `.wind_calls_<YYYY-MM-DD>` 追加一行计数。
   - **默认不再拦截**（`SX_WIND_DAILY_CAP` 默认 `0` = 不限）。若临时设了具体数字，当日计数 ≥ 该值 → 拒绝（退出码 3），脚本走「重试 / 保留旧值」安全降级。
   - argv / stdio / 退出码对调用方**完全透明**；真实 cli.mjs 路径可用 `SX_WIND_CLI_REAL` 覆盖（默认 `~/.agents/skills/wind-mcp-skill/scripts/cli.mjs`）。
2. **整跑级闸 —— `run_gate.py`（流水线开头调用）**
   - 记录 `.run_state.json`（`{date,count,lastStart}`）；当日整跑次数 ≥ `SX_MAX_FULL_RUNS`（默认 **1**）→ **拒绝启动**（退出码 3）。
   - 强制再跑：`SX_FORCE_RUN=1 bash auto_sync_deploy.sh`；上限可调 `SX_MAX_FULL_RUNS`。
   - 同时打印当日 Wind 用量（读 `.wind_calls_<date>`）。
3. **按档位计数 + 断点续跑 —— `wind_client.py`（2026-10-07 新增，重构阶段 1）**
   - **2026-11-15 起 `SX_WIND_BUDGET` 与 `SX_WIND_DAY_CAP` 默认均为 `0`（不限）**，只统计 `.wind_usage` 与 `by_mode`。如需临时限流，用环境变量给数字，达到后行为与原来一致（拒绝 + 记 pending）。
   - 某步骤因任何原因失败/被拒 → 记入 `.wind_pending.json`；`auto_sync_deploy.sh` 开头读取 pending，本次**无论档位都先跑**这些步骤（读后清空）。
   - 档位：**日更**（日常日频数据）/ **周更**（仅周级步骤：分红日期、生命周期、新 REITs/新 ETF/港 ETF、月月发现）；备份/校验/内嵌（17/18/19）两档都跑。
   - **入口自动判档（2026-10-07 · 按星期 · 北京时间）**：`auto_sync_deploy.sh` 默认按星期自动决定档位——**周一至周五只跑日更；周六/周日同一次运行先日更再周更、只部署一次**；**同一个周末只跑一次周更**（若本周六 0 点后已跑过周更，即 `.run_state.json:lastWeekly ≥ 本周六`，则周日再点只跑日更）；**兜底：距上次周更 > 13 天，不论周几都补跑周更**。手动覆盖：`--weekly` 强制只跑周更、`--daily` 强制只跑日更（手动优先于自动判档）。上次周更日期记于 `.run_state.json:lastWeekly`（初始 2026-10-07）；运行报告开头写明本次档位与原因。`preflight.py --weekly` 可预览周更计划。
4. **一次构建 + 合并写入 + 运行报告（2026-10-07 新增，重构阶段 3/4）**
   - `build_lists` **只跑一次**（置原第 11 步位置）：assetData 取当日最新 divHistory；其后 new_*/fund_divdate/wind_fields 再更新。重建**保留** divDate/size/divHistory/dailyChange/yrChange（旧不覆盖新）。
   - 取数步骤**合并写入**：`sync_daily_change`/`sync_money_fund` 加日期守卫（本次日期早于现有则不写）；序列类步骤只补缺口/追加。
   - `sync_div_history` **按市场补缺口**（目标日按指数所属市场日历）；`fix_laggard_indexes.py` 已删除（逻辑并入 div_history）。
   - **运行报告**：每次运行末尾 `make_run_report.py` 生成 **`logs/update-YYYYMMDD-HHMM.md`**（逐项「已更新/本次不跑(原因)/失败」+ Wind 次数 + 耗时）。

> 产物 `.wind_calls_*` / `.run_state.json` / `.wind_usage/` / `.wind_pending.json` / `.run_timings.jsonl` / `.run_report.jsonl` / `logs/` 均**不入库**（已加入 `.gitignore`）。经验：先做**轻量/单项验证**，确认无误后当日**只整跑一次**。
