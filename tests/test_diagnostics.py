# -*- coding: utf-8 -*-
"""一键诊断包：脱敏、数据库计数与界面接入回归。"""
from __future__ import annotations

import json
import sqlite3
import zipfile
from datetime import datetime
from pathlib import Path
from core import diagnostics


BASE = Path(__file__).resolve().parents[1]


def _make_db(path: Path, table: str, rows: int) -> None:
    connection = sqlite3.connect(path)
    try:
        connection.execute('CREATE TABLE "%s" (id INTEGER PRIMARY KEY, text TEXT)' % table)
        connection.executemany('INSERT INTO "%s" (text) VALUES (?)' % table,
                               [('secret chat %d' % i,) for i in range(rows)])
        connection.commit()
    finally:
        connection.close()


def _zip_texts(path: Path) -> dict:
    with zipfile.ZipFile(path) as bundle:
        return {name: bundle.read(name).decode('utf-8', errors='replace')
                for name in bundle.namelist()}


def test_build_diagnostics_redacts_and_summarizes(tmp_path):
    data_dir = tmp_path / 'data'
    data_dir.mkdir()
    (data_dir / 'debug.log').write_text(
        'start ok\n'
        'api_key=SECRET_LOG\n'
        'Authorization: Bearer SECRET_AUTH\n'
        'Traceback (most recent call last): boom\n'
        'E_AUTH 401 Unauthorized\n'
        'E_STORE disk full\n'
        '更新失败：网络超时\n'
        'C:\\Users\\Alice\\private\\file.txt\n',
        encoding='utf-8')
    (data_dir / 'plugins.json').write_text(
        json.dumps({'token': 'SECRET_PLUGIN', 'enabled': ['qq'], 'path': 'C:\\Users\\Alice'}),
        encoding='utf-8')
    (data_dir / 'state.json').write_text(
        json.dumps({'x': 10, 'secret': 'SECRET_STATE'}), encoding='utf-8')
    _make_db(data_dir / 'domain.db', 'todo_rows', 2)
    _make_db(data_dir / 'chat.db', 'msgs', 1)

    result = diagnostics.build_diagnostics(
        data_dir, install_dir=tmp_path / 'install', out_dir=tmp_path / 'out',
        version='v280', now=datetime(2026, 12, 26, 12, 0, 0))

    assert result['ok'] is True
    output = Path(result['path'])
    assert output.is_file() and output.parent == tmp_path / 'out'
    texts = _zip_texts(output)
    combined = '\n'.join(texts.values())
    for secret in ('SECRET_LOG', 'SECRET_AUTH', 'SECRET_PLUGIN', 'SECRET_STATE',
                   'secret chat', 'C:\\Users\\Alice'):
        assert secret not in combined, secret
    assert 'Traceback' in texts['logs/errors.txt']
    signals = json.loads(texts['meta/signals.json'])
    assert signals['startup'] is True
    assert signals['auth'] is True
    assert signals['dbWrite'] is True
    assert signals['update'] is True
    assert signals['errorLineCount'] >= 4

    system = json.loads(texts['meta/system.json'])
    assert system['version'] == 'v280'
    assert 'installDirName' in system
    domain = json.loads(texts['db/domain.json'])
    assert domain['tables']['todo_rows'] == 2
    chat = json.loads(texts['db/chat.json'])
    assert chat['tables']['msgs'] == 1
    assert 'msgs' in chat['tables']
    files = json.loads(texts['meta/files.json'])
    assert files['entryCount'] >= 6


def test_build_diagnostics_works_with_missing_files(tmp_path):
    data_dir = tmp_path / 'empty'
    data_dir.mkdir()
    result = diagnostics.build_diagnostics(
        data_dir, out_dir=tmp_path / 'out', version='v280',
        now=datetime(2026, 12, 26, 12, 0, 1))
    assert result['ok'] is True
    texts = _zip_texts(Path(result['path']))
    assert '没有找到 debug.log' in texts['logs/debug.log']
    assert 'README.txt' in texts


def test_diagnostics_ui_and_api_wiring():
    hub_src = (BASE / 'app' / 'settings_hub.py').read_text(encoding='utf-8')
    assert 'import diagnostics' in hub_src
    assert '/api/settings/diagnostics' in hub_src
    assert '/api/settings/export' in hub_src
    # 学习平台设置页已收口成手账自己的设置：保留数据备份入口，不再放诊断/模型等主程序设置
    ui_src = (BASE / 'tauri' / 'public' / 'study-settings.js').read_text(encoding='utf-8')
    assert '/api/settings/export' in ui_src and '备份手账数据' in ui_src
    assert '/api/settings/diagnostics' not in ui_src
    assert '/api/settings/model' not in ui_src and '/api/settings/approval' not in ui_src
    assert '/api/settings/companion' not in ui_src and '/api/settings/rest' not in ui_src
