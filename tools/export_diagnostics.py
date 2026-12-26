# -*- coding: utf-8 -*-
"""命令行生成鲸鱼娘诊断包。

用法：
    python tools/export_diagnostics.py
    python tools/export_diagnostics.py --data-dir "%APPDATA%\\WhalePet" --out <目录>
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _default_data_dir() -> Path:
    if sys.platform == 'win32':
        root = os.environ.get('APPDATA') or os.path.expanduser('~')
    else:
        root = os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config')
    return Path(root) / 'WhalePet'


def main(argv=None) -> int:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    import diagnostics
    import versioning

    parser = argparse.ArgumentParser()
    parser.add_argument('--data-dir', default=str(_default_data_dir()), help='数据目录')
    parser.add_argument('--install-dir', default='', help='安装目录（可选）')
    parser.add_argument('--out', default='', help='输出目录，默认 <data-dir>/diagnostics')
    parser.add_argument('--version', default='', help='版本号，默认读取 main.py')
    args = parser.parse_args(argv)

    data_dir = Path(args.data_dir).expanduser()
    version = args.version or versioning.read_app_version(ROOT)
    result = diagnostics.build_diagnostics(
        data_dir, install_dir=Path(args.install_dir) if args.install_dir else None,
        out_dir=Path(args.out) if args.out else None, version=version)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
