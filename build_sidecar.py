# -*- coding: utf-8 -*-
"""构建并自检糯米 Python sidecar，可复制到 Tauri externalBin 目录。

用法：
    uv run --python 3.13 --with pyinstaller==6.22.3 python build_sidecar.py --copy-to-tauri
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SPEC = ROOT / "study_sidecar.spec"
DIST = ROOT / "sidecar-dist"
WORK = ROOT / "build" / "sidecar"
TAURI_BIN = ROOT / "tauri" / "src-tauri" / "sidecar"


def _target_triple() -> str:
    machine = platform.machine().lower()
    if sys.platform == "win32":
        arch = "aarch64" if machine in ("arm64", "aarch64") else "x86_64"
        return "%s-pc-windows-msvc" % arch
    if sys.platform == "darwin":
        arch = "aarch64" if machine in ("arm64", "aarch64") else "x86_64"
        return "%s-apple-darwin" % arch
    arch = "aarch64" if machine in ("arm64", "aarch64") else "x86_64"
    return "%s-unknown-linux-gnu" % arch


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def build() -> Path:
    cmd = [
        sys.executable, "-m", "PyInstaller", str(SPEC), "--noconfirm", "--clean",
        "--distpath", str(DIST), "--workpath", str(WORK),
    ]
    result = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True,
                            encoding="utf-8", errors="replace")
    if result.returncode != 0:
        print((result.stdout or "")[-4000:])
        print((result.stderr or "")[-4000:])
        raise SystemExit("sidecar PyInstaller 失败，退出码 %d" % result.returncode)
    exe = DIST / "whalepet-sidecar" / (
        "whalepet-sidecar.exe" if sys.platform == "win32" else "whalepet-sidecar")
    if not exe.is_file():
        raise SystemExit("没有生成 sidecar：%s" % exe)
    return exe


def smoke(exe: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="whalepet-sidecar-smoke-") as tmp:
        port = _free_port()
        flags = 0x08000000 if sys.platform == "win32" else 0
        proc = subprocess.Popen(
            [str(exe), "--app-dir", tmp, "--preferred-port", str(port)],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
            text=True, encoding="utf-8", creationflags=flags,
        )
        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                line = pool.submit(proc.stdout.readline).result(timeout=30)
            if not line:
                raise SystemExit("sidecar 没有返回就绪信息")
            ready = json.loads(line)
            if not ready.get("ok") or not ready.get("token"):
                raise SystemExit("sidecar 就绪信息无效：%s" % line.strip())
            req = urllib.request.Request(
                "http://127.0.0.1:%d/api/study/health" % int(ready["port"]),
                headers={"X-Study-Token": str(ready["token"])},
            )
            with urllib.request.urlopen(req, timeout=10) as response:
                health = json.loads(response.read().decode("utf-8"))
            if health != {"ok": True, "service": "whalepet-study", "version": 1}:
                raise SystemExit("sidecar 健康检查异常：%r" % health)
            if not (Path(tmp) / "domain.db").is_file():
                raise SystemExit("sidecar 没有创建共享 domain.db")
            plugins_req = urllib.request.Request(
                "http://127.0.0.1:%d/api/plugins/list" % int(ready["port"]),
                headers={"X-Study-Token": str(ready["token"])},
            )
            with urllib.request.urlopen(plugins_req, timeout=10) as response:
                plugins = json.loads(response.read().decode("utf-8"))
            if not plugins.get("ok") or not plugins.get("readOnly"):
                raise SystemExit("sidecar 插件接口异常：%r" % plugins)
            if int(plugins.get("total") or 0) < 1:
                raise SystemExit("sidecar 没有打入插件 manifest")
            pet_req = urllib.request.Request(
                "http://127.0.0.1:%d/api/pet/status" % int(ready["port"]),
                headers={"X-Study-Token": str(ready["token"])},
            )
            with urllib.request.urlopen(pet_req, timeout=10) as response:
                pet = json.loads(response.read().decode("utf-8"))
            if not pet.get("ok") or not pet.get("readOnly"):
                raise SystemExit("sidecar 桌宠接口异常：%r" % pet)
            if not pet.get("actions"):
                raise SystemExit("sidecar 没有打入模型动作清单")
        finally:
            if proc.poll() is None:
                if sys.platform == "win32":
                    subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                                   capture_output=True)
                else:
                    proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--copy-to-tauri", action="store_true")
    args = parser.parse_args()

    exe = build()
    smoke(exe)
    digest = hashlib.sha256(exe.read_bytes()).hexdigest()
    print("sidecar:", exe)
    print("size   :", exe.stat().st_size, "bytes")
    print("sha256 :", digest)
    if args.copy_to_tauri:
        if TAURI_BIN.exists():
            shutil.rmtree(TAURI_BIN)
        shutil.copytree(exe.parent, TAURI_BIN)
        print("copied :", TAURI_BIN)
        print("target :", _target_triple())


if __name__ == "__main__":
    main()
