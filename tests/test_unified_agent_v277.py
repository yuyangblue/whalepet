# -*- coding: utf-8 -*-
"""v277：统一为带工具的单一 Agent 路由，消除闲聊/工具两套前缀造成的缓存分裂。"""
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]


def test_frontend_uses_single_tool_agent_route():
    app = (BASE / "app.js").read_text(encoding="utf-8")
    assert "const useAgent = canAct;" in app
    # 旧后端兜底和升级重跑仍保留；现代后端所有聊天都直接进入 agentRun
    assert "const stableSys = personaText() + (useAgent ? agentCap : chatCap);" in app
    assert "msgs[0].content = personaText() + agentCap;" in app
    assert "if (useAgent) return agentRun();" in app


def test_agent_system_prompt_does_not_depend_on_intent_tag(monkeypatch):
    import main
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
        return {'choices': [{'finish_reason': 'stop', 'message': {
            'role': 'assistant', 'content': '嗯嗯'}}]}

    api._post_chat = fake_post
    for tag in ('', 'todo', 'qq'):
        api._agent_worker(
            [{'role': 'system', 'content': 'PERSONA_SYS'},
             {'role': 'user', 'content': '随便聊聊'}],
            'http://x/v1', 'k', 'm', {'tool_tag': tag})

    systems = [c['messages'][0]['content'] for c in captured]
    tool_lists = [c.get('tools') for c in captured]
    assert systems[0] == systems[1] == systems[2]
    assert systems[0].startswith(tc.STABLE_AGENT_RULES)
    assert 'PLUGIN_BRIEF' in systems[0]
    assert tool_lists[0] == tool_lists[1] == tool_lists[2]
