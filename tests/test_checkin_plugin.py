# -*- coding: utf-8 -*-
import importlib
import importlib.util
import sys
import time
import types
from datetime import datetime
from pathlib import Path

from integrations.plugins import PluginHost
PET = Path(__file__).resolve().parents[1]
PLUGIN_SRC = PET / "plugins"


def _load_providers():
    p = str(PLUGIN_SRC / "checkin")
    if p not in sys.path:
        sys.path.insert(0, p)
    return importlib.import_module("ai_checkin.providers")


class _FakeProvider:
    key = "trae"
    name = "Trae CN"
    vendor = "字节跳动"
    color = "#4F7CFF"
    icon = "T"

    def __init__(self, calls):
        self.calls = calls

    def claim(self):
        self.calls.append("claim")
        pv = _load_providers()
        st = pv.PlatformState(
            self.key, self.name, self.vendor, self.color, self.icon,
            status=pv.DONE, status_text="已签到", balance=150.0,
            balance_text="150", updated_at=time.time(),
        )
        return st, "Trae CN 签到成功，+50 积分"

    def refresh(self):
        self.calls.append("refresh")
        pv = _load_providers()
        st = pv.PlatformState(
            self.key, self.name, self.vendor, self.color, self.icon,
            status=pv.READY, status_text="待签到", balance=100.0,
            balance_text="100", updated_at=time.time(),
        )
        return st


def test_on_ready_fires_once_and_for_late_plugin(tmp_path):
    host = PluginHost([PLUGIN_SRC], tmp_path / "plugins.json")
    host.discover()
    assert host.meta["checkin"]["_valid"] is True
    assert "checkin" in host.meta

    # 先加载 checkin，但页面还没就绪：on_ready 不应提前跑；关掉自动运行避免碰真实客户端
    host.save_cfg("checkin", {"autoRun": False})
    host.set_enabled("checkin", True)
    state = tmp_path / "plugin_data" / "checkin" / "state.json"
    assert not state.exists()
    host.mark_ui_ready()
    host.mark_ui_ready()  # 幂等
    # 再卸载/重载一个简单插件，验证 ui_ready 后的新加载也会立刻触发 on_ready
    marker = tmp_path / "late.txt"
    late = tmp_path / "late-src" / "late"
    late.mkdir(parents=True)
    (late / "plugin.json").write_text(
        '{"id":"late","name":"late","version":"1","entry":"plugin.py"}', encoding="utf-8")
    (late / "plugin.py").write_text(
        'from pathlib import Path\n'
        'def setup(ctx):\n'
        '    def hello():\n'
        '        Path(%r).write_text("ready", encoding="utf-8")\n'
        '    ctx.on_ready(hello)\n' % str(marker), encoding="utf-8")
    host2 = PluginHost([late.parent], tmp_path / "late.json")
    host2.discover()
    host2.mark_ui_ready()
    host2.set_enabled("late", True)
    assert marker.read_text(encoding="utf-8") == "ready"


def test_checkin_plugin_runs_once_per_day_and_notifies(tmp_path, monkeypatch):
    monkeypatch.setenv("WHALEPET_CHECKIN_DELAY", "0")
    providers = _load_providers()
    calls = []
    monkeypatch.setattr(providers, "all_providers", lambda: [_FakeProvider(calls)])

    captured = []
    host = PluginHost([PLUGIN_SRC], tmp_path / "plugins.json",
                      pet_eval=lambda js: captured.append(js))
    host.discover()
    host.set_enabled("checkin", True)
    ctx = host.loaded["checkin"]
    assert "px_ai_checkin_run" in ctx.tools
    assert "px_ai_checkin_last" in ctx.tools

    host.mark_ui_ready()
    deadline = time.time() + 4
    while time.time() < deadline and not captured:
        time.sleep(0.03)
    assert captured, "daily checkin did not emit notice"
    assert calls == ["claim"]
    js = captured[0]
    assert '"kind": "notice"' in js
    assert "AI 每日签到结果" in js
    assert "Trae CN" in js and "150" in js

    state_file = tmp_path / "plugin_data" / "checkin" / "state.json"
    import json
    state = json.loads(state_file.read_text(encoding="utf-8"))
    assert state["lastRunDate"] == time.strftime("%Y-%m-%d")
    assert "Trae CN" in state["lastSummary"]
    assert (tmp_path / "plugin_data" / "checkin" / "snapshot.json").exists()

    # 同一天第二次启动：即使重新加载插件，也不再自动跑/发通知
    captured.clear()
    calls.clear()
    host2 = PluginHost([PLUGIN_SRC], tmp_path / "plugins.json",
                       pet_eval=lambda js: captured.append(js))
    host2.discover()
    host2.set_enabled("checkin", True)
    host2.mark_ui_ready()
    time.sleep(0.25)
    assert calls == []
    assert captured == []

    # 手动工具：claim=false 只刷新；缓存缺少 CodeArts 时 last 也会先只读刷新
    last = host.call_tool("px_ai_checkin_last", {})
    assert last["ok"], last
    assert "Trae CN" in last["summary"], last
    assert calls == ["refresh"]
    calls.clear()
    manual = host.call_tool("px_ai_checkin_run", {"claim": False})
    assert manual["ok"] and "待签到" in manual["summary"]
    assert calls == ["refresh"]


def test_qoder_daily_cycle_waits_before_10_then_marks_today(monkeypatch):
    providers = _load_providers()
    old_start = datetime(2026, 12, 20, 10, 0).timestamp()
    new_start = datetime(2026, 12, 21, 10, 0).timestamp()

    def camp(start_ts, status):
        return {
            "campaignId": "c1", "actionType": "CLAIM_BENEFIT", "claimStatus": status,
            "startAt": start_ts, "endAt": start_ts + 86340,
            "benefit": {"kind": "CREDITS", "amount": 100},
            "placements": [{"content": {"zh": {"title": "每天领 100 Credits"}}}],
        }

    def make_provider(now_dt, campaigns):
        p = providers.QoderProvider()
        monkeypatch.setattr(p, "_load_token", lambda: "tok")
        monkeypatch.setattr(p, "_get_usage", lambda token: (200, {"qoderUsage": {
            "userQuota": {"total": 300, "remaining": 300},
            "addOnQuota": {"total": 200, "remaining": 200},
        }}))
        monkeypatch.setattr(p, "_get_campaigns", lambda token: {"campaigns": campaigns})
        monkeypatch.setattr(p, "_rewards_expiry_text", lambda: "")
        monkeypatch.setattr(providers, "_request", lambda *a, **k: (
            200, {"name": "u", "userType": "personal_professional_trial"}, "{}"))

        class FixedDT(datetime):
            @classmethod
            def now(cls, tz=None):
                return now_dt

        monkeypatch.setattr(providers, "datetime", FixedDT)
        # _cycle_day 用的是 datetime.fromtimestamp(time.time())，不会被 FixedDT.now 固定，这里显式跟随注入时间，避免依赖运行当天日期。
        monkeypatch.setattr(p, "_cycle_day", lambda now_ts=None: now_dt.strftime("%Y-%m-%d"))
        return p

    # 12/21 08:45：接口还是 12/20 周期且已领，不能误报「今日已签到」，应等 10:00 新一轮。
    p = make_provider(datetime(2026, 12, 21, 8, 45), [camp(old_start, "CLAIMED")])
    st = p.refresh()
    assert st.status == providers.WAIT
    assert st.status_text == "待刷新"
    assert st.cycle_day == "2026-12-21"
    assert "上一轮" in st.note and "10:00" in st.note
    st2, msg = p.claim()
    assert st2.status == providers.WAIT
    assert "10:00" in msg and "签到成功" not in msg

    # 10:05 新一轮已领取 -> 今日已签到；可领 -> 待签到。
    p = make_provider(datetime(2026, 12, 21, 10, 5), [camp(new_start, "CLAIMED")])
    st = p.refresh()
    assert st.status == providers.DONE and "今日已领取" in st.note
    p = make_provider(datetime(2026, 12, 21, 10, 5), [camp(new_start, "CLAIMABLE")])
    st = p.refresh()
    assert st.status == providers.READY


def test_qoder_wait_schedules_retry_and_notifies_when_ready(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "checkin_plugin_retry_test", PLUGIN_SRC / "checkin" / "plugin.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    providers = _load_providers()
    now_ts = datetime(2026, 12, 21, 8, 45).timestamp()
    assert mod._seconds_until_qoder_refresh(now_ts) == 4508.0
    assert mod._seconds_until_qoder_refresh(datetime(2026, 12, 21, 10, 5).timestamp()) == 0.0

    class FakeQoder:
        key = "qoder"
        name = "Qoder CN"
        vendor = "阿里巴巴"
        color = "#7B5CFF"
        icon = "Q"
        status = "wait"
        status_text = "待刷新"
        cycle_day = ""
        balance = 500.0
        balance_text = "500"
        note = ""
        def __init__(self):
            self.calls = 0
        def claim(self):
            self.calls += 1
            if self.calls == 1:
                return providers.PlatformState(
                    self.key, self.name, self.vendor, self.color, self.icon,
                    status=providers.WAIT, status_text="待刷新", balance=500.0,
                    balance_text="500", note="每日 10:00 刷新新一轮；上一轮 12-20 已领取 100 Credits",
                    cycle_day="2026-12-21", updated_at=time.time(),
                ), "新一轮每日 10:00 才开始（每日 10:00 刷新新一轮）"
            return providers.PlatformState(
                self.key, self.name, self.vendor, self.color, self.icon,
                status=providers.DONE, status_text="已签到", balance=600.0,
                balance_text="600", note="今日已领取 100 Credits",
                cycle_day="2026-12-21", updated_at=time.time(),
            ), "Qoder CN 签到成功，+100 Credits"

    fake = FakeQoder()
    monkeypatch.setattr(providers, "all_providers", lambda: [fake])
    monkeypatch.setattr(mod, "_seconds_until_qoder_refresh", lambda now=None: 0.05)
    sent = []
    logs = []
    ctx = types.SimpleNamespace(
        host=types.SimpleNamespace(settings_path=tmp_path / "settings.json"),
        dir=PLUGIN_SRC / "checkin",
        log=lambda msg: logs.append(msg),
        get_cfg=lambda: {"autoRun": True, "autoClaim": True, "restartDoubao": False},
        to_pet=lambda payload: sent.append(payload),
    )
    mod._daily_worker(ctx, 0)
    deadline = time.time() + 3
    while time.time() < deadline and len(sent) < 2:
        time.sleep(0.03)
    assert fake.calls == 2
    assert len(sent) == 2
    assert sent[0]["kind"] == "notice" and "10:00" in sent[0]["text"]
    assert sent[1]["title"] == "Qoder 每日签到"
    assert "签到成功" in sent[1]["text"] and "600" in sent[1]["text"]
    state = mod._read_json(tmp_path / "plugin_data" / "checkin" / "state.json", {})
    snap = state["lastSnapshot"]["qoder"]
    assert snap["status"] == providers.DONE and snap["cycle_day"] == "2026-12-21"
    assert state.get("qoderWaitDate") == ""
    assert state.get("qoderRetryTries") == 0
    assert "· Qoder CN：签到成功，+100 Credits；余额 600" in state["lastSummary"]
    assert "当前余额合计：600" in state["lastSummary"]


def test_close_dedicated_doubao_only_targets_profile_process(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "checkin_plugin_under_test", PLUGIN_SRC / "checkin" / "plugin.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    ran = []

    def fake_check_output(cmd, **kw):
        assert kw["env"]["WP_CHECKIN_PROFILE"] == str(tmp_path.resolve())
        return "111\n222\n111\nnot-a-pid\n"

    fake_sub = types.SimpleNamespace(
        check_output=fake_check_output,
        run=lambda cmd, **kw: ran.append(cmd),
        DEVNULL=-3, CREATE_NO_WINDOW=0,
    )
    monkeypatch.setattr(mod, "subprocess", fake_sub)
    monkeypatch.setattr(mod, "_local_port_open", lambda port=9414: False)
    assert mod._dedicated_doubao_pids(tmp_path) == [111, 222]
    assert mod._close_dedicated_doubao(tmp_path) is True
    assert ran == [
        ["taskkill", "/PID", "111", "/T", "/F"],
        ["taskkill", "/PID", "222", "/T", "/F"],
    ]


def test_execute_closes_newly_opened_doubao_only(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "checkin_plugin_close_after_test", PLUGIN_SRC / "checkin" / "plugin.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    providers = _load_providers()
    mod._PROVIDERS = None

    pids_state = {"current": []}
    mode = {"action": "start"}
    closed = []

    class FakeDoubao:
        key = "doubao"
        name = "豆包"
        vendor = "字节跳动"
        color = "#3D6BFF"
        icon = "豆"

        def claim(self):
            if mode["action"] in ("start", "replace"):
                pids_state["current"] = [4321]
            st = providers.PlatformState(
                self.key, self.name, self.vendor, self.color, self.icon,
                status=providers.NONE, status_text="无签到入口", balance=2800.0,
                balance_text="2,800", updated_at=time.time(),
            )
            return st, "豆包：无签到入口；余额 2,800"

        def refresh(self):
            return self.claim()[0]

    monkeypatch.setattr(providers, "all_providers", lambda: [FakeDoubao()])
    profile = tmp_path / "plugin_data" / "checkin" / "doubao-profile"
    profile.mkdir(parents=True)
    logs = []
    ctx = types.SimpleNamespace(
        host=types.SimpleNamespace(settings_path=tmp_path / "settings.json"),
        dir=PLUGIN_SRC / "checkin",
        log=lambda msg: logs.append(msg),
        get_cfg=lambda: {"autoRun": True, "autoClaim": True, "restartDoubao": False},
        to_pet=lambda payload: None,
    )
    monkeypatch.setattr(mod, "_dedicated_doubao_pids",
                        lambda p: list(pids_state["current"]))

    def fake_close(p):
        closed.append(str(p))
        pids_state["current"] = []
        return True

    monkeypatch.setattr(mod, "_close_dedicated_doubao", fake_close)

    # 1) 运行前没有专用豆包，本轮新拉起 -> 签到结束后关闭
    pids_state["current"] = []
    mode["action"] = "start"
    summary, snap, rows = mod._execute(ctx, True)
    assert "豆包" in summary and snap["doubao"]["balance"] == 2800.0
    assert closed == [str(profile)]
    assert any("已关闭本轮新开的豆包" in m for m in logs)

    # 2) 运行前已有专用豆包且被复用 -> 不关闭
    closed.clear()
    pids_state["current"] = [111]
    mode["action"] = "reuse"
    mod._execute(ctx, True)
    assert closed == []

    # 3) 运行前已有，但本轮换成新进程 -> 关闭
    pids_state["current"] = [111]
    mode["action"] = "replace"
    mod._execute(ctx, True)
    assert closed == [str(profile)]
