# -*- coding: utf-8 -*-
"""v274：Agent 运行时加固回归——参数/工具名校验、截断重试、网络退避、统一确认等待。"""
from __future__ import annotations

import io
import json
import time
import urllib.error

import main
from action_center import ActionCenter
from agent_tool_router import AgentToolRouter, PLUGIN_CONFIRM


def _make_api(monkeypatch, runner):
    api = main.Api.__new__(main.Api)
    api._agent_cancel = False
    api._agent_busy = False
    api._emitted = []
    api._events = []
    api._emit = lambda js, *a, **k: api._emitted.append(str(js))
    api._inject_system_prefix = lambda *a: None
    api._inject_tail_context = lambda *a: None
    api._inject_system_block = lambda *a: None
    api._plugin_briefing = lambda: ''
    api._agent_event = lambda ev, target=None: api._events.append(ev)
    api._run_tool = runner
    monkeypatch.setattr(main, 'PLUGIN_HOST', None)
    monkeypatch.setattr(main, '_usage_record', lambda usage, model: {})
    return api


def _reply(content='', calls=None, finish='stop'):
    msg = {'role': 'assistant', 'content': content}
    if calls:
        msg['tool_calls'] = calls
        finish = finish if finish != 'stop' else 'tool_calls'
    return {'choices': [{'finish_reason': finish, 'message': msg}]}


def _call(cid, name, arguments):
    return {'id': cid, 'type': 'function',
            'function': {'name': name, 'arguments': arguments}}


def test_invalid_tool_arguments_are_rejected_without_executing(monkeypatch):
    seen = []
    said = []

    def runner(name, args, target=None):
        seen.append((name, args))
        return {'ok': True, 'summary': 'ok'}

    api = _make_api(monkeypatch, runner)
    api._agent_say = lambda text, target=None, req_id='': said.append(text)
    calls = []

    def fake_post(url, key, payload):
        calls.append(payload)
        if len(calls) == 1:
            return _reply(calls=[_call('c1', 'todo_list', '{"broken":')])
        return _reply('整理好了，今天没有待办。')

    api._post_chat = fake_post
    api._agent_worker([{'role': 'user', 'content': '看看待办'}], 'http://x/v1', 'k', 'm', {})
    assert len(calls) == 2
    assert seen == []  # 参数坏掉时绝不拿空参数执行
    tool_msgs = [m for m in calls[1]['messages'] if m.get('role') == 'tool']
    assert tool_msgs and 'E_BAD_ARGS' in tool_msgs[0]['content']
    assert '没有执行' in tool_msgs[0]['content']
    assert said == ['整理好了，今天没有待办。']
    assert any(ev.get('type') == 'tool_result' and ev.get('ok') is False for ev in api._events)


def test_tool_not_in_allowed_names_is_rejected(monkeypatch):
    seen = []

    def runner(name, args, target=None):
        seen.append((name, args))
        return {'ok': True, 'summary': 'ok'}

    api = _make_api(monkeypatch, runner)
    api._agent_say = lambda text, target=None, req_id='': None
    calls = []

    def fake_post(url, key, payload):
        calls.append(payload)
        if len(calls) == 1:
            return _reply(calls=[_call('c1', 'not_a_real_tool', '{}')])
        return _reply('好了。')

    api._post_chat = fake_post
    api._agent_worker([{'role': 'user', 'content': '随便做点什么'}], 'http://x/v1', 'k', 'm', {})
    assert len(calls) == 2
    assert seen == []
    tool_msgs = [m for m in calls[1]['messages'] if m.get('role') == 'tool']
    assert tool_msgs and 'E_TOOL_UNKNOWN' in tool_msgs[0]['content']


def test_tool_exception_becomes_tool_error_and_loop_continues(monkeypatch):
    said = []

    def runner(name, args, target=None):
        raise RuntimeError('boom')

    api = _make_api(monkeypatch, runner)
    api._agent_say = lambda text, target=None, req_id='': said.append(text)
    calls = []

    def fake_post(url, key, payload):
        calls.append(payload)
        if len(calls) == 1:
            return _reply(calls=[_call('c1', 'todo_list', '{}')])
        return _reply('刚才工具报错，我换个办法。')

    api._post_chat = fake_post
    api._agent_worker([{'role': 'user', 'content': '看看待办'}], 'http://x/v1', 'k', 'm', {})
    assert len(calls) == 2
    tool_msgs = [m for m in calls[1]['messages'] if m.get('role') == 'tool']
    assert tool_msgs and 'E_TOOL_EXC' in tool_msgs[0]['content'] and 'boom' in tool_msgs[0]['content']
    assert said == ['刚才工具报错，我换个办法。']


def test_finish_reason_length_retries_once_with_larger_max_tokens(monkeypatch):
    said = []
    api = _make_api(monkeypatch, lambda *a: {'ok': True})
    api._agent_say = lambda text, target=None, req_id='': said.append(text)
    calls = []

    def fake_post(url, key, payload):
        calls.append(payload)
        if len(calls) == 1:
            return _reply('说到一半', finish='length')
        return _reply('完整回答。')

    api._post_chat = fake_post
    api._agent_worker([{'role': 'user', 'content': '多写点'}], 'http://x/v1', 'k', 'm', {'max_tokens': 2048})
    assert len(calls) == 2
    assert calls[0]['max_tokens'] == 2048
    assert calls[1]['max_tokens'] == 4096
    assert said == ['完整回答。']
    assert all(not (m.get('role') == 'assistant' and m.get('content') == '说到一半')
               for m in calls[1]['messages'])


def _http_error(code, body):
    return urllib.error.HTTPError('http://x/v1/chat/completions', code, 'err',
                                  {'Content-Type': 'application/json'}, io.BytesIO(body.encode('utf-8')))


def test_context_length_http_error_is_not_misread_as_no_tools(monkeypatch):
    api = _make_api(monkeypatch, lambda *a: {'ok': True})
    api._agent_say = lambda *a, **k: None
    calls = []

    def fake_post(url, key, payload):
        calls.append(payload)
        raise _http_error(400, '{"error":{"message":"maximum context length exceeded"}}')

    api._post_chat = fake_post
    api._agent_worker([{'role': 'user', 'content': '聊太多'}], 'http://x/v1', 'k', 'm', {})
    assert len(calls) == 1  # 不做无工具降级重试
    err_js = [x for x in api._emitted if '__chatErr' in x]
    assert err_js and '\\u4e0a\\u4e0b\\u6587\\u592a\\u957f' in err_js[0]


def test_unsupported_tools_http_error_still_falls_back_to_no_tools(monkeypatch):
    api = _make_api(monkeypatch, lambda *a: {'ok': True})
    api._agent_say = lambda text, target=None, req_id='': None
    calls = []

    def fake_post(url, key, payload):
        calls.append(payload)
        if len(calls) == 1:
            raise _http_error(400, '{"error":{"message":"tools are not supported by this model"}}')
        return _reply('只能直接回答。')

    api._post_chat = fake_post
    api._agent_worker([{'role': 'user', 'content': '随便聊聊'}], 'http://x/v1', 'k', 'm', {})
    assert len(calls) == 2
    assert 'tools' not in calls[1]
    assert calls[1]['messages'][0]['role'] == 'system'
    assert '没有工具权限' in calls[1]['messages'][0]['content']


class _FakeResp:
    def __init__(self, payload):
        self._data = json.dumps(payload).encode('utf-8')

    def read(self):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_post_chat_retries_429_respecting_retry_after(monkeypatch):
    api = main.Api.__new__(main.Api)
    calls = []
    slept = []

    def fake_urlopen(req, timeout=90):
        calls.append(req)
        if len(calls) == 1:
            raise urllib.error.HTTPError('http://x', 429, 'rate', {'Retry-After': '0'}, io.BytesIO(b'busy'))
        return _FakeResp({'ok': True})

    monkeypatch.setattr(main.urllib.request, 'urlopen', fake_urlopen)
    monkeypatch.setattr(main.time, 'sleep', lambda s: slept.append(s))
    out = api._post_chat('http://x/v1/chat/completions', 'k', {'model': 'm'})
    assert out == {'ok': True}
    assert len(calls) == 2
    assert slept == [0.0]


def test_post_chat_retries_network_error_then_succeeds(monkeypatch):
    api = main.Api.__new__(main.Api)
    calls = []

    def fake_urlopen(req, timeout=90):
        calls.append(req)
        if len(calls) == 1:
            raise urllib.error.URLError('timed out')
        return _FakeResp({'ok': True})

    monkeypatch.setattr(main.urllib.request, 'urlopen', fake_urlopen)
    monkeypatch.setattr(main.time, 'sleep', lambda s: None)
    out = api._post_chat('http://x/v1/chat/completions', 'k', {'model': 'm'})
    assert out == {'ok': True}
    assert len(calls) == 2


def test_post_chat_does_not_retry_bad_request(monkeypatch):
    api = main.Api.__new__(main.Api)
    calls = []

    def fake_urlopen(req, timeout=90):
        calls.append(req)
        raise urllib.error.HTTPError('http://x', 400, 'bad', {}, io.BytesIO(b'bad'))

    monkeypatch.setattr(main.urllib.request, 'urlopen', fake_urlopen)
    monkeypatch.setattr(main.time, 'sleep', lambda s: None)
    try:
        api._post_chat('http://x/v1/chat/completions', 'k', {'model': 'm'})
        assert False, 'should raise'
    except urllib.error.HTTPError as e:
        assert e.code == 400
    assert len(calls) == 1


def test_router_waits_for_plugin_confirm_and_returns_real_result():
    waited = []

    class Host:
        def has_tool(self, name):
            return name == 'qq_send'

    api = type('Api', (), {
        '_tool_action_desc': staticmethod(lambda kind, args: '发送 QQ 消息'),
        'action_propose': staticmethod(lambda payload, win=None: {
            'ok': True, 'status': 'pending', 'action_id': 'a1', 'desc': payload.get('desc') or ''}),
        '_wait_action_result': staticmethod(lambda aid, desc='': (
            waited.append((aid, desc)) or {'ok': True, 'summary': '发送成功', 'sent': True})),
    })()
    router = AgentToolRouter(api, backend_tools=set(), learn_tools=set(), learn_confirm=set(),
                             plugin_host=Host(), plugin_confirm=PLUGIN_CONFIRM)
    res = router.call('qq_send', {'to': 'group', 'text': 'hi'})
    assert res['ok'] is True and res.get('sent') is True
    assert waited == [('a1', '发送 QQ 消息')]
    assert 'need_approve' not in res


def test_router_waits_for_learn_confirm_and_returns_real_result():
    waited = []

    class Api:
        _window = object()

        def learn_propose(self, name, args, win):
            return {'ok': True, 'status': 'pending', 'action_id': 'a9', 'token': 'a9',
                    'desc': '新增待办：买牛奶'}

        def _wait_action_result(self, aid, desc=''):
            waited.append((aid, desc))
            return {'ok': True, 'summary': '待办已添加', 'id': 't1'}

    router = AgentToolRouter(Api(), backend_tools=set(), learn_tools=set(),
                             learn_confirm={'todo_add'}, plugin_host=None)
    res = router.call('todo_add', {'text': '买牛奶'}, win=object())
    assert res == {'ok': True, 'summary': '待办已添加', 'id': 't1'}
    assert waited == [('a9', '新增待办：买牛奶')]
    assert 'need_approve' not in res


class _FakeActions:
    def __init__(self, final):
        self.final = final
        self.cancelled = []

    def wait_for(self, aid, timeout=180, cancel_check=None):
        return self.final

    def cancel(self, aid, summary=''):
        self.cancelled.append((aid, summary))
        return {'ok': True, 'status': 'cancelled'}


def test_wait_action_result_maps_terminal_and_pending_states():
    api = main.Api.__new__(main.Api)
    api._agent_cancel = False
    api._actions = _FakeActions({'status': 'done', 'result': {'ok': True, 'summary': 'done'}})
    assert api._wait_action_result('a1', 'x') == {'ok': True, 'summary': 'done'}

    api._actions = _FakeActions({'status': 'cancelled'})
    res = api._wait_action_result('a1', 'x')
    assert res.get('cancelled') is True and res.get('ok') is False

    api._actions = _FakeActions({'status': 'pending'})
    res = api._wait_action_result('a1', '写文件')
    assert res.get('need_approve') is True and res.get('status') == 'pending'
    assert '写文件' in res.get('summary', '')

    api._agent_cancel = True
    api._actions = _FakeActions({'status': 'pending'})
    res = api._wait_action_result('a2', '写文件')
    assert res.get('cancelled') is True and res.get('ok') is False
    assert api._actions.cancelled == [('a2', '主人停下了')]


def test_action_center_wait_for_can_be_cancelled_quickly():
    center = ActionCenter(ttl=60)
    rec = center.propose('file_write', {'path': 'a.txt', 'text': 'x'}, desc='写文件')
    assert rec['ok'] and rec['status'] == 'pending'
    t0 = time.time()
    out = center.wait_for(rec['action_id'], 5, cancel_check=lambda: True)
    assert out and out.get('status') == 'pending'
    assert time.time() - t0 < 1.0
