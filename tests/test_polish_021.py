# -*- coding: utf-8 -*-
"""0.2.1：体验修复与工程整理回归（主动陪伴开关/邮件清单/插件日志/新手引导/样式拆分/文档）。"""
import datetime
import json
from pathlib import Path

from app.settings_hub import SettingsHub
from chat import bg_agent
from integrations import plugins_hub as ph

BASE = Path(__file__).resolve().parents[1]


def _ms(h):
    return int(datetime.datetime(2026, 12, 29, h, 0).timestamp() * 1000)


class _Bus:
    def __init__(self):
        self.items = []

    def emit(self, payload):
        self.items.append(payload)


class _MailCtx:
    def __init__(self):
        self._cfg = {"judge": False}
        self.sent = []

    def get_cfg(self):
        return dict(self._cfg)

    def to_pet(self, payload):
        self.sent.append(payload)

    def chat(self, messages, cfg=None):
        return {"ok": False}

    def secret_has(self, key):
        return False

    def log(self, msg):
        pass


def test_companion_master_switch_roundtrip(tmp_path):
    hub = SettingsHub(tmp_path / "app", "tok", version="0.2.1")
    hub.app_dir.mkdir(parents=True, exist_ok=True)
    assert hub._companion_view()["enabled"] is True
    out = hub._companion_save({"enabled": False})
    assert out["ok"] and out["enabled"] is False
    assert hub._companion_view()["enabled"] is False
    assert hub._companion_save({"enabled": True})["enabled"] is True


def test_bg_agent_skips_proactive_when_master_switch_off(tmp_path):
    (tmp_path / "data.json").write_text(json.dumps({"companion": {"enabled": False}}), encoding="utf-8")
    bus = _Bus()
    agent = bg_agent.BgAgent(tmp_path, bus, generator=lambda f, t: "下午好呀",
                             presence_fn=lambda: "atDesk")
    assert agent.tick_once(now_ms=_ms(10)) is None
    assert bus.items == []
    (tmp_path / "data.json").write_text(json.dumps({"companion": {"enabled": True}}), encoding="utf-8")
    ev = agent.tick_once(now_ms=_ms(10))
    assert ev and ev["type"] == "bg" and bus.items


def test_mail_notify_payload_carries_item_list_for_detail_modal():
    from plugins.mail import plugin as mail

    ctx = _MailCtx()
    mail._notify_new(ctx, ctx.get_cfg(), [
        {"uid": 5, "from": "a@b.com", "subject": "一"},
        {"uid": 6, "from": "c@d.com", "subject": "二"},
    ])
    p = ctx.sent[0]
    assert p["kind"] == "mail" and p["count"] == 2
    assert [it["subject"] for it in p["items"]] == ["一", "二"]
    assert p["items"][1]["from"] == "c@d.com"


def test_plugins_hub_returns_runtime_state_and_recent_logs(tmp_path, monkeypatch):
    hub = ph.PluginsHub(tmp_path / "app", "tok", [tmp_path / "plugins"])
    monkeypatch.setattr(hub, "_discover", lambda: {
        "mail": {
            "id": "mail", "name": "邮箱提醒", "desc": "d", "version": "1", "kind": "tool",
            "permissions": [], "valid": True, "error": "", "defaultOn": True, "config": [],
        },
    })

    class _Host:
        log_tail = [
            {"at": 11, "msg": "[mail] 早上 检查异常：timed out"},
            {"at": 12, "msg": "[plugins] 其他日志"},
            {"at": 13, "msg": "[mail] 中午 检查未完成：登录失败"},
        ]

        def status(self):
            return {"ok": True, "items": [
                {"id": "mail", "loaded": True, "tools": ["px_mail_check"], "ports": [18901]},
            ]}

    hub.host = _Host()
    row = hub._list()["items"][0]
    assert row["loaded"] is True and row["tools"] == ["px_mail_check"] and row["ports"] == [18901]
    assert row["recentLogs"] == ["[mail] 早上 检查异常：timed out", "[mail] 中午 检查未完成：登录失败"]
    assert row["lastLogAt"] == 13


def test_plugin_runtime_keeps_log_tail_for_ui():
    src = (BASE / "integrations" / "plugins_runtime.py").read_text(encoding="utf-8")
    assert "log_tail = deque(maxlen=120)" in src
    assert "host.log_tail = log_tail" in src
    assert "deque" in src and "import time" in src


def test_study_newbie_guide_and_cache_versions():
    plan = (BASE / "tauri" / "public" / "study" / "views" / "plan.js").read_text(encoding="utf-8")
    css = (BASE / "tauri" / "public" / "study.css").read_text(encoding="utf-8")
    html = (BASE / "tauri" / "public" / "legacy-study.html").read_text(encoding="utf-8")
    main = (BASE / "tauri" / "public" / "study" / "main.js").read_text(encoding="utf-8")
    assert "guide-card" in plan and "guide-step" in plan and "data-guide-go" in plan
    assert "switchView(b.dataset.guideGo)" in plan
    assert "const fresh = " in plan
    assert ".guide-card" in css and ".guide-step:hover" in css and ".guide-steps" in css
    assert "plan.js?v=22" in main
    assert "study.css?v=24" in html and "study/main.js?v=29" in html
    assert "study-settings.css?v=1" in html


def test_study_settings_css_extracted_from_js():
    js = (BASE / "tauri" / "public" / "study-settings.js").read_text(encoding="utf-8")
    css = (BASE / "tauri" / "public" / "study-settings.css").read_text(encoding="utf-8")
    assert "createElement('style')" not in js and "style.textContent" not in js
    assert "#studySettings" in css and ".ss-book" in css and "@keyframes ss-pop" in css
    settings_src = "\n".join(
        p.read_text(encoding="utf-8")
        for p in sorted((BASE / "tauri" / "src" / "features" / "settings").iterdir())
        if p.is_file()
    )
    assert "comp.enabled" in settings_src and "soundOn" in settings_src and "setSoundEnabled" in settings_src


def test_frontend_render_tests_and_docs_wiring():
    pkg = json.loads((BASE / "tauri" / "package.json").read_text(encoding="utf-8"))
    assert pkg["scripts"]["test"] == "vitest run"
    dev = pkg["devDependencies"]
    assert "vitest" in dev and "@vue/test-utils" in dev and "happy-dom" in dev
    assert (BASE / "tauri" / "vitest.config.ts").is_file()
    for name in ("settings-view.test.ts", "chat-view.test.ts", "app-mail.test.ts", "sound.test.ts"):
        assert (BASE / "tauri" / "tests" / name).is_file(), name
    readme = (BASE / "README.md").read_text(encoding="utf-8")
    assert "Windows 10/11 x64" in readme and "仅支持" in readme
    assert "npm test" in readme and "Vitest" in readme
    assert "npm test" in (BASE / "RELEASE.md").read_text(encoding="utf-8")
