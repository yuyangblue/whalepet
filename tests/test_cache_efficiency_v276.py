# -*- coding: utf-8 -*-
"""v276：真正提高 DeepSeek 前缀缓存命中、诚实用量记账的回归。"""
from __future__ import annotations

import io
import json
from pathlib import Path

import main

BASE = Path(__file__).resolve().parents[1]


def _agent_api(monkeypatch, fake_post, tools=None):
    api = main.Api.__new__(main.Api)
    api._agent_cancel = False
    api._agent_busy = False
    api._emit = lambda *a, **k: None
    api._agent_event = lambda e, target=None: None
    api._plugin_briefing = lambda *a, **k: ''
    api._run_tool = lambda *a, **k: {'ok': True, 'summary': 'ok'}
    api._post_chat = fake_post
    monkeypatch.setattr(main, 'PLUGIN_HOST', None)
    monkeypatch.setattr(main, '_usage_record', lambda usage, model: {})
    return api


def test_agent_tools_identical_across_different_tool_tags(monkeypatch):
    captured = []

    def fake_post(url, key, payload):
        captured.append(payload)
        return {'choices': [{'message': {'role': 'assistant', 'content': '好的'}}]}

    api = _agent_api(monkeypatch, fake_post)
    for tag in ('todo', 'course', ''):
        api._agent_worker(
            [{'role': 'system', 'content': 'S'},
             {'role': 'user', 'content': '帮我记一下'}],
            'http://x/v1', 'k', 'm', {'tool_tag': tag})
    assert len(captured) == 3
    names = [[(t.get('function') or {}).get('name') for t in c.get('tools') or []] for c in captured]
    assert names[0] == names[1] == names[2]
    # 同一套工具列表，不会因为上一条消息意图不同而整段前缀失效
    assert len(names[0]) > 20


def test_agent_tools_frozen_within_multi_step_turn(monkeypatch):
    calls = []

    def fake_post(url, key, payload):
        calls.append(payload)
        if len(calls) == 1:
            # 让模型调用一个不在首轮渐进 schema 里的工具，验证第二轮工具列表仍不变
            return {'choices': [{'finish_reason': 'tool_calls', 'message': {
                'role': 'assistant', 'content': '',
                'tool_calls': [{'id': 'c1', 'type': 'function', 'function': {
                    'name': 'file_read', 'arguments': '{}'}}]}}]}
        return {'choices': [{'finish_reason': 'stop', 'message': {
            'role': 'assistant', 'content': '读完了。'}}]}

    api = _agent_api(monkeypatch, fake_post)
    api._agent_worker([{'role': 'user', 'content': '读一下文件'}], 'http://x/v1', 'k', 'm', {})
    assert len(calls) == 2
    first_tools = [(t.get('function') or {}).get('name') for t in calls[0].get('tools') or []]
    second_tools = [(t.get('function') or {}).get('name') for t in calls[1].get('tools') or []]
    assert first_tools == second_tools
    assert 'file_read' not in first_tools


def test_non_stream_chat_records_usage_and_retries_empty_content(monkeypatch):
    usages = []
    payloads = []
    responses = [
        {'choices': [{'finish_reason': 'length', 'message': {
            'role': 'assistant', 'content': '', 'reasoning_content': '思考很长'}}],
         'usage': {'prompt_tokens': 100, 'completion_tokens': 60, 'total_tokens': 160,
                   'prompt_cache_hit_tokens': 40}},
        {'choices': [{'finish_reason': 'stop', 'message': {
            'role': 'assistant', 'content': '这是摘要'}}],
         'usage': {'prompt_tokens': 120, 'completion_tokens': 20, 'total_tokens': 140,
                   'prompt_cache_hit_tokens': 100}},
    ]

    class FakeResp:
        def __init__(self, data):
            self._data = data

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps(self._data).encode('utf-8')

    def fake_urlopen(req, timeout=60):
        payloads.append(json.loads(req.data.decode('utf-8')))
        return FakeResp(responses[min(len(payloads) - 1, len(responses) - 1)])

    monkeypatch.setattr(main, '_usage_record', lambda usage, model: usages.append((usage, model)) or {})
    monkeypatch.setattr(main.urllib.request, 'urlopen', fake_urlopen)
    api = main.Api.__new__(main.Api)
    api._emit = lambda *a, **k: None
    api._window = None
    api._secret_key = lambda: 'secret'

    res = api.chat([{'role': 'system', 'content': 'S'},
                    {'role': 'user', 'content': '压缩'}],
                   {'base': 'http://x/v1', 'model': 'deepseek-flash', 'max_tokens': 600})
    assert res == {'ok': True, 'text': '这是摘要'}
    assert len(payloads) == 2
    assert payloads[0]['max_tokens'] == 600
    assert payloads[1]['max_tokens'] == 1200
    # 两次请求都真实计费，因此两次都要入账（包括第一次空正文）
    assert len(usages) == 2
    assert usages[0][0]['prompt_tokens'] == 100
    assert usages[1][0]['prompt_tokens'] == 120


def test_non_stream_chat_records_usage_even_when_still_empty(monkeypatch):
    usages = []
    payloads = []

    class FakeResp:
        def __init__(self, data):
            self._data = data

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps(self._data).encode('utf-8')

    def fake_urlopen(req, timeout=60):
        payloads.append(json.loads(req.data.decode('utf-8')))
        return FakeResp({'choices': [{'finish_reason': 'length', 'message': {
            'role': 'assistant', 'content': ''}}],
            'usage': {'prompt_tokens': 50, 'completion_tokens': 20, 'total_tokens': 70}})

    monkeypatch.setattr(main, '_usage_record', lambda usage, model: usages.append(usage) or {})
    monkeypatch.setattr(main.urllib.request, 'urlopen', fake_urlopen)
    api = main.Api.__new__(main.Api)
    api._emit = lambda *a, **k: None
    api._window = None
    api._secret_key = lambda: 'secret'
    res = api.chat([{'role': 'user', 'content': 'hi'}],
                   {'base': 'http://x/v1', 'model': 'deepseek-flash', 'max_tokens': 600})
    assert res['ok'] is False
    assert len(payloads) == 2
    assert len(usages) == 2


def test_frontend_history_is_persisted_pinned_and_compress_gets_budget():
    app = (BASE / "app.js").read_text(encoding="utf-8")
    # 每轮动态上下文钉在 user 消息上并重放，历史前缀不因重放变短
    assert "curUser.turnCtx = turnBlock" in app
    assert "m.turnCtx ? String(m.turnCtx)" in app
    # 上下文固定起点只追加，不再到 80 条后每轮滑掉最旧一条
    assert "CTX_TAIL_HARD_MSGS" in app and "s.tailFromAt" in app
    # 自动压缩从完整历史取未摘要片段，并给推理模型留出足够 max_tokens
    assert "DB.chatOld : []).concat(getChat())" in app
    assert "max_tokens: 1600" in app
    # 流式 usage 记账在空内容/失败判断之前
    src = (BASE / "main.py").read_text(encoding="utf-8")
    i_usage = src.index("if usage_holder:", src.index("def _stream_worker"))
    i_fail = src.index("if not ok:", i_usage)
    i_empty = src.index("if not text:", i_usage)
    assert i_usage < i_fail and i_usage < i_empty
