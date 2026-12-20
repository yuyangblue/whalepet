# -*- coding: utf-8 -*-
"""v238：LLBot 登录助手 API（不启动真实进程、不打开真实浏览器）。"""
import types

import main as m


class FakeHost:
    def __init__(self, summary, ok=True, cfg=None):
        self.summary = summary
        self.ok = ok
        self.cfg = cfg or {}

    def cfg_of(self, pid):
        return self.cfg

    def status(self):
        return {'items': [{'id': 'qq', 'loaded': True}]}

    def call_tool(self, name, args=None):
        return {'ok': self.ok, 'summary': self.summary}


def api():
    return object.__new__(m.Api)


def test_status_recognizes_logged_in(monkeypatch):
    monkeypatch.setattr(m, 'PLUGIN_HOST', FakeHost('LLOneBot 在跑，登录的是 鲸鱼（QQ 12345）'))
    r = api().llbot_login_status()
    assert r['ok'] is True and r['loggedIn'] is True
    assert '12345' in r['msg']


def test_status_reports_not_connected(monkeypatch):
    monkeypatch.setattr(m, 'PLUGIN_HOST', FakeHost('LLOneBot 没连上', ok=False))
    r = api().llbot_login_status()
    assert r['ok'] is False and r['loggedIn'] is False


def test_open_starts_llbot_only_when_needed(monkeypatch, tmp_path):
    exe = tmp_path / 'LLBot.exe'
    exe.write_text('fake', encoding='utf-8')
    calls = []
    monkeypatch.setattr(m, 'PLUGIN_HOST', FakeHost(
        'LLOneBot 没连上', ok=False, cfg={'llbotExe': str(exe), 'stickerWebui': 'http://127.0.0.1:3080'}))
    monkeypatch.setattr(m.sticker_hub, 'webui_base', lambda conf=None: 'http://127.0.0.1:3080')
    monkeypatch.setattr(m.webbrowser, 'open', lambda url: calls.append(('open', url)))
    monkeypatch.setattr(m.subprocess, 'Popen', lambda *a, **k: calls.append(('popen', a[0])))

    r = api().llbot_open()
    assert r['ok'] is True and r['started'] is True
    assert ('popen', [str(exe)]) in calls
    assert ('open', 'http://127.0.0.1:3080') in calls
    assert '扫码' in r['msg']


def test_open_reuses_existing_login(monkeypatch, tmp_path):
    exe = tmp_path / 'LLBot.exe'
    exe.write_text('fake', encoding='utf-8')
    calls = []
    monkeypatch.setattr(m, 'PLUGIN_HOST', FakeHost(
        'LLOneBot 在跑，登录的是 鲸鱼（QQ 12345）', cfg={'llbotExe': str(exe)}))
    monkeypatch.setattr(m.sticker_hub, 'webui_base', lambda conf=None: 'http://127.0.0.1:3080')
    monkeypatch.setattr(m.webbrowser, 'open', lambda url: calls.append(('open', url)))
    monkeypatch.setattr(m.subprocess, 'Popen', lambda *a, **k: calls.append(('popen', a[0])))

    r = api().llbot_open()
    assert r['loggedIn'] is True and r['started'] is False
    assert all(c[0] != 'popen' for c in calls)
    assert '已经登录' in r['msg']
