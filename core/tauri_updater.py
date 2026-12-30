# -*- coding: utf-8 -*-
"""糯米 Tauri 版一键更新：清单检查 / 下载校验 / 暂存 / 替换重启。

沿用旧 updater.py 的清单格式与镜像回退，但目标程序换成
`whalepet-tauri.exe` + `sidecar/`，由 Rust 传入主进程 PID 与安装目录。

清单示例（latest.json）：
    {"version": "v305", "url": ".../糯米_便携版_v305.zip", "sha256": "...",
     "tauriVersion": "0.1.1"}
`tauriVersion` 可选；没有时用 version 的数字段与当前 Tauri 版本比较。
"""
from __future__ import annotations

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

DEFAULT_MANIFEST = (
    "https://raw.githubusercontent.com/yuyangblue/whalepet/main/tauri-latest.json"
)
MAX_PKG_BYTES = 120 * 1024 * 1024
MIN_PKG_BYTES = 1024 * 1024


def _ver_key(v):
    nums = re.findall(r"\d+", str(v or ""))
    return tuple(int(x) for x in (nums[:3] if nums else [0]))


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
                    cand, headers={"User-Agent": "WhalePet-Tauri/0.1.0"}
                )
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8", "ignore"))
            if isinstance(data, dict) and data.get("version"):
                return data, cand, ""
        except Exception as exc:  # noqa: BLE001
            last_err = repr(exc)[:160]
    return None, "", last_err


def check(url: str = "", current_version: str = "0.1.0") -> dict:
    """只比版本，不下载包。"""
    target = str(url or "").strip() or DEFAULT_MANIFEST
    data, via, err = _read_manifest(target)
    if data is None:
        return {"ok": False, "err": "更新清单没读到：%s" % (err or "地址无效")}
    ver = str(data.get("tauriVersion") or data.get("version") or "")
    if not ver:
        return {"ok": False, "err": "清单里没有 version 字段"}
    newer = _ver_key(ver) > _ver_key(current_version)
    return {
        "ok": True,
        "version": ver,
        "newer": newer,
        "upToDate": not newer,
        "notes": str(data.get("notes") or "")[:200],
        "size": int(data.get("size") or 0),
        "url": str(data.get("url") or ""),
        "sha256": str(data.get("sha256") or ""),
        "src": "local" if (via.startswith("file:") or re.match(r"^[a-zA-Z]:[\\/]", via)) else "remote",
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
                cand, headers={"User-Agent": "WhalePet-Tauri/0.1.0"}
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
    """下载 + 校验 + 解压到 staging，返回暂存根目录。"""
    app = Path(app_dir) if app_dir else Path.home() / "AppData" / "Roaming" / "WhalePet"
    upd = app / "update"
    upd.mkdir(parents=True, exist_ok=True)
    pkg = upd / "pkg.zip"
    stage_dir = upd / "stage"
    try:
        info = check(url)
        if not info.get("ok"):
            return info
        pkg_url = str(info.get("url") or "")
        if not pkg_url:
            return {"ok": False, "err": "清单里没有 url 字段"}
        _download(pkg_url, pkg)
        want = str(expected_sha256 or info.get("sha256") or "").strip().lower()
        if want:
            got = hashlib.sha256(pkg.read_bytes()).hexdigest()
            if got != want:
                pkg.unlink(missing_ok=True)
                return {"ok": False, "err": "包的 sha256 与清单不符，已删掉"}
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
        return {"ok": True, "root": str(root), "version": info["version"],
                "bytes": pkg.stat().st_size, "hasSidecar": (root / "sidecar").is_dir()}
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


def apply(root: Path | str, pid: int, target: Path | str,
          app_dir: Path | str | None = None) -> dict:
    """写并拉起独立 PowerShell：等主进程退出 → 覆盖文件 → 重启。"""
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
    ps_exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    if not ps_exe.exists():
        ps_exe = Path("powershell.exe")
    try:
        subprocess.Popen(
            [str(ps_exe), "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-WindowStyle", "Hidden", "-File", str(ps),
             "-ProcId", str(int(pid)), "-Stage", str(stage_root),
             "-Target", str(exe_dir), "-Exe", str(exe), "-Log", str(log)],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200),
            close_fds=True,
        )
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "err": "起不来更新程序：%s" % repr(exc)[:120]}
    return {"ok": True, "pid": int(pid), "target": str(exe_dir)}


def install(url: str = "", pid: int = 0, target: str = "",
            app_dir: Path | str | None = None) -> dict:
    """一键更新主入口：检查 → 下载 → 校验 → 暂存 → 拉起替换脚本（随后主程序退出）。"""
    staged = stage(url, app_dir=app_dir)
    if not staged.get("ok"):
        return staged
    res = apply(staged["root"], int(pid), target, app_dir=app_dir)
    if not res.get("ok"):
        return res
    return {"ok": True, "version": staged["version"], "bytes": staged["bytes"],
            "pid": int(pid), "target": str(target)}


def build_manifest(pkg: Path | str, version: str, url: str, notes: str = "",
                   out: Path | str | None = None) -> dict:
    """从真实安装包生成发布清单（sha256 / size 均来自文件，禁止手填）。"""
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
        "notes": str(notes or "")[:200],
    }
    if out is not None:
        dst = Path(out)
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                       encoding="utf-8")
    return data
