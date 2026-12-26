# -*- coding: utf-8 -*-
"""v280 实现清单 3 回归：课表周网格、HTTP 错误分类收紧、定期记忆/性格整理、删除夜间功课。"""
from __future__ import annotations

import io
import urllib.error
from pathlib import Path

import main

BASE = Path(__file__).resolve().parents[1]


def _http_error(code, body):
    return urllib.error.HTTPError('http://x/v1/chat/completions', code, 'err',
                                  {'Content-Type': 'application/json'},
                                  io.BytesIO(body.encode('utf-8')))


def _reply(content='', calls=None, finish='stop'):
    msg = {'role': 'assistant', 'content': content}
    if calls:
        msg['tool_calls'] = calls
        finish = 'tool_calls'
    return {'choices': [{'finish_reason': finish, 'message': msg}]}


def _call(cid, name, arguments):
    return {'id': cid, 'type': 'function',
            'function': {'name': name, 'arguments': arguments}}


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


# ---- 第 6 项：不再把普通 400/422 误报成「这个模型不支持工具调用，只能聊天」 ----

def _classify(body, code=400):
    return main._classify_chat_http_error(_http_error(code, body))


def test_classify_chat_http_error_only_flags_explicit_tool_rejection():
    # 服务端明确表示不支持工具/函数调用才判 no_tools
    assert _classify('{"error":{"message":"tools are not supported by this model"}}') == 'no_tools'
    assert _classify('{"error":{"message":"function calling is not supported"}}') == 'no_tools'
    assert _classify('{"error":{"message":"该模型不支持工具调用"}}') == 'no_tools'
    assert _classify('{"error":{"message":"这个接口不支持 function calling"}}') == 'no_tools'
    # 参数/格式/消息结构问题不能当成模型只能聊天
    assert _classify('{"error":{"message":"Invalid tool call id: call_abc"}}') == ''
    assert _classify('{"error":{"message":"Invalid schema for function \'todo_list\': missing type"}}') == ''
    assert _classify('{"error":{"message":"messages[1].content: invalid type"}}') == ''
    assert _classify('') == ''
    # 上下文超长仍单独归类
    assert _classify('{"error":{"message":"maximum context length exceeded"}}') == 'context'
    assert _classify('{"error":{"message":"上下文超过最大长度"}}') == 'context'


def test_generic_bad_request_is_reported_instead_of_no_tools_fallback(monkeypatch):
    bodies = (
        '',
        '{"error":{"message":"Invalid tool call id: call_abc"}}',
        '{"error":{"message":"Invalid schema for function \'todo_list\': missing type"}}',
    )
    for body in bodies:
        api = _make_api(monkeypatch, lambda *a: {'ok': True})
        api._agent_say = lambda *a, **k: None
        calls = []

        def fake_post(url, key, payload, _body=body):
            calls.append(payload)
            raise _http_error(400, _body)

        api._post_chat = fake_post
        api._agent_worker([{'role': 'user', 'content': '看看待办'}],
                          'http://x/v1', 'k', 'm', {})
        assert len(calls) == 1, body                    # 不做无工具降级重试
        assert not any(e.get('type') == 'note' for e in api._events), body
        err_js = [x for x in api._emitted if '__chatErr' in x]
        assert err_js and 'HTTP 400' in err_js[0], body


def test_explicit_unsupported_tools_at_first_step_still_downgrades(monkeypatch):
    api = _make_api(monkeypatch, lambda *a: {'ok': True})
    said = []
    api._agent_say = lambda text, target=None, req_id='': said.append(text)
    calls = []

    def fake_post(url, key, payload):
        calls.append(payload)
        if len(calls) == 1:
            raise _http_error(400, '{"error":{"message":"该模型不支持工具调用"}}')
        return _reply('那就直接聊。')

    api._post_chat = fake_post
    api._agent_worker([{'role': 'user', 'content': '随便聊聊'}],
                      'http://x/v1', 'k', 'm', {})
    assert len(calls) == 2
    assert 'tools' not in calls[1]
    assert calls[1]['messages'][0]['role'] == 'system'
    assert '没有工具权限' in calls[1]['messages'][0]['content']
    assert any(e.get('type') == 'note' and '不支持工具' in e.get('text', '')
               for e in api._events)
    assert said == ['那就直接聊。']


def test_tools_rejected_after_real_tool_use_does_not_downgrade(monkeypatch):
    ran = []

    def runner(name, args, target=None):
        ran.append(name)
        return {'ok': True, 'summary': 'ok'}

    api = _make_api(monkeypatch, runner)
    api._agent_say = lambda *a, **k: None
    calls = []

    def fake_post(url, key, payload):
        calls.append(payload)
        if len(calls) == 1:
            return _reply(calls=[_call('c1', 'todo_list', '{}')])
        raise _http_error(400, '{"error":{"message":"tools are not supported by this model"}}')

    api._post_chat = fake_post
    api._agent_worker([{'role': 'user', 'content': '看看待办'}],
                      'http://x/v1', 'k', 'm', {})
    assert len(calls) == 2
    assert ran == ['todo_list']
    assert 'tools' in calls[1]                          # 已经跑过工具，不允许再降级重试
    assert not any(e.get('type') == 'note' for e in api._events)
    err_js = [x for x in api._emitted if '__chatErr' in x]
    assert err_js and 'tools are not supported' in err_js[0]


def test_agent_worker_static_guards_for_no_tools_downgrade():
    py = (BASE / 'main.py').read_text(encoding='utf-8')
    assert 'def _classify_chat_http_error(e):' in py
    assert '_TOOL_NOT_SUPPORTED_HINTS' in py and '_TOOL_NOT_SUPPORTED_WORDS' in py
    assert 'tools_used = False' in py and 'tools_used = True' in py
    assert 'not no_tools and not tools_used and step == 0' in py
    assert "kind == 'no_tools'" in py


# ---- 第 5 项：学习平台课表改为周网格视图 ----

def test_course_plan_uses_week_grid_view():
    js = (BASE / 'study/views/course.js').read_text(encoding='utf-8')
    css = (BASE / 'study.css').read_text(encoding='utf-8')
    assert 'const CO_PERIODS = 13;' in js
    assert 'const CO_COLS = [7, 1, 2, 3, 4, 5, 6];' in js
    assert "const CO_WD = ['日', '一', '二', '三', '四', '五', '六'];" in js
    assert 'function coPeriodFromText(c)' in js
    assert 'function coPeriodOfTime(hm, end)' in js
    assert 'function coPeriodRange(c)' in js
    assert 'function coWeekDates(week1, viewWeek, today)' in js
    assert 'function coGridHtml(activeCourses, courses, week1, viewWeek, today)' in js
    assert 'co-grid-scroll' in js and 'co-block co-t' in js and 'co-today' in js
    assert 'c.periodText || c.period' in js
    assert 'c.teacher' in js and 'courseWeekText(c)' in js
    assert 'coGridHtml(activeCourses, courses, week1, viewWeek, today)' in js
    # 旧列表渲染已换成网格；加课表单、周次切换、删除、目标、倒数日交互保留
    assert 'co-item' not in js
    assert 'class="co-day"' not in js
    assert 'id="co-day"' in js
    for keep in ('co-weekbar', 'id="co-add"', 'co-prev', 'co-next', 'co-week', 'co-now',
                 'data-op="co-del"', 'course_delete', 'goal_update', 'du-add',
                 'courseActiveInWeek(c, viewWeek)'):
        assert keep in js, keep
    # 样式：周网格、今天列高亮、跨行课程块、浅/深色 6 套配色、窄屏行高
    for token in ('.co-grid-scroll{', '.co-grid{', '.co-hd.co-today{', '.co-rn{', '.co-col{',
                  '.co-cell{', '.co-block{', '.co-bname{', '.co-bmeta,.co-bplace{',
                  '.co-short{', '.co-bdel{', '[data-theme="dark"] .co-hd.co-today{',
                  '[data-theme="dark"] .co-block.co-t0{', '.co-block.co-t5{',
                  '.co-grid{--co-row:32px'):
        assert token in css, token


# ---- 第 7 项：定期整理记忆/性格（不用工具） ----

def test_mind_tidy_is_scheduled_without_tools():
    app = (BASE / 'app.js').read_text(encoding='utf-8')
    assert 'mindtidy: mindTidy' in app
    assert "mindtidy: '记忆整理'" in app
    assert ("{ title: '记忆整理', kind: 'daily', time: '03:30', catchUp: true, "
            "action: 'local', op: 'mindtidy', quiet: true }") in app
    assert 'const MIND_TIDY_PROMPT = [' in app
    for fn in ('function mindChatDigest()', 'function mindStudyDigest(snap)',
               'function mindTidyMaterial(day, snap)', 'function mindTidySend(day, sys, tries)',
               'function mindTidy(force)', 'function mindTidyApply(text, meta)',
               'function mindTidyFail(reason)'):
        assert fn in app, fn
    # 整理任务完全不传工具，且不把结果发进聊天/气泡
    assert "title: '整理记忆', quiet: true, mindTidy: true, tools: []" in app
    assert 'if (meta && meta.mindTidy) {' in app
    assert 'window.__mindTidyNow = function () { return mindTidy(true); };' in app
    assert 'window.__mindTidyApply' in app and 'window.__mindTidyState' in app
    # 材料：最近聊天 + 学习记录 + 现有记忆/画像/性格
    assert '[最近聊天记录]' in app and '[学习记录]' in app
    assert '[长期记忆]' in app and '[现有画像]' in app and '[现有性格]' in app
    assert '8 * 60000' in app                         # 超时兜底
    # 本地合并的保护：上限、判重、删除需唯一命中、画像字段白名单、性格 why 留痕且静默
    assert 'adds.slice(0, 5)' in app and 'ups.slice(0, 5)' in app and 'dels.slice(0, 5)' in app
    assert 'memFindSimilar(v.text)' in app
    assert 'memKey(hit.item.text) !== kw && kw.length < 4' in app
    assert "['traits', 'interests', 'goals', 'habits', 'current', 'preferences', 'taboos']" in app
    assert "memCoreApply({ core: safe }, '', true)" in app
    assert "const why = memTrim(per.why, 60) || '定期整理';" in app
    assert "personaApply(patch, false, { why: '整理记忆：' + why, silent: true })" in app
    # 性格落库带上 why / silent；面板普通保存不受影响
    assert 'if (changed.length && !quiet) personaPersist(p, changed, opts);' in app
    assert 'if (why) op.why = why;' in app
    assert 'if (opts.silent) {' in app
    assert "showBubble('性格没存上：' + msg, 3200);" in app


def test_persona_set_with_why_trace_and_partial_fields(tmp_path):
    from domain_service import DomainService
    from domain_store import DomainStore

    store = DomainStore(tmp_path / 'domain.db', data_path=tmp_path / 'data.json')
    svc = DomainService(store, data_provider=lambda: {})
    r1 = svc.apply({'op_id': 'v280-p1', 'kind': 'persona_set', 'nick': '鱼汤'})
    assert r1['ok'], r1
    r2 = svc.apply({'op_id': 'v280-p2', 'kind': 'persona_set',
                    'tone': 'calm', 'cling': 2, 'extra': '喜欢安静地陪着',
                    'why': '整理记忆：最近聊天更平和'})
    assert r2['ok'], r2
    data = r2['data']
    assert data['nick'] == '鱼汤'                     # 没传的字段保持原样
    assert data['tone'] == 'calm' and data['cling'] == 2
    assert data['extra'] == '喜欢安静地陪着'
    rec = data['log'][-1]
    assert rec['why'] == '整理记忆：最近聊天更平和'
    assert '语气=平和' in rec['what'] and '撒娇=常常' in rec['what']
    saved = store.read_domain('persona', {})
    assert saved.get('tone') == 'calm'
    assert saved['log'][-1]['why'] == '整理记忆：最近聊天更平和'
    # 多余字段不报错也不落库
    r3 = svc.apply({'op_id': 'v280-p3', 'kind': 'persona_set', 'tone': 'warm',
                    'why': '整理记忆：恢复', 'bogus': 123})
    assert r3['ok'] and r3['data']['tone'] == 'warm' and 'bogus' not in r3['data']


# ---- 第 8 项：删除夜间功课工具与旧规则迁移 ----

def test_night_homework_tool_is_removed_and_old_rules_migrated():
    app = (BASE / 'app.js').read_text(encoding='utf-8')
    for gone in ('goalDailyWork', '__goalWorkNow', 'goalwork: goalDailyWork',
                 "goalwork: '夜间功课'", "op: 'goalwork'", "title: '夜间功课'"):
        assert gone not in app, gone
    # 旧存档里的夜间功课规则会被清掉，种子版本提升到 8，通用目标工具保留
    assert "if (r && (r.op === 'goalwork' || String(r.title || '') === '夜间功课')) {" in app
    assert 'DB.schedSeedV = 8;' in app
    assert 'goal_update(a) {' in app
    assert "goal_add: '记下一个目标', goal_list: '看目标', goal_update: '更新目标'," in app


# ---- 打包回归：conda 版 Python 的运行时 DLL 必须随包 ----

def test_spec_bundles_conda_runtime_dlls():
    # 构建用的 Python 来自 conda 环境，ffi.dll 等在 Library\bin 里，未激活环境时
    # PyInstaller 扫不到，启动 import ctypes 就报 _ctypes 找不到指定的模块。
    spec = (BASE / 'whalepet.spec').read_text(encoding='utf-8')
    assert 'def _runtime_dlls():' in spec
    assert 'binaries=_runtime_dlls(),' in spec
    assert 'Path(sys.base_prefix) / "Library" / "bin"' in spec
    for name in ('ffi.dll', 'libbz2.dll', 'libexpat.dll', 'liblzma.dll'):
        assert name in spec, name
