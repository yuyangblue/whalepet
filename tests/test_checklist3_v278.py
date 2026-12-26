# -*- coding: utf-8 -*-
"""v278 实现清单 3 回归：专注保存并完成、聊天思考开关与精简工具栏、学习概览随页面滚动、专注计时同步。"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]


def test_focus_result_editor_has_save_and_complete_for_task_and_checkin():
    js = (BASE / "study/views/focus.js").read_text(encoding="utf-8")
    assert "保存结果并完成任务" in js
    assert "保存结果并打卡" in js
    assert "id=\"${prefix}-save-done\"" in js
    assert "function completeFocusTask(live, isCk)" in js
    assert "applyQuiet('focus_end'" in js
    assert "applyQuiet('focus_decide', { action: 'done'" in js
    # 先保存成果，再结束专注并完成任务
    body = js.split("function completeFocusTask", 1)[1].split("function updateFocusCountdown", 1)[0]
    assert body.index("saveResultDraft") < body.index("focus_end") < body.index("focus_decide")
    assert "fxres-save-done" in js


def test_study_overview_scrolls_with_page():
    html = (BASE / "study.html").read_text(encoding="utf-8")
    css = (BASE / "study.css").read_text(encoding="utf-8")
    router = (BASE / "study/router.js").read_text(encoding="utf-8")
    assert '<div class="scroll-body" id="scrollBody">' in html
    assert html.index('id="scrollBody"') < html.index('id="stats"') < html.index('id="view"')
    assert ".scroll-body{position:relative;flex:1 1 auto;min-height:0;overflow-y:auto;scroll-behavior:smooth}" in css
    assert ".view{position:relative;padding:14px 30px 50px;min-height:0}" in css
    assert "scrollBody" in router and "scrollTop = 0" in router


def test_chat_composer_removed_chips_and_has_think_toggle():
    vue = (BASE / "frontend/src/ChatComposer.vue").read_text(encoding="utf-8")
    assert "chatChips" not in vue
    assert "查今天" not in vue and "安排今晚" not in vue and "复盘本周" not in vue
    assert 'id="chatThink"' in vue
    assert "toggleThinkMode" in vue
    assert "推理 token 也按输出计费" in vue
    built = (BASE / "webui/chat-view.js").read_text(encoding="utf-8")
    assert 'id:"chatThink"' in built or "chatThink" in built
    assert "切换思考模式" in built
    assert "查今天" not in built and "安排今晚" not in built and "复盘本周" not in built


def test_permission_and_attach_only_in_enlarged_chat():
    css = (BASE / "style.css").read_text(encoding="utf-8")
    app = (BASE / "app.js").read_text(encoding="utf-8")
    assert "body:not(.chatonly) #chatInputRow .perm-quick" in css
    assert "body:not(.chatonly) #chatInputRow #chatAttach" in css
    assert "chipsOn = false" in app
    assert "dispatchEvent(new CustomEvent('ctxcfgchange'" in app


def test_agent_honors_think_setting_and_returns_reasoning(monkeypatch):
    import main

    api = main.Api.__new__(main.Api)
    api._agent_cancel = False
    api._agent_busy = False
    api._emit = lambda *a, **k: None
    api._agent_event = lambda e, target=None: None
    api._plugin_briefing = lambda *a, **k: ''
    api._run_tool = lambda *a, **k: {'ok': True}
    monkeypatch.setattr(main, 'PLUGIN_HOST', None)
    monkeypatch.setattr(main, '_usage_record', lambda usage, model: {})
    captured = []
    said = {}

    def fake_post(url, key, payload):
        captured.append(dict(payload))
        return {'choices': [{'finish_reason': 'stop', 'message': {
            'role': 'assistant', 'content': '答案是 42',
            'reasoning_content': '先列方程，再求解。'}}]}

    api._post_chat = fake_post
    api._agent_say = lambda text, target=None, req_id='', think='', secs=0: said.update(
        text=text, think=think, secs=secs)
    api._agent_worker([{'role': 'system', 'content': 'S'},
                       {'role': 'user', 'content': '算一下'}],
                      'http://x/v1', 'k', 'm', {'think': 1})
    assert captured and captured[0].get('reasoning_effort') == 'medium'
    assert said.get('text') == '答案是 42'
    assert '先列方程' in said.get('think', '')
    assert said.get('secs', 0) >= 1

    captured.clear()
    said.clear()
    api._agent_worker([{'role': 'user', 'content': '再算一下'}],
                      'http://x/v1', 'k', 'm', {})
    assert 'reasoning_effort' not in captured[0]


def test_focus_save_then_complete_marks_todo_and_checkin_done(tmp_path):
    from domain_service import DomainService
    from domain_store import DomainStore

    store = DomainStore(tmp_path / "domain.db", data_path=tmp_path / "data.json")
    svc = DomainService(store, data_provider=lambda: {})

    # 任务：创建 -> 专注 -> 保存成果 -> 结束 -> done
    tid = svc.apply({'kind': 'todo_add', 'op_id': 'v278-t-add', 'text': '写完线代作业'})['id']
    r = svc.apply({'kind': 'focus_start', 'op_id': 'v278-f-start', 'id': tid, 'countup': True})
    assert r['ok'], r
    at = svc.snapshot()['focus']['at']
    sv = svc.apply({'kind': 'focus_result_save', 'op_id': 'v278-f-save', 'at': at,
                    'text': '写完了前两节'})
    assert sv['ok'], sv
    en = svc.apply({'kind': 'focus_end', 'op_id': 'v278-f-end', 'at': at})
    assert en['ok'] and en['rec']['result']['text'] == '写完了前两节', en
    dc = svc.apply({'kind': 'focus_decide', 'op_id': 'v278-f-done',
                    'action': 'done', 'at': en['rec']['at']})
    assert dc['ok'], dc
    todo = next(x for x in svc.snapshot()['todos'] if x['id'] == tid)
    assert todo.get('done') is True

    # 打卡：创建任务 -> 专注 -> 保存成果 -> 结束 -> done(打卡)
    cid = svc.apply({'kind': 'checkin_add', 'op_id': 'v278-c-add', 'name': '背单词'})['data']['id']
    r2 = svc.apply({'kind': 'focus_start', 'op_id': 'v278-c-start', 'ck_id': cid,
                    'countup': True})
    assert r2['ok'], r2
    at2 = svc.snapshot()['focus']['at']
    svc.apply({'kind': 'focus_result_save', 'op_id': 'v278-c-save', 'at': at2,
               'text': '背了 50 个'})
    en2 = svc.apply({'kind': 'focus_end', 'op_id': 'v278-c-end', 'at': at2})
    assert en2['ok'] and en2['rec']['result']['text'] == '背了 50 个', en2
    dc2 = svc.apply({'kind': 'focus_decide', 'op_id': 'v278-c-done',
                     'action': 'done', 'at': en2['rec']['at']})
    assert dc2['ok'], dc2
    ck = next(x for x in svc._list('checkin_tasks') if x['id'] == cid)
    assert any(bool(v) for v in (ck.get('days') or {}).values())


# ---- 实现清单 3 第 4 项：专注计时同步（学习平台暂停后桌宠必须跟着停表） ----


class _FakeWin:
    """记录主进程往主窗推的 __domainSync 脚本，代替 pywebview 窗口。"""

    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def evaluate_js(self, js):
        if self.fail:
            raise RuntimeError('window busy')
        self.calls.append(js)
        return {'ok': True}


def _make_sync_api(store, win=None):
    import main

    api = main.Api.__new__(main.Api)
    api._domain_store = store
    api._window = win
    api._pending_sync = {}
    api._sync_rev = {}
    api._sync_order_lock = threading.RLock()
    api._push_lock = threading.Lock()
    api._pushing = 0
    api._quitting = False
    api._in_bridge = 0
    api._bridge_lock = threading.Lock()
    return api


def _sync_payloads(win):
    out = []
    for js in win.calls:
        assert 'window.__domainSync(' in js, js
        raw = js.split('window.__domainSync(', 1)[1].rsplit(') : false', 1)[0]
        out.append(json.loads(raw))
    return out


def test_domain_store_versioned_read_matches_snapshot(tmp_path):
    from domain_service import DomainService
    from domain_store import DomainStore

    store = DomainStore(tmp_path / 'domain.db', data_path=tmp_path / 'data.json')
    svc = DomainService(store, data_provider=lambda: {})
    svc.apply({'kind': 'focus_start', 'op_id': 'v278-v-start', 'free': True})
    svc.apply({'kind': 'focus_pause', 'op_id': 'v278-v-pause'})

    vs = store.domain_versions()
    assert vs.get('focus_live', 0) >= 1 and vs.get('focus', 0) == 0
    only = store.domain_versions(('focus_live', 'focus'))
    assert only == {'focus_live': vs['focus_live'], 'focus': 0}
    assert store.domain_versions(()) == {}

    val, rev = store.read_domain_versioned('focus_live', {})
    assert val.get('status') == 'paused' and val.get('at'), val
    assert rev == only['focus_live']

    # 结束自由专注：live 清空、focus 落记录，版本化读取能同时拿到新内容与新版本
    en = svc.apply({'kind': 'focus_end', 'op_id': 'v278-v-end'})
    assert en['ok'], en
    only2 = store.domain_versions(('focus_live', 'focus'))
    assert only2['focus'] >= 1 and only2['focus_live'] > only['focus_live']
    lst, frev = store.read_domain_versioned('focus', [])
    assert len(lst) == 1 and lst[0]['at'] == en['rec']['at']
    assert lst == store.read_domain('focus') and frev == only2['focus']
    live2, lrev = store.read_domain_versioned('focus_live', {})
    assert live2 == {} and lrev == only2['focus_live']
    assert store.read_domain_versioned('no_such_domain', {'x': 1}) == ({'x': 1}, 0)


def test_study_process_focus_pause_pushes_paused_live_to_pet(tmp_path):
    from domain_service import DomainService
    from domain_store import DomainStore

    db = tmp_path / 'domain.db'
    data = tmp_path / 'data.json'
    store_pet = DomainStore(db, data_path=data)
    store_study = DomainStore(db, data_path=data)
    svc_study = DomainService(store_study, data_provider=lambda: {})

    # 学习平台是独立进程：用自己的存储连接开一轮待办正计时
    tid = svc_study.apply({'kind': 'todo_add', 'op_id': 'v278-s-todo',
                           'text': '线代第三章'})['id']
    st = svc_study.apply({'kind': 'focus_start', 'op_id': 'v278-s-start',
                          'id': tid, 'countup': True})
    assert st['ok'], st
    at = svc_study.snapshot()['focus']['at']

    win = _FakeWin()
    api = _make_sync_api(store_pet, win)
    seen = api._focus_sync_baseline()
    base_live = seen['focus_live']
    assert base_live >= 1
    # 基线之后没有变化：不重复推，主窗保持安静
    assert api._focus_watch_tick(seen) == []
    assert win.calls == []

    # 学习平台暂停：主进程轮询到 focus_live 版本变化，把权威 paused 推给主窗
    p = svc_study.apply({'kind': 'focus_pause', 'op_id': 'v278-s-pause', 'at': at})
    assert p['ok'], p
    pushed = api._focus_watch_tick(seen)
    assert len(pushed) == 1 and pushed[0]['ok'] is True, pushed
    assert pushed[0]['domain'] == 'focus_live'
    assert pushed[0]['rev'] > base_live
    pl = _sync_payloads(win)
    assert len(pl) == 1
    assert pl[0]['domain'] == 'focus_live' and pl[0]['kind'] == 'focus_sync'
    assert pl[0]['rev'] == pushed[0]['rev']
    assert pl[0]['items']['status'] == 'paused'
    assert pl[0]['items']['at'] == at and pl[0]['items']['startedAt'] == 0

    # 版本没再变化：下一轮不再重推
    assert api._focus_watch_tick(seen) == []
    assert len(win.calls) == 1

    # 迟到的旧包（如主窗自己提交时排队的 running）不能覆盖新状态
    stale = api._push_domain_sync({'domain': 'focus_live',
                                   'items': {'status': 'running', 'at': at},
                                   'rev': base_live, 'touched': [], 'kind': 'focus_pause'})
    assert stale is True and len(win.calls) == 1
    assert 'focus_live' not in api._pending_sync

    # 继续：新一轮版本推回 running
    r = svc_study.apply({'kind': 'focus_resume', 'op_id': 'v278-s-resume', 'at': at})
    assert r['ok'], r
    pushed = api._focus_watch_tick(seen)
    assert [x['domain'] for x in pushed] == ['focus_live'] and pushed[0]['ok']
    pl = _sync_payloads(win)
    assert len(pl) == 2 and pl[-1]['items']['status'] == 'running'
    assert pl[-1]['items']['startedAt'] > 0

    # 结束：focus_live 收尾态和 focus 记录同时同步，桌宠能收掉计时并显示结束卡
    en = svc_study.apply({'kind': 'focus_end', 'op_id': 'v278-s-end', 'at': at})
    assert en['ok'], en
    pushed = api._focus_watch_tick(seen)
    assert {x['domain'] for x in pushed} == {'focus_live', 'focus'}
    assert all(x['ok'] for x in pushed), pushed
    pl = _sync_payloads(win)
    last = {p['domain']: p for p in pl[-2:]}
    assert last['focus_live']['items']['status'] == 'ended'
    assert last['focus_live']['items']['recAt'] == at
    assert len(last['focus']['items']) == 1 and last['focus']['items'][0]['at'] == at


def test_focus_sync_retries_after_window_not_ready(tmp_path):
    from domain_service import DomainService
    from domain_store import DomainStore

    db = tmp_path / 'domain.db'
    data = tmp_path / 'data.json'
    store_pet = DomainStore(db, data_path=data)
    svc = DomainService(DomainStore(db, data_path=data), data_provider=lambda: {})
    api = _make_sync_api(store_pet, win=None)
    seen = api._focus_sync_baseline()

    st = svc.apply({'kind': 'focus_start', 'op_id': 'v278-p-start',
                    'countup': True, 'free': True})
    assert st['ok'], st
    pushed = api._focus_watch_tick(seen)
    assert len(pushed) == 1 and pushed[0]['ok'] is False, pushed
    assert pushed[0]['domain'] == 'focus_live'
    # 主窗还没就绪：推送失败要留在 pending，不能把状态变化丢掉
    assert api._pending_sync.get('focus_live', {}).get('items', {}).get('status') == 'running'

    # 主窗就绪后，下一轮即使版本没变也会把 pending 补推
    win = _FakeWin()
    api._window = win
    assert api._focus_watch_tick(seen) == []
    pl = _sync_payloads(win)
    assert len(pl) == 1 and pl[0]['domain'] == 'focus_live'
    assert pl[0]['items']['status'] == 'running'
    assert 'focus_live' not in api._pending_sync


def test_focus_watch_loop_stops_and_env_disables(monkeypatch, tmp_path):
    import main
    from domain_store import DomainStore

    api = main.Api.__new__(main.Api)
    api._domain_store = None
    api._quitting = False
    ev = threading.Event()
    api._focus_watch_stop = ev
    t = threading.Thread(target=api._focus_watch_loop, args=({}, 0.05))
    t.start()
    time.sleep(0.12)
    assert t.is_alive()
    ev.set()
    t.join(1.0)
    assert not t.is_alive()

    store = DomainStore(tmp_path / 'd.db', data_path=tmp_path / 'd.json')
    api2 = _make_sync_api(store)
    monkeypatch.setenv('WHALEPET_NO_FOCUS_WATCH', '1')
    assert api2._start_focus_watch() is None
    monkeypatch.delenv('WHALEPET_NO_FOCUS_WATCH', raising=False)
    api3 = main.Api.__new__(main.Api)
    api3._domain_store = None
    assert api3._start_focus_watch() is None

    # 正常启动：后台 daemon 线程只起一条，退出事件能把它停掉
    api4 = _make_sync_api(DomainStore(tmp_path / 'e.db', data_path=tmp_path / 'e.json'))
    th = api4._start_focus_watch(interval=0.05)
    assert th is not None and th.daemon and th.is_alive()
    assert api4._start_focus_watch(interval=0.05) is th
    api4._focus_watch_stop.set()
    th.join(1.0)
    assert not th.is_alive()


def test_domain_read_exposes_focus_live(tmp_path):
    from domain_service import DomainService
    from domain_store import DomainStore

    db = tmp_path / 'domain.db'
    store = DomainStore(db, data_path=tmp_path / 'data.json')
    svc = DomainService(store, data_provider=lambda: {})
    svc.apply({'kind': 'focus_start', 'op_id': 'v278-r-start', 'free': True})
    svc.apply({'kind': 'focus_pause', 'op_id': 'v278-r-pause'})
    api = _make_sync_api(store)
    r = api.domain_read('focus_live')
    assert r['ok'] and r['domain'] == 'focus_live'
    assert r['items']['status'] == 'paused'
    assert r['rev'] == store.domain_version('focus_live')


def test_focus_sync_frontend_and_backend_wiring():
    app = (BASE / 'app.js').read_text(encoding='utf-8')
    # 主窗丢弃迟到的旧版本包，并保留 paused 停表逻辑
    assert "if ((name === 'focus_live' || name === 'focus') && inRev > 0 && seenRev > 0 && inRev < seenRev)" in app
    assert 'return { ok: true, stale: true };' in app
    assert 'fx.running = false; fx.runSince = 0;' in app
    assert 'if (fxTimer) { clearInterval(fxTimer); fxTimer = 0; }' in app

    main_js = (BASE / 'study/main.js').read_text(encoding='utf-8')
    assert "import { configureApi, refresh, api } from './api.js';" in main_js
    assert 'function focusSigOf(f, e)' in main_js
    assert 'function probeFocusSync()' in main_js
    assert '/api/study/focus?ts=' in main_js
    assert 'setInterval(probeFocusSync, 2000);' in main_js

    py = (BASE / 'main.py').read_text(encoding='utf-8')
    assert "FOCUS_SYNC_DOMAINS = ('focus_live', 'focus')" in py
    assert 'def _focus_watch_tick(self, seen):' in py
    assert 'def _start_focus_watch(self, interval=0.5):' in py
    assert 'app_api._start_focus_watch()' in py
