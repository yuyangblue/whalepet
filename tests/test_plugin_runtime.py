# -*- coding: utf-8 -*-
"""插件运行时装配测试：ready 白名单解析（默认 mail / env 可关 / 逗号分隔）。"""
from integrations.plugins_runtime import _resolve_ready_plugins

def test_resolve_explicit_values():
    assert _resolve_ready_plugins("") == []
    assert _resolve_ready_plugins("mail") == ["mail"]
    assert _resolve_ready_plugins("mail, qq") == ["mail", "qq"]
    assert _resolve_ready_plugins("   ") == []


def test_resolve_default_when_env_unset(monkeypatch):
    monkeypatch.delenv("WHALEPET_READY_PLUGINS", raising=False)
    assert _resolve_ready_plugins() == ["mail", "checkin"]


def test_resolve_env_override(monkeypatch):
    monkeypatch.setenv("WHALEPET_READY_PLUGINS", "")
    assert _resolve_ready_plugins() == []
    monkeypatch.setenv("WHALEPET_READY_PLUGINS", "mail,qq")
    assert _resolve_ready_plugins() == ["mail", "qq"]
