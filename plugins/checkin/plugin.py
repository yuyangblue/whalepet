# -*- coding: utf-8 -*-
"""AI 每日签到插件（v241，v247 补：签到完关闭本轮新开的签到专用豆包）。

把 ai-checkin 的五个平台适配器（Trae CN / Qoder CN / WorkBuddy / 豆包 / 华为码道 CodeArts）
接进桌宠：每天第一次打开桌宠时，页面 ready 后自动在后台跑一轮
（默认“查询 + 领取”），完成后通过 `kind=notice` 推送结果到聊天、气泡和系统通知。
同一天只自动跑一次；结果写入 `<appdata>/plugin_data/checkin/state.json`。
签到/查询结束后，本轮新拉起的签到专用豆包会被自动关闭（原本就在运行的复用实例不关）。

手动工具：
    px_ai_checkin_run   现在跑一轮（可传 claim=false 只查状态）
    px_ai_checkin_last  查看最近一次自动/手动结果缓存
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import threading
import time
import traceback
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

DEFAULTS = {
    "autoRun": True,
    "autoClaim": True,
    "restartDoubao": True,
    "doubaoProfile": "",
}

_PROVIDERS = None
_CROSSDAY_STARTED = False
_CROSSDAY_LOCK = threading.Lock()
_LOCK = threading.Lock()
_QODER_TIMER = None
_QODER_TIMER_KEY = None
_QODER_TIMER_LOCK = threading.Lock()
_QODER_CYCLE_HOUR = 10  # Qoder 每日 10:00 刷新新一轮签到活动


def _providers():
    """按需导入随插件内置的 ai_checkin 包（避免依赖缺失时整块插件加载失败）。"""
    global _PROVIDERS
    if _PROVIDERS is None:
        from ai_checkin import providers as pv
        _PROVIDERS = pv
    return _PROVIDERS


def _cfg(ctx):
    c = dict(DEFAULTS)
    c.update(ctx.get_cfg() or {})
    return c


def _app_root(ctx):
    sp = getattr(ctx.host, "settings_path", None)
    if sp is not None:
        return Path(sp).resolve().parent
    return Path(ctx.dir).resolve().parent.parent


def _data_dir(ctx):
    d = _app_root(ctx) / "plugin_data" / "checkin"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _read_json(path, default):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else default
    except Exception:
        return default


def _write_json(path, data):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, p)


def _today():
    return time.strftime("%Y-%m-%d")


def _profile_dir(ctx, cfg, data_dir):
    raw = str(cfg.get("doubaoProfile") or "").strip().strip('"')
    if raw:
        p = Path(os.path.expandvars(os.path.expanduser(raw)))
        if not p.is_absolute():
            p = data_dir / p
        return p
    return data_dir / "doubao-profile"


def _make_providers(ctx, cfg, data_dir):
    pv = _providers()
    # providers.py 默认按自己所在目录找这两个路径；插件把运行期数据统一放到 plugin_data/checkin
    pv.QoderProvider.REWARDS_FILE = str(data_dir / "qoder_rewards.json")
    pv.DoubaoProvider.PROFILE_DIR = str(_profile_dir(ctx, cfg, data_dir))
    pv.CodeArtsProvider.CRED_FILE = str(data_dir / "codearts.json")
    return pv.all_providers()


def _local_port_open(port=9414):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(0.25)
    try:
        return s.connect_ex(("127.0.0.1", int(port))) == 0
    except Exception:
        return False
    finally:
        try:
            s.close()
        except Exception:
            pass


def _dedicated_doubao_pids(profile_dir):
    """只找命令行带该专用数据目录的豆包主进程（--type= 子进程不算，主豆包不会命中）。"""
    if os.name != "nt":
        return []
    marker = str(Path(profile_dir).resolve())
    script = (
        "$ErrorActionPreference='SilentlyContinue';"
        "$marker=$env:WP_CHECKIN_PROFILE;"
        "Get-CimInstance Win32_Process -Filter \"Name='Doubao.exe'\" | "
        "Where-Object { $_.CommandLine -and "
        "$_.CommandLine.IndexOf($marker, [StringComparison]::OrdinalIgnoreCase) -ge 0 -and "
        "$_.CommandLine -notmatch '--type=' } | "
        "ForEach-Object { [Console]::Out.WriteLine($_.ProcessId) }"
    )
    env = dict(os.environ)
    env["WP_CHECKIN_PROFILE"] = marker
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            env=env, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
            timeout=10, text=True, encoding="utf-8", errors="replace",
            creationflags=flags,
        )
    except Exception:
        return []
    pids = []
    for line in str(out or "").splitlines():
        try:
            n = int(line.strip())
            if n > 0 and n not in pids:
                pids.append(n)
        except Exception:
            pass
    return pids


def _close_dedicated_doubao(profile_dir, wait_port=9414, wait_s=5.0):
    """关闭上一轮遗留的签到专用豆包窗口，让本轮重新拉起并触发当日签到弹窗。"""
    pids = _dedicated_doubao_pids(profile_dir)
    if not pids:
        return False
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    for pid in pids:
        try:
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           stdin=subprocess.DEVNULL, timeout=8, creationflags=flags)
        except Exception:
            pass
    deadline = time.time() + wait_s
    while time.time() < deadline and _local_port_open(wait_port):
        time.sleep(0.2)
    return True


def _prepare_claim_window(ctx, cfg, data_dir):
    if not cfg.get("restartDoubao", True):
        return
    profile = _profile_dir(ctx, cfg, data_dir)
    if not profile.exists():
        return
    try:
        if _close_dedicated_doubao(profile):
            ctx.log("[checkin] 已关闭上一轮签到专用豆包窗口，等待本轮重新拉起")
    except Exception as e:      # noqa: BLE001
        ctx.log("[checkin] 关闭签到专用豆包窗口失败: %r" % (e,))


def _close_newly_opened_doubao(ctx, profile, before_pids):
    """签到结束后关闭本轮新拉起的签到专用豆包；复用原本已在运行的实例则不动。"""
    if os.name != "nt":
        return False
    try:
        if not Path(profile).exists():
            return False
        after_pids = set(_dedicated_doubao_pids(profile))
    except Exception:
        return False
    new_pids = after_pids - set(before_pids or ())
    if not new_pids:
        return False
    try:
        _close_dedicated_doubao(profile)
        ctx.log("[checkin] 签到完成，已关闭本轮新开的豆包（%d 个进程）" % len(new_pids))
        return True
    except Exception as e:      # noqa: BLE001
        ctx.log("[checkin] 关闭本轮新开的豆包失败: %r" % (e,))
        return False


def _fmt_num(v):
    try:
        f = float(v)
    except Exception:
        return str(v)
    if abs(f - round(f)) < 1e-9:
        return str(int(round(f)))
    return ("%.2f" % f).rstrip("0").rstrip(".")


def _one_line(text, limit=150):
    s = " ".join(str(text or "").split()).strip()
    if len(s) > limit:
        s = s[:limit - 1] + "…"
    return s


def _summarize(rows):
    lines = []
    total = 0.0
    has_total = False
    for name, st, msg in rows:
        m = _one_line(msg or getattr(st, "status_text", "") or "完成")
        bal = getattr(st, "balance", None)
        if bal is not None:
            try:
                total += float(bal)
                has_total = True
            except Exception:
                pass
            bt = str(getattr(st, "balance_text", "") or "").strip()
            if bt and bt != "—":
                m += "；余额 %s" % bt
        lines.append("· %s：%s" % (name, m))
    if has_total:
        lines.append("当前余额合计：%s" % _fmt_num(total))
    return "AI 每日签到结果：\n" + "\n".join(lines)


def _qoder_wait(st) -> bool:
    return str(getattr(st, "status", "") or "") == "wait"


def _qoder_refresh_ts(now=None) -> float:
    d = datetime.fromtimestamp(time.time() if now is None else float(now))
    return d.replace(hour=_QODER_CYCLE_HOUR, minute=0, second=8, microsecond=0).timestamp()


def _seconds_until_qoder_refresh(now=None) -> float:
    ts = time.time() if now is None else float(now)
    return max(0.0, _qoder_refresh_ts(ts) - ts)


def _qoder_line(msg, st) -> str:
    m = str(msg or getattr(st, "status_text", "") or "完成").strip()
    for prefix in ("Qoder CN：", "Qoder CN "):
        if m.startswith(prefix):
            m = m[len(prefix):].lstrip("： ")
            break
    m = _one_line(m, 200)
    bt = str(getattr(st, "balance_text", "") or "").strip()
    if bt and bt != "—":
        m += "；余额 %s" % bt
    return "· Qoder CN：%s" % m


def _merge_qoder_summary(old_summary, msg, st, snap) -> str:
    line = _qoder_line(msg, st)
    lines = str(old_summary or "").splitlines()
    if not lines or not lines[0].strip():
        lines = ["AI 每日签到结果："]
    out = []
    replaced = False
    for ln in lines:
        if ln.startswith("当前余额合计："):
            continue
        if ln.startswith("· Qoder CN："):
            if not replaced:
                out.append(line)
                replaced = True
            continue
        out.append(ln)
    if not replaced:
        out.append(line)
    total = 0.0
    has_total = False
    for v in (snap or {}).values():
        if not isinstance(v, dict) or v.get("balance") is None:
            continue
        try:
            total += float(v.get("balance"))
            has_total = True
        except Exception:
            pass
    if has_total:
        out.append("当前余额合计：%s" % _fmt_num(total))
    return "\n".join(out)


def _schedule_qoder_retry(ctx, delay=None) -> bool:
    """安排 Qoder 新一轮刷新后再签一次（每日 10:00 刷新周期，早上首开可能只拿到上一轮）。"""
    global _QODER_TIMER, _QODER_TIMER_KEY
    if delay is None:
        delay = _seconds_until_qoder_refresh()
        if delay <= 0:
            delay = 0.8
    try:
        delay = max(0.05, float(delay))
    except Exception:
        delay = 0.8
    today = _today()
    with _QODER_TIMER_LOCK:
        if (_QODER_TIMER is not None and _QODER_TIMER.is_alive()
                and _QODER_TIMER_KEY == (id(ctx), today)):
            return False

        def _fire():
            global _QODER_TIMER, _QODER_TIMER_KEY
            with _QODER_TIMER_LOCK:
                _QODER_TIMER = None
                _QODER_TIMER_KEY = None
            _qoder_retry_worker(ctx)

        t = threading.Timer(delay, _fire)
        t.daemon = True
        t.name = "whalepet-checkin-qoder"
        _QODER_TIMER = t
        _QODER_TIMER_KEY = (id(ctx), today)
        t.start()
    ctx.log("[checkin] Qoder 新一轮待刷新，已安排在 %.0f 秒后补签" % delay)
    return True


def _qoder_retry_worker(ctx):
    if not _LOCK.acquire(blocking=False):
        _schedule_qoder_retry(ctx, delay=3.0)
        return
    try:
        pv = _providers()
        cfg = _cfg(ctx)
        data_dir = _data_dir(ctx)
        provs = _make_providers(ctx, cfg, data_dir)
        p = next((x for x in provs if getattr(x, "key", None) == "qoder"), None)
        if p is None:
            return
        claim = bool(cfg.get("autoClaim", True))
        if claim:
            st, msg = p.claim()
            if getattr(st, "status", None) == pv.NOLOGIN:
                note = str(getattr(st, "note", "") or "").strip()
                if note:
                    msg = "%s：%s" % (getattr(st, "status_text", "") or "未登录", note)
        else:
            st = p.refresh()
            msg = str(getattr(st, "status_text", "") or "")
            note = str(getattr(st, "note", "") or "").strip()
            if note:
                msg += "（%s）" % note
        state = _read_json(data_dir / "state.json", {})
        snap = state.get("lastSnapshot") if isinstance(state.get("lastSnapshot"), dict) else {}
        snap["qoder"] = st.to_dict()
        state["lastSnapshot"] = snap
        state["lastQoderRetryAt"] = time.time()
        state["lastQoderSummary"] = msg
        state["lastSummary"] = _merge_qoder_summary(state.get("lastSummary", ""), msg, st, snap)
        state["qoderWaitDate"] = _today() if _qoder_wait(st) else ""
        if _qoder_wait(st):
            tries = int(state.get("qoderRetryTries") or 0) + 1
            state["qoderRetryTries"] = tries
            _write_json(data_dir / "state.json", state)
            ctx.log("[checkin] Qoder 新一轮暂未刷新（第 %d 次）：%s" % (tries, _one_line(msg, 200)))
            if tries <= 5 and time.time() >= _qoder_refresh_ts() - 1:
                _schedule_qoder_retry(ctx, delay=180.0)
            return
        state["qoderRetryTries"] = 0
        _write_json(data_dir / "state.json", state)
        try:
            _write_json(data_dir / "snapshot.json", snap)
        except Exception:
            pass
        line = _qoder_line(msg, st)
        text = "Qoder 每日签到（10:00 新一轮）：\n" + line
        ctx.to_pet({
            "kind": "notice",
            "title": "Qoder 每日签到",
            "text": text,
            "toast": _one_line(text.replace("\n", "；"), 120),
            "ms": 12000,
        })
        ctx.log("[checkin] Qoder 新一轮签到完成: %s" % _one_line(text.replace("\n", " | "), 500))
    except Exception as e:  # noqa: BLE001
        ctx.log("[checkin] Qoder 新一轮补签失败: %r" % (e,))
        traceback.print_exc()
    finally:
        _LOCK.release()


def _execute(ctx, claim):
    """跑完四个平台，返回 (summary, snapshot, rows)；调用方需持有 _LOCK。"""
    pv = _providers()
    cfg = _cfg(ctx)
    data_dir = _data_dir(ctx)
    profile = _profile_dir(ctx, cfg, data_dir)
    rows = []
    snap = {}
    before_pids = set()
    if os.name == "nt" and profile.exists():
        try:
            before_pids = set(_dedicated_doubao_pids(profile))
        except Exception:
            before_pids = set()
    try:
        for p in _make_providers(ctx, cfg, data_dir):
            name = str(getattr(p, "name", None) or getattr(p, "key", "?") or "?")
            try:
                if claim:
                    st, msg = p.claim()
                    # 未登录时 claim() 往往只回“当前无可领取的签到（未登录）”，把真实原因带出来
                    if getattr(st, "status", None) == pv.NOLOGIN:
                        note = str(getattr(st, "note", "") or "").strip()
                        if note:
                            msg = "%s：%s" % (getattr(st, "status_text", "") or "未登录", note)
                else:
                    st = p.refresh()
                    msg = str(getattr(st, "status_text", "") or "")
                    note = str(getattr(st, "note", "") or "").strip()
                    if note:
                        msg += "（%s）" % note
            except Exception as exc:      # noqa: BLE001
                ctx.log("[checkin] %s 运行失败: %r" % (name, exc))
                st = pv.PlatformState(
                    getattr(p, "key", name), name, getattr(p, "vendor", ""),
                    getattr(p, "color", "#667085"), getattr(p, "icon", "?"),
                    status=pv.ERROR, status_text="运行出错",
                    note=str(exc)[:180], updated_at=time.time(),
                )
                msg = "运行出错：%s" % str(exc)[:140]
            rows.append((name, st, msg))
            try:
                snap[getattr(p, "key", name)] = st.to_dict()
            except Exception:
                snap[getattr(p, "key", name)] = {}
        summary = _summarize(rows)
        return summary, snap, rows
    finally:
        # 签到（查询）结束就把本轮新拉起的豆包关掉，避免专用实例常驻后台
        _close_newly_opened_doubao(ctx, profile, before_pids)


def _save_result(ctx, summary, snap, claim):
    data_dir = _data_dir(ctx)
    st_path = data_dir / "state.json"
    state = _read_json(st_path, {})
    q = snap.get("qoder") if isinstance(snap, dict) else None
    state.update({
        "lastRunDate": _today(),
        "lastRunAt": time.time(),
        "lastSummary": summary,
        "lastClaim": bool(claim),
        "lastSnapshot": snap,
        "qoderWaitDate": _today() if isinstance(q, dict) and str(q.get("status") or "") == "wait" else "",
        "qoderRetryTries": 0,
    })
    _write_json(st_path, state)
    try:
        _write_json(data_dir / "snapshot.json", snap)
    except Exception:
        pass


def _daily_worker(ctx, delay):
    try:
        if delay > 0:
            time.sleep(delay)
        if not _LOCK.acquire(blocking=False):
            ctx.log("[checkin] 已有一轮签到在运行，跳过自动触发")
            return
        try:
            cfg = _cfg(ctx)
            data_dir = _data_dir(ctx)
            state = _read_json(data_dir / "state.json", {})
            today = _today()
            if state.get("lastRunDate") == today:
                ctx.log("[checkin] 今天已自动签到过（%s），跳过" % today)
                return
            claim = bool(cfg.get("autoClaim", True))
            ctx.log("[checkin] 每日首次启动自动运行开始（claim=%s）" % claim)
            if claim:
                _prepare_claim_window(ctx, cfg, data_dir)
            summary, snap, rows = _execute(ctx, claim)
            _save_result(ctx, summary, snap, claim)
            ctx.to_pet({
                "kind": "notice",
                "title": "AI 每日签到",
                "text": summary,
                "toast": _one_line(summary.replace("\n", "；"), 120),
                "ms": 12000,
            })
            ctx.log("[checkin] 自动签到完成: %s" % _one_line(summary.replace("\n", " | "), 600))
            if any(_qoder_wait(st) for _name, st, _msg in rows):
                _schedule_qoder_retry(ctx)
        finally:
            _LOCK.release()
    except Exception as e:      # noqa: BLE001
        ctx.log("[checkin] 自动签到失败: %r" % (e,))
        traceback.print_exc()


def _crossday_loop(ctx):
    """跨天守护：桌宠连续多天不重启时，日期变化后自动补跑当天签到。"""
    global _CROSSDAY_STARTED
    while True:
        time.sleep(60)
        try:
            if not _cfg(ctx).get("autoRun", True):
                continue
            state = _read_json(_data_dir(ctx) / "state.json", {})
            if state.get("lastRunDate") != _today():
                ctx.log("[checkin] 检测到跨天未签到（缓存日期 %s），触发今日自动签到" % state.get("lastRunDate"))
                _daily_worker(ctx, 0.0)
        except Exception as e:      # noqa: BLE001
            ctx.log("[checkin] 跨天巡检异常: %r" % (e,))


def setup(ctx):
    def _run_tool(a):
        a = a if isinstance(a, dict) else {}
        claim = a.get("claim", True)
        if isinstance(claim, str):
            claim = claim.strip().lower() not in ("0", "false", "no", "off", "")
        claim = bool(claim)
        if not _LOCK.acquire(blocking=False):
            return {"ok": False, "summary": "AI 每日签到正在运行，完成后会告诉你结果。"}
        try:
            cfg = _cfg(ctx)
            data_dir = _data_dir(ctx)
            if claim:
                _prepare_claim_window(ctx, cfg, data_dir)
            summary, snap, rows = _execute(ctx, claim)
            _save_result(ctx, summary, snap, claim)
            if any(_qoder_wait(st) for _name, st, _msg in rows):
                if _cfg(ctx).get("autoRun", True):
                    _schedule_qoder_retry(ctx)
            return {"ok": True, "summary": summary}
        except Exception as e:      # noqa: BLE001
            return {"ok": False, "summary": "AI 签到运行失败：%s" % str(e)[:160]}
        finally:
            _LOCK.release()

    def _last_tool(a):
        data_dir = _data_dir(ctx)
        state = _read_json(data_dir / "state.json", {})
        snap = state.get("lastSnapshot") if isinstance(state.get("lastSnapshot"), dict) else {}
        last_at = float(state.get("lastRunAt") or 0)
        stale = (
            state.get("lastRunDate") != _today()
            or (time.time() - last_at) > 1800
            or "codearts" not in snap
        )
        if stale and _LOCK.acquire(blocking=False):
            try:
                # 只查不领：实时刷新各平台余额与签到状态（claim=False 不会领积分）
                summary, snap, rows = _execute(ctx, False)
                _save_result(ctx, summary, snap, False)
                if any(_qoder_wait(st) for _name, st, _msg in rows):
                    if _cfg(ctx).get("autoRun", True):
                        _schedule_qoder_retry(ctx)
                return {"ok": True, "summary": "（实时查询，未领取）\n" + summary}
            except Exception as e:      # noqa: BLE001
                ctx.log("[checkin] 实时刷新状态失败，回退缓存: %r" % (e,))
            finally:
                _LOCK.release()
        summary = str(state.get("lastSummary") or "").strip()
        if not summary:
            return {"ok": True, "summary": "还没有 AI 每日签到记录；可以直接调 ai_checkin_run 查余额或领取。"}
        suffix = "\n（当前正在执行签到，稍后可用 ai_checkin_last 再查最新结果）" if _LOCK.locked() else ""
        return {"ok": True, "summary": summary + suffix}

    ctx.register_tool("ai_checkin_run", "立即运行一轮 AI 每日签到（查询并领取 Trae/Qoder/WorkBuddy/豆包/华为码道每日积分）", {
        "type": "object", "properties": {
            "claim": {"type": "boolean", "description": "是否领取每日奖励；false 只查状态和实时余额，默认 true"}},
        "required": []}, _run_tool)
    ctx.register_tool("ai_checkin_last", "查询今天的 AI 签到状态和实时积分余额（Trae/Qoder/WorkBuddy/豆包/华为码道；缓存过期自动联网刷新，只查不领）", {
        "type": "object", "properties": {}, "required": []}, _last_tool)

    def _on_ready():
        global _CROSSDAY_STARTED
        with _CROSSDAY_LOCK:
            if not _CROSSDAY_STARTED:
                _CROSSDAY_STARTED = True
                threading.Thread(target=_crossday_loop, args=(ctx,),
                                 daemon=True, name="whalepet-checkin-crossday").start()
        cfg = _cfg(ctx)
        if not cfg.get("autoRun", True):
            ctx.log("[checkin] 自动运行已关闭")
            return
        try:
            state = _read_json(_data_dir(ctx) / "state.json", {})
        except Exception:
            state = {}
        if state.get("lastRunDate") == _today():
            snap = state.get("lastSnapshot") if isinstance(state.get("lastSnapshot"), dict) else {}
            q = snap.get("qoder") if isinstance(snap.get("qoder"), dict) else {}
            # 早上 10:00 前 Qoder 仍是上一轮已领状态；或从旧版本缓存升级（没有 cycle_day）时补查一次。
            if q and (str(q.get("status") or "") == "wait" or not q.get("cycle_day")):
                ctx.log("[checkin] Qoder 新一轮待刷新/需补查，安排补签（10:00 后执行）")
                _schedule_qoder_retry(ctx)
            else:
                ctx.log("[checkin] 今天已运行过（%s），无需自动启动" % _today())
            return
        try:
            delay = float(os.environ.get("WHALEPET_CHECKIN_DELAY", "1.8") or 0)
        except Exception:
            delay = 1.8
        threading.Thread(target=_daily_worker, args=(ctx, max(0.0, delay)),
                         daemon=True, name="whalepet-checkin").start()

    ctx.on_ready(_on_ready)
