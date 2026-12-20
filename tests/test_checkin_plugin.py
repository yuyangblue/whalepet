# -*- coding: utf-8 -*-
import importlib
import importlib.util
import sys
import time
import types
from pathlib import Path

from plugins import PluginHost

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

    # 手动工具：claim=false 只刷新
    last = host.call_tool("px_ai_checkin_last", {})
    assert last["ok"], last
    assert "Trae CN" in last["summary"], last
    manual = host.call_tool("px_ai_checkin_run", {"claim": False})
    assert manual["ok"] and "待签到" in manual["summary"]
    assert calls == ["refresh"]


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
