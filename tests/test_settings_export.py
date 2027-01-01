# -*- coding: utf-8 -*-
"""设置页全量导出 / 诊断包 / 定位 / 静态文件暴露收口。"""
import json
import socket
import zipfile

from chat.chat_store import ChatStore

from domain.domain_store import DomainStore
from app.settings_hub import SettingsHub
from core.static_server import static_allowed

def _hub(tmp_path):
    app = tmp_path / "app"
    app.mkdir()
    ds = DomainStore(app / "domain.db", data_path=app / "data.json")
    cs = ChatStore(app / "chat.db")
    return SettingsHub(app, "tok", domain_store=ds, chat_store=cs, version="0.1.0"), app, ds, cs


def _call(hub, method, path, payload=None):
    body = json.dumps(payload or {}).encode("utf-8") if payload is not None else b""
    status, _ctype, data = hub.handle(method, path, body,
                                      {"X-Study-Token": "tok"}, {})
    return status, json.loads(data.decode("utf-8"))


def test_export_and_diagnostics_zip_created_with_redaction(tmp_path):
    hub, app, ds, cs = _hub(tmp_path)
    (app / "data.json").write_text(json.dumps({
        "chatCfg": {"base": "https://api.deepseek.com", "key": "sk-secret-123"},
        "note": "C:\\Users\\alice\\secret.txt",
    }), encoding="utf-8")
    cs.append([{"role": "user", "text": "你好", "at": "2026-12-30T10:00:00"}])

    status, res = _call(hub, "POST", "/api/settings/export")
    assert status == 200 and res["ok"]
    out = app / "exports" / ("WhalePet-export-" + res["manifest"]["generated_at"][:10].replace("-", "") + ".zip")
    assert out.is_file()
    with zipfile.ZipFile(out) as zf:
        names = zf.namelist()
        assert "chat/messages.md" in names and "meta/manifest.json" in names
        assert "你好" in zf.read("chat/messages.md").decode("utf-8")
        snapshot = zf.read("learn/data.json").decode("utf-8")
        assert "sk-secret-123" not in snapshot
        assert "<本地路径>" in snapshot

    status, diag = _call(hub, "POST", "/api/settings/diagnostics")
    assert status == 200 and diag["ok"]
    assert (app / "diagnostics").is_dir()
    with zipfile.ZipFile(diag["path"]) as zf:
        assert "meta/system.json" in zf.namelist()
        assert "db/domain.json" in zf.namelist()


def test_reveal_only_allows_export_dirs(tmp_path, monkeypatch):
    hub, app, _ds, _cs = _hub(tmp_path)
    good = app / "exports" / "demo.zip"
    good.parent.mkdir(parents=True, exist_ok=True)
    good.write_bytes(b"PK")
    # 测试里不能真的拉起资源管理器，否则每次跑 pytest 都会弹窗选中 demo.zip
    opened = []
    monkeypatch.setattr(
        "app.settings_hub.subprocess.Popen",
        lambda args, *a, **k: opened.append(list(args)),
    )
    assert _call(hub, "POST", "/api/settings/export/reveal", {"path": str(good)})[1]["ok"]
    assert len(opened) == 1 and opened[0][0] == "explorer" and "demo.zip" in opened[0][1]

    bad = app / "data.json"
    bad.write_text("{}", encoding="utf-8")
    assert not _call(hub, "POST", "/api/settings/export/reveal", {"path": str(bad)})[1]["ok"]
    assert not _call(hub, "POST", "/api/settings/export/reveal",
                     {"path": str(app / "exports" / "missing.zip")})[1]["ok"]
    assert len(opened) == 1
    assert _call(hub, "GET", "/api/settings/export")[0] == 405


def test_static_allowed_blocks_secrets_and_allows_assets():
    assert static_allowed("/index.html")
    assert static_allowed("/assets/model/whale.moc3")
    assert static_allowed("/study/main.js")
    assert not static_allowed("/data.json")
    assert not static_allowed("/chatkey.bin")
    assert not static_allowed("/domain.db")
    assert not static_allowed("/exports/WhalePet-export-20261230.zip")
    assert not static_allowed("/diagnostics/糯米诊断_20261230.zip")
    assert not static_allowed("/../data.json")
    assert not static_allowed("/main.py")
    assert not static_allowed("/.git/config")


def _raw(port, request):
    sock = socket.create_connection(("127.0.0.1", port), timeout=5)
    sock.sendall(request)
    data = b""
    try:
        while True:
            chunk = sock.recv(4096)
            if not chunk:
                break
            data += chunk
    except socket.timeout:
        pass
    sock.close()
    return data


def test_static_server_rejects_secret_file(tmp_path):
    from core.static_server import start_local_server
    (tmp_path / "data.json").write_text('{"secret":"x"}', encoding="utf-8")
    (tmp_path / "hello.html").write_text("<b>ok</b>", encoding="utf-8")
    port = start_local_server(tmp_path, preferred_port=19166)
    denied = _raw(port, b"GET /data.json HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n")
    assert b"403" in denied.split(b"\r\n", 1)[0]
    assert b"secret" not in denied
    ok = _raw(port, b"GET /hello.html HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n")
    assert b"200" in ok.split(b"\r\n", 1)[0]
    assert b"<b>ok</b>" in ok
