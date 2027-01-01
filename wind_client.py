#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统一 Wind 调用客户端 —— 数据更新流程重构的唯一 Wind 入口

以 `docs/data-governance/update-redesign.md` 为准。

阶段 0（2026-10-06）：只计数（`.wind_usage/YYYY-MM-DD.json`，按日 + 步骤）。
阶段 1（2026-10-07）：加每日预算 + 额度用尽优雅停止 + pending 续补。

预算（按「运行档位」的当日调用数；**0 = 不限**，2026-11-15 起默认不限）：
    - 日更（SX_WIND_MODE=daily，默认）：SX_WIND_BUDGET 默认 0
    - 周更（SX_WIND_MODE=weekly）      ：SX_WIND_BUDGET 默认 0
    - 当天合计上限 SX_WIND_DAY_CAP（默认 0 = 不限）
    2026-11-15：Wind 取消每日取数次数上限，本站同步取消 2000 / 1600 / 日更 800 / 周更 650 的次数限制，
    只保留「计数 + 连续失败熔断 + 单步并发」来应对服务端的频次限制（短时间调用过多会被限流）。
    如需临时设限，用环境变量给具体数字，达到上限时的行为与原来一致：
    当日该档位的调用数达到预算 → **拒绝**后续调用（返回 rc=3 的合成结果），
    并把当前步骤记入 `.wind_pending.json`；调用方视 rc≠0 为失败 → 走既有「重试/保留旧值」逻辑，
    安全降级、绝不误改数据（额度不足不失败）。下次运行先补 pending（见 auto_sync_deploy.sh）。

用法（各脚本）：
    import wind_client
    cp = wind_client.run(['node', wind_client.CLI, 'call', server, tool, q], ...)  # 与 subprocess.run 同形

计数：`.wind_usage/YYYY-MM-DD.json` -> {"date","total","by_step":{...},"by_mode":{...}}
步骤名：环境变量 `SX_WIND_STEP`（run_py 注入，与 `.run_timings.jsonl` 的 label 对齐）。

自测：`python3 wind_client.py`（用量/预算报表）；`--pending`（打印待补步骤）；`--clear-pending`。
探活：`python3 wind_client.py --probe`（1 次真实取数并检查返回内容；2026-10-25 起，不再只看返回码）。

熔断（2026-11-15 中央复盘落地；此前只写在文档里、代码未实现）：
    - 收到 Wind「短时间内异常调用次数过多」→ **立即熔断**；连续 SX_WIND_BREAK_N 次（默认 8）调用失败
      （返回码 ≠ 0 或返回体 ok=false）→ 熔断。成功一次即清零。SX_WIND_BREAK_N=0 关闭。
    - 熔断状态写 `.wind_breaker.json`，冷却 SX_WIND_BREAK_COOLDOWN 秒（默认 900）内**跨步骤生效**：
      之后任何 `run()` 都不再发起真实调用，记入 pending 后抛 `WindBreakerOpen`。
    - `WindBreakerOpen` 继承 BaseException（不是 Exception），各脚本的 `except Exception: sleep; retry`
      拦不住它 ⇒ 当前步骤立即失败退出、不写半截数据；流水线按既有「失败保留旧值、下次补 pending」处理。
      （11-08 产品行情空转 50 分钟 / 1129 次、11-11 指数股息率 261 次空跑，都是重试风暴。）
    - 手动解除：`python3 wind_client.py --clear-breaker`。
"""
import datetime
import json
import os
import subprocess
import sys
import threading
import time

BASE = os.path.dirname(os.path.abspath(__file__))
USAGE_DIR = os.path.join(BASE, ".wind_usage")
PENDING_PATH = os.path.join(BASE, ".wind_pending.json")
# 真实 CLI 经「额度守卫」包装器（只计数；每日硬上限默认取消，见 wind_guard_cli.mjs）
CLI = os.path.join(BASE, "wind_guard_cli.mjs")

# 运行档位：daily（默认）/ weekly
_MODE_RAW = (os.environ.get("SX_WIND_MODE") or "daily").strip().lower()
MODE = "weekly" if _MODE_RAW.startswith("w") else "daily"
# 0 = 不限（2026-11-15 起默认不限：Wind 取消每日取数次数上限，改为按频次限流）
_DEFAULT_BUDGET = {"daily": 0, "weekly": 0}
BUDGET = int(os.environ.get("SX_WIND_BUDGET", str(_DEFAULT_BUDGET[MODE])))
# 全局每日上限（守卫层）与「当天合计」上限：0 = 不限
CAP = int(os.environ.get("SX_WIND_DAILY_CAP", "0"))
DAY_CAP = int(os.environ.get("SX_WIND_DAY_CAP", "0"))
# 熔断（见文件头）
BREAKER_PATH = os.path.join(BASE, ".wind_breaker.json")
BREAK_N = int(os.environ.get("SX_WIND_BREAK_N", "8"))
BREAK_COOLDOWN = int(os.environ.get("SX_WIND_BREAK_COOLDOWN", "900"))
THROTTLE_MARKS = ("异常调用次数过多", "请求暂时受限")

_LOCK = threading.Lock()
_FAIL_STREAK = [0]


class WindBreakerOpen(BaseException):
    """熔断中：不再发起 Wind 调用。继承 BaseException，避免被脚本的 `except Exception` 重试循环吞掉。"""


def _today():
    return datetime.date.today().isoformat()


def _step():
    """当前步骤名：优先 SX_WIND_STEP（流水线 run_py 注入），否则用脚本文件名。"""
    return os.environ.get("SX_WIND_STEP") or os.path.basename(sys.argv[0] or "unknown")


def _path(day):
    return os.path.join(USAGE_DIR, "%s.json" % day)


def load(day=None):
    """读取某日用量（默认今天）；无文件返回空结构。"""
    day = day or _today()
    try:
        with open(_path(day), encoding="utf-8") as f:
            obj = json.load(f)
        obj.setdefault("by_mode", {})
        return obj
    except Exception:
        return {"date": day, "total": 0, "by_step": {}, "by_mode": {}}


def _save(obj):
    try:
        os.makedirs(USAGE_DIR, exist_ok=True)
        with open(_path(obj["date"]), "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=1)
    except Exception:
        pass  # 计数失败绝不阻断取数


def record(n=1, sec=0.0, step=None):
    """记 n 次调用、耗时 sec 秒到当日用量。线程安全（并发脚本安全）。"""
    step = step or _step()
    with _LOCK:
        obj = load()
        obj["total"] = int(obj.get("total", 0)) + n
        bs = obj.setdefault("by_step", {})
        e = bs.setdefault(step, {"n": 0, "sec": 0.0})
        e["n"] = int(e.get("n", 0)) + n
        e["sec"] = round(float(e.get("sec", 0.0)) + float(sec), 1)
        bm = obj.setdefault("by_mode", {})
        bm[MODE] = int(bm.get(MODE, 0)) + n
        _save(obj)


def _log_call(step, sec, rc, throttled):
    """逐次调用留痕（2026-11-21）：`.wind_usage/calls-<日期>.jsonl`，每行 {t, step, sec, rc, throttle}。
    仅用于分析「短时间内异常调用次数过多」的触发条件（同一时间窗内的调用密度）；失败不影响取数。"""
    try:
        os.makedirs(USAGE_DIR, exist_ok=True)
        rec = {"t": round(time.time(), 3), "step": step, "sec": round(float(sec), 2),
               "rc": rc, "throttle": bool(throttled)}
        with open(os.path.join(USAGE_DIR, "calls-%s.jsonl" % _today()), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


def used_today():
    """当日总调用数（跨档位）。"""
    return int(load().get("total", 0))


def used_mode():
    """当日「本档位」调用数（预算基准）。"""
    return int(load().get("by_mode", {}).get(MODE, 0))


def remaining():
    """剩余可用次数；返回 -1 表示本档位不限次数（2026-11-15 起默认）。"""
    if BUDGET <= 0:
        return -1
    return max(0, BUDGET - used_mode())


# ---------------------------------------------------------------------------
# pending（额度不足待补）
# ---------------------------------------------------------------------------
def _load_pending_file():
    try:
        with open(PENDING_PATH, encoding="utf-8") as f:
            obj = json.load(f)
    except Exception:
        obj = {}
    obj.setdefault("steps", [])
    return obj


def _save_pending(obj):
    try:
        with open(PENDING_PATH, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


def add_pending(step=None):
    step = step or _step()
    with _LOCK:
        obj = _load_pending_file()
        if step not in obj["steps"]:
            obj["steps"].append(step)
        obj["updated"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        obj["mode"] = MODE
        _save_pending(obj)


def load_pending():
    return _load_pending_file().get("steps", [])


def clear_pending():
    _save_pending({"steps": [], "updated": datetime.datetime.now().strftime("%Y-%m-%d %H:%M")})


# ---------------------------------------------------------------------------
# 调用
# ---------------------------------------------------------------------------
def _refused(cmd, kwargs):
    """预算用尽时的合成结果（rc=3），stdout/stderr 类型与 kwargs 的 text 设置一致。"""
    msg = ("[wind_client] %s 档位今日调用 %d/%s、当日合计 %d/%s → 已达上限，拒绝本次调用并记入 pending。"
           % (MODE, used_mode(), BUDGET if BUDGET > 0 else "不限",
              used_today(), DAY_CAP if DAY_CAP > 0 else "不限"))
    text = bool(kwargs.get("text") or kwargs.get("encoding") or kwargs.get("universal_newlines"))
    return subprocess.CompletedProcess(cmd, 3,
                                       "" if text else b"",
                                       (msg + "\n") if text else (msg + "\n").encode("utf-8"))


def breaker_state():
    """熔断状态：未熔断返回 None；熔断中返回 {"until","reason","at"}（过期自动视为未熔断）。"""
    try:
        with open(BREAKER_PATH, encoding="utf-8-sig") as f:
            st = json.load(f)
        return st if float(st.get("until", 0)) > time.time() else None
    except Exception:
        return None


def clear_breaker():
    try:
        os.remove(BREAKER_PATH)
    except FileNotFoundError:
        pass
    _FAIL_STREAK[0] = 0


def _trip(reason):
    st = {"until": time.time() + BREAK_COOLDOWN, "reason": reason,
          "at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "step": _step()}
    try:
        with open(BREAKER_PATH, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False)
    except Exception:
        pass
    sys.stderr.write("[wind_client] ⛔ 熔断：%s —— %d 分钟内本流水线不再调用 Wind，当前步骤记入 pending、保留旧值"
                     "（手动解除：python3 wind_client.py --clear-breaker）\n" % (reason, BREAK_COOLDOWN // 60))


def _is_throttled(cp):
    """返回体/错误里是否出现限流文案。"""
    out = cp.stdout if isinstance(cp.stdout, str) else (cp.stdout or b"").decode("utf-8", "ignore")
    err = cp.stderr if isinstance(cp.stderr, str) else (cp.stderr or b"").decode("utf-8", "ignore")
    blob = (out or "") + (err or "")
    return any(m in blob for m in THROTTLE_MARKS)


def _check_result(cp):
    """按返回判定成功/失败并维护熔断计数。"""
    out = cp.stdout if isinstance(cp.stdout, str) else (cp.stdout or b"").decode("utf-8", "ignore")
    if _is_throttled(cp):
        _trip("Wind 返回「短时间内异常调用次数过多」（服务端限流）")
        return
    failed = cp.returncode != 0 or '"ok": false' in out[:300] or '"ok":false' in out[:300]
    with _LOCK:
        _FAIL_STREAK[0] = _FAIL_STREAK[0] + 1 if failed else 0
        n = _FAIL_STREAK[0]
    if failed and BREAK_N > 0 and n >= BREAK_N:
        _trip("连续 %d 次调用失败" % n)


# ---------------------------------------------------------------------------
# wind-mcp-skill 4.0.0 兼容适配层（2026-12-19）
# ---------------------------------------------------------------------------
# 4.0.0 起 CLI 改为两步 search → call <toolName>，不再接受旧式 `call <server_type> <tool>`
# （首参是 server_type 时直接报 LEGACY_USAGE）。各脚本沿用旧调用形态，这里在 run() 里统一翻译：
#   - index_data 的 4 个 JSON 表格工具仍存在且参数兼容 → 去掉 server 参数直接调；
#   - fund_data / bond_data 的自然语言问法工具（旧名已下线）→ 统一走 general_query_data（回包同构）；
#   - economic_data.query_economic_indicator_data → economic_query_indicator_series（beginDate→startDate）；
#   - fund_data.get_fund_price_indicators（行情快照）→ general_query_data 问句，并把结果归一成旧扁平表。
# 新 CLI 的 stdout 是工具原文（不再包 {"content":[{"text":…}]} 信封）→ 成功后重新包成旧信封，
# 让所有脚本的解析代码保持不变。
LEGACY_SERVERS = ("index_data", "fund_data", "bond_data", "economic_data")
_LEGACY_INDEX_TOOLS = ("get_index_fundamentals", "get_index_basicinfo",
                       "get_index_kline", "get_index_price_indicators")
_LEGACY_NL_FUND_TOOLS = ("get_fund_financials", "get_fund_info", "get_fund_holders",
                         "get_fund_performance", "search_funds")
_LEGACY_NL_BOND_TOOLS = ("get_bond_basicinfo", "get_bond_market_data")


def _legacy_plan(cmd):
    """旧式调用 → (新命令行, 输出处理模式)。不匹配返回 (None, None)。
    模式：'wrap' 仅包旧信封；'flat' 先把 NL 表归一成旧扁平快照表再包信封。"""
    if not (isinstance(cmd, (list, tuple)) and len(cmd) == 6 and str(cmd[0]) == "node"
            and cmd[2] == "call" and cmd[3] in LEGACY_SERVERS):
        return None, None
    server, tool, raw = cmd[3], cmd[4], cmd[5]
    try:
        params = json.loads(raw) if isinstance(raw, str) else {}
    except Exception:
        return None, None
    if not isinstance(params, dict):
        return None, None
    if server == "index_data" and tool in _LEGACY_INDEX_TOOLS:
        raw_s = raw if isinstance(raw, str) else json.dumps(params, ensure_ascii=False)
        return ["node", cmd[1], "call", tool, raw_s], "wrap"
    if ((server == "fund_data" and tool in _LEGACY_NL_FUND_TOOLS)
            or (server == "bond_data" and tool in _LEGACY_NL_BOND_TOOLS)):
        q = params.get("question")
        if q is None:
            return None, None
        return ["node", cmd[1], "call", "general_query_data",
                json.dumps({"question": q}, ensure_ascii=False)], "wrap"
    if server == "economic_data" and tool == "query_economic_indicator_data":
        p2 = {"question": params.get("question")}
        if params.get("beginDate"):
            p2["startDate"] = params["beginDate"]
        if params.get("endDate"):
            p2["endDate"] = params["endDate"]
        return ["node", cmd[1], "call", "economic_query_indicator_series",
                json.dumps(p2, ensure_ascii=False)], "wrap"
    if server == "fund_data" and tool == "get_fund_price_indicators":
        code = str(params.get("windcode") or "").strip().replace(",", " ")
        idx = [t.strip() for t in str(params.get("indexes") or "").split(",") if t.strip()]
        if not code or not idx:
            return None, None
        if any("七日年化" in t for t in idx):
            # 货币基金：用「最新交易日是哪天」拿日期（2027-01-01：「最新净值日期」被 Wind 解析成
            #   「净值披露首日」=成立日 2013-05-29，货基 yieldDate 卡在旧日期）；列名/日期在 _flat_snapshot 归一
            toks = ["最新" + t for t in idx if t != "最新交易日"]
            q = "{} {} 最新交易日是哪天".format(code, " ".join(toks))
        else:
            # 产品行情快照（最新交易日/涨跌幅/年初至今涨跌幅）与 REITs 前收盘价
            q = "{} {}".format(code, " ".join(idx))
        return ["node", cmd[1], "call", "general_query_data",
                json.dumps({"question": q}, ensure_ascii=False)], "flat"
    return None, None


def _flat_snapshot(inner):
    """把 general_query_data 的 NL 表格（data.data[0]）归一成旧 get_fund_price_indicators 的扁平表，
    并把新列名/日期格式映射回旧脚本期望的口径：
      基金净值日期→最新交易日（YYYY-MM-DD → YYYYMMDD）、最新七日年化收益率→七日年化收益率、
      最新万份基金收益→万份基金收益、最新交易日涨跌幅→涨跌幅、日期→最新交易日。"""
    d = inner.get("data") if isinstance(inner, dict) else None
    tabs = d.get("data") if isinstance(d, dict) else None
    if isinstance(tabs, list) and tabs:
        t = tabs[0]
    elif isinstance(d, dict) and "columns" in d:
        t = d
    else:
        return inner
    cols = [c.get("name") if isinstance(c, dict) else str(c) for c in (t.get("columns") or [])]
    rows = [list(r) for r in (t.get("rows") or [])]
    ren = {"基金净值日期": "最新交易日", "最新七日年化收益率": "七日年化收益率",
           "最新万份基金收益": "万份基金收益", "最新交易日涨跌幅": "涨跌幅"}
    newcols = []
    for c in cols:
        if c in ren:
            newcols.append(ren[c])
        elif c == "日期" and "最新交易日" not in cols and "最新交易日" not in newcols:
            newcols.append("最新交易日")
        else:
            newcols.append(c)
    if "最新交易日" in newcols:
        di = newcols.index("最新交易日")
        for r in rows:
            if di < len(r) and r[di] is not None:
                s = str(r[di]).strip()[:10]
                if len(s) == 10 and s[4] == "-" and s[7] == "-":
                    r[di] = s.replace("-", "")
    return {"data": {"columns": [{"name": n} for n in newcols], "rows": rows}}


def _rewrap(cp, cmd, mode):
    """新 CLI 成功后把 stdout（工具原文）包回旧信封 {"content":[{"type":"text","text":…}]}。"""
    try:
        if getattr(cp, "returncode", 1) != 0:
            return cp
        out = cp.stdout
        is_text = isinstance(out, str)
        text = out if is_text else (out or b"").decode("utf-8", "ignore")
        if mode == "flat":
            try:
                inner = json.loads(text)
            except Exception:
                inner = None
            if isinstance(inner, dict) and inner.get("data") is not None:
                text = json.dumps(_flat_snapshot(inner), ensure_ascii=False)
        env = json.dumps({"content": [{"type": "text", "text": text}]}, ensure_ascii=False)
        new_out = env if is_text else env.encode("utf-8")
        return subprocess.CompletedProcess(cmd, cp.returncode, new_out, cp.stderr)
    except Exception:
        return cp


def run(cmd, **kwargs):
    """透传 `subprocess.run`，并把本次 Wind 调用计入当日用量。

    额度用尽（本档位当日调用 ≥ 预算，且预算 > 0）时 **不再发起真实调用**：记入 pending 并返回 rc=3 的
    合成 CompletedProcess，使调用方按既有「失败/保留旧值」路径安全降级。
    熔断中（见文件头）：记入 pending 后抛 `WindBreakerOpen`，当前步骤立即失败退出。
    旧式 `call <server> <tool>` 调用会自动翻译成 wind-mcp-skill 4.0.0 的新式调用并回包旧信封（见 _legacy_plan）。
    参数/返回值其余与 `subprocess.run` 一致。
    """
    st = breaker_state()
    if st:
        add_pending()
        raise WindBreakerOpen("Wind 熔断中（%s，%s 起）" % (st.get("reason"), st.get("at")))
    if (BUDGET > 0 and used_mode() >= BUDGET) or (DAY_CAP > 0 and used_today() >= DAY_CAP):
        add_pending()
        return _refused(cmd, kwargs)
    new_cmd, mode = _legacy_plan(cmd)
    t0 = time.time()
    cp = subprocess.run(new_cmd or cmd, **kwargs)
    if mode:
        cp = _rewrap(cp, cmd, mode)
    dt = time.time() - t0
    try:
        record(1, dt)
    except Exception:
        pass
    try:
        _log_call(_step(), dt, getattr(cp, "returncode", None), _is_throttled(cp))
    except Exception:
        pass
    try:
        _check_result(cp)
    except Exception:
        pass
    if breaker_state():
        add_pending()
        raise WindBreakerOpen("Wind 已熔断")
    return cp


def report(day=None):
    """返回「档位/预算/用量 + 步骤明细」的可读文本。"""
    obj = load(day)
    out = ["日期: %s" % obj.get("date")]
    out.append("档位: %s    预算: %s    本档已用: %d    剩余: %s"
               % (MODE, "不限" if BUDGET <= 0 else "%d 次/日" % BUDGET,
                  used_mode(), "不限" if BUDGET <= 0 else remaining()))
    out.append("当日合计: %d 次（上限 %s）"
               % (int(obj.get("total", 0)), "不限" if CAP <= 0 else CAP))
    bm = obj.get("by_mode") or {}
    if bm:
        out.append("按档位: " + "  ".join("%s=%d" % (k, v) for k, v in bm.items()))
    for step, e in (obj.get("by_step") or {}).items():
        out.append("  %-40s %4d 次   %6.1f s" % (step, int(e.get("n", 0)), float(e.get("sec", 0.0))))
    pend = load_pending()
    if pend:
        out.append("待补(pending): " + " ".join(pend))
    st = breaker_state()
    out.append("熔断: " + ("⛔ 熔断中（%s，%s 起，步骤 %s）" % (st.get("reason"), st.get("at"), st.get("step"))
                           if st else "未熔断（连续失败 %d 次或遇限流即熔断）" % BREAK_N))
    return "\n".join(out)


def _probe_env():
    env = dict(os.environ)
    if os.path.exists("/etc/ssl/cert.pem"):          # Mac 上的系统证书；Windows 没有这个文件，设了只会多一行警告（2026-11-08）
        env["NODE_EXTRA_CA_CERTS"] = "/etc/ssl/cert.pem"
    for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "NODE_USE_ENV_PROXY"):
        env.pop(k, None)
    return env


def probe():
    """开跑前探活：做 1 次真实取数并**检查返回内容**（2026-10-25）。

    只验返回码不够 —— 账户积分余额不足时接口 rc=0，错误写在返回体里
    （`{"ok": false, "code": "backend_error", "message": "…积分余额不足…"}`），
    调用方会当成「0 行 = 没数据」。这里把这类返回判为故障。

    返回：0 可用；2 返回体报错/取不到数据；3 额度拒绝（本档位预算或当日硬上限）。
    """
    os.environ.setdefault("SX_WIND_STEP", "probe")
    end = datetime.date.today()
    q = {"windcode": "000922.CSI", "begin_date": (end - datetime.timedelta(days=7)).isoformat(),
         "end_date": end.isoformat(), "period": "1d"}
    skill = os.path.expanduser("~/.agents/skills/wind-mcp-skill")
    try:
        cp = run(["node", CLI, "call", "index_data", "get_index_kline", json.dumps(q, ensure_ascii=False)],
                 capture_output=True, text=True, timeout=90, env=_probe_env(), cwd=skill)
    except WindBreakerOpen as e:
        print("[探活] ⛔ %s —— 冷却结束前不要整跑；确认已恢复可 `python3 wind_client.py --clear-breaker`" % e)
        return 2
    except Exception as e:
        print("[探活] ✗ 调用失败：%s" % e)
        return 2
    if cp.returncode == 3:
        print("[探活] ⏸ 额度拒绝（本档位用尽）：%s" % (cp.stderr or "").strip())
        return 3
    if cp.returncode != 0:
        # 2026-11-08：CLI 的错误说明写在 stdout（JSON），stderr 里常常只有无关警告，两者都打出来
        print("[探活] ✗ 返回码 %s：%s" % (cp.returncode, ((cp.stdout or "").strip()[:400] + " | " + (cp.stderr or "").strip()[:200]).strip(" |")))
        return 2
    try:
        text = json.loads(cp.stdout)["content"][0]["text"]
        inner = json.loads(text)
    except Exception:
        print("[探活] ✗ 返回体无法解析：%s" % (cp.stdout or "").strip()[:300])
        return 2
    if isinstance(inner, dict) and inner.get("ok") is False:
        print("[探活] ✗ 接口报错 %s：%s" % (inner.get("code", "?"), inner.get("message", "")))
        return 2
    rows = (((inner or {}).get("data") or {}).get("rows")) or []
    if not rows:
        print("[探活] ✗ 返回 0 行（可能无数据或口径漂移），原始返回：%s" % text[:200])
        return 2
    cols = [c.get("name") if isinstance(c, dict) else str(c) for c in ((inner or {}).get("data") or {}).get("columns", [])]
    latest = str(rows[-1][0])[:10] if rows else "—"
    print("[探活] ✅ 账号可用：000922.CSI 日 K 取到 %d 行（最新 %s，列 %s）" % (len(rows), latest, ",".join(cols[:4])))
    return 0


def main():
    argv = sys.argv[1:]
    if "--probe" in argv:
        sys.exit(probe())
    if "--pending" in argv:
        print(" ".join(load_pending()))
        return
    if "--clear-pending" in argv:
        clear_pending()
        print("[wind_client] pending 已清空")
        return
    if "--clear-breaker" in argv:
        clear_breaker()
        print("[wind_client] 熔断已解除")
        return
    print(report())


if __name__ == "__main__":
    main()
