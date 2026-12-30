# -*- coding: utf-8 -*-
"""Tauri 一键更新：清单比版本、下载校验、解压暂存、替换重启脚本。"""
import hashlib
import json
import zipfile

from core import tauri_updater as tu
from app.settings_hub import SettingsHub

def _zip(path, files):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, blob in files.items():
            zf.writestr(name, blob)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_check_local_manifest_version_compare(tmp_path):
    man = tmp_path / "latest.json"
    man.write_text(json.dumps({
        "version": "v306", "tauriVersion": "0.1.1",
        "url": "C:/tmp/update.zip", "sha256": "abc", "notes": "测试新版",
    }), encoding="utf-8")
    res = tu.check("file:" + str(man), current_version="0.1.0")
    assert res["ok"] and res["newer"] and res["version"] == "0.1.1"
    assert res["notes"] == "测试新版" and res["sha256"] == "abc"
    same = tu.check(str(man), current_version="0.1.1")
    assert same["ok"] and same["upToDate"] and not same["newer"]
    bad = tu.check(str(tmp_path / "missing.json"))
    assert not bad["ok"]


def test_stage_validates_sha256_and_rejects_bad_pkg(tmp_path):
    app = tmp_path / "app"
    app.mkdir()
    pkg = tmp_path / "pkg.zip"
    sha = _zip(pkg, {"whalepet-tauri.exe": b"MZ" + b"0" * 2048,
                     "sidecar/whalepet-sidecar.exe": b"MZ" + b"1" * 2048})
    man = tmp_path / "latest.json"
    man.write_text(json.dumps({
        "version": "v306", "tauriVersion": "0.1.1",
        "url": str(pkg), "sha256": sha,
    }), encoding="utf-8")
    ok = tu.stage(str(man), app_dir=app)
    assert ok["ok"] and ok["version"] == "0.1.1" and ok["hasSidecar"]
    assert (app / "update" / "stage" / "whalepet-tauri.exe").is_file()

    bad_sha = dict(json.loads(man.read_text(encoding="utf-8")), sha256="0" * 64)
    man.write_text(json.dumps(bad_sha), encoding="utf-8")
    assert not tu.stage(str(man), app_dir=app)["ok"]

    evil = tmp_path / "evil.zip"
    _zip(evil, {"../escape.txt": b"bad", "whalepet-tauri.exe": b"MZ"})
    ev_man = tmp_path / "evil.json"
    ev_man.write_text(json.dumps({"version": "v999", "url": str(evil)}), encoding="utf-8")
    assert "可疑路径" in tu.stage(str(ev_man), app_dir=app)["err"]

    no_exe = tmp_path / "noexe.zip"
    _zip(no_exe, {"readme.txt": b"hello"})
    ne_man = tmp_path / "ne.json"
    ne_man.write_text(json.dumps({"version": "v999", "url": str(no_exe)}), encoding="utf-8")
    assert "whalepet-tauri.exe" in tu.stage(str(ne_man), app_dir=app)["err"]


def test_apply_writes_wait_robocopy_restart_script(tmp_path, monkeypatch):
    app = tmp_path / "app"
    target = tmp_path / "install"
    target.mkdir()
    (target / "whalepet-tauri.exe").write_bytes(b"MZ")
    stage = app / "update" / "stage"
    stage.mkdir(parents=True)
    (stage / "whalepet-tauri.exe").write_bytes(b"MZ")

    seen = {}
    monkeypatch.setattr(tu.subprocess, "Popen", lambda args, **kw: seen.update(args=args, kw=kw))
    res = tu.apply(stage, 12345, target, app_dir=app)
    assert res["ok"] and res["pid"] == 12345
    ps = app / "update" / "apply_tauri.ps1"
    text = ps.read_text(encoding="utf-8-sig")
    assert "Get-Process -Id $ProcId" in text
    assert "robocopy $Stage $Target" in text
    assert "Start-Process -FilePath $Exe" in text
    assert "-ProcId" in seen["args"] and "12345" in seen["args"]
    assert str(target) in seen["args"]


def test_settings_hub_update_routes(tmp_path):
    hub = SettingsHub(tmp_path / "app", "tok", version="0.1.0")
    app = hub.app_dir
    app.mkdir(parents=True)
    status, _ct, data = hub.handle("GET", "/api/settings/update", b"",
                                   {"X-Study-Token": "tok"}, {})
    body = json.loads(data.decode("utf-8"))
    assert status == 200 and body["version"] == "0.1.0" and body["manifest"]

    man = tmp_path / "m.json"
    man.write_text(json.dumps({"version": "v306", "tauriVersion": "0.1.1", "url": ""}), encoding="utf-8")
    status, _ct, data = hub.handle("POST", "/api/settings/update/check",
                                   json.dumps({"url": str(man)}).encode("utf-8"),
                                   {"X-Study-Token": "tok"}, {})
    assert status == 200 and json.loads(data.decode("utf-8"))["newer"]

    # 非法 target 拒绝，避免任意目录覆盖
    status, _ct, data = hub.handle("POST", "/api/settings/update/install",
                                   json.dumps({"url": str(man), "pid": 42,
                                               "target": str(tmp_path)}).encode("utf-8"),
                                   {"X-Study-Token": "tok"}, {})
    assert status == 200 and not json.loads(data.decode("utf-8"))["ok"]
    assert hub.handle("GET", "/api/settings/update/install", b"",
                      {"X-Study-Token": "tok"}, {})[0] == 405


def test_build_manifest_uses_real_hash_and_size(tmp_path):
    pkg = tmp_path / "糯米_0.1.0_x64-setup.exe"
    pkg.write_bytes(b"MZ" + b"x" * (1024 * 1024))
    out = tmp_path / "tauri-latest.json"
    data = tu.build_manifest(
        pkg, "0.1.0", "https://example.test/0.1.0/pkg.exe",
        notes="测试发布", out=out,
    )
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved == data
    assert data["sha256"] == hashlib.sha256(pkg.read_bytes()).hexdigest()
    assert data["size"] == pkg.stat().st_size
    assert data["tauriVersion"] == "0.1.0" and data["version"] == "0.1.0"
    res = tu.check(str(out), current_version="0.0.9")
    assert res["ok"] and res["newer"] and res["sha256"] == data["sha256"]


def test_repo_manifest_is_valid():
    from pathlib import Path

    man = Path(__file__).resolve().parents[1] / "tauri-latest.json"
    data = json.loads(man.read_text(encoding="utf-8"))
    assert data["tauriVersion"] == data["version"] == "0.1.0"
    assert len(data["sha256"]) == 64 and data["size"] > 1024 * 1024
    assert data["url"].startswith("https://github.com/yuyangblue/whalepet/releases/download/")
    res = tu.check(str(man), current_version="0.1.0")
    assert res["ok"] and res["upToDate"]
