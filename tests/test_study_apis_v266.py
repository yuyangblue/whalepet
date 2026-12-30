# -*- coding: utf-8 -*-
"""v266：错题标签/分类/详情/编辑、全模块 REST 便捷接口、今日提醒、打卡专注模式。"""
import json
from datetime import date, timedelta
from domain import domain_service
from domain import domain_store
from domain import study_hub


_seq = [0]


def _op(kind, **kw):
    _seq[0] += 1
    return {'kind': kind, 'op_id': 'v266-%d' % _seq[0], **kw}


def _make(tmp_path):
    svc = domain_service.DomainService(
        domain_store.DomainStore(tmp_path / 'domain.db', data_path=tmp_path / 'data.json'),
        data_provider=lambda: {'week1': '2026-09-07', 'whuTerm': '2026-2027-1'})
    hub = study_hub.StudyHub(svc, tmp_path)
    hub.port = 18761
    return svc, hub


def _post(hub, path, data=None):
    status, _, body = hub.handle('POST', path, json.dumps(data or {}).encode('utf-8'),
                                 headers={'X-Study-Token': hub.token})
    return status, json.loads(body.decode('utf-8'))


def _get(hub, path, query=None):
    status, _, body = hub.handle('GET', path, headers={'X-Study-Token': hub.token},
                                 query=query or {})
    return status, json.loads(body.decode('utf-8'))


def _snap(hub):
    return hub.full_state()['state']


def test_mistake_tags_category_detail_update(tmp_path):
    svc, hub = _make(tmp_path)
    r = svc.apply(_op('mistake_add', subject='高数', text='极限算错', why='等价无穷小用反',
                     item_kind='doubt', category='概念', tags='极限, 易错'))
    assert r['ok'], r
    mid = r['data']['id']
    assert r['data']['category'] == '概念' and r['data']['tags'] == ['极限', '易错']
    assert '概念' in r['summary']
    # MCP 新增：kind=doubt + 数组 tags
    r2 = hub.mcp_call('study_mistake_add', {
        'subject': '线代', 'text': '施密特正交化为什么两步？', 'why': '没听懂',
        'kind': 'doubt', 'category': '思路', 'tags': ['正交化', '易错']})
    assert r2['ok'] and r2['data']['kind'] == 'doubt', r2
    assert r2['data']['tags'] == ['正交化', '易错']
    # 缺省分类/标签老数据兼容
    r3 = svc.apply(_op('mistake_add', subject='高数', text='老数据样式'))
    m3 = next(x for x in _snap(hub)['mistakes'] if x['id'] == r3['data']['id'])
    assert m3['category'] == '未分类' and m3['tags'] == []
    # 列表筛选：分类 / 标签 / 关键词 / 类型
    st = _snap(hub)['mistakes']
    assert len(hub.mcp_call('study_mistake_list', {'category': '概念'})['items']) == 1
    assert len(hub.mcp_call('study_mistake_list', {'tag': '易错'})['items']) == 2
    assert len(hub.mcp_call('study_mistake_list', {'q': '施密特'})['items']) == 1
    assert len(hub.mcp_call('study_mistake_list', {'q': '无穷小'})['items']) == 1
    qs = {'kind': 'doubt', 'category': '概念', 'tag': '极限', 'q': '等价'}
    status, body = _get(hub, '/api/study/mistakes', qs)
    assert status == 200 and [x['id'] for x in body['items']] == [mid]
    status, body = _get(hub, '/api/study/mistakes', {'category': '未分类'})
    assert [x['id'] for x in body['items']] == [r3['data']['id']]
    # 详情：MCP / REST 两种路径
    detail = hub.mcp_call('study_mistake_detail', {'id': mid})
    assert detail['ok'] and detail['item']['tags'] == ['极限', '易错']
    assert detail['item']['category'] == '概念' and detail['item']['kindLabel'] == '疑惑'
    status, body = _get(hub, '/api/study/mistake/detail', {'id': mid})
    assert status == 200 and body['item']['text'] == '极限算错'
    status, body = _get(hub, '/api/study/mistakes/' + mid)
    assert status == 200 and body['item']['why'] == '等价无穷小用反'
    status, body = _get(hub, '/api/study/mistake/detail', {'id': 'nope'})
    assert status == 404 and body['ok'] is False
    # 先复习一次，确保更新保留进度
    rev = hub.mcp_call('study_mistake_review', {'id': mid})
    assert rev['ok']
    before = next(x for x in _snap(hub)['mistakes'] if x['id'] == mid)
    assert before['hits'] == 1 and int(before['stage']) >= 1
    # MCP 更新：改类型、分类、标签、正文；复习进度不回退
    upd = hub.mcp_call('study_mistake_update', {
        'id': mid, 'kind': 'mistake', 'category': '计算',
        'tags': ['中值定理', '计算失误'], 'text': '极限计算错', 'why': '等价无穷小用反'})
    assert upd['ok'] and upd['data']['kind'] == 'mistake', upd
    after = next(x for x in _snap(hub)['mistakes'] if x['id'] == mid)
    assert after['kind'] == 'mistake' and after['kindLabel'] == '错题'
    assert after['category'] == '计算' and after['tags'] == ['中值定理', '计算失误']
    assert after['hits'] == before['hits'] and after['stage'] == before['stage']
    assert after['next'] == before['next'] and after['at'] == before['at']
    # REST 便捷更新：清空分类、字符串标签
    status, body = _post(hub, '/api/study/mistake/update', {
        'id': mid, 'kind': 'doubt', 'category': '', 'tags': '公式, 必看', 'subject': ''})
    assert status == 200 and body['ok'], body
    final = next(x for x in _snap(hub)['mistakes'] if x['id'] == mid)
    assert final['kind'] == 'doubt' and final['category'] == '未分类'
    assert final['tags'] == ['公式', '必看'] and final['subject'] == '未分类'
    # REST 便捷新增 + 删除
    status, body = _post(hub, '/api/study/mistake/add', {
        'subject': '英语', 'text': '虚拟语气', 'kind': 'doubt', 'category': '记忆', 'tags': '语法'})
    assert status == 200 and body['ok'], body
    nid = body['data']['id']
    assert _get(hub, '/api/study/mistakes/' + nid)[1]['item']['tags'] == ['语法']
    status, body = _post(hub, '/api/study/mistake/delete', {'id': nid})
    assert status == 200 and body['ok']


def test_full_rest_convenience_and_catalog(tmp_path):
    svc, hub = _make(tmp_path)
    tk = str(svc.snapshot()['now']['date'])
    # 学习计划 REST
    status, rp = _post(hub, '/api/study/review/add', {
        'subject': '高数', 'chapter': '积分', 'date': tk})
    assert status == 200 and rp['ok'], rp
    pid = rp['data']['id']
    status, body = _post(hub, '/api/study/review/stage_add', {'id': pid, 'text': '看例题'})
    assert status == 200 and body['ok'], body
    sid = body['data']['stage']['id']
    assert _post(hub, '/api/study/review/stage_toggle', {'id': pid, 'stage_id': sid})[1]['ok']
    assert _post(hub, '/api/study/review/update', {'id': pid, 'note': '先看例题'} )[1]['ok']
    assert _post(hub, '/api/study/review/done', {'id': pid, 'done': True})[1]['ok']
    # 待办 REST：新增 -> 详情 -> 子项 -> 更新 -> 完成 -> 删除
    status, r = _post(hub, '/api/study/todo/add', {'text': '做题', 'date': tk})
    assert status == 200 and r['ok'], r
    tid = r['id']
    status, r = _post(hub, '/api/study/todo/entry_add', {'id': tid, 'text': '看例题'})
    assert status == 200 and r['ok'], r
    status, det = _get(hub, '/api/study/todo/detail', {'id': tid})
    assert status == 200 and det['ok'] and det['item']['entryTotal'] == 1, det
    eid = det['item']['entries'][0]['id']
    assert _post(hub, '/api/study/todo/entry_toggle', {'id': tid, 'entry_id': eid})[1]['ok']
    det = _get(hub, '/api/study/todo/detail', {'id': tid})[1]
    assert det['item']['entryDone'] == 1 and det['item']['entries'][0]['done'] is True
    mcp_det = hub.mcp_call('study_todo_detail', {'keyword': '做题'})
    assert mcp_det['ok'] and mcp_det['item']['today'] is True
    assert _post(hub, '/api/study/todo/update', {'id': tid, 'text': '做题并订正'})[1]['ok']
    assert _post(hub, '/api/study/todo/done', {'id': tid, 'done': True})[1]['ok']
    assert next(x for x in _snap(hub)['todos'] if x['id'] == tid)['done'] is True
    status, r = _post(hub, '/api/study/todo/add', {'text': '临时待办'})
    assert status == 200 and r['ok']
    tid2 = r['id']
    assert _post(hub, '/api/study/todo/entry_add', {'id': tid2, 'text': '子项A'})[1]['ok']
    det2 = _get(hub, '/api/study/todo/detail', {'id': tid2})[1]['item']
    assert _post(hub, '/api/study/todo/entry_delete', {'id': tid2, 'entry_id': det2['entries'][0]['id']})[1]['ok']
    assert _get(hub, '/api/study/todo/detail', {'id': tid2})[1]['item']['entryTotal'] == 0
    assert _post(hub, '/api/study/todo/delete', {'id': tid2})[1]['ok']
    # 打卡 REST：新增/改名/打卡
    status, r = _post(hub, '/api/study/checkin/add', {'name': '背单词'})
    assert status == 200 and r['ok'], r
    cid = r['data']['id']
    assert _post(hub, '/api/study/checkin/rename', {'id': cid, 'name': '每日背单词'})[1]['ok']
    status, r = _post(hub, '/api/study/checkin/mark', {'id': cid})
    assert status == 200 and r['ok'], r
    ck = next(x for x in _snap(hub)['checkinTasks'] if x['id'] == cid)
    assert ck['done'] is True and ck['streak'] >= 1 and ck['name'] == '每日背单词'
    # 前端用到的学习平台操作都应能在 REST 便捷路径/MCP 中找到（无遗漏功能）
    ui_ops = {
        'review_add', 'review_update', 'review_done', 'review_delete', 'review_shift',
        'review_plan_ai', 'review_stage_add', 'review_stage_toggle', 'review_stage_delete',
        'todo_add', 'todo_update', 'todo_done', 'todo_delete', 'todo_entry_add',
        'todo_entry_toggle', 'todo_entry_delete', 'checkin_add', 'checkin_mark',
        'checkin_rename', 'checkin_delete', 'mistake_add', 'mistake_update',
        'mistake_review', 'mistake_delete', 'focus_start', 'focus_pause', 'focus_resume',
        'focus_end', 'focus_cancel', 'focus_result_save', 'focus_decide',
        'course_add', 'course_update', 'course_delete', 'goal_add', 'goal_update',
        'goal_done', 'goal_delete', 'daylog_add', 'due_add', 'due_update', 'due_delete',
    }
    assert ui_ops <= set(study_hub.REST_OPS.values()), ui_ops - set(study_hub.REST_OPS.values())
    mcp_ops = set(study_hub.MCP_TOOL_NAMES)
    assert 'study_checkin_focus' in mcp_ops and 'study_today' in mcp_ops
    # 其他模块 REST 便捷写入也能识别（合法/校验失败都返回 200，不能 404 或路由缺失）
    for path in study_hub.REST_OPS:
        status, body = _post(hub, path, {})
        assert status == 200, (path, status, body)
    # 接口清单
    status, cap = _get(hub, '/api/study/capabilities')
    assert status == 200 and cap['ok']
    paths = {x['path'] for x in cap['rest']}
    for p in ('/api/study/today', '/api/study/todo/detail?id=', '/api/study/mistake/detail?id=',
              '/api/study/checkin/focus', '/api/study/todo/entry_add', '/api/study/mistake/update'):
        assert p in paths, p
    names = {x['name'] for x in cap['mcp']}
    for n in ('study_today', 'study_todo_detail', 'study_todo_entry_add', 'study_todo_entry_toggle',
              'study_todo_entry_delete', 'study_checkin_focus', 'study_mistake_detail',
              'study_mistake_update'):
        assert n in names, n


def test_checkin_focus_and_auto_mark(tmp_path):
    svc, hub = _make(tmp_path)
    status, r = _post(hub, '/api/study/checkin/add', {'name': '每天背单词'})
    assert status == 200 and r['ok']
    cid = r['data']['id']
    status, r = _post(hub, '/api/study/checkin/add', {'name': '瑜伽'})
    assert status == 200 and r['ok']
    # REST 打卡专注：正计时 + 绑定 ck + 不自动打卡
    status, r = _post(hub, '/api/study/checkin/focus', {'id': cid})
    assert status == 200 and r['ok'] and r['kind'] == 'ck' and r['countup'] is True, r
    assert '打卡专注' in r['summary'] and r['id'] == cid
    state = _snap(hub)
    assert state['focus']['kind'] == 'ck' and state['focus']['id'] == cid
    assert next(x for x in state['checkinTasks'] if x['id'] == cid)['done'] is False
    # 结束 -> decide(done) 顺带打今天的卡（先直接走 apply 验证旧路径兼容）
    ended = svc.apply(_op('focus_end', at=state['focus']['at']))
    assert ended['ok'] and ended['rec']['kind'] == 'ck', ended
    dec = svc.apply(_op('focus_decide', action='done', at=ended['rec']['at']))
    assert dec['ok'] and '打上了' in dec['summary'], dec
    st = _snap(hub)
    ck = next(x for x in st['checkinTasks'] if x['id'] == cid)
    assert ck['done'] is True and ck['streak'] == 1 and ck['total'] == 1
    assert st['focusRounds'][-1]['kind'] == 'ck' and st['focusRounds'][-1]['todo'] == '每天背单词'
    # 已经打过卡的习惯再走一遍「打卡专注 -> 完成」：不重复加天，并提示已经打过
    assert hub.mcp_call('study_checkin_focus', {'id': cid})['ok']
    st_again = _snap(hub)
    end_again = svc.apply(_op('focus_end', at=st_again['focus']['at']))
    dec2 = svc.apply(_op('focus_decide', action='done', at=end_again['rec']['at']))
    assert dec2['ok'] and '已经打过了' in dec2['summary'], dec2
    assert next(x for x in _snap(hub)['checkinTasks'] if x['id'] == cid)['total'] == 1
    # MCP 按关键词发起打卡专注，并在 REST 结束后只结束不打卡
    r2 = hub.mcp_call('study_checkin_focus', {'keyword': '瑜伽'})
    assert r2['ok'] and r2['kind'] == 'ck' and '打卡专注' in r2['summary'], r2
    state2 = _snap(hub)
    cid2 = state2['focus']['id']
    status, ended2 = _post(hub, '/api/study/focus/end', {'at': state2['focus']['at']})
    assert status == 200 and ended2['ok'], ended2
    status, dec_later = _post(hub, '/api/study/focus/decide', {'action': 'later', 'at': ended2['rec']['at']})
    assert status == 200 and dec_later['ok'], dec_later
    ck2 = next(x for x in _snap(hub)['checkinTasks'] if x['id'] == cid2)
    assert ck2['done'] is False and ck2['total'] == 0
    # 再发起并验证 via apply done 时自动 mark（前端「结束并打卡」同路径）
    assert hub.mcp_call('study_checkin_focus', {'keyword': '瑜伽'})['ok']
    state3 = _snap(hub)
    e3 = svc.apply(_op('focus_end', at=state3['focus']['at']))
    d3 = svc.apply(_op('focus_decide', action='done', at=e3['rec']['at']))
    assert d3['ok'] and '打卡' in d3['summary']
    assert next(x for x in _snap(hub)['checkinTasks'] if x['id'] == cid2)['done'] is True


def test_today_reminders_aggregate(tmp_path):
    svc, hub = _make(tmp_path)
    snap = svc.snapshot()
    tk = str(snap['now']['date'])
    yday = str(date.fromisoformat(tk) - timedelta(days=1))
    soon = str(date.fromisoformat(tk) + timedelta(days=3))
    far = str(date.fromisoformat(tk) + timedelta(days=20))
    # 待办：今天 1、逾期 1、已完成 1、未来 1
    assert svc.apply(_op('todo_add', text='今天交作业', date=tk))['ok']
    assert svc.apply(_op('todo_add', text='逾期报告', date=yday))['ok']
    done_r = svc.apply(_op('todo_add', text='已完成', date=tk))
    assert svc.apply(_op('todo_done', id=done_r['id'], done=True))['ok']
    assert svc.apply(_op('todo_add', text='以后再说', date=far))['ok']
    # 打卡：一个未打、一个已打
    c1 = svc.apply(_op('checkin_add', name='跑步'))
    c2 = svc.apply(_op('checkin_add', name='喝水'))
    assert svc.apply(_op('checkin_mark', id=c2['data']['id']))['ok']
    # 错题：一条今天到期、一条未到期、一条已归档今天到期
    m1 = svc.apply(_op('mistake_add', subject='高数', text='极限', item_kind='doubt',
                       category='概念', tags='易错'))
    m2 = svc.apply(_op('mistake_add', subject='高数', text='未到期'))
    m3 = svc.apply(_op('mistake_add', subject='高数', text='已归档到期'))
    raw = svc._list('mistakes')
    for m in raw:
        if m['id'] == m1['data']['id']:
            m['next'] = tk
        elif m['id'] == m3['data']['id']:
            m['next'] = tk
            m['archived'] = True
    svc.store.replace_domain('mistakes', raw, source='test', action='set_next', bump=True)
    # 计划：今天 1、未来 1、已完成 1
    assert svc.apply(_op('review_add', subject='高数', chapter='积分', date=tk))['ok']
    assert svc.apply(_op('review_add', subject='英语', chapter='阅读', date=far))['ok']
    dplan = svc.apply(_op('review_add', subject='线代', chapter='矩阵', date=tk))
    assert svc.apply(_op('review_done', id=dplan['data']['id'], done=True))['ok']
    # 倒数日：3 天后 1、20 天后 1
    assert svc.apply(_op('due_add', name='考试', date=soon))['ok']
    assert svc.apply(_op('due_add', name='很远', date=far))['ok']

    ov = hub.mcp_call('study_today', {})
    assert ov['ok'], ov
    su = ov['summary']
    assert su['todoDue'] == 2 and su['todoOverdue'] == 1, su
    assert su['checkinPending'] == 1 and su['checkinDone'] == 1 and su['checkinTotal'] == 2, su
    assert su['mistakeDue'] == 1, su
    assert su['reviewDue'] == 1, su
    assert su['dueSoon'] == 1 and su['dueOverdue'] == 0, su
    types = [x['type'] for x in ov['reminders']]
    assert types.count('todo') == 2 and types.count('checkin') == 1
    assert types.count('mistake') == 1 and types.count('review') == 1 and types.count('due') == 1
    rm = next(x for x in ov['reminders'] if x['type'] == 'mistake')
    assert rm['kind'] == 'doubt' and rm['category'] == '概念' and rm['tags'] == ['易错'], rm
    assert ov['checkins']['pending'][0]['name'] == '跑步'
    assert [x['text'] for x in ov['reviews']] == ['高数 · 积分']
    # REST 完整/紧凑两种
    status, body = _get(hub, '/api/study/today')
    assert status == 200 and body['ok'] and body['summary'] == su
    assert len(body['reminders']) == len(ov['reminders'])
    status, body2 = _get(hub, '/api/study/today', {'compact': '1'})
    assert status == 200 and body2['reminders'] == ov['reminders'] and 'todos' not in body2
    status, body3 = _get(hub, '/api/study/reminders')
    assert status == 200 and body3['summary']['todoDue'] == 2
