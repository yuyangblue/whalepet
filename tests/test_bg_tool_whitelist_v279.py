# -*- coding: utf-8 -*-
"""v279：后台任务按需下发工具。

- meta.tools 白名单：只暴露该任务需要的工具，空列表=完全不传 tools；
- meta.discover：即使没下发业务工具，也只挂 tool_describe，让模型按需取回参数说明；
- 没传 meta.tools 时保持旧的全量行为，兼容旧前端。
"""
from __future__ import annotations

import json
from pathlib import Path

import main
import tool_catalog as tc

BASE = Path(__file__).resolve().parents[1]


class _FakePluginHost:
    def __init__(self, specs):
        self._specs = list(specs or [])
        self.calls = []

    def tool_specs(self):
        return list(self._specs)

    def call_tool(self, name, args):
        self.calls.append((name, args))
        return {'ok': True, 'summary': 'called ' + name}


def _spec(name, desc='', params=None):
    return {'type': 'function', 'function': {
        'name': name, 'description': desc,
        'parameters': params or {'type': 'object', 'properties': {}}}}


def _stop(text):
    return {'choices': [{'finish_reason': 'stop', 'message': {
        'role': 'assistant', 'content': text}}]}


def _tool_call(cid, name, args):
    return {'choices': [{'finish_reason': 'tool_calls', 'message': {
        'role': 'assistant', 'content': '',
        'tool_calls': [{'id': cid, 'type': 'function', 'function': {
            'name': name, 'arguments': json.dumps(args, ensure_ascii=False)}}]}}]}


def _bg_api(monkeypatch, fake_post, plugin_host=None):
    said = []
    ran = []

    api = main.Api.__new__(main.Api)
    api._agent_cancel = False
    api._agent_busy = False
    api._bg_busy = False
    api._emit = lambda *a, **k: None
    api._agent_event = lambda e, target=None: None
    api._plugin_briefing = lambda *a, **k: 'PLUGIN_BRIEF'
    api._run_tool = lambda name, args=None, win=None: (
        ran.append(name) or {'ok': True, 'summary': 'ok ' + name})
    api._post_chat = fake_post
    api._agent_bg_say = lambda text, meta=None, win=None, ok=True: said.append((text, ok))
    monkeypatch.setattr(main, 'PLUGIN_HOST', plugin_host)
    monkeypatch.setattr(main, '_usage_record', lambda usage, model: {})
    return api, said, ran


def _tool_names(payload):
    return [(t.get('function') or {}).get('name') for t in payload.get('tools') or []]


def test_bg_empty_tools_sends_no_tools_and_skips_agent_rules(monkeypatch):
    captured = []

    def fake_post(url, key, payload):
        captured.append(payload)
        return _stop('晚安，早点睡')

    api, said, _ = _bg_api(monkeypatch, fake_post)
    api._agent_worker([{'role': 'system', 'content': 'PERSONA'}],
                      'http://x/v1', 'k', 'm', {}, True, {'tools': []})

    assert len(captured) == 1
    assert 'tools' not in captured[0]
    # 完全不给工具的后台任务不再注入 Agent 工具规则和插件简报，省下系统提示
    sys = captured[0]['messages'][0]['content']
    assert sys == 'PERSONA'
    assert said == [('晚安，早点睡', True)]


def test_bg_whitelist_exposes_only_allowed_tools_and_rejects_others(monkeypatch):
    captured = []

    def fake_post(url, key, payload):
        captured.append(payload)
        if len(captured) == 1:
            return _tool_call('c1', 'shell_run', {'cmd': 'echo hi'})
        return _stop('看完了')

    api, said, ran = _bg_api(monkeypatch, fake_post)
    api._agent_worker([{'role': 'system', 'content': 'SYS'}],
                      'http://x/v1', 'k', 'm', {}, True,
                      {'tools': ['notify_user'], 'discover': False})

    assert _tool_names(captured[0]) == ['notify_user']
    assert len(captured) == 2
    assert ran == []          # 白名单外的工具不会被执行
    tool_msgs = [m for m in captured[1]['messages'] if m.get('role') == 'tool']
    assert tool_msgs and 'E_TOOL_UNKNOWN' in tool_msgs[-1]['content']
    assert said and said[-1][0] == '看完了'


def test_bg_discover_only_uses_tool_describe_then_calls_real_tool(monkeypatch):
    captured = []

    def fake_post(url, key, payload):
        captured.append(payload)
        if len(captured) == 1:
            return _tool_call('d1', 'tool_describe', {'names': ['review_list']})
        if len(captured) == 2:
            return _tool_call('c1', 'review_list', {})
        return _stop('今天有两项要复习')

    api, said, ran = _bg_api(monkeypatch, fake_post)
    api._agent_worker([{'role': 'system', 'content': 'SYS'}],
                      'http://x/v1', 'k', 'm', {}, True,
                      {'tools': [], 'discover': True})

    # 只显示 tool_describe，模型自己先取说明再调用真实工具
    assert _tool_names(captured[0]) == ['tool_describe']
    sys = captured[0]['messages'][0]['content']
    assert sys.startswith(tc.STABLE_AGENT_RULES)
    assert '可通过 tool_describe' in sys
    assert 'PLUGIN_BRIEF' in sys
    assert ran == ['review_list']
    assert said and said[-1][0] == '今天有两项要复习'


def test_bg_discover_handles_plugin_tool_without_px_prefix(monkeypatch):
    host = _FakePluginHost([
        _spec('px_qq_qzone_friends', '看 QQ 空间好友动态'),
    ])
    captured = []

    def fake_post(url, key, payload):
        captured.append(payload)
        if len(captured) == 1:
            # 提示词里通常写不带 px_ 的名字，tool_describe 要能认回来
            return _tool_call('d1', 'tool_describe', {'names': ['qq_qzone_friends']})
        if len(captured) == 2:
            # 模型也可能直接按提示词里的名字调用，主循环帮着补 px_ 前缀
            return _tool_call('c1', 'qq_qzone_friends', {})
        return _stop('空间里有一条新动态')

    api, said, ran = _bg_api(monkeypatch, fake_post, plugin_host=host)
    api._agent_worker([{'role': 'system', 'content': 'SYS'}],
                      'http://x/v1', 'k', 'm', {}, True,
                      {'tools': [], 'discover': True})

    assert _tool_names(captured[0]) == ['tool_describe']
    tool_msgs = [m for m in captured[1]['messages'] if m.get('role') == 'tool']
    assert 'px_qq_qzone_friends' in tool_msgs[-1]['content']
    assert ran == ['px_qq_qzone_friends']
    assert said and said[-1][0] == '空间里有一条新动态'


def test_bg_whitelist_with_discover_keeps_listed_and_describe(monkeypatch):
    captured = []

    def fake_post(url, key, payload):
        captured.append(payload)
        return _stop('加好了')

    api, _, _ = _bg_api(monkeypatch, fake_post)
    api._agent_worker([{'role': 'system', 'content': 'SYS'}],
                      'http://x/v1', 'k', 'm', {}, True,
                      {'tools': ['goal_update'], 'discover': True})
    names = _tool_names(captured[0])
    assert names == ['goal_update', 'tool_describe']


def test_bg_without_meta_tools_keeps_legacy_full_tool_list(monkeypatch):
    captured = []

    def fake_post(url, key, payload):
        captured.append(payload)
        return _stop('好的')

    api, _, _ = _bg_api(monkeypatch, fake_post)
    api._agent_worker([{'role': 'system', 'content': 'SYS'}],
                      'http://x/v1', 'k', 'm', {}, True, {'title': '旧前端任务'})
    assert _tool_names(captured[0]) == tc.names_of(main.AGENT_TOOLS)


def test_describe_result_resolves_px_prefix_alias():
    specs = [_spec('px_qq_qzone_friends', '看 QQ 空间好友动态')]
    res = tc.describe_result(specs, names=['qq_qzone_friends'])
    assert res['activated'] == ['px_qq_qzone_friends']
    assert res['missing'] == []
    assert res['tools'][0]['name'] == 'px_qq_qzone_friends'


def test_frontend_bg_call_sites_pass_tool_whitelist_or_discover():
    app = (BASE / 'app.js').read_text(encoding='utf-8')
    assert "run_id: 'greet:' + kind + ':' + day,\n        tools: []" in app
    assert "tools: plan.kind === 'casual' ? ['chat_sticker'] : [],\n        discover: true" in app
    assert "tools: ['notify_user'], discover: false" in app
    assert "tools: ['px_qq_qzone_friends', 'px_qq_qzone', 'notify_user'],\n                         discover: true" in app
    assert "tools: toolSet, discover: true" in app
    assert "toolSet.push('px_qq_qzone_friends')" in app
