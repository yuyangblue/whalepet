# -*- coding: utf-8 -*-
"""Tauri 一键更新：清单比版本/验签、下载校验、NSIS 安装包与 zip 暂存、替换重启脚本。"""
import hashlib
import json
import zipfile

from core import tauri_updater as tu
from core.version import APP_VERSION
from app.settings_hub import SettingsHub


def _zip(path, files):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, blob in files.items():
            zf.writestr(name, blob)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _keypair():
    from Crypto.PublicKey import RSA

    key = RSA.generate(2048)
    return key.export_key().decode("ascii"), key.publickey().export_key().decode("ascii")


def _setup_exe(path):
    blob = b"MZ" + b"0" * 4096
    path.write_bytes(blob)
    return hashlib.sha256(blob).hexdigest()


def test_check_local_manifest_version_compare(tmp_path):
    man = tmp_path / "latest.json"
    man.write_text(json.dumps({
        "version": "v306", "tauriVersion": "0.1.1",
        "url": "C:/tmp/update.zip", "sha256": "abc", "notes": "测试新版",
    }), encoding="utf-8")
    res = tu.check("file:" + str(man), current_version="0.1.0")
    assert res["ok"] and res["newer"] and res["version"] == "0.1.1"
    assert res["notes"] == "测试新版" and res["sha256"] == "abc"
    assert res["src"] == "local" and res["kind"] == "zip"
    same = tu.check(str(man), current_version="0.1.1")
    assert same["ok"] and same["upToDate"] and not same["newer"]
    bad = tu.check(str(tmp_path / "missing.json"))
    assert not bad["ok"]


def test_remote_manifest_requires_valid_signature(tmp_path, monkeypatch):
    """远程清单必须有发布私钥签名；缺签名/被篡改/换公钥都拒绝。"""
    priv, pub = _keypair()
    orig_pub = tu.UPDATE_PUBLIC_KEY_PEM
    monkeypatch.setattr(tu, "UPDATE_PUBLIC_KEY_PEM", pub)
    body = {
        "version": APP_VERSION, "tauriVersion": APP_VERSION,
        "url": "https://example.test/whalepet_%s_x64-setup.exe" % APP_VERSION,
        "sha256": "a" * 64, "size": 2000000, "notes": "远程测试",
        "changelog": ["修了更新签名", "主窗设置页"],
    }
    signed = tu.sign_manifest_dict(body, priv)
    assert tu.verify_manifest_signature(signed)
    tampered = dict(signed, notes="被中间人改过")
    assert not tu.verify_manifest_signature(tampered)
    assert not tu.verify_manifest_signature(dict(body))

    remote = "https://raw.githubusercontent.com/yuyangblue/whalepet/main/tauri-latest.json"
    monkeypatch.setattr(tu, "_read_manifest",
                        lambda url, timeout=20.0: (body, remote, ""))
    res = tu.check(remote, current_version="0.1.9")
    assert not res["ok"] and "签名" in res["err"]

    monkeypatch.setattr(tu, "_read_manifest",
                        lambda url, timeout=20.0: (tampered, remote, ""))
    assert not tu.check(remote, current_version="0.1.9")["ok"]

    monkeypatch.setattr(tu, "_read_manifest",
                        lambda url, timeout=20.0: (signed, remote, ""))
    ok = tu.check(remote, current_version="0.1.9")
    assert ok["ok"] and ok["newer"] and ok["signed"] and ok["src"] == "remote"
    assert ok["changelog"] == ["修了更新签名", "主窗设置页"]
    assert ok["kind"] == "setup"
    # 换回内置的发布公钥（不是这对临时密钥）验签失败
    monkeypatch.setattr(tu, "UPDATE_PUBLIC_KEY_PEM", orig_pub)
    assert not tu.verify_manifest_signature(signed)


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
    assert ok["ok"] and ok["version"] == "0.1.1" and ok["hasSidecar"] and ok["kind"] == "zip"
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


def test_stage_nsis_setup_exe_and_apply_setup_script(tmp_path, monkeypatch):
    """官方 Release 的 NSIS 安装包：校验后暂存，并生成静默安装 + 重启脚本。"""
    app = tmp_path / "app"
    app.mkdir()
    setup = tmp_path / "whalepet_0.2.0_x64-setup.exe"
    sha = _setup_exe(setup)
    man = tmp_path / "latest.json"
    man.write_text(json.dumps({
        "version": APP_VERSION, "tauriVersion": APP_VERSION,
        "url": str(setup), "sha256": sha, "size": setup.stat().st_size,
        "notes": "正式安装包",
    }), encoding="utf-8")

    staged = tu.stage(str(man), app_dir=app)
    assert staged["ok"] and staged["kind"] == "setup"
    assert staged["setup"].endswith("pkg-setup.exe")
    assert staged["bytes"] == setup.stat().st_size

    target = tmp_path / "install"
    target.mkdir()
    (target / "whalepet-tauri.exe").write_bytes(b"MZ")
    seen = {}
    monkeypatch.setattr(tu, "_spawn_hidden", lambda args: seen.update(args=args))
    res = tu.apply_setup(staged["setup"], 4321, target, app_dir=app)
    assert res["ok"] and res["kind"] == "setup"
    ps = (app / "update" / "apply_setup.ps1").read_text(encoding="utf-8-sig")
    assert "Get-Process -Id $ProcId" in ps
    assert 'ArgumentList "/S"' in ps and "Start-Process -FilePath $Setup" in ps
    assert "Start-Process -FilePath $Exe" in ps
    assert "whalepet-sidecar" in ps
    args = seen["args"]
    assert "-ProcId" in args and "4321" in args and str(target) in args
    assert "-InstallDirArg" in args and "/D=%s" % target in args

    # 默认安装目录（%LOCALAPPDATA%\糯米）不加 /D=，让 NSIS 静默升级原位置
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    default_dir = tmp_path / tu.DEFAULT_INSTALL_DIR_NAME
    default_dir.mkdir()
    (default_dir / "whalepet-tauri.exe").write_bytes(b"MZ")
    seen.clear()
    res2 = tu.apply_setup(staged["setup"], 1, default_dir, app_dir=app)
    assert res2["ok"]
    assert "-InstallDirArg" not in seen["args"]

    # 伪装成 exe 但不是 PE → 拒绝
    bad = tmp_path / "bad-setup.exe"
    bad.write_bytes(b"not-an-exe")
    bad_man = tmp_path / "bad.json"
    bad_man.write_text(json.dumps({
        "version": "9.9.9", "url": str(bad),
        "sha256": hashlib.sha256(b"not-an-exe").hexdigest(),
    }), encoding="utf-8")
    assert "Windows 安装程序" in tu.stage(str(bad_man), app_dir=app)["err"]


def test_install_dispatches_setup_and_zip(tmp_path, monkeypatch):
    app = tmp_path / "app"
    app.mkdir()
    target = tmp_path / "install"
    target.mkdir()
    (target / "whalepet-tauri.exe").write_bytes(b"MZ")
    spawned = []
    monkeypatch.setattr(tu, "_spawn_hidden", lambda args: spawned.append(args))

    setup = tmp_path / "whalepet_x64-setup.exe"
    _setup_exe(setup)
    man = tmp_path / "m.json"
    man.write_text(json.dumps({
        "version": "0.3.0", "tauriVersion": "0.3.0",
        "url": str(setup), "sha256": hashlib.sha256(setup.read_bytes()).hexdigest(),
        "size": setup.stat().st_size, "notes": "n", "changelog": ["c1"],
    }), encoding="utf-8")
    res = tu.install(str(man), pid=7, target=str(target), app_dir=app)
    assert res["ok"] and res["kind"] == "setup" and res["changelog"] == ["c1"]
    assert (app / "update" / "apply_setup.ps1").is_file()

    pkg = tmp_path / "pkg.zip"
    sha = _zip(pkg, {"whalepet-tauri.exe": b"MZ" + b"0" * 1024})
    man.write_text(json.dumps({
        "version": "0.3.1", "tauriVersion": "0.3.1",
        "url": str(pkg), "sha256": sha, "size": pkg.stat().st_size,
    }), encoding="utf-8")
    spawned.clear()
    res2 = tu.install(str(man), pid=8, target=str(target), app_dir=app)
    assert res2["ok"] and res2["kind"] == "zip"
    assert (app / "update" / "apply_tauri.ps1").is_file()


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
    hub = SettingsHub(tmp_path / "app", "tok", version=APP_VERSION)
    app = hub.app_dir
    app.mkdir(parents=True)
    status, _ct, data = hub.handle("GET", "/api/settings/update", b"",
                                   {"X-Study-Token": "tok"}, {})
    body = json.loads(data.decode("utf-8"))
    assert status == 200 and body["version"] == APP_VERSION and body["manifest"]

    man = tmp_path / "m.json"
    man.write_text(json.dumps({"version": "v306", "tauriVersion": "9.9.9", "url": ""}), encoding="utf-8")
    status, _ct, data = hub.handle("POST", "/api/settings/update/check",
                                   json.dumps({"url": str(man)}).encode("utf-8"),
                                   {"X-Study-Token": "tok"}, {})
    body = json.loads(data.decode("utf-8"))
    assert status == 200 and body["newer"] and body["currentVersion"] == APP_VERSION

    # 非法 target 拒绝，避免任意目录覆盖
    status, _ct, data = hub.handle("POST", "/api/settings/update/install",
                                   json.dumps({"url": str(man), "pid": 42,
                                               "target": str(tmp_path)}).encode("utf-8"),
                                   {"X-Study-Token": "tok"}, {})
    assert status == 200 and not json.loads(data.decode("utf-8"))["ok"]
    assert hub.handle("GET", "/api/settings/update/install", b"",
                      {"X-Study-Token": "tok"}, {})[0] == 405


def test_build_manifest_uses_real_hash_and_size(tmp_path):
    pkg = tmp_path / "糯米_0.2.0_x64-setup.exe"
    pkg.write_bytes(b"MZ" + b"x" * (1024 * 1024))
    out = tmp_path / "tauri-latest.json"
    data = tu.build_manifest(
        pkg, "0.2.0", "https://example.test/0.2.0/pkg.exe",
        notes="测试发布", out=out, changelog=["条目一", "条目二"],
    )
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved == data
    assert data["sha256"] == hashlib.sha256(pkg.read_bytes()).hexdigest()
    assert data["size"] == pkg.stat().st_size
    assert data["tauriVersion"] == "0.2.0" and data["version"] == "0.2.0"
    assert data["changelog"] == ["条目一", "条目二"] and "signature" not in data
    res = tu.check(str(out), current_version="0.0.9")
    assert res["ok"] and res["newer"] and res["sha256"] == data["sha256"]
    assert res["upToDate"] is False


def test_build_manifest_can_sign_and_roundtrip(tmp_path):
    priv, pub = _keypair()
    pkg = tmp_path / "whalepet_0.2.0_x64-setup.exe"
    pkg.write_bytes(b"MZ" + b"x" * (1024 * 1024))
    data = tu.build_manifest(
        pkg, "0.2.0", "https://example.test/0.2.0/pkg.exe",
        notes="签名发布", private_key=priv, changelog=["签名清单"],
    )
    assert data.get("signature") and tu.verify_manifest_signature(data, pub)


def test_repo_manifest_is_valid_and_signed():
    from pathlib import Path

    man = Path(__file__).resolve().parents[1] / "tauri-latest.json"
    data = json.loads(man.read_text(encoding="utf-8"))
    assert data["tauriVersion"] == data["version"] == APP_VERSION
    assert len(data["sha256"]) == 64 and data["size"] > 1024 * 1024
    assert data["url"] == (
        "https://github.com/yuyangblue/whalepet/releases/download/%s/whalepet_%s_x64-setup.exe"
        % (APP_VERSION, APP_VERSION))
    assert tu.verify_manifest_signature(data), "仓库清单必须带发布私钥签名"
    res = tu.check(str(man), current_version=APP_VERSION)
    assert res["ok"] and res["upToDate"] and res["signed"]
    newer = tu.check(str(man), current_version="0.1.0")
    assert newer["ok"] and newer["newer"]
