# -*- coding: utf-8 -*-
"""版本与发布清单的唯一读取、生成、校验层。

唯一版本源是 main.py 的 APP_VERSION。构建、打包、发布清单都必须复用这里，
避免各脚本手写正则导致版本漂移或发布清单与真实产物不一致。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import zipfile
from datetime import date, datetime
from pathlib import Path
from urllib.parse import quote, urlsplit

DEFAULT_REPO = 'yuyangblue/whalepet'
PET = Path(__file__).resolve().parent

_VERSION_RE = re.compile(r'^v([0-9]+)$')
_APP_VERSION_RE = re.compile(
    r"""^APP_VERSION\s*=\s*(['"])(?P<version>[^'"]+)\1\s*$""", re.M)
_SHA256_RE = re.compile(r'^[0-9a-f]{64}$')
_REPO_RE = re.compile(r'^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$')
_DATE_RE = re.compile(r'^[0-9]{4}-[0-9]{2}-[0-9]{2}$')


class VersionError(ValueError):
    """版本号或发布清单不合法。"""


def validate_version(version: str) -> str:
    value = str(version or '').strip()
    if not _VERSION_RE.fullmatch(value):
        raise VersionError('版本号必须是 v<数字>，当前为 %r' % value)
    return value


def version_key(version: str) -> int:
    return int(validate_version(version)[1:])


def read_app_version(root: Path | None = None) -> str:
    """从 main.py 读取唯一 APP_VERSION。"""
    main_py = Path(root or PET) / 'main.py'
    try:
        text = main_py.read_text(encoding='utf-8')
    except OSError as exc:
        raise VersionError('读取 main.py 失败：%s' % exc) from exc
    matches = list(_APP_VERSION_RE.finditer(text))
    if len(matches) != 1:
        raise VersionError('main.py 必须且只能有一个 APP_VERSION 定义，实际 %d 个' % len(matches))
    return validate_version(matches[0].group('version'))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _validate_date(value: str) -> str:
    text = str(value or '').strip()
    if not _DATE_RE.fullmatch(text):
        raise VersionError('released 必须是 YYYY-MM-DD，当前为 %r' % text)
    try:
        parsed = datetime.strptime(text, '%Y-%m-%d').date()
    except ValueError as exc:
        raise VersionError('released 不是真实日期：%r' % text) from exc
    if parsed.isoformat() != text:
        raise VersionError('released 不是真实日期：%r' % text)
    return text


def validate_latest_manifest(data: dict, expected_version: str | None = None) -> dict:
    """校验 latest.json，返回原字典；不通过时抛 VersionError。"""
    if not isinstance(data, dict):
        raise VersionError('latest.json 必须是 JSON 对象')
    required = ('version', 'url', 'sha256', 'size', 'notes', 'released')
    missing = [key for key in required if key not in data]
    if missing:
        raise VersionError('latest.json 缺少字段：%s' % ', '.join(missing))

    version = validate_version(data.get('version'))
    if expected_version is not None and version != validate_version(expected_version):
        raise VersionError('发布清单版本 %s 与预期 %s 不一致' % (version, expected_version))

    url = str(data.get('url') or '').strip()
    parsed = urlsplit(url)
    if parsed.scheme not in ('http', 'https') or not parsed.netloc:
        raise VersionError('latest.json url 必须是 http(s) 地址')

    sha256 = str(data.get('sha256') or '').strip().lower()
    if not _SHA256_RE.fullmatch(sha256):
        raise VersionError('latest.json sha256 必须是 64 位十六进制')

    size = data.get('size')
    if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
        raise VersionError('latest.json size 必须是正整数')

    if not isinstance(data.get('notes'), str):
        raise VersionError('latest.json notes 必须是字符串')

    _validate_date(str(data.get('released') or ''))
    return data


def load_latest_manifest(path: Path, expected_version: str | None = None) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
    except OSError as exc:
        raise VersionError('读取发布清单失败：%s' % exc) from exc
    except json.JSONDecodeError as exc:
        raise VersionError('发布清单不是合法 JSON：%s' % exc) from exc
    return validate_latest_manifest(data, expected_version=expected_version)


def package_version(zip_path: Path) -> str:
    """读取发布 zip 内 version.json 的版本号。"""
    archive = Path(zip_path)
    try:
        with zipfile.ZipFile(archive) as bundle:
            candidates = [name for name in bundle.namelist()
                          if name == 'version.json' or name.endswith('/version.json')]
            if not candidates:
                raise VersionError('发布包内没有 version.json：%s' % archive)
            name = sorted(candidates, key=lambda item: (item.count('/'), len(item), item))[0]
            try:
                data = json.loads(bundle.read(name).decode('utf-8'))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise VersionError('发布包内 version.json 无法解析：%s' % exc) from exc
    except zipfile.BadZipFile as exc:
        raise VersionError('不是合法 zip：%s' % archive) from exc
    if not isinstance(data, dict):
        raise VersionError('发布包内 version.json 必须是 JSON 对象')
    return validate_version(str(data.get('version') or ''))


def build_latest_manifest(zip_path: Path, repo: str = DEFAULT_REPO, notes: str = '',
                          released: str | None = None,
                          version: str | None = None) -> dict:
    """按真实 zip 生成 latest.json 内容，URL、SHA-256、size 全部自动计算。"""
    archive = Path(zip_path)
    if not archive.is_file():
        raise VersionError('发布包不存在：%s' % archive)
    if not _REPO_RE.fullmatch(str(repo or '')):
        raise VersionError('repo 必须是 owner/repo，当前为 %r' % repo)
    if not isinstance(notes, str):
        raise VersionError('notes 必须是字符串')

    package_ver = package_version(archive)
    expected = validate_version(version) if version else package_ver
    if package_ver != expected:
        raise VersionError('发布包版本 %s 与目标版本 %s 不一致' % (package_ver, expected))

    release_date = _validate_date(released or date.today().isoformat())
    asset_url = 'https://github.com/%s/releases/download/%s/%s' % (
        repo, expected, quote(archive.name))
    manifest = {
        'version': expected,
        'url': asset_url,
        'sha256': sha256_file(archive),
        'size': archive.stat().st_size,
        'notes': notes.strip(),
        'released': release_date,
    }
    return validate_latest_manifest(manifest, expected_version=expected)


def write_latest_manifest(manifest: dict, path: Path) -> Path:
    """先校验再原子写入发布清单。"""
    data = validate_latest_manifest(manifest, expected_version=manifest.get('version'))
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + '.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    os.replace(temporary, destination)
    return destination
