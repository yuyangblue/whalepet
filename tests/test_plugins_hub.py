# -*- coding: utf-8 -*-
import json

from integrations.plugins_hub import PluginsHub

def test_plugins_hub_hides_secrets_and_reads_manifest_without_code(tmp_path):
    plugin_dir = tmp_path / "plugins" / "demo"
    plugin_dir.mkdir(parents=True)
    (plugin_dir / "plugin.json").write_text(json.dumps({
        "id": "demo",
        "name": "演示插件",
        "desc": "只靠 manifest 展示",
        "version": "1.2",
        "kind": "tool",
        "defaultOn": True,
        "permissions": ["tool", "net"],
        "config": [
            {"key": "port", "label": "端口", "type": "number", "default": 8720},
            {"key": "endpoint", "label": "接口", "default": "http://127.0.0.1"},
            {"key": "authToken", "label": "令牌", "secret": True, "default": ""},
            {"key": "passwordField", "label": "密码", "type": "password", "default": ""},
        ],
    }, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "plugins.json").write_text(json.dumps({
        "on": {"demo": False},
        "cfg": {"demo": {
            "port": 9000,
            "authToken": "SECRET_TOKEN",
            "passwordField": "SECRET_PASSWORD",
        }},
    }, ensure_ascii=False), encoding="utf-8")

    broken = tmp_path / "plugins" / "broken"
    broken.mkdir()
    (broken / "plugin.json").write_text("{bad json", encoding="utf-8")

    hub = PluginsHub(tmp_path, "secret", [tmp_path / "plugins"])
    auth = {"X-Study-Token": "secret"}

    assert hub.handle("GET", "/api/plugins/list")[0] == 401
    status, _, body = hub.handle("GET", "/api/plugins/list", headers=auth)
    raw = body.decode("utf-8")
    data = json.loads(raw)

    assert status == 200 and data["ok"] is True and data["readOnly"] is True
    assert data["total"] == 2 and data["onCount"] == 0
    assert "SECRET_TOKEN" not in raw and "SECRET_PASSWORD" not in raw
    demo = next(item for item in data["items"] if item["id"] == "demo")
    assert demo["on"] is False and demo["valid"] is True
    config = {entry["key"]: entry for entry in demo["config"]}
    assert config["port"]["value"] == 9000
    assert config["endpoint"]["value"] == "http://127.0.0.1"
    assert config["authToken"]["secret"] is True
    assert config["authToken"]["hasValue"] is True
    assert "value" not in config["authToken"]
    assert config["passwordField"]["hasValue"] is True
    assert "value" not in config["passwordField"]
    broken_item = next(item for item in data["items"] if item["id"] == "broken")
    assert broken_item["valid"] is False and broken_item["error"]

    assert hub.handle("POST", "/api/plugins/list", headers=auth)[0] == 405
    assert hub.handle("GET", "/api/plugins/nope", headers=auth)[0] == 404


def test_plugins_hub_toggle_and_config_write(tmp_path):
    plugin_dir = tmp_path / "plugins" / "demo"
    plugin_dir.mkdir(parents=True)
    (plugin_dir / "plugin.json").write_text(json.dumps({
        "id": "demo",
        "name": "Demo",
        "kind": "tool",
        "config": [
            {"key": "greeting", "label": "问候", "type": "text", "default": "hey"},
            {"key": "apiKey", "label": "密钥", "type": "password", "secret": True},
        ],
        "permissions": [],
    }, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "plugins.json").write_text(json.dumps({
        "on": {"demo": False}, "cfg": {"demo": {"greeting": "hi"}}, "other": "KEEP",
    }, ensure_ascii=False), encoding="utf-8")

    hub = PluginsHub(tmp_path, "secret", [tmp_path / "plugins"])
    auth = {"X-Study-Token": "secret"}

    status, _, body = hub.handle(
        "POST", "/api/plugins/toggle",
        body=json.dumps({"pid": "demo", "on": True}).encode(), headers=auth)
    data = json.loads(body)
    assert status == 200 and data["ok"] is True
    saved = json.loads((tmp_path / "plugins.json").read_text(encoding="utf-8"))
    assert saved["on"]["demo"] is True and saved["other"] == "KEEP"

    status, _, body = hub.handle("POST", "/api/plugins/config", body=json.dumps({
        "pid": "demo", "patch": {"greeting": "hello", "apiKey": "leak", "nope": "x"},
    }).encode(), headers=auth)
    data = json.loads(body)
    assert status == 200 and data["accepted"] == ["greeting"]
    assert {row["key"] for row in data["rejected"]} == {"apiKey", "nope"}
    saved = json.loads((tmp_path / "plugins.json").read_text(encoding="utf-8"))
    assert saved["cfg"]["demo"]["greeting"] == "hello"
    assert "apiKey" not in saved["cfg"]["demo"]
    assert saved["other"] == "KEEP"

    assert hub.handle("POST", "/api/plugins/toggle", body=b"{}")[0] == 401
    assert hub.handle("POST", "/api/plugins/toggle",
                      body=json.dumps({"pid": "zzz", "on": True}).encode(), headers=auth)[0] == 404
    assert hub.handle("POST", "/api/plugins/config", body=b"xx", headers=auth)[0] == 400
