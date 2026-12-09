# -*- coding: utf-8 -*-
"""一条命令出便携包（v140 统一打包流程）。

用法：
    python build_release.py                     # 构建 + version.json + zip，打印校验信息
    python build_release.py --out <目录>         # 再把 zip 复制到交付目录
    python build_release.py --skip-build        # 只重新写版本号/打包（改过文案时用）

做的事：杀掉正在跑的鲸鱼娘 → PyInstaller → 写 version.json →
打 鲸鱼娘便携版_<ver>.zip → 打印 zip 大小/SHA-256/exe 大小 → 可选复制。
"""
import argparse
import hashlib
import os
import pathlib
import shutil
import subprocess
import sys

PET = pathlib.Path(__file__).resolve().parent
DIST = PET / "dist"
APP = DIST / "鲸鱼娘"
SPEC = PET / "whalepet.spec"
PY = sys.executable


def kill_pet():
    try:
        subprocess.run(["taskkill", "/F", "/IM", "鲸鱼娘.exe", "/T"],
                       capture_output=True, timeout=10)
    except Exception:
        pass


def build():
    kill_pet()
    cmd = [PY, "-m", "PyInstaller", str(SPEC), "--noconfirm",
           "--distpath", str(DIST), "--workpath", str(PET / "build")]
    r = subprocess.run(cmd, cwd=str(PET), capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        print(r.stdout[-3000:])
        print(r.stderr[-3000:])
        raise SystemExit("PyInstaller 失败，退出码 %d" % r.returncode)
    tail = [l for l in (r.stdout or "").splitlines() if "Build complete" in l or "Building EXE" in l]
    for l in tail[-3:]:
        print(l)


def version():
    txt = (PET / "main.py").read_text(encoding="utf-8")
    import re
    m = re.search(r"""^APP_VERSION\s*=\s*(["'])([^"']+)\1""", txt, re.M)
    if not m:
        raise SystemExit("main.py 里找不到 APP_VERSION")
    return m.group(2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="")
    ap.add_argument("--skip-build", action="store_true")
    a = ap.parse_args()
    if not a.skip_build:
        build()
    ver = version()
    r = subprocess.run([PY, str(PET / "write_version.py"), "--zip"], cwd=str(PET),
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    print((r.stdout or "").strip())
    if r.returncode != 0:
        print((r.stderr or "")[-2000:])
        raise SystemExit("write_version.py 失败")
    z = DIST / ("鲸鱼娘便携版_%s.zip" % ver)
    if not z.exists():
        raise SystemExit("zip 没生成：%s" % z)
    h = hashlib.sha256(z.read_bytes()).hexdigest()
    exe = APP / "鲸鱼娘.exe"
    print("版本   :", ver)
    print("zip    :", z, z.stat().st_size, "bytes")
    print("sha256 :", h)
    print("exe    :", exe.stat().st_size, "bytes" if exe.exists() else "（缺）")
    if a.out:
        dst = pathlib.Path(a.out) / z.name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(z, dst)
        print("复制到 :", dst)


if __name__ == "__main__":
    main()
