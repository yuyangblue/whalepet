# -*- coding: utf-8 -*-
"""一键诊断包：版本、系统信息、日志尾部、数据库表计数、脱敏配置。

安全口径：
- 不导出聊天正文或数据库内容，只输出表名和行数；
- 日志与配置中的 token / api_key / secret / Authorization 一律脱敏；
- Windows/POSIX 本机绝对路径替换为 `<本地路径>`；
- 不读取 chatkey.bin、codearts.json 等凭据文件。
"""
from __future__ import annotations

import json
import platform
import re
import sqlite3
import sys
import zipfile
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from core import export_all

MAX_LOG_BYTES = 256 * 1024
MAX_CONFIG_BYTES = 1024 * 1024
MAX_PACKAGE_BYTES = 5 * 1024 * 1024

_AUTH_RE = re.compile(r'(?i)(authorization\s*[:=]\s*)([^\r\n]+)')
_SECRET_RE = re.compile(
    r'(?i)(\b(?:api[_-]?key|access[_-]?key(?:_id)?|secret(?:[_-]?key)?|'
    r'security[_-]?token|password|passwd|token)\b\s*[:=]\s*)([^\s,;&]+)')
_BEARER_RE = re.compile(r'(?i)(\bbearer\s+)([A-Za-z0-9._~+/=-]+)')
_ERROR_HINT_RE = re.compile(
    r'(?i)traceback|error|exception|\bfail(?:ed|ure)?\b|unauthorized|'
    r'\bE_[A-Z_]+\b|database is locked|disk full|失败|超时')
_SIGNAL_PATTERNS = {
    'startup': re.compile(r'(?i)traceback|process failed|启动失败'),
    'update': re.compile(r'(?i)\bupdate\b.*fail|更新.*(?:失败|错误)'),
    'auth': re.compile(r'(?i)E_AUTH|401 unauthorized|token\s*不对'),
    'dbWrite': re.compile(r'(?i)E_STORE|database is locked|disk full|写入失败|落盘失败'),
}


def redact_text(value) -> str:
    """脱敏日志/配置中的密钥与本机路径。"""
    text = export_all.scrub_text(str(value or ''))
    text = _AUTH_RE.sub(lambda m: m.group(1) + '[已脱敏]', text)
    text = _SECRET_RE.sub(lambda m: m.group(1) + '[已脱敏]', text)
    text = _BEARER_RE.sub(lambda m: m.group(1) + '[已脱敏]', text)
    return text


def redact_obj(obj):
    """递归脱敏 JSON 对象。"""
    if isinstance(obj, dict):
        return {
            str(key): '[已脱敏]' if export_all._is_secret_key(key) else redact_obj(value)
            for key, value in obj.items()
        }
    if isinstance(obj, list):
        return [redact_obj(item) for item in obj]
    if isinstance(obj, str):
        return redact_text(obj)
    return obj


def tail_text(path: Path, max_bytes: int = MAX_LOG_BYTES) -> str:
    """读取文件尾部，返回已脱敏文本；不存在或无权限返回空串。"""
    file_path = Path(path)
    if not file_path.is_file():
        return ''
    try:
        size = file_path.stat().st_size
        with file_path.open('rb') as handle:
            if size > max_bytes:
                handle.seek(size - max_bytes)
            raw = handle.read()
    except OSError:
        return ''
    return redact_text(raw.decode('utf-8', errors='replace'))


def db_summary(path: Path) -> dict:
    """只读统计 SQLite 表名与行数，不读取业务内容。"""
    db_path = Path(path)
    result = {'file': db_path.name, 'exists': db_path.is_file(), 'bytes': 0, 'tables': {}}
    if not db_path.is_file():
        return result
    try:
        result['bytes'] = db_path.stat().st_size
        uri = 'file:%s?mode=ro' % quote(str(db_path.resolve()).replace('\\', '/'), safe='/:')
        connection = sqlite3.connect(uri, uri=True)
        try:
            rows = connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
            for (table_name,) in rows:
                safe_name = str(table_name).replace('"', '""')
                count = connection.execute('SELECT COUNT(*) FROM "%s"' % safe_name).fetchone()[0]
                result['tables'][str(table_name)] = int(count)
        finally:
            connection.close()
    except (OSError, sqlite3.Error) as exc:
        result['error'] = redact_text(exc)
    return result


def _read_json_redacted(path: Path) -> dict | None:
    file_path = Path(path)
    if not file_path.is_file():
        return None
    try:
        if file_path.stat().st_size > MAX_CONFIG_BYTES:
            return {'error': '文件超过 1MB，已跳过'}
        data = json.loads(file_path.read_text(encoding='utf-8'))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return {'error': redact_text(exc)}
    return redact_obj(data)


def _unique_path(directory: Path, stamp: str) -> Path:
    base = directory / ('糯米诊断_%s' % stamp)
    candidate = base.with_suffix('.zip')
    index = 2
    while candidate.exists():
        candidate = directory / ('%s-%d.zip' % (base.name, index))
        index += 1
    return candidate


def build_diagnostics(app_dir: Path, install_dir: Path | None = None,
                      out_dir: Path | None = None, version: str = '',
                      now: datetime | None = None) -> dict:
    """生成诊断 zip，返回 {ok, path, manifest}。"""
    data_dir = Path(app_dir)
    target_dir = Path(out_dir) if out_dir else data_dir / 'diagnostics'
    target_dir.mkdir(parents=True, exist_ok=True)
    created = now or datetime.now()
    output = _unique_path(target_dir, created.strftime('%Y%m%d_%H%M%S'))

    entries = []

    def add_text(arcname: str, text: str) -> None:
        entries.append((arcname, redact_text(text).encode('utf-8')))

    def add_json(arcname: str, payload) -> None:
        text = json.dumps(redact_obj(payload), ensure_ascii=False, indent=2)
        entries.append((arcname, text.encode('utf-8')))

    system_info = {
        'version': str(version or ''),
        'generatedAt': created.astimezone().isoformat(timespec='seconds'),
        'platform': platform.platform(),
        'python': platform.python_version(),
        'frozen': bool(getattr(sys, 'frozen', False)),
        'appDirName': data_dir.name,
        'installDirName': Path(install_dir).name if install_dir else '',
    }
    add_json('meta/system.json', system_info)
    add_json('meta/manifest.json', {'version': str(version or ''), 'generatedAt': system_info['generatedAt']})

    log_parts = []
    for log_name in ('debug.log', 'debug.log.1'):
        text = tail_text(data_dir / log_name)
        if text:
            log_parts.append(text)
            add_text('logs/%s' % log_name, text)
    if not log_parts:
        add_text('logs/debug.log', '（没有找到 debug.log）')

    error_lines = []
    for line in '\n'.join(log_parts).splitlines():
        if _ERROR_HINT_RE.search(line):
            error_lines.append(line[:800])
    add_text('logs/errors.txt', '\n'.join(error_lines[-200:]) or '（未发现明显错误行）')
    log_text = '\n'.join(log_parts)
    signals = {name: bool(pattern.search(log_text))
               for name, pattern in _SIGNAL_PATTERNS.items()}
    signals['errorLineCount'] = len(error_lines)
    add_text('meta/signals.json', json.dumps(signals, ensure_ascii=False, indent=2))

    for db_name in ('domain.db', 'chat.db'):
        add_json('db/%s.json' % db_name.replace('.db', ''), db_summary(data_dir / db_name))

    for config_name in ('plugins.json', 'state.json'):
        config = _read_json_redacted(data_dir / config_name)
        if config is not None:
            add_json('config/%s' % config_name, config)

    add_text(
        'README.txt',
        '糯米诊断包\n'
        '包含：版本/系统信息、日志尾部、数据库表计数、脱敏后的插件与状态配置。\n'
        '不包含：聊天正文、数据库业务内容、API Key、token、AK/SK。\n'
        '提交问题前请再检查一遍，确认没有你不希望公开的内容。\n')

    manifest = {
        'version': str(version or ''),
        'generatedAt': system_info['generatedAt'],
        'entries': [{'name': name, 'bytes': len(blob)} for name, blob in entries],
    }
    manifest['entryCount'] = len(manifest['entries'])
    entries.append(('meta/files.json', json.dumps(manifest, ensure_ascii=False, indent=2).encode('utf-8')))

    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as bundle:
        for arcname, blob in entries:
            bundle.writestr(arcname, blob)
    size = output.stat().st_size
    if size > MAX_PACKAGE_BYTES:
        output.unlink(missing_ok=True)
        raise RuntimeError('诊断包超过 5MB，已取消生成')
    manifest['path'] = str(output)
    manifest['bytes'] = size
    return {'ok': True, 'path': str(output), 'manifest': manifest}
