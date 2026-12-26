# -*- coding: utf-8 -*-
"""版本来源、构建产物与 latest.json 发布清单的回归测试。"""
from __future__ import annotations

import json
import zipfile
from pathlib import Path
from urllib.parse import quote

import pytest

import build_release
import versioning
import write_version

BASE = Path(__file__).resolve().parents[1]


def _valid_manifest() -> dict:
    return {
        'version': 'v280',
        'url': 'https://github.com/yuyangblue/whalepet/releases/download/v280/a.zip',
        'sha256': 'a' * 64,
        'size': 1,
        'notes': 'test',
        'released': '2026-12-26',
    }


def _make_zip(path: Path, version: str | None) -> Path:
    with zipfile.ZipFile(path, 'w') as bundle:
        if version is not None:
            info = json.dumps({'version': version}, ensure_ascii=False)
            bundle.writestr('鲸鱼娘/version.json', info)
        bundle.writestr('鲸鱼娘/readme.txt', 'ok')
    return path


def test_version_source_is_single_and_shared():
    app_version = versioning.read_app_version(BASE)
    assert build_release.version() == app_version
    assert write_version.app_version() == app_version
    assert versioning.version_key(app_version) >= 280


def test_current_latest_manifest_schema_is_valid():
    manifest = versioning.load_latest_manifest(BASE / 'latest.json')
    assert manifest['version'].startswith('v')
    assert len(manifest['sha256']) == 64


def test_manifest_uses_actual_artifact_bytes(tmp_path):
    app_version = versioning.read_app_version(BASE)
    archive = _make_zip(tmp_path / ('鲸鱼娘便携版_%s.zip' % app_version), app_version)
    manifest = versioning.build_latest_manifest(
        archive, repo='owner/repo', notes='  发布说明  ',
        released='2026-12-26', version=app_version)
    assert manifest['version'] == app_version
    assert manifest['sha256'] == versioning.sha256_file(archive)
    assert manifest['size'] == archive.stat().st_size
    assert manifest['notes'] == '发布说明'
    assert manifest['url'].endswith('/%s' % quote(archive.name))


def test_package_version_reads_nested_version_json(tmp_path):
    archive = _make_zip(tmp_path / 'pkg.zip', 'v999')
    assert versioning.package_version(archive) == 'v999'


def test_package_without_version_json_is_rejected(tmp_path):
    archive = _make_zip(tmp_path / 'pkg.zip', None)
    with pytest.raises(versioning.VersionError, match='version.json'):
        versioning.package_version(archive)


def test_package_version_mismatch_is_rejected(tmp_path):
    archive = _make_zip(tmp_path / 'pkg.zip', 'v280')
    with pytest.raises(versioning.VersionError, match='不一致'):
        versioning.build_latest_manifest(
            archive, notes='x', released='2026-12-26', version='v281')


def test_build_verify_artifact_checks_dist_and_zip(tmp_path, monkeypatch):
    archive = _make_zip(tmp_path / 'pkg.zip', 'v280')
    app_dir = tmp_path / 'app'
    app_dir.mkdir()
    info = app_dir / 'version.json'
    info.write_text(json.dumps({'version': 'v280'}), encoding='utf-8')
    monkeypatch.setattr(build_release, 'APP', app_dir)
    assert build_release.verify_artifact(archive, 'v280') == 'v280'

    info.write_text(json.dumps({'version': 'v281'}), encoding='utf-8')
    with pytest.raises(SystemExit, match='dist/version.json=v281'):
        build_release.verify_artifact(archive, 'v280')


def test_build_release_draft_requires_notes(tmp_path):
    archive = _make_zip(tmp_path / 'pkg.zip', 'v280')
    with pytest.raises(SystemExit, match='--notes'):
        build_release.write_release_draft(archive, 'v280', '  ')


def test_build_release_draft_uses_real_artifact(tmp_path):
    archive = _make_zip(tmp_path / '鲸鱼娘便携版_v280.zip', 'v280')
    destination = tmp_path / 'latest.json'
    out = build_release.write_release_draft(
        archive, 'v280', '更新说明', '2026-12-26', 'owner/repo', str(destination))
    manifest = json.loads(out.read_text(encoding='utf-8'))
    assert manifest['version'] == 'v280'
    assert manifest['sha256'] == versioning.sha256_file(archive)
    assert manifest['size'] == archive.stat().st_size
    assert manifest['url'].endswith('/%s' % quote(archive.name))


@pytest.mark.parametrize(('field', 'value'), [
    ('version', '280'),
    ('url', 'ftp://example.com/a.zip'),
    ('sha256', 'abc'),
    ('size', 0),
    ('size', True),
    ('notes', 1),
    ('released', '2026-02-30'),
    ('released', '2026-13-01'),
])
def test_invalid_manifest_field_is_rejected(field, value):
    manifest = _valid_manifest()
    manifest[field] = value
    with pytest.raises(versioning.VersionError):
        versioning.validate_latest_manifest(manifest)


def test_missing_manifest_field_is_rejected():
    for field in ('version', 'url', 'sha256', 'size', 'notes', 'released'):
        manifest = _valid_manifest()
        manifest.pop(field)
        with pytest.raises(versioning.VersionError, match='缺少字段'):
            versioning.validate_latest_manifest(manifest)


def test_expected_manifest_version_must_match():
    with pytest.raises(versioning.VersionError, match='不一致'):
        versioning.validate_latest_manifest(_valid_manifest(), expected_version='v281')


def test_write_manifest_roundtrip(tmp_path):
    manifest = _valid_manifest()
    destination = versioning.write_latest_manifest(manifest, tmp_path / 'latest.json')
    assert json.loads(destination.read_text(encoding='utf-8')) == manifest
