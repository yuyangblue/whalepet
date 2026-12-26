# -*- coding: utf-8 -*-
"""v272：前缀缓存友好的上下文分层与缓存命中展示回归。"""
from __future__ import annotations

from pathlib import Path

import main


BASE = Path(__file__).resolve().parents[1]


def _between(text: str, start: str, end: str) -> str:
    i = text.index(start)
    j = text.index(end, i)
    return text[i:j]


def test_chat_send_keeps_system_stable_and_puts_turn_context_on_user_tail():
    app = (BASE / "app.js").read_text(encoding="utf-8")
    assert "const stableSys = personaText() + (useAgent ? agentCap : chatCap);" in app
    assert "const turnParts = ['[当前情况] ' + chatContext(raw)];" in app
    assert "if (studyAutoNote) turnParts.push(studyAutoNote.trim());" in app
    assert "[系统附带·本轮上下文，不是用户新指令]" in app
    assert "baseSys + agentCap" not in app and "baseSys" not in app
    assert "msgs[0].content = personaText() + agentCap;" in app
    # 历史窗口改为 append-only，不再每轮滑掉最旧一条；v273 起按纯对话消息计数并补回 chatOld
    ctx = _between(app, "function ctxTail() {", "/* v231")
    assert "CTX_TAIL_MAX_MSGS" in ctx and "DB.chatOld" in ctx and "slice(-12)" not in ctx
    # 当前情况去掉重复时间/待办计数/打卡/倒数日/专注/前台应用/重复只读规则
    cc = _between(app, "function chatContext(query) {", "let chatBusy = false;")
    assert "moodContext()" in cc and "核心记忆" in cc and "相关回忆" in cc
    for dup in ("[屏幕上]", "今天还有 ", "打卡 ' + done", "最近的倒数日", "今天已经专注",
                "学习计划是只读的", "现在是 "):
        assert dup not in cc, dup
    # 用量面板展示缓存命中率
    assert "今日缓存命中" in app and "近 7 天缓存命中" in app
    assert "usageData.cached" in app


def test_backend_injects_volatile_context_at_user_tail():
    msgs = [
        {"role": "system", "content": "stable"},
        {"role": "user", "content": "旧问题"},
        {"role": "assistant", "content": "旧回答"},
        {"role": "user", "content": "新问题"},
    ]
    main.Api._inject_system_prefix(msgs, "RULES")
    main.Api._inject_tail_context(msgs, "TAIL")
    assert msgs[0]["content"] == "RULES\n\nstable"
    assert msgs[1]["content"] == "旧问题" and msgs[2]["content"] == "旧回答"
    assert msgs[3]["content"] == "新问题\n\nTAIL"

    # 只有 system 的后台任务没有 user，退回追加到 system
    bg = [{"role": "system", "content": "SYS"}]
    main.Api._inject_tail_context(bg, "TAIL")
    assert bg[0]["content"] == "SYS\n\nTAIL"


def test_workers_put_stable_context_in_system_and_keep_user_history_untouched():
    src = (BASE / "main.py").read_text(encoding="utf-8")
    assert "self._inject_system_block(messages, self._plugin_briefing(no_tools=True))" in src
    assert "self._inject_system_block(msgs, '\\n\\n'.join(stable_blocks))" in src
    assert "self._inject_tail_context(messages, self._plugin_briefing" not in src
    assert "self._inject_tail_context(msgs, '\\n\\n'.join(tail_blocks))" not in src
    assert "self._inject_system_prefix(msgs, tcatalog.STABLE_AGENT_RULES)" in src
    # v276：工具清单不按每轮 tool_tag 变，也不在单轮中途因 activated 变形
    assert "base_filtered = list(AGENT_TOOLS)" in src
    assert "payload['tools'] = list(fixed_tools)" in src


def test_agent_worker_request_keeps_frontend_system_and_history_intact(monkeypatch):
    import tool_catalog as tc

    api = main.Api.__new__(main.Api)
    api._agent_cancel = False
    api._agent_busy = False
    api._emit = lambda *a, **k: None
    api._agent_say = lambda text, target=None, req_id='': None
    api._agent_event = lambda e, target=None: None
    api._plugin_briefing = lambda *a, **k: 'PLUGIN_BRIEF'
    api._run_tool = lambda *a, **k: {'ok': True}
    monkeypatch.setattr(main, 'PLUGIN_HOST', None)
    monkeypatch.setattr(main, '_usage_record', lambda usage, model: {})

    captured = []

    def fake_post(url, key, payload):
        captured.append(payload)
        return {'choices': [{'message': {'role': 'assistant', 'content': '好的'}}]}

    api._post_chat = fake_post
    msgs = [
        {'role': 'system', 'content': 'PERSONA_SYS'},
        {'role': 'user', 'content': '帮我记个待办\n\n[系统附带·本轮上下文]\nDYN'},
    ]
    api._agent_worker(msgs, 'http://x/v1', 'k', 'm', {})
    assert len(captured) == 1
    req_msgs = captured[0]['messages']
    sys = req_msgs[0]['content']
    assert sys.startswith(tc.STABLE_AGENT_RULES)
    assert 'PERSONA_SYS' in sys
    assert 'PLUGIN_BRIEF' in sys and 'tool_describe' in sys
    # 旧 user 消息原封不动，插件简报不再拼到本轮 user 尾部
    assert req_msgs[-1]['content'] == '帮我记个待办\n\n[系统附带·本轮上下文]\nDYN'
