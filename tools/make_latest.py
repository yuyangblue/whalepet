# -*- coding: utf-8 -*-
"""根据真实构建产物生成 latest.json。

用法：
    python tools/make_latest.py --zip dist/鲸鱼娘便携版_v281.zip --notes "本次更新说明"
    python tools/make_latest.py --zip ... --notes ... --dry-run

URL、SHA-256、size 均由产物计算，禁止手工填写。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

DEFAULT_REPO = 'yuyangblue/whalepet'
ROOT = Path(__file__).resolve().parents[1]


def main(argv=None) -> int:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    import versioning

    parser = argparse.ArgumentParser()
    parser.add_argument('--zip', required=True, help='真实发布 zip')
    parser.add_argument('--notes', required=True, help='更新说明')
    parser.add_argument('--repo', default=DEFAULT_REPO, help='GitHub owner/repo')
    parser.add_argument('--released', default='', help='发布日期 YYYY-MM-DD，默认今天')
    parser.add_argument('--out', default=str(ROOT / 'latest.json'), help='输出路径')
    parser.add_argument('--dry-run', action='store_true', help='只打印，不写文件')
    args = parser.parse_args(argv)

    app_version = versioning.read_app_version(ROOT)
    manifest = versioning.build_latest_manifest(
        Path(args.zip), repo=args.repo, notes=args.notes,
        released=args.released or None, version=app_version)
    text = json.dumps(manifest, ensure_ascii=False, indent=2)
    if not args.dry_run:
        versioning.write_latest_manifest(manifest, Path(args.out))
    print(text)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
