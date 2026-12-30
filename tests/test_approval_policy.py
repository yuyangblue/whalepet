# -*- coding: utf-8 -*-
from core import approval_policy as ap


def test_safe_mode_only_remembers_exact_low_risk_keys(tmp_path):
    path = tmp_path / "approvals.json"

    info = ap.info("qq_send", {"name": "qq_send", "args": {"to": "x"}}, allow_all=False)
    assert info["auto"] is False
    assert info["rememberable"] is False

    denied = ap.grant(path, "shell_exec")
    assert denied["ok"] is False

    granted = ap.grant(path, "todo_entry_add")
    assert granted["ok"] is True
    data = ap.load_policy(path)
    assert data["mode"] == "safe"
    assert data["allow"] == ["todo_entry_add"]

    allowed = ap.info("todo_entry_add", {}, allowed=data["allow"])
    assert allowed["auto"] is True

    revoked = ap.revoke(path, "todo_entry_add")
    assert revoked["policy"]["allow"] == []


def test_all_mode_requires_explicit_confirmation_and_covers_high_risk(tmp_path):
    path = tmp_path / "approvals.json"

    denied = ap.set_mode(path, "all", confirm=False)
    assert denied["ok"] is False
    assert ap.load_policy(path)["mode"] == "safe"

    enabled = ap.set_mode(path, "all", confirm=True)
    assert enabled["ok"] is True
    assert enabled["policy"]["mode"] == "all"

    # 即使 allow 白名单为空，all 模式也覆盖外发、命令和文件动作。
    for kind, args in (
        ("plugin_tool", {"name": "qq_send", "args": {"to": "group"}}),
        ("shell_exec", {"command": "echo hi"}),
        ("file_write", {"path": "x.txt", "text": "hi"}),
        ("todo_delete", {"keyword": "旧待办"}),
    ):
        info = ap.info(kind, args, allowed=[], allow_all=True)
        assert info["auto"] is True, kind

    reloaded = ap.load_policy(path)
    assert reloaded["mode"] == "all"
    assert reloaded["allowAllAt"] > 0

    disabled = ap.set_mode(path, "safe")
    assert disabled["policy"]["mode"] == "safe"
    assert ap.info("shell_exec", {}, allowed=[], allow_all=False)["auto"] is False


def test_quick_presets_switch_between_ask_daily_and_all(tmp_path):
    path = tmp_path / "approvals.json"

    daily = ap.apply_preset(path, "daily")
    assert daily["ok"] is True
    data = ap.load_policy(path)
    assert data["mode"] == "safe"
    assert set(data["allow"]) == set(ap.REMEMBERABLE)

    asked = ap.apply_preset(path, "ask")
    assert asked["ok"] is True
    assert ap.load_policy(path)["allow"] == []

    denied = ap.apply_preset(path, "all")
    assert denied["ok"] is False
    enabled = ap.apply_preset(path, "all", confirm=True)
    assert enabled["policy"]["mode"] == "all"


def test_corrupt_or_manual_allow_cannot_expand_safe_whitelist(tmp_path):
    path = tmp_path / "approvals.json"
    path.write_text('{"mode":"safe","allow":["shell_exec","todo_add"]}', encoding="utf-8")

    data = ap.load_policy(path)
    assert data["allow"] == ["todo_add"]

    path.write_text("{bad json", encoding="utf-8")
    assert ap.load_policy(path)["mode"] == "safe"
    assert ap.load_policy(path)["allow"] == []
