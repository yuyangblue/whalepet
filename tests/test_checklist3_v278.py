# -*- coding: utf-8 -*-
"""v278 实现清单 3 回归：专注保存并完成、领域版本化读取。"""
from __future__ import annotations


def test_focus_save_then_complete_marks_todo_and_checkin_done(tmp_path):
    from domain.domain_service import DomainService
    from domain.domain_store import DomainStore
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


def test_domain_store_versioned_read_matches_snapshot(tmp_path):
    from domain.domain_service import DomainService
    from domain.domain_store import DomainStore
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

    # 结束专注：live 转「已结束」(前端弹结束决定卡)、focus 落记录，版本化读取能同时拿到新内容与新版本
    en = svc.apply({'kind': 'focus_end', 'op_id': 'v278-v-end'})
    assert en['ok'], en
    only2 = store.domain_versions(('focus_live', 'focus'))
    assert only2['focus'] >= 1 and only2['focus_live'] > only['focus_live']
    lst, frev = store.read_domain_versioned('focus', [])
    assert len(lst) == 1 and lst[0]['at'] == en['rec']['at']
    assert lst == store.read_domain('focus') and frev == only2['focus']
    live2, lrev = store.read_domain_versioned('focus_live', {})
    assert live2.get('status') == 'ended' and live2.get('recAt') == en['rec']['at'], live2
    assert lrev == only2['focus_live']
    assert store.read_domain_versioned('no_such_domain', {'x': 1}) == ({'x': 1}, 0)
