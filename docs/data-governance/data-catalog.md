# 数据目录（data-governance）

> 来源：《网站更新与数据管理对照文档》（2026-08-22 拆分；原件归档为 `docs/_archived_网站更新与数据管理对照文档.md`）**流程篇**「数据矩阵」「数据文件清单」「数据来源明细」「数据源优先级」；「规范数据库（Wind Excel 快照）表头结构」「指数币种变体归并」「口径模糊 / 数据重复问题的标准处理范式」为 2026-09-20 新增。
---

> 本文档内容迁移自《网站更新与数据管理对照文档》（2026-08-22 docs 重组）。
> 当前唯一权威规范以 `reference/` 与 `data-governance/` 下的文件为准；`changelog/` 只是历史记录，不代表当前状态。

## 数据矩阵（文件 → 来源 → 脚本 → 保护）

| 数据文件 | 数据源 | 更新脚本 | 覆盖范围规则 | 写回保护 |
|----------|--------|----------|--------------|----------|
| indexData.json（divHistory）| Wind 指数股息率日频 | sync_div_history.py | 增量补到最新交易日（2023-01 起全量）；缺口由本脚本**日频查询 + 合并**补（2026-09-13 修订；2026-10-07 起 `fix_laggard_indexes` 已并入本脚本、脚本已删除）| **绝不删除**（跳过做占位 + 写回兜底）|
| indexData.json（dailyChange）| Wind 涨跌幅 | sync_daily_change.py | 每日最新交易日 | 仅更新两字段；**存小数**（-0.0204=-2.04%）|
| productQuotes.json（产品行情快照）| Wind `fund_data.get_fund_price_indicators` | **sync_product_quotes.py** | 各 ETF/基金【按日期追加】快照（当日涨跌幅 / 今年以来回报）；新交易日追加、同日仅补空值 | **只追加不覆盖**（历史永久保留）；**独立文件**，不受 build_lists 整表重建；缺数据写 `null`（前端「—」）；**绝不跨取跟踪指数**（2026-10-05）；位置=「月月名单自动补入」之后（2026-10-06 后移，使新补入产品同轮取到行情）|
| indexData.json（新指数）| Wind（自动发现）| sync_new_etf.py | 新 ETF 跟踪指数缺失时补入 | 自动纳入，含 divHistory |
| cnEtfData/hkEtf/etf/fundData | **`data/curation/*.json` 清单 + 标注**（2026-10-06 excel-exit P2 起，原 Excel 快照已弃用）| build_lists.py | 全量重建（按【列名】取值）| divHistory/dailyChange/divDate/yieldDate 保护；**cnEtf 保留 Wind 自动发现标的**；**hkEtf 保留表外标的 + `active`/`shares` 字段（2026-10-05，如主动管理ETF 3555.HK）**；**etf/fund 保留表外标的（月月名单自动补入，2026-10-06）** |
| cnEtfData（新 ETF）| Wind（自动发现）| sync_new_etf.py | 近 30 天成立红利类 ETF 自动补入 | 与 curation 重建合并去重 |
| reitsData.json（新 REITs）| Wind（自动发现）| sync_new_reits.py | 全部已上市公募 REITs（508xxx.SH / 180xxx.SZ）对照补入；明细字段本次取不到**留空不填 0**（数值 null / 字符串 ''）| 与 curation 重建合并去重（build_lists 保留 Wind 自动发现标的，2026-09-26 起）|
| etfData/fundData（月月名单**新增**成员）| Wind `search_funds` 全市场检索（近 1 年分红次数 ≥ 11；A 类去重；限指数产品）| **sync_new_monthly.py** | 每次自动补入（2026-10-06 起；编号外步骤，位于 step 13 后）| 与 curation 重建合并去重（build_lists 保留表外行，2026-10-06 起）|
| divDate | Wind 最近分红 | sync_fund_divdate.py | 全量重拉 | 无数据保留原值；**必须在 build_lists 之后**；措辞**多路兜底**（最近分红情况→最近分红发放日期→基金分红 分红发放日）|
| moneyFundData（yield7d/yieldDate）| Wind 实时 | sync_money_fund.py | 最新交易日 | 重建时保留 yieldDate；**必须早于重建（build_lists，唯一一次）** |
| yuebaoHistory.json | Wind 日频 | sync_yuebao_history.py | **动态：divHistory 最早日期向前 180 天** | 每段重试 3 次 + 写回前与现有文件**合并**兜底（2026-09-13 加固，防瞬时失败丢段）|
| assetHistory.json | Wind EDB + 中央库 rates 导出 + 中指季度报告 | sync_asset_macro.py + sync_reits_daily.py | 各序列全量；REITs 两类为**日频增量**；重点50城租金率为**中指季度时点序列**（用户/季度报告更新，asset_macro 保留现有值）；10年期国债收益率为**日频**（中央库 `rates` 优先）；中证同业存单AAA为**日频**（931059.CSI 日收盘 30 自然日滚动复利年化，2026-10-17 起，原月度年化序列未沿用）| safe_fetch：拉取空保留旧值；asset_macro 不覆盖 REITs 与重点50城租金率 |
| reitsDaily.json | Wind REITs 日频原始缓存（89 只逐只）| sync_reits_daily.py | **增量缓存**（每只续补新段 → 汇总两类中位数 → 写 assetHistory）| 纯缓存，可从 Wind 重建；断点续传落盘处 |
| dailyData.json | digest-db.json（坚果云同步，稳定机器接口）| sync_daily.py | 最新一期前置 | 独立 |
| dailyTagColors.json | digest-db.json → meta.tagColors | sync_daily.py | 10 标签浅底/深字配色，前端直接复用 | 独立 |
| blogData.json（博客 · 子弹列车文章目录）| **仓库内 curation JSON**（`data/curation/blog_articles.json` 文章清单 + `data/curation/blog_annotations.json` 内容标签/相关指数，按 url 合并）—— 用户维护的《博客文章标注表*.xlsx》（已合并文章清单+标注）**自 2026-10-10 起固定放在 `blog/mp-bullettrain/`**，`export_curation.py` 的 `export_blog()` 直接从该目录读（不再扫 `user_upload/`，用户要求固定此位置、不要移动）；2026-10-06 excel-exit P1 已冻结迁移 | **手动**（用户更新 Excel → `python3 -c "import export_curation as e; e.export_blog()"` → `sync_blog.py` → `embed_data.py`；`sync_blog.py` 只读 curation、**不依赖 Excel**）| 目标 = 公众号历史文章全量目录（当前 **290 篇**，含付费 **2** 篇；已标注内容标签 **118** 篇 / 相关指数 **88** 篇，其余留空待补；相关指数为 Wind 指数简称，前端按站点 `indexData` 匹配，命中者标蓝并可跳转其指数代码）| 独立（不参与自动流水线）|
| etfData/fundData/cnEtfData/hkEtf/indexData（Wind 化字段）| Wind get_fund_financials / get_index_fundamentals | **sync_wind_fields.py** | 步骤 15，在**重建（build_lists，唯一一次）**之后（不被覆盖）| **fundCount/yrChange/divDate/yield=指数股息率 均保护**；N 前缀摘除不恢复（fix_n_prefix + build_lists 保护）|

## 数据文件清单（data/）

| 文件 | 当前数量 | 生成脚本 | 主来源 | 更新方式 |
|------|---------|---------|--------|---------|
| indexData.json | 58 指数 | build_lists.py + sync_new_etf | ②+① 混合 | 流水线 |
| cnEtfData.json | 102 ETF | build_lists.py + sync_new_etf + sync_fund_divdate | ② Wind 快照（divDate/新 ETF 由 ③）| 流水线（2026-12-29：102 只 = 已上市 100 + 未上市 2（563130/563160）；总数提醒 2026-12-19 起按**已上市口径**统计，已上市 100 + 主动管理类 3 = 103，**已触发 >100 强提醒**）|
| hkEtfData.json | 13 | build_lists.py（表外行保留）| ① 用户表优先；人工补充（3555.HK 主动管理ETF，2026-10-05）| 流水线 |
| etfData.json | 15 | build_lists.py + sync_fund_divdate | ② Wind 快照 | 流水线 |
| fundData.json | 28 | build_lists.py + sync_new_monthly + sync_fund_divdate | ② Wind 快照 + 全市场自动补入（2026-10-06）| 流水线 |
| moneyFundData.json | 43（**站点仅用天弘余额宝**）| build_lists.py + sync_money_fund | ② Wind 快照 | 流水线。**说明（2026-10-06）**：清单为静态对比样本；`sync_money_fund` **只实时刷新 `000198.OF 天弘余额宝`**，`build_money_fund_data()` 重建时只对带 `yieldDate` 的行（=余额宝）保留 Wind 实时值，其余 42 行沿用冻结值；**前端不展示其余货基**（`getYuebaoRate()` 只取余额宝；无「货币基金列表」页）。 |
| reitsData.json | 89（新上市自动补入）| build_lists.py + sync_new_reits | ② Wind 快照（新 REITs 由 ③ 自动发现）| 流水线 |
| assetData.json | 18 | build_lists.py（+ `EXTRA_ASSETS` 手工补加）| ① 用户表（总表）+ 手工补加行（「红利低波」，2026-10-06；「10年期国债到期收益率」，2026-10-17）| 流水线 |
| （Wind 化字段）| — | **sync_wind_fields.py** | Wind get_fund_financials / get_index_fundamentals | 周流水线 步骤 15 |
| assetHistory.json | 13 序列 | sync_asset_macro.py + sync_reits_daily.py | ③ Wind MCP（REITs 日频独立脚本；重点50城租金率=中指季度报告；10年期国债收益率=中央库 rates 导出；同业存单=931059.CSI 日收盘近30日滚动年化）| 流水线 |
| reitsDaily.json | 89 只日频缓存 | sync_reits_daily.py | ③ Wind MCP | 流水线（缓存，可重建）|
| yuebaoHistory.json | 1090 条（截至 2026-12-31，2027-01-01） | sync_yuebao_history.py | ③ Wind MCP | 流水线 |
| productQuotes.json | 135 产品 / 135 条快照（逐日累积）| **sync_product_quotes.py** | ③ Wind MCP（`get_fund_price_indicators`）| 流水线（步骤 12 后·编号外；只追加不覆盖）|
| dailyData.json | 期数随 digest-db.json 累积 | sync_daily.py | digest-db.json | 流水线 |
| dailyTagColors.json | 10 标签 | sync_daily.py | digest-db.json → meta.tagColors | 流水线 |
| blogData.json | 290 篇 | sync_blog.py（手动）| 仓库内 `data/curation/blog_articles.json` + `blog_annotations.json`（源：用户固定维护的 `blog/mp-bullettrain/博客文章标注表*.xlsx`；excel-exit P1 后 sync_blog 不再依赖 Excel）| 手动（随补充而更新）|
| backup/ + index.html 内嵌 | — | backup_db.py / embed_data.py | 本地 | 同步后自动 |

## 数据来源明细（按数据域）

### 红利指数（indexData.json）
- ① 用户手动（受保护，不更新）：`publisher/listedDate/weight/weightExtra/components/market/currency/fullReturn/adjustCycle/adjustDate`。
- ③ Wind：`yield/yieldNum`（divHistory 最新值覆盖）、`divHistory`（日频，2023-01 起，只补不删）、`dailyChange/dailyDate`（独立脚本，存小数）。
- 新指数：sync_new_etf 自动补入（基础信息 + divHistory）。
- **详情页补充指数（`trackOnly: true`）**：**不进「红利指数浏览器」列表**（前端 `renderIndices` 用 `!x.trackOnly` 过滤；`check_data` 第 2 项亦跳过），仅供 ETF/基金**详情页图表**按 `trackCode` 取用（`findIndexForTrack` 按 code 精确命中 → 取其 `divHistory` 画「跟踪指数股息率」曲线）。其 `divHistory` 亦由 `sync_div_history`（遍历**全部** indexData 代码）每周自动维护，并由 `build_lists` 表外行护栏保留。
  - 既有 7 个：`930782.CSI`(500SNLV)、`930915.CSI`(港股通高股息CNY)、`399433.SZ`(国证交运)、`000510.SH`(中证A500)、`888888.FI`(富时A股自由现金流聚焦)、`932365.CSI`(中证现金流)、`932368.CSI`(800现金流)。
  - **2026-10-06 新增** `HSSSCHD.HI`（恒生沪深港(特选企业)高股息率，挂钩港交所 `3190.HK 富邦沪深港高股息`）——用户要求把港交所红利 ETF 的挂钩指数股息率数据补入、并展示在对应详情页（不入浏览器）。divHistory 504 点（2024-09-13 起）。

### A股红利ETF（cnEtfData.json）
- **只放被动指数型 ETF，主动管理类一律不放**（2026-11-30 用户确立）：判据 = 有跟踪指数（`trackCode` 非空）且简称不含「主动」。历史误入的 158905.OF（红利主动ETF工银）、158902.OF（红利智选主动ETF大成）、581070.OF（红利主动ETF平安）已写入 `curation/_retired.json` 移出；`sync_new_etf.py` 自动发现时同样跳过主动管理类。
- 基本信息（名称/管理人/费率/跟踪指数/上市日）：② Wind 快照「境内红利ETF」；**新 ETF 由 sync_new_etf 用 ③ Wind 自动补入**。
- `name`（ETF 简称）：**唯一口径 = Wind「基金扩位场内简称」**（快照列名即「ETF扩位场内简称」；新 ETF 由 `sync_new_etf.fetch_ext_short_names()` 取该字段覆盖 `search_funds` 的证券简称）——2026-09-20 用户要求，详见「规范数据库（Wind Excel 快照）表头结构」。
- `divDate`：③ Wind（sync_fund_divdate.py，**多措辞兜底**：`{code} 最近分红情况` → `{code} 最近分红发放日期` → `{code} 基金分红 分红发放日`，首个返回「基金红利发放日」者即用；2026-09-13 起「最近分红情况」为主），Wind 查不到留空 `—`。
- `divCount/size/shares/holders`：② 快照；空值 `—`。**`divCount` 由 `sync_wind_fields` 每周刷新为「近12个月分红次数」（2026-12-05 起；原为「2026年分红次数」，跨年 1 月会整体归零）**。

### 港交所红利ETF（hkEtfData.json）
- **代码约定（2026-10-08）**：站点存储 **5 位 + `.HK`**（与中央库 `sec_code` 对齐）；**调 Wind 用 4 位**（`03070.HK`→`3070.HK`，经 `lifecycle_common.hk_wind()`），写回用 `hk_site()` 转回 5 位。
- `connect/trackCode/trackName`：① 用户手动（修订 Wind 缺失；如 `03145.HK` 彭博、`03590.HK` 富时——`trackCode` 均留空）；`divDate` 港股 Wind 不支持，保留 Excel 值；其余 ② 快照。
- **管理规模来源（2026-10-08 口径确认）**：规模由 `sync_wind_fields.update_hk_etf` 写入本站 `data/hkEtfData.json` 的 `fundSize`（+ `sizeDate` 取数日期）；**中央库 data_center 今后直接读取本站 `hkEtfData.json` 的规模，站内不再通过 `submit_data` 推送港股 ETF 规模**（站内历史上也无该推送脚本）。

### 月月分红 ETF/场外基金（etfData/fundData.json）

**股息率口径（2026-08-16 用户确认）**：`yield/yieldNum` = **跟踪指数股息率**（trackCode → indexData.yieldNum 映射；trackCode 不在 57 指数时由 `_extend_yield_map` 从 Wind 查指数股息率兜底）；Wind「近12月分红收益率」（ETF 实际派息口径，≠指数股息率）另存 `divYieldNum` 备用，**禁止写入 yield**。
- 全部字段：② 快照「月月可分红ETF/月月可分红（场外）」。
- **`annualDiv`（页面「近12个月分红」）= Wind「近12个月分红次数」**（2026-12-05 用户要求）：原取「2026年分红次数」，按自然年统计、跨年 1 月会整体变小；改为滚动 12 个月后与「近 1 年分红次数 ≥ 11」的入榜阈值口径一致。ETF 与场外基金两张表同口径（列名在 Wind 不同问句里有 `近12个月分红次数` / `近12月分红次数` / `区间分红次数` 三种，`_ttm_div_count()` 依次匹配）。
- **名单成员（月月分红）**：**新增**成员**自动化**——全市场检索「近 1 年分红次数 ≥ 11」的指数产品（A 类去重），由 `sync_new_monthly.py` 自动补入（2026-10-06 起；2026-12-05 起另要求「最近分红 ≤ 45 天」，**2026-12-12 起再用「近 12 个月分红次数 ≥ 11」复核**，与出榜同口径；完整口径见 `update-mechanism.md`「月月分红名单『自动补入 + 自动移出』规则」）；**移出**已停止月月分红的成员**自动化**——步骤 14 `sync_fund_divdate.prune_stale_monthly`：最近一次分红早于「上一个月」，或**近 12 个月分红次数（`annualDiv`）< 11 次**（2026-12-05 起）即移出；停用按 `lists` 作用域生效（只在月月名单停用不影响红利ETF栏目，`lifecycle_common.retired_applies()`）；「停止月月分红」与「近12个月分红不足11次」两种停用原因都可由 `sync_new_monthly` 自动恢复。
  - 当前 etfData **15** 只 / fundData **30** 只（2026-12-19：`159119.OF 800现金流ETF招商` 近 1 年回到 11 次（最近分红 2026-12-17）→ 自动恢复，etfData 14→15；021961.OF 同轮被补入后，步骤 14 按「最近分红 2026-10-26 早于上一个月」再次移出，fundData 净保持 30）。2026-12-12：`520810.OF 港股通红利ETF易方达` 近 12 个月回到 **11 次**（12-16 将分红）→ 自动恢复；新增 `021707.OF 富国中证红利低波动ETF联接A`（11 次、跟踪 H30269.CSI）。演进：2026-12-05 按新出榜规则移出 159119/520810（各 10 次）、021388（10 次），etfData 15→13、fundData 30→29。
  - fundData 演变（早期）：2026-10-06 由 26 移出 `022097.OF 长城中证红利低波100ETF联接A`（最近分红 2026-07-28，8/9 月均无分红，已非月月）→ 25；同日再自动补入 `021583.OF 中欧中证港股通央企红利指数A`、`022325.OF 长城中证港股通高股息投资指数A`、`021375.OF 中欧中证红利低波动100指数A` → 28。
  - **金额字段（`annualDivAmt`/`monthlyDivAmt`/`divTotalAmt`）**：Excel 行取 Excel 快照；**自动补入行**（不在 Excel 内）由步骤 15 `sync_wind_fields` **补空白**（仅当为空/0 时用 Wind「最新单位年度分红」「最新年度分红总额（亿元）」；`monthlyDivAmt = 年度单位分红 ÷ 年度分红次数`，2026-10-06）。此前自动补入行的这些金额恒为 0（表现为「有最近分红日、但月均分红=0」）。
- `name`（ETF 简称）：**统一 = Wind「基金扩位场内简称」**（快照「月月可分红ETF」表头 2026-09-20 由「ETF简称」更名为「ETF扩位场内简称」；取值本就是扩位简称，实测 15/15 与 Wind 一致）。**场外基金表「月月可分红（场外）」无场内概念，`fundData.name` 仍是基金简称，不受此规则约束**。
- `divDate`：③ Wind（sync_fund_divdate，**多措辞兜底**，2026-09-13 起「最近分红情况」为主）。
- `taxRate`（港股红利税系数）：① 用户（名称智能识别 0.8/1.0）。

### 首页食息资产（assetData.json + assetHistory.json）
| 资产 | 列表快照来源 | 历史曲线来源 |
|------|-------------|-------------|
| 红利类（中证红利等 6 个；2026-10-06 增「红利低波」）| ② Wind（divHistory 最新覆盖；「红利低波」由 `EXTRA_ASSETS` 手工补加）| ③ Wind MCP |
| 5年期LPR | ① 用户（央行）| ③ Wind EDB |
| REITs 两类 | **③ Wind 日频中位数**（assetHistory 覆盖，Excel 不覆盖）| ③ Wind MCP（日频）|
| 重点50城租金率 | ① 用户（**中指研究院 50城租金房价比**，2026-08-15 确认权威；用户手动提供列表值）| ① 中指季度报告（**季度时点序列 2023Q1 起 14 点**，08-16 接入；每季度从中指云报告更新）；中原 6 城均值→备用 key「重点城市租金率(中原6城均值)」|
| 预定利率研究值 | ① 用户（保协）| ③ Wind EDB + 官方发布覆盖 |
| 3/5年期储蓄国债 | ② Wind（**储蓄国债票面利率**，Wind 债券发行记录周频采样）| ③ Wind bond_data |
| 10年期国债到期收益率 | ② 中央库 `rates`（本项目 opportunity 的 Wind 取数按日写回）+ assetHistory 最新覆盖 | ③ Wind EDB「中债国债到期收益率:10年」**本账号无权限**（2026-11-15 换新 Key 后仍无，中债全族受限）→ 改取 **`bond_data` 当前活跃 10 年期国债的「收盘价收益率」**（选剩余期限最接近 10 年的银行间券，与中债曲线基差 −0.8~−1.6bp；2008-07-01 起日频，经中央库 `exports/dividend/rates.json` 读取，叠加 `inputs/opportunity/increments.csv` 的 RATES 最新点，按日期去重）|
| 整存整取 1/3年期 | ① 用户（工行官网核对）| ③ Wind EDB |
| 中证同业存单AAA | ② Wind（assetHistory 最新覆盖，note=近30日年化收益率）| ③ Wind 指数日线 `931059.CSI`（**近30日滚动复利年化**，2026-10-17 起日频；原「月度年化」已停用）|
| 天弘余额宝 | ② Wind（快照）+ ③ 实时覆盖 | ④ iFind 日频（Wind 限流）|

> **红利组展示顺序（2026-10-06 用户要求）**：首页「主流资产食息率」中 `type=红利` 的行**默认按股息率从高到低排名** —— 由 `build_lists.py · build_asset_data()` 在重建末尾按 `yield` 降序重排红利组（按出现位置原地替换，各组位置与其它组内部顺序不变）。站点为**静态更新**，故须在**数据层**落地：每次更新数据后红利组自动保持降序（前端默认按 `assetData` 数组顺序渲染，用户点击表头排序可临时覆盖）。

### 货币基金 / REITs / 食息资讯（日报）
- 货币基金（moneyFundData）：② 快照「货币基金」+ sync_money_fund ③ 实时更新头部（含 yieldDate）。
- REITs（reitsData）：② 快照「REITs（产权类）/REITs（经营权类）」89 只。
- 食息资讯（dailyData）：**只读 `digest-db.json`**（坚果云同步目录内的稳定机器接口，schema 见同目录 `DATA-SCHEMA.md`）→ sync_daily.py 提取。
  - 产出 `dailyData.json`（= `db["digests"]` 按期倒序，item 含 `id/tags/time/source/text/url`）与
    `dailyTagColors.json`（= `db["meta"]["tagColors"]`，前端运行时覆盖内嵌兜底，实现「配色复用」）。
  - **不解析** `yield-guide-daily-digest.html`（它只是同一份数据的视图，结构随改版变动；不一致时以 JSON 为准）；
    **不执行** `yield-guide-daily-digest-skill.md` 的采集流程（那是 Windows 生成端的事，消费方只读）。
  - 原**周报**线路（`dividend-guide-weekly-digest.html` → sync_weekly.py → weeklyData.json）已于 2026-09-20 退役，
    完整实现归档在 `archive/weekly-feed-2026-09/`（可回滚，未删除）。

## 清单/标注来源（`data/curation/`）列结构与编辑约定（2026-10-06 excel-exit P2 后）

> **规范数据库（2026-10-06 excel-exit P2 后）**：清单 + 标注的单一事实来源 = **`data/curation/*.json`**（仓库内、git 版本化；结构与编辑约定见 `data/curation/README.md`）。原 Excel 快照（`data/user/食息指南*`）**已无脚本引用**；**P3（2026-10-06）起已归档 `archive/excel-baseline-20261006/`（不入库）**。
> `build_lists.py` 各 builder **按【列名】取值**（不再有 `pd.read_excel` / 列下标）→ 增删/移动列不再有「静默错位」风险（backlog **B-1 已关闭**）。
> ⚠️ 若改动 curation 的**列名**（`columns` 数组）或字段名，需同步改 `build_lists.py` 里对应的 `row.get('列名')`；仅改**行值**则无需动代码。

### ETF 简称的唯一口径

**站内所有 ETF 的简称（JSON `name` 字段）统一使用 Wind 的「基金扩位场内简称」。**
Wind 对同一只 ETF 提供三个简称，**只用第三个**：

| # | Wind 字段 | 说明 | 站点是否使用 |
|---|-----------|------|--------------|
| 1 | 基金简称 / 证券简称 | 如「嘉实中证红利低波动100ETF」 | ❌ 不用 |
| 2 | 场内简称 | 交易所短简称 | ❌ 不用 |
| 3 | **基金扩位场内简称** | 如「红利低波100ETF嘉实」 | ✅ **唯一口径** |

覆盖范围：`cnEtfData.json`（102 只）、`etfData.json`（15 只）。
**例外**：`hkEtfData.json`（港交所 ETF）——Wind 的「基金扩位场内简称」**对港股返回空字符串**（该字段仅 A 股适用），故保留 `name` = 场内简称（= 证券简称），表头沿用「ETF简称」。
**不受约束**：`fundData.json`（月月可分红场外，非 ETF）、`moneyFundData.json`（货币基金）仍为「基金简称」。

### 各工作表简称列表头

| 快照 | 工作表 | 列下标 | 简称列表头 | 取值口径 |
|------|--------|--------|-----------|----------|
| PRO 表 | 境内红利ETF | r[1] | **ETF扩位场内简称** | Wind 基金扩位场内简称 |
| 主表 | 月月可分红ETF | r[1] | **ETF扩位场内简称**（2026-09-20 由「ETF简称」更名） | Wind 基金扩位场内简称（取值原本就是） |
| PRO 表 | 港交所红利ETF | r[1] | ETF简称（例外保留） | 港交所场内简称（Wind 无扩位字段） |
| 主表 | 月月可分红（场外） | r[1] | 基金简称（不改） | 场外基金，无场内概念 |
| 主表 | 货币基金 | r[1] | 基金简称（不改） | 货币基金，非 ETF |
| PRO 表 | 境内红利指数 | r[1] | 指数名称 | 指数简称 |

### 「境内红利ETF」完整表头（19 列，顺序即脚本下标）

```
ETF代码 | ETF扩位场内简称 | 跟踪指数代码 | 跟踪指数名称 | 基金管理人 | 成立日期 | 上市日期 | 管理费率 |
最近分红日期 | 年度分红次数(2026) | 场内流通份额(亿份) | 持有人户数(2025,万) | ETF联接基金持有比例(2025) |
管理规模(最新,亿元) | 管理规模(2025,亿元) | 管理规模(2024,亿元) | 管理规模(2023,亿元) |
管理规模(2022,亿元) | 管理规模(2021,亿元)
```

### 防回退要点

- 修改 JSON 简称后，**必须同时更新 `data/curation/` 里对应行的简称**（清单/标注来源），否则下次重建（`build_lists.py`，唯一一次；2026-10-07 起由原第 4/11 步合并）会按 curation 旧值重建并回退。
- 新 ETF（`sync_new_etf.py` 自动发现）不走 curation 清单，其简称由 `fetch_ext_short_names()` 从 Wind 取「基金扩位场内简称」，已内置，无需人工干预。

## 关联子页面数据 · 红利机会值（A股）（2026-10-08 并入主站）

> 已由独立子页 `红利机会值/` **并入主站**：DOM 内联于 `index.html` 的 `#subOpportunity`，渲染/图表见 `opportunity-page.js`；路由 `#/index/opportunity`。**算法与数字由 `opportunity_engine.py` 生成，网页侧不改**。

| 文件 | 来源 | 生成脚本 | 频次 | 备注 |
|---|---|---|---|---|
| `data/opportunity.json` | **中央库 data_center**（`exports/dividend/`）+ Wind MCP 增量（`fetch_opportunity_inputs.py` → `inputs/opportunity/increments.csv`，并写回中央库）（2026-10-08 起，不再读手工导出）| `opportunity_engine.py`（仓库根）+ `opportunity_central.py` | 周更（已并入 `auto_sync_deploy.sh`）| 页面 fetch；另有 `index.html` 内嵌兜底（`embed_data.py` 刷新）|
| `data/opportunity_history_monthly.csv` | 同上 | 同上 | 同上 | 2018 年以来每月末机会值与四项机会分 |
| `inputs/opportunity/increments.csv` + `.cache/` | Wind MCP 增量缓存与写回中央库队列（不再有手工导出）| `fetch_opportunity_inputs.py`（增量） | 周更 | **不入库、不部署**（根 `.gitignore` + `deploy_cloudflare.sh` 已挡）|
| `data/curation/opportunity_observe.json` | 用户手工 | — | 手动 | 观察指标，不参与计算；入库 |

> 口径/方法见 `docs/data-governance/opportunity/方法说明.md`；分工见 `docs/data-governance/opportunity/README.md`；取数（若并入流水线）须走 `wind_client.py`。

## 数据源优先级

**优先使用万得（Wind）数据，不得已才取其他数据源。**

| 优先级 | 数据源 | 用途 |
|--------|--------|------|
| ① 首选 | Wind（快照 Excel + Wind MCP）| 所有基础数据、股息率历史、宏观资产、货币基金、指数/ETF/REITs 快照 |
| ② 备选 | iFind（EDB/基金端）| Wind 配额不足/超限时（国债中债收益率、余额宝日频历史）|
| ③ 权威 | 用户手动（对话告知 AI → 登记 `manual-overrides.md`；官方发布）| 指数公司、加权方式、发布日期、存款利率、LPR 等 |

**执行要求**：Wind 优先；Wind `QUOTA_ERROR` 才切 iFind 并记录"本次用 X 源替代"；已用其他源补的数据，Wind 配额可用时优先 Wind 重拉核对（`SX_FULL_REFRESH=1`）；用户表字段永远优先不被覆盖。

**已知替代（2026-08-05 确认）**：国债 3/5 年期 Wind EDB 无权限（S0059746）→ 保留 iFind；余额宝 Wind get_fund_kline 限流严重 → iFind 日频 1311 条保留；标普A股红利100 各源均无股息率 → 维持 `—`。

## 指数币种变体归并（2026-09-20）

**规则：同一指数的港币版 / 人民币版在站内只保留一条 —— 取「基准版」，不并列。**

用户原话（2026-09-20）：「关于港币版取数的问题，直接取人民币版就行了。这也是数据治理的一方面 …… 一旦出现了港币版，就不要再单独列出来，这样显得很傻。」

### 为什么要规范
Wind 对港股通 / 香港类指数通常**同时发布港币版与人民币版两条**，**代码不同、股息率数值完全相同**（2026-09-20 逐日比对一致）。不归并的话：同一指数在站内出现两条，且 ETF 的 `trackCode` 分裂到两个代码上 —— 表现就是同一页面里有的行显示「港股通高股息(HKD)」、有的显示「港股通高股息CNY」。

### 基准版判定（可核验，不靠猜）
1. Wind 全称里写**「人民币」**的那一版 = **变体**（折算派生版），另一版为基准版；
2. 若没有带「人民币」的版本，则带**「港币 / (港币)」**的那一版 = 变体。

### 已核验的变体对
| 变体版 | 基准版 | 站内处理（截至 2026-09-20）|
|---|---|---|
| `SPAHLVHP.SPI` 标普港股通低波红利指数(港币) | **`SPAHLVCP.SPI` 标普港股通低波红利指数** | ✅ **已启用归并** —— 6 只 ETF 全部指向基准版（含新收录的 `158039.OF`）|
| `930915.CSI` 港股通高股息CNY | `930914.CSI` 港股通高股息(HKD) | ⏸ **保持现状（用户 2026-09-20 确认，不迁移）** —— 站内 9 处用 930914、2 处用 930915 |
| `930840.CSI` 港股通高息精选CNY | `930839.CSI` 港股通高息精选 | ⏸ 保持现状（变体版未出现于站内）|
| `930793.CSI` HK银行(CNY) | `930792.CSI` HK银行(HKD) | ⏸ 保持现状（变体版未出现于站内）|

### 实现与防回退（单一事实来源）
| 位置 | 作用 |
|---|---|
| `index_variants.py` | **映射表 `VARIANT_TO_BASE` + `BASE_NAME` + `normalize()`**，全站唯一来源；改口径只改这里 |
| `build_lists.py` | 所有 builder 产出后**统一归并**（置于「按跟踪指数股息率校正」之前，保证取到的是基准版股息率）|
| `sync_new_etf.py` | 补入新 ETF 前**归并**跟踪指数，避免港币版进入数据 |
| `check_data.py` 第 17 项 | 硬校验：站内任何 `trackCode` 都不得是变体代码 |

**注意**：归并会改变展示名（去掉「(港币)」），而主题 / 市场筛选由 `trackName` 推导（`cnEtfThemeOf` / `cnEtfMarketOf`）；归并前后命中结果一致（2026-09-20 实测：`标普港股通低波红利指数` 仍归「红利低波」主题 +「港股」市场）。

### 已确认：其余变体对保持现状（2026-09-20）
用户 2026-09-20 明确：标普那一组已归并，**其余变体对保持现状、不做迁移**。以下仅作记录、不作处理：
- `930914.CSI`(HKD) / `930915.CSI`(CNY)：`cnEtfData` 7 只 + `etfData` 3 处 + `fundData` 2 处引用 `930914.CSI`；`513530.OF`（`cnEtfData`/`etfData`）与 `018387.OF`（`fundData`）引用 `930915.CSI`；`indexData` 只有 `930914.CSI`。属"同指数分裂两版"，但两版数值完全相同，**不影响线上数值**。
- `930840.CSI` / `930793.CSI`：站内均未出现变体版，无需处理。
- **映射表不含以上三组** —— `index_variants.py` 的 `VARIANT_TO_BASE` 只启用标普一组。
  将来若要统一，把对应键加进该映射表（一行）即可，`check_data.py` 第 17 项会自动覆盖新启用的变体代码。
  参考：按「基准版判定」规则，930914 那组的基准版应为 `930914.CSI`（把 2 处 930915 归并过去，改动最小）；若届时要求"一律人民币版"，则需迁移 `indexData` 代码 + 9 处引用 + 规范数据库 5 张表。

## 口径模糊 / 数据重复问题的标准处理范式（2026-09-20 确立）

> 起因：「指数币种变体归并」这一节处理得非常规范，用户要求把它**沉淀为通用原则**，今后遇到任何"同一对象出现两条、口径说不清、不知道听谁的"问题，一律照此执行，**不要每次重新讨论判断标准**。

**四步范式（缺一不可）**：

1. **可核验的判定规则**——用一条**可查证、不靠主观**的规则决定取舍，代替"看着办"。
   - 正例：币种变体取"Wind 全称里写『人民币』的那版为变体，否则带『港币/(港币)』的为变体"——规则可由任何人按同一份 Wind 数据独立复现。
   - 反例：❌「哪个看起来更准就留哪个」「我印象中应该是 A」——不可核验，不可继承。
2. **单一事实来源（Single Source of Truth）**——把规则与映射落到**一个文件、一处定义**，全站只引用它、不各自实现。
   - 正例：`index_variants.py` 的 `VARIANT_TO_BASE` / `normalize()`；改口径只改这里。
3. **自动化硬校验（防回退）**——在 `check_data.py` 加一项断言，把"规则"变成**部署硬门槛**，任何人手滑回退都会当场失败。
   - 正例：`check_data.py` 第 17 项「站内任何 `trackCode` 都不得是变体代码」。
4. **明确记录"故意不处理"的部分**——把**经确认后维持现状**的例外写进文档（连同理由与将来如何启用），避免后人误以为遗漏而反复"顺手修一刀"。
   - 正例：本节前述「已确认：其余变体对保持现状」——写明 930914/930915 等同指数分裂但数值相同、不影响线上，且注明"将来要统一，把键加进映射表一行即可"。

**沿用清单（已有实例）**：指数币种变体归并（`index_variants.py` + `check_data` 第 17 项）、ETF 简称唯一口径（`data-catalog`「规范数据库表头结构」+ `sync_new_etf.fetch_ext_short_names`）、每日资讯【】符号（生成端规范 + `sync_daily.strip_marks` + `check_data` 第 16 项）。

