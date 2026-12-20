# -*- coding: utf-8 -*-
"""v240：模型把 <tool name="px_..."> 写成正文时的清洗与解析。"""
import main


def test_textual_tool_calls_in_long_prose_are_parsed_and_stripped():
    text = (
        '我刚又去试了一遍，空间那边还是同样的毛病，消息能看但空间没登录。\n'
        '<tool name="px_qq_qzone">{"count": 10}</tool>\n'
        '<tool name="px_qq_status">{}</tool>\n'
        '我先把 QQ 空间访问权限说清楚：需要你现在在 LLBot 里完成扫码登录，'
        '然后我再帮你重新拉一遍说说列表，不会动你的账号设置。'
    )
    cleaned, calls = main._textual_tool_calls(text)
    assert [c['name'] for c in calls] == ['px_qq_qzone', 'px_qq_status']
    assert calls[0]['args'] == {'count': 10}
    assert calls[0]['valid'] is True
    assert calls[1]['args'] == {}
    assert calls[1]['valid'] is True
    assert '<tool' not in cleaned and 'px_qq_qzone' not in cleaned
    assert '我刚又去试了一遍' in cleaned
    assert '不会动你的账号设置' in cleaned


def test_textual_tool_examples_are_not_treated_as_calls():
    text = '例如 <tool name="px_qq_status"></tool> 这种标签只是示例，不会真的执行。'
    cleaned, calls = main._textual_tool_calls(text)
    assert calls == []
    assert cleaned == text
    assert main._strip_textual_tool_calls(text) == text


def test_textual_tool_invalid_json_is_marked_not_valid():
    cleaned, calls = main._textual_tool_calls('查一下 <tool name="chat_sticker">not-json</tool>')
    assert calls and calls[0]['name'] == 'chat_sticker'
    assert calls[0]['valid'] is False
    assert 'tool name' not in cleaned


def test_agent_worker_executes_textual_tool_call_then_answers(monkeypatch):
    class FakeHost:
        def tool_specs(self):
            return [{'type': 'function', 'function': {
                'name': 'px_qq_status', 'description': 'status', 'parameters': {}}}]

    api = main.Api.__new__(main.Api)
    api._agent_cancel = False
    api._agent_busy = False
    api._emit = lambda *a, **k: None
    api._inject_system_prefix = lambda *a: None
    api._inject_system_block = lambda *a: None
    api._plugin_briefing = lambda: ''
    said = []
    seen_tool_args = []
    api._agent_say = lambda text, target=None, req_id='': said.append(text)
    api._agent_event = lambda e, target=None: None

    def fake_run_tool(name, args, target=None):
        seen_tool_args.append((name, args))
        return {'ok': True, 'summary': 'TOOL:' + name}

    api._run_tool = fake_run_tool
    monkeypatch.setattr(main, 'PLUGIN_HOST', FakeHost())
    monkeypatch.setattr(main, '_usage_record', lambda usage, model: {})

    raw = ('我先说结论，再补一句说明：\n'
           '<tool name="px_qq_status">{}</tool>\n'
           '接下来我会根据结果继续回复你，不会让你自己去看。')
    calls = []

    def fake_post(url, key, payload):
        calls.append(payload)
        if len(calls) == 1:
            return {'choices': [{'message': {'role': 'assistant', 'content': raw}}]}
        return {'choices': [{'message': {'role': 'assistant', 'content': '查好了，一切正常。'}}]}

    api._post_chat = fake_post
    api._agent_worker([{'role': 'user', 'content': '看看 QQ 状态'}], 'http://x/v1', 'k', 'm', {})
    assert len(calls) == 2
    second = calls[-1]['messages']
    assert any(m.get('role') == 'tool' and 'TOOL:px_qq_status' in m.get('content', '')
               for m in second)
    assert seen_tool_args == [('px_qq_status', {})]
    assert said == ['查好了，一切正常。']
    assert all('<tool' not in x for x in said)


def test_notools_brief_does_not_list_plugin_tool_names(monkeypatch):
    class Host:
        def cfg_of(self, pid):
            return {'readOnly': True, 'api': 'http://127.0.0.1:3000', 'port': 8720}

        def status(self):
            return {'items': [{'id': 'qq', 'name': 'QQ 只读巡检', 'desc': '看消息',
                               'on': True, 'loaded': True,
                               'tools': ['px_qq_qzone', 'px_qq_status']}]}

    api = main.Api.__new__(main.Api)
    monkeypatch.setattr(main, 'PLUGIN_HOST', Host())
    brief = api._plugin_briefing(no_tools=True)
    assert 'px_qq' not in brief and '<tool' not in brief
    assert '没有挂任何可调用工具' in brief
    agent_brief = api._plugin_briefing()
    assert 'px_qq_qzone' in agent_brief  # 带工具的 Agent 轮仍能拿到工具名
