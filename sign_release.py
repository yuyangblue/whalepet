# -*- coding: utf-8 -*-
"""发布清单签名 / 验签 / 生成工具。

用法：
  1) 只给已有清单补签名（私钥不入库，默认在 %USERPROFILE%\\.. 外的发布密钥目录）：
     python sign_release.py --manifest tauri-latest.json --key D:\\keys\\whalepet_release_private.pem
  2) 从真实安装包生成并签名清单：
     python sign_release.py --pkg 糯米_0.2.0_x64-setup.exe --version 0.2.0 ^
         --url https://github.com/yuyangblue/whalepet/releases/download/0.2.0/whalepet_0.2.0_x64-setup.exe ^
         --notes "更新说明" --changelog "第一条" --changelog "第二条" ^
         --key D:\\keys\\whalepet_release_private.pem --out tauri-latest.json
  3) 验签：
     python sign_release.py --verify tauri-latest.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import tauri_updater as tu  # noqa: E402


def _read_key(path: str) -> bytes:
    return Path(path).expanduser().read_bytes()


def _dump(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="糯米更新清单签名 / 验签")
    ap.add_argument("--manifest", help="已有清单 JSON 路径（补签名）")
    ap.add_argument("--pkg", help="安装包路径（生成清单）")
    ap.add_argument("--version", help="版本号，如 0.2.0")
    ap.add_argument("--url", help="安装包下载地址")
    ap.add_argument("--notes", default="", help="更新说明")
    ap.add_argument("--changelog", action="append", default=[], help="更新条目，可重复")
    ap.add_argument("--key", help="RSA 私钥 PEM 路径")
    ap.add_argument("--out", help="清单输出路径（默认覆盖 --manifest 或仓库根 tauri-latest.json）")
    ap.add_argument("--verify", help="校验清单签名")
    args = ap.parse_args(argv)

    if args.verify:
        data = json.loads(Path(args.verify).read_text(encoding="utf-8"))
        ok = tu.verify_manifest_signature(data)
        print("签名有效" if ok else "签名无效或缺失")
        return 0 if ok else 1

    if not args.key:
        ap.error("需要 --key 指定私钥 PEM")
    key = _read_key(args.key)

    if args.pkg:
        if not (args.version and args.url):
            ap.error("生成清单需要 --version 与 --url")
        out = Path(args.out) if args.out else ROOT / "tauri-latest.json"
        data = tu.build_manifest(
            args.pkg, args.version, args.url, notes=args.notes,
            out=out, changelog=args.changelog, private_key=key)
    elif args.manifest:
        src = Path(args.manifest)
        raw = json.loads(src.read_text(encoding="utf-8"))
        data = tu.sign_manifest_dict(raw, key)
        _dump(Path(args.out) if args.out else src, data)
    else:
        ap.error("需要 --pkg 或 --manifest")
        return 2

    if not tu.verify_manifest_signature(data):
        print("生成后验签失败，请检查私钥与公钥是否匹配")
        return 1
    print("已签名:", data.get("version"), data.get("sha256"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
