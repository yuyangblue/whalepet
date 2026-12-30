# -*- coding: utf-8 -*-
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_tauri_bundles_onedir_sidecar_as_resource():
    conf = json.loads((ROOT / "tauri" / "src-tauri" / "tauri.conf.json").read_text(encoding="utf-8"))
    bundle = conf["bundle"]
    assert bundle["resources"] == ["sidecar/"]
    assert "externalBin" not in bundle
    assert "npm run sidecar:build" in conf["build"]["beforeBuildCommand"]

    package = json.loads((ROOT / "tauri" / "package.json").read_text(encoding="utf-8"))
    assert "build_sidecar.py --copy-to-tauri" in package["scripts"]["sidecar:build"]

    spec = (ROOT / "study_sidecar.spec").read_text(encoding="utf-8")
    assert "exclude_binaries=True" in spec
    assert "COLLECT(" in spec
    assert "console=True" in spec

    builder = (ROOT / "build_sidecar.py").read_text(encoding="utf-8")
    assert 'ROOT / "tauri" / "src-tauri" / "sidecar"' in builder
    assert "shutil.copytree(exe.parent, TAURI_BIN)" in builder


def test_tauri_runtime_prefers_resource_sidecar_and_keeps_source_fallback():
    source = (ROOT / "tauri" / "src-tauri" / "src" / "main.rs").read_text(encoding="utf-8")
    assert 'root.join("sidecar").join(name)' in source
    assert "resource_dir.as_deref()" in source
    assert 'script: Some(backend_root.join("study_sidecar.py"))' in source
    assert 'config.app_dir.join("sidecar_start_error.txt")' in source
