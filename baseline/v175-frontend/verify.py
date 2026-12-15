# -*- coding: utf-8 -*-
r"""对照 v175-frontend 阶段基线。

用法（在任意目录）：
    python baseline/v175-frontend/verify.py
    python baseline/v175-frontend/verify.py --project-root C:\path\to\pet

默认把本文件上两级目录当作项目根。逐项校验基线副本和当前工作区；
任何一项缺失或哈希不同都会返回退出码 1，方便在改前端或打包配置后
直接拿这次通过验收的版本定位回归。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MANIFEST = HERE / "manifest.json"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description="对照 v175 前端阶段基线")
    ap.add_argument("--project-root", default=str(HERE.parents[1]))
    args = ap.parse_args()
    project = Path(args.project_root).resolve()
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))

    print("baseline : %s (%s)" % (data["baseline"], data["app_version"]))
    print("project  : %s" % project)
    print("release  : %s  %d bytes  %s" % (
        data["release_zip"]["name"], data["release_zip"]["bytes"],
        data["release_zip"]["sha256"]))
    print("")

    bad = 0
    for item in data["entries"]:
        bp = HERE / item["baseline_path"]
        pp = project / item["project_path"]
        b_ok = bp.exists() and sha256(bp) == item["sha256"]
        p_ok = pp.exists() and sha256(pp) == item["sha256"]
        status = "OK" if (b_ok and p_ok) else "DIFF"
        if status == "DIFF":
            bad += 1
            why = []
            if not bp.exists():
                why.append("baseline missing")
            elif not b_ok:
                why.append("baseline hash")
            if not pp.exists():
                why.append("project missing")
            elif not p_ok:
                why.append("project hash")
            print("%-6s %-32s %s" % (status, item["project_path"], ", ".join(why)))
        else:
            print("%-6s %-32s %d bytes" % (status, item["project_path"], item["bytes"]))

    print("")
    if bad:
        print("FAIL: %d/%d 项与 v175-frontend 基线不一致" % (bad, len(data["entries"])))
        return 1
    print("PASS: %d/%d 项与 v175-frontend 基线一致" % (len(data["entries"]), len(data["entries"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())

