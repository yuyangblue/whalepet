# -*- coding: utf-8 -*-
"""QQ 侧边栏后端：LLBot 自动检测与配置回填。"""
import json
from pathlib import Path


def _make_fake_llbot(root: Path):
    root.mkdir(parents=True, exist_ok=True)
    exe = root / "LuckyLillia.exe"
    exe.write_bytes(b"MZ")
    lb = root / "bin" / "llbot"
    data = lb / "data"
    inst = data / "instances" / "default"
    inst.mkdir(parents=True, exist_ok=True)
    (lb / "llbot.js").write_text("//", encoding="utf-8")
    (lb / "default_config.json").write_text(json.dumps({"webui": {"port": 3080}}), encoding="utf-8")
    (data / "manager.json").write_text(json.dumps({"gateway": {"port": 3081}}), encoding="utf-8")
    (data / "webui_token.txt").write_text("tok123", encoding="utf-8")
    (inst / "plugins.json").write_text(json.dumps({"entries": [{
        "name": "@luckylillia-dev/plugin-onebot11",
        "config": {"connect": [
            {"type": "http", "enable": True, "host": "127.0.0.1", "port": 3000},
            {"type": "http-post", "enable": True, "url": "http://127.0.0.1:8720/"},
        ]},
    }]}, ensure_ascii=False), encoding="utf-8")
    return exe


def test_autodetect_llbot_from_config_exe_and_save(tmp_path):
    from integrations.qq_hub import QqHub
    exe = _make_fake_llbot(tmp_path / "LLBotBox")
    app_dir = tmp_path / "app"
    app_dir.mkdir()
    (app_dir / "plugins.json").write_text(json.dumps({
        "on": {"qq": True},
        "cfg": {"qq": {"port": 8722, "token": "", "muteGroups": "123"}},
    }, ensure_ascii=False), encoding="utf-8")
    hub = QqHub(app_dir, "secret")
    auth = {"X-Study-Token": "secret"}
    # 配置里的 llbotExe 指向假 LLBot 目录
    (app_dir / "plugins.json").write_text(json.dumps({
        "on": {"qq": True},
        "cfg": {"qq": {"port": 8722, "llbotExe": str(exe), "muteGroups": "123"}},
    }, ensure_ascii=False), encoding="utf-8")
    status, _ctype, body = hub.handle(
        "POST", "/api/qq/autodetect", body=json.dumps({"save": True}).encode(), headers=auth)
    data = json.loads(body)
    assert status == 200 and data["ok"] is True
    assert data["llbotExe"] == str(exe)
    assert data["stickerWebui"] == "http://127.0.0.1:3081"
    assert data["api"] == "http://127.0.0.1:3000"
    assert data["port"] == "8720"
    assert data["tokenFound"] is True
    saved = json.loads((app_dir / "plugins.json").read_text(encoding="utf-8"))["cfg"]["qq"]
    assert saved["llbotExe"] == str(exe)
    assert saved["stickerWebui"] == "http://127.0.0.1:3081"
    assert saved["api"] == "http://127.0.0.1:3000"
    assert saved["port"] == "8720"
    assert saved["muteGroups"] == "123"  # 原有配置不丢


def test_sticker_token_resolves_from_llbot_exe(tmp_path):
    from integrations import sticker_hub
    exe = _make_fake_llbot(tmp_path / "LLBotBox")
    token, err = sticker_hub.resolve_token({"llbotExe": str(exe)})
    assert err == "" and token
    assert len(token) == 64
