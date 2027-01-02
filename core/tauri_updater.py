# -*- coding: utf-8 -*-
"""糯米 Tauri 版一键更新：清单检查（签名校验）/ 下载校验 / 暂存 / 替换重启。

支持两种更新包：
- NSIS 安装包（.exe，官方 Release 资产）：下载 → 校验 SHA-256 → 静默 `/S` 安装 → 重新拉起主程序；
- 便携 zip 包（旧格式 / 本地测试）：下载 → 校验 → 解压暂存 → robocopy 覆盖。

清单示例（tauri-latest.json）：
    {"version": "0.2.0", "tauriVersion": "0.2.0",
     "url": "https://.../whalepet_0.2.0_x64-setup.exe", "sha256": "...",
     "size": 123456, "notes": "更新说明", "changelog": ["...", "..."],
     "signature": "<RSA-SHA256 对规范化清单体的 base64 签名>"}

远程清单必须带有效签名；本地文件（file: 或盘符路径，测试/内网分发用）可免签名。
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import urllib.request
import zipfile
from pathlib import Path

from core import updater
from core.version import APP_VERSION

DEFAULT_MANIFEST = (
    "https://raw.githubusercontent.com/yuyangblue/whalepet/main/tauri-latest.json"
)
MAX_PKG_BYTES = 120 * 1024 * 1024
MIN_PKG_BYTES = 1024 * 1024
DEFAULT_INSTALL_DIR_NAME = "糯米"

# 发布清单验签公钥（私钥只保存在发布者本机，不入库）。
UPDATE_PUBLIC_KEY_PEM = """-----BEGIN PUBLIC KEY-----
MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAqkP3QsZdP7o1LSo1NH+E
sEhBVc7NfneqckCRFwL86B2bDedpwJUGxwomU1nV+3Mdlq22rPlRK0WEhvn1gn5h
u2sgWpdQ6U6znqlBW4rRlllV/oBhMHhBkNE7HOfTZBUowd1NB/EH/vkq2BRNxtKE
S7Dwq2JSEGcLIpAc8tdjZ/RbjJhU9VuRasajkCNSDN1UE9KRxLATgxsvCSEV1p7R
ehk3+fhCmqf4PV7ow49AMS+cWykA+pENimkIdPmXeBsIPU52liqO9m/J2h04/prm
MVlnx2eP183TTzBzDfIm/l6loXsbpi/ihygxh0W/YFJT5JdvGhyx5Uw7FwO2Wgdq
AwIDAQAB
-----END PUBLIC KEY-----"""


def _ver_key(v):
    nums = re.findall(r"\d+", str(v or ""))
    return tuple(int(x) for x in (nums[:3] if nums else [0]))


def _is_local_source(via: str) -> bool:
    v = str(via or "").strip()
    return (
        v.startswith("file:")
        or bool(re.match(r"^[a-zA-Z]:[\\/]", v))
        or v.startswith("\\\\")
    )


def manifest_signing_bytes(data: dict) -> bytes:
    """规范化待签名内容：去掉 signature 字段，按 key 排序后紧凑 JSON（UTF-8）。"""
    body = {k: v for k, v in (data or {}).items() if k != "signature"}
    return json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sign_manifest_dict(data: dict, private_key_pem) -> dict:
    """对清单做 RSA-SHA256 签名，返回带 signature 字段的新清单。"""
    from Crypto.Hash import SHA256
    from Crypto.PublicKey import RSA
    from Crypto.Signature import pkcs1_15

    body = {k: v for k, v in (data or {}).items() if k != "signature"}
    key = RSA.import_key(private_key_pem)
    sig = pkcs1_15.new(key).sign(SHA256.new(manifest_signing_bytes(body)))
    out = dict(body)
    out["signature"] = base64.b64encode(sig).decode("ascii")
    return out


def verify_manifest_signature(data: dict, public_key_pem: str | None = None) -> bool:
    """校验清单签名；缺少签名字段或验签失败都返回 False。"""
    sig_b64 = str((data or {}).get("signature") or "").strip()
    if not sig_b64:
        return False
    key_pem = public_key_pem or UPDATE_PUBLIC_KEY_PEM
    try:
        from Crypto.Hash import SHA256
        from Crypto.PublicKey import RSA
        from Crypto.Signature import pkcs1_15

        sig = base64.b64decode(sig_b64, validate=True)
        key = RSA.import_key(key_pem)
        pkcs1_15.new(key).verify(SHA256.new(manifest_signing_bytes(data)), sig)
        return True
    except Exception:  # noqa: BLE001
        return False


def _read_manifest(url: str, timeout: float = 20.0):
    """读清单，支持 raw.githubusercontent ↔ jsDelivr 镜像回退与本地文件。"""
    last_err = ""
    for cand in updater._url_mirrors(url or DEFAULT_MANIFEST):
        try:
            if cand.startswith("file:"):
                p = Path(urllib.request.url2pathname(cand[5:]))
                data = json.loads(p.read_text(encoding="utf-8"))
            elif re.match(r"^[a-zA-Z]:[\\/]", cand):
                data = json.loads(Path(cand).read_text(encoding="utf-8"))
            else:
                req = urllib.request.Request(
                    cand, headers={"User-Agent": "WhalePet-Tauri/%s" % APP_VERSION}
                )
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8", "ignore"))
            if isinstance(data, dict) and data.get("version"):
                return data, cand, ""
        except Exception as exc:  # noqa: BLE001
            last_err = repr(exc)[:160]
    return None, "", last_err


def check(url: str = "", current_version: str = APP_VERSION) -> dict:
    """读清单 + 验签 + 比版本；不下载安装包。"""
    target = str(url or "").strip() or DEFAULT_MANIFEST
    data, via, err = _read_manifest(target)
    if data is None:
        return {"ok": False, "err": "更新清单没读到：%s" % (err or "地址无效")}
    local = _is_local_source(via)
    signed = verify_manifest_signature(data)
    if not local and not signed:
        return {"ok": False, "err": "更新清单签名校验没通过，已拒绝更新（清单需由发布私钥签名）"}
    ver = str(data.get("tauriVersion") or data.get("version") or "")
    if not ver or not re.search(r"\d", ver):
        return {"ok": False, "err": "清单里没有有效的 version 字段"}
    cur = str(current_version or APP_VERSION)
    newer = _ver_key(ver) > _ver_key(cur)
    pkg_url = str(data.get("url") or "")
    sha = str(data.get("sha256") or "").strip().lower()
    if not local and (not pkg_url or len(sha) != 64):
        return {"ok": False, "err": "清单缺少 url 或 sha256，已拒绝更新"}
    path_part = pkg_url.lower().split("?", 1)[0]
    kind = "setup" if (path_part.endswith(".exe") or str(data.get("kind") or "") == "setup") else "zip"
    raw_changelog = data.get("changelog")
    changelog = []
    if isinstance(raw_changelog, list):
        changelog = [str(x).strip()[:300] for x in raw_changelog if str(x).strip()][:20]
    return {
        "ok": True,
        "version": ver,
        "currentVersion": cur,
        "newer": newer,
        "upToDate": not newer,
        "notes": str(data.get("notes") or "")[:400],
        "changelog": changelog,
        "size": int(data.get("size") or 0),
        "url": pkg_url,
        "sha256": sha,
        "kind": kind,
        "signed": signed,
        "src": "local" if local else "remote",
    }


def _download(url: str, dst: Path, timeout: float = 120.0) -> None:
    """下载更新包，限制大小，支持镜像回退。"""
    last_err = ""
    for cand in updater._url_mirrors(url):
        try:
            if cand.startswith("file:"):
                src = Path(urllib.request.url2pathname(cand[5:]))
                if not src.is_file():
                    raise FileNotFoundError(str(src))
                shutil.copyfile(src, dst)
                return
            if re.match(r"^[a-zA-Z]:[\\/]", cand):
                shutil.copyfile(Path(cand), dst)
                return
            req = urllib.request.Request(
                cand, headers={"User-Agent": "WhalePet-Tauri/%s" % APP_VERSION}
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                with dst.open("wb") as handle:
                    shutil.copyfileobj(resp, handle, 262144)
            if MIN_PKG_BYTES <= dst.stat().st_size <= MAX_PKG_BYTES:
                return
            raise ValueError("更新包大小异常：%d bytes" % dst.stat().st_size)
        except Exception as exc:  # noqa: BLE001
            last_err = repr(exc)[:160]
            dst.unlink(missing_ok=True)
    raise RuntimeError("下载更新包失败：%s" % (last_err or "地址无效"))


def stage(url: str = "", app_dir: Path | str | None = None,
          expected_sha256: str = "") -> dict:
    """下载 + 校验 + 按包类型暂存：zip 解压到 staging；NSIS 安装包留在 update/ 下。"""
    app = Path(app_dir) if app_dir else Path.home() / "AppData" / "Roaming" / "WhalePet"
    upd = app / "update"
    upd.mkdir(parents=True, exist_ok=True)
    stage_dir = upd / "stage"
    try:
        info = check(url)
        if not info.get("ok"):
            return info
        pkg_url = str(info.get("url") or "")
        if not pkg_url:
            return {"ok": False, "err": "清单里没有 url 字段"}
        kind = str(info.get("kind") or "zip")
        pkg = upd / ("pkg-setup.exe" if kind == "setup" else "pkg.zip")
        for old in (upd / "pkg.zip", upd / "pkg-setup.exe"):
            if old != pkg:
                old.unlink(missing_ok=True)
        _download(pkg_url, pkg)
        want = str(expected_sha256 or info.get("sha256") or "").strip().lower()
        if want:
            got = hashlib.sha256(pkg.read_bytes()).hexdigest()
            if got != want:
                pkg.unlink(missing_ok=True)
                return {"ok": False, "err": "包的 sha256 与清单不符，已删掉"}
        elif info.get("src") != "local":
            pkg.unlink(missing_ok=True)
            return {"ok": False, "err": "清单没有 sha256，不能校验安装包"}
        base = {
            "ok": True,
            "version": info["version"],
            "bytes": pkg.stat().st_size,
            "kind": kind,
            "notes": info.get("notes") or "",
            "changelog": info.get("changelog") or [],
        }
        if kind == "setup":
            if pkg.read_bytes()[:2] != b"MZ":
                pkg.unlink(missing_ok=True)
                return {"ok": False, "err": "更新包不是 Windows 安装程序，已删掉"}
            return {**base, "setup": str(pkg)}
        shutil.rmtree(stage_dir, ignore_errors=True)
        stage_dir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(str(pkg)) as zf:
            for name in zf.namelist():
                if name.startswith("/") or ".." in Path(name).parts:
                    shutil.rmtree(stage_dir, ignore_errors=True)
                    return {"ok": False, "err": "包里有可疑路径，已拒绝"}
            zf.extractall(str(stage_dir))
        root = _pkg_root(stage_dir)
        if root is None:
            return {"ok": False, "err": "包里没找到 whalepet-tauri.exe，确认是糯米更新包"}
        return {**base, "root": str(root), "hasSidecar": (root / "sidecar").is_dir()}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "err": str(exc)[:180]}


def _pkg_root(root: Path):
    if (root / "whalepet-tauri.exe").exists():
        return root
    try:
        for sub in sorted(root.iterdir()):
            if sub.is_dir() and (sub / "whalepet-tauri.exe").exists():
                return sub
    except OSError:
        pass
    return None


def _powershell_exe() -> Path:
    ps_exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    if not ps_exe.exists():
        ps_exe = Path("powershell.exe")
    return ps_exe


def _spawn_hidden(args: list[str]) -> None:
    subprocess.Popen(
        args,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200),
        close_fds=True,
    )


UPD_PS1 = r'''
param([int]$ProcId,[string]$Stage,[string]$Target,[string]$Exe,[string]$Log)
$ErrorActionPreference = "Continue"
function Verdict([string]$s) { try { Set-Content -LiteralPath $Log -Value $s -Encoding UTF8 } catch {} }
try {
  $waited = 0.0
  while ($waited -lt 90) {
    if (-not (Get-Process -Id $ProcId -ErrorAction SilentlyContinue)) { break }
    Start-Sleep -Milliseconds 400
    $waited += 0.4
  }
  Start-Sleep -Milliseconds 700
  # 清掉可能残留的 sidecar 进程，否则 sidecar\_internal 里的 dll 会锁住覆盖
  Get-Process whalepet-sidecar -ErrorAction SilentlyContinue |
    Where-Object { $_.Path -like "$Target\sidecar\*" } |
    Stop-Process -Force -ErrorAction SilentlyContinue
  Start-Sleep -Milliseconds 500
  $ok = $false; $code = 0
  for ($i = 0; $i -lt 8; $i++) {
    robocopy $Stage $Target /E /R:2 /W:1 /NFL /NDL /NJH /NJS /NP | Out-Null
    $code = $LASTEXITCODE
    if ($code -lt 8) { $ok = $true; break }
    Start-Sleep -Seconds 2
  }
  if ($ok) { Verdict ("OK " + (Get-Date -Format "yyyy-MM-dd HH:mm:ss")) }
  else { Verdict ("FAIL robocopy=" + $code) }
  if ($ok) { Start-Process -FilePath $Exe -WorkingDirectory $Target }
  if ($ok) {
    Remove-Item -LiteralPath $Stage -Recurse -Force -ErrorAction SilentlyContinue
  }
} catch {
  Verdict ("ERROR " + $_.Exception.Message)
} finally {
  Remove-Item -LiteralPath $MyInvocation.MyCommand.Path -Force -ErrorAction SilentlyContinue
}
'''

SETUP_PS1 = r'''
param([int]$ProcId,[string]$Setup,[string]$Target,[string]$Exe,[string]$Log,[string]$InstallDirArg)
$ErrorActionPreference = "Continue"
function Verdict([string]$s) { try { Set-Content -LiteralPath $Log -Value $s -Encoding UTF8 } catch {} }
try {
  $waited = 0.0
  while ($waited -lt 90) {
    if (-not (Get-Process -Id $ProcId -ErrorAction SilentlyContinue)) { break }
    Start-Sleep -Milliseconds 400
    $waited += 0.4
  }
  Start-Sleep -Milliseconds 700
  Get-Process whalepet-sidecar -ErrorAction SilentlyContinue |
    Where-Object { $_.Path -like "$Target\sidecar\*" } |
    Stop-Process -Force -ErrorAction SilentlyContinue
  Get-Process whalepet-tauri -ErrorAction SilentlyContinue |
    Where-Object { $_.Path -like "$Target\*" } |
    Stop-Process -Force -ErrorAction SilentlyContinue
  Start-Sleep -Milliseconds 900
  $code = -1
  for ($i = 0; $i -lt 3; $i++) {
    if ($InstallDirArg) {
      $install = Start-Process -FilePath $Setup -ArgumentList @("/S", $InstallDirArg) -PassThru -Wait
    } else {
      $install = Start-Process -FilePath $Setup -ArgumentList "/S" -PassThru -Wait
    }
    $code = $install.ExitCode
    if ($code -eq 0) { break }
    Start-Sleep -Seconds 2
  }
  if ($code -eq 0 -and (Test-Path -LiteralPath $Exe)) {
    Verdict ("OK " + (Get-Date -Format "yyyy-MM-dd HH:mm:ss"))
    Start-Process -FilePath $Exe -WorkingDirectory $Target
  } else {
    Verdict ("FAIL install=" + $code)
  }
} catch {
  Verdict ("ERROR " + $_.Exception.Message)
} finally {
  Remove-Item -LiteralPath $Setup -Force -ErrorAction SilentlyContinue
  Remove-Item -LiteralPath $MyInvocation.MyCommand.Path -Force -ErrorAction SilentlyContinue
}
'''


def apply(root: Path | str, pid: int, target: Path | str,
          app_dir: Path | str | None = None) -> dict:
    """写并拉起独立 PowerShell：等主进程退出 → 覆盖文件 → 重启（zip 便携包路径）。"""
    stage_root = Path(root)
    exe_dir = Path(target)
    exe = exe_dir / "whalepet-tauri.exe"
    if not (stage_root / "whalepet-tauri.exe").is_file():
        return {"ok": False, "err": "暂存目录里没有 whalepet-tauri.exe"}
    if not exe.exists():
        return {"ok": False, "err": "当前目录里没有 whalepet-tauri.exe，不能自更新"}
    app = Path(app_dir) if app_dir else Path.home() / "AppData" / "Roaming" / "WhalePet"
    upd = app / "update"
    upd.mkdir(parents=True, exist_ok=True)
    ps = upd / "apply_tauri.ps1"
    ps.write_text(UPD_PS1.strip() + "\n", encoding="utf-8-sig")
    log = upd / "last_result.txt"
    log.unlink(missing_ok=True)
    try:
        _spawn_hidden(
            [str(_powershell_exe()), "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-WindowStyle", "Hidden", "-File", str(ps),
             "-ProcId", str(int(pid)), "-Stage", str(stage_root),
             "-Target", str(exe_dir), "-Exe", str(exe), "-Log", str(log)]
        )
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "err": "起不来更新程序：%s" % repr(exc)[:120]}
    return {"ok": True, "pid": int(pid), "target": str(exe_dir)}


def apply_setup(setup: Path | str, pid: int, target: Path | str,
                app_dir: Path | str | None = None) -> dict:
    """写并拉起独立 PowerShell：等主进程退出 → 静默跑 NSIS 安装包 → 重启新版本。"""
    setup_path = Path(setup)
    exe_dir = Path(target)
    exe = exe_dir / "whalepet-tauri.exe"
    if not setup_path.is_file():
        return {"ok": False, "err": "暂存目录里没有更新安装包"}
    if not exe.exists():
        return {"ok": False, "err": "当前目录里没有 whalepet-tauri.exe，不能自更新"}
    app = Path(app_dir) if app_dir else Path.home() / "AppData" / "Roaming" / "WhalePet"
    upd = app / "update"
    upd.mkdir(parents=True, exist_ok=True)
    ps = upd / "apply_setup.ps1"
    ps.write_text(SETUP_PS1.strip() + "\n", encoding="utf-8-sig")
    log = upd / "last_result.txt"
    log.unlink(missing_ok=True)
    install_arg = ""
    local_app_data = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    try:
        is_default_dir = exe_dir.resolve() == (local_app_data / DEFAULT_INSTALL_DIR_NAME).resolve()
    except OSError:
        is_default_dir = False
    # 非默认目录（便携版）：用 /D= 指定安装目录；NSIS 要求 /D= 必须是最后一个参数且不加引号
    if not is_default_dir and " " not in str(exe_dir):
        install_arg = "/D=%s" % exe_dir
    cmd = [
        str(_powershell_exe()), "-NoProfile", "-ExecutionPolicy", "Bypass",
        "-WindowStyle", "Hidden", "-File", str(ps),
        "-ProcId", str(int(pid)), "-Setup", str(setup_path),
        "-Target", str(exe_dir), "-Exe", str(exe), "-Log", str(log),
    ]
    if install_arg:
        cmd += ["-InstallDirArg", install_arg]
    try:
        _spawn_hidden(cmd)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "err": "起不来更新程序：%s" % repr(exc)[:120]}
    return {"ok": True, "pid": int(pid), "target": str(exe_dir), "kind": "setup"}


def install(url: str = "", pid: int = 0, target: str = "",
            app_dir: Path | str | None = None) -> dict:
    """一键更新主入口：检查验签 → 下载 → 校验 → 暂存 → 拉起替换脚本（随后主程序退出）。"""
    staged = stage(url, app_dir=app_dir)
    if not staged.get("ok"):
        return staged
    if staged.get("kind") == "setup":
        res = apply_setup(staged["setup"], int(pid), target, app_dir=app_dir)
    else:
        res = apply(staged["root"], int(pid), target, app_dir=app_dir)
    if not res.get("ok"):
        return res
    return {"ok": True, "version": staged["version"], "bytes": staged["bytes"],
            "pid": int(pid), "target": str(target), "kind": staged.get("kind") or "zip",
            "notes": staged.get("notes") or "", "changelog": staged.get("changelog") or []}


def build_manifest(pkg: Path | str, version: str, url: str, notes: str = "",
                   out: Path | str | None = None, changelog: list | None = None,
                   private_key=None) -> dict:
    """从真实安装包生成发布清单；传 private_key（PEM）时同时签名。"""
    src = Path(pkg)
    if not src.is_file():
        raise FileNotFoundError(str(src))
    blob = src.read_bytes()
    if not (MIN_PKG_BYTES <= len(blob) <= MAX_PKG_BYTES):
        raise ValueError("安装包大小异常：%d bytes" % len(blob))
    data = {
        "tauriVersion": str(version),
        "version": str(version),
        "url": str(url),
        "sha256": hashlib.sha256(blob).hexdigest(),
        "size": len(blob),
        "notes": str(notes or "")[:400],
        "changelog": [str(x).strip() for x in (changelog or []) if str(x).strip()],
    }
    if private_key:
        data = sign_manifest_dict(data, private_key)
    if out is not None:
        dst = Path(out)
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                       encoding="utf-8")
    return data
