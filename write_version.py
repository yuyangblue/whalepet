# -*- coding: utf-8 -*-
"""把 main.py 里的 APP_VERSION 写到 dist 的 version.json，顺便可选打 zip。

用法：
    python write_version.py                 # 写 dist/鲸鱼娘/version.json
    python write_version.py --zip           # 再打一个 鲸鱼娘便携版_<ver>.zip
"""
import argparse
import json
import pathlib
import re
import time
import zipfile

PET = pathlib.Path(__file__).resolve().parent
DIST = PET / "dist" / "鲸鱼娘"


def app_version() -> str:
    txt = (PET / "main.py").read_text(encoding="utf-8")
    m = re.search(r"""^APP_VERSION\s*=\s*(["'])([^"']+)\1""", txt, re.M)
    if not m:
        raise SystemExit("main.py 里找不到 APP_VERSION")
    return m.group(2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", action="store_true")
    a = ap.parse_args()
    ver = app_version()
    exe = DIST / "鲸鱼娘.exe"
    if not exe.exists():
        raise SystemExit("dist 里没有 exe，先跑 PyInstaller")
    info = {
        "version": ver,
        "built": time.strftime("%Y-%m-%d %H:%M:%S"),
        "exeBytes": exe.stat().st_size,
    }
    (DIST / "version.json").write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8")
    print("version.json ->", ver)
    if a.zip:
        out = PET / "dist" / ("鲸鱼娘便携版_%s.zip" % ver)
        files = [p for p in DIST.rglob("*") if p.is_file()]
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for p in files:
                z.write(p, pathlib.Path("鲸鱼娘") / p.relative_to(DIST))
        print("zip ->", out, out.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
