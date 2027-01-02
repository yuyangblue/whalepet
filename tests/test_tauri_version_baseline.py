# -*- coding: utf-8 -*-
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_tauri_version_is_consistent_across_package_cargo_and_config():
    from core.version import APP_VERSION

    package = json.loads((ROOT / "tauri" / "package.json").read_text(encoding="utf-8"))
    config = json.loads(
        (ROOT / "tauri" / "src-tauri" / "tauri.conf.json").read_text(encoding="utf-8"))
    cargo = (ROOT / "tauri" / "src-tauri" / "Cargo.toml").read_text(encoding="utf-8")
    cargo_version = re.search(r'^version\s*=\s*"([^"]+)"', cargo, re.M)
    main_rs = (ROOT / "tauri" / "src-tauri" / "src" / "main.rs").read_text(encoding="utf-8")

    versions = {
        "package.json": package.get("version"),
        "tauri.conf.json": config.get("version"),
        "Cargo.toml": cargo_version.group(1) if cargo_version else None,
        "core/version.py": APP_VERSION,
    }
    assert len(set(versions.values())) == 1, versions
    assert versions["package.json"] != "0.1.0", "发版要递增版本号，否则检查更新永远显示已是最新"
    assert re.fullmatch(r"\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?", versions["package.json"])
    assert 'env!("CARGO_PKG_VERSION")' in main_rs
