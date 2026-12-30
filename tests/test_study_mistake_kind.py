# -*- coding: utf-8 -*-
"""v265：错题本扩充为「错题 + 疑惑」，MCP/REST/快照与筛选兼容老数据。"""
import json
from domain import domain_service
from domain import domain_store
from domain import study_hub



def _make(tmp_path):
    svc = domain_service.DomainService(
        domain_store.DomainStore(tmp_path / 'domain.db', data_path=tmp_path / 'data.json'),
        data_provider=lambda: {})
    hub = study_hub.StudyHub(svc, tmp_path)
    return svc, hub


_seq = [0]


def _op(kind, **kw):
    _seq[0] += 1
    return {'kind': kind, 'op_id': 'mk-test-%d' % _seq[0], **kw}


def _add_mistake(svc, subject, text, why='', item_kind=None):
    op = _op('mistake_add', subject=subject, text=text, why=why)
    if item_kind is not None:
        op['item_kind'] = item_kind
    return svc.apply(op)


def test_mistake_add_kind_apply_and_snapshot(tmp_path):
    svc, hub = _make(tmp_path)
    r = _add_mistake(svc, '高数', '极限算错', '等价无穷小用反')
    assert r['ok'] and r['data']['kind'] == 'mistake', r
    assert '错题本' in r['summary']
    r2 = _add_mistake(svc, '线代', '特征值为什么要正交化？', '没听懂施密特', item_kind='doubt')
    assert r2['ok'] and r2['data']['kind'] == 'doubt', r2
    assert '疑惑本' in r2['summary']
    # 兼容 category / 中文别名
    r3 = _add_mistake(svc, '概率论', '全概率公式什么时候用', item_kind='doubt')
    assert r3['ok'] and r3['data']['kind'] == 'doubt'
    r4 = svc.apply(_op('mistake_add', subject='离散', text='同余方向搞反',
                       category='疑惑'))
    assert r4['ok'] and r4['data']['kind'] == 'doubt'

    snap = hub.full_state()['state']
    items = snap['mistakes']
    by_text = {m['text']: m for m in items}
    assert by_text['极限算错']['kind'] == 'mistake'
    assert by_text['极限算错']['kindLabel'] == '错题'
    assert by_text['特征值为什么要正交化？']['kind'] == 'doubt'
    assert by_text['特征值为什么要正交化？']['kindLabel'] == '疑惑'
    assert by_text['同余方向搞反']['kind'] == 'doubt'
    # 老数据缺 kind 时按错题处理
    legacy = svc._list('mistakes')
    legacy.append({'id': 'mklegacy', 'subject': '英语', 'text': '虚拟语气老记录',
                   'why': '', 'stage': 0, 'hits': 0, 'next': '', 'at': ''})
    saved = svc.store.replace_domain('mistakes', legacy, source='test', action='legacy')
    assert saved is not None
    items2 = hub.full_state()['state']['mistakes']
    leg = next(m for m in items2 if m['id'] == 'mklegacy')
    assert leg['kind'] == 'mistake' and leg['kindLabel'] == '错题'
    # 复习疑惑不会丢类型
    assert svc.apply(_op('mistake_review', id=r2['data']['id']))['ok']
    m = next(x for x in svc._list('mistakes') if x['id'] == r2['data']['id'])
    assert m['kind'] == 'doubt' and int(m['hits']) == 1


def test_mistake_mcp_kind_and_filters(tmp_path):
    svc, hub = _make(tmp_path)
    r1 = hub.mcp_call('study_mistake_add', {'text': '一道错题', 'subject': '高数', 'kind': 'mistake'})
    assert r1['ok'] and r1['data']['kind'] == 'mistake', r1
    r2 = hub.mcp_call('study_mistake_add', {'text': '一条疑惑', 'subject': '高数', 'why': '卡在定义',
                                            'kind': 'doubt'})
    assert r2['ok'] and r2['data']['kind'] == 'doubt', r2
    r3 = hub.mcp_call('study_mistake_add', {'text': '默认还是错题', 'subject': '线代'})
    assert r3['ok'] and r3['data']['kind'] == 'mistake', r3
    all_r = hub.mcp_call('study_mistake_list', {})
    assert all_r['ok'] and len(all_r['items']) == 3
    assert all_r['counts'] == {'total': 3, 'mistake': 2, 'doubt': 1, 'archived': 0}
    doubt_r = hub.mcp_call('study_mistake_list', {'kind': 'doubt'})
    assert [m['text'] for m in doubt_r['items']] == ['一条疑惑']
    mis_r = hub.mcp_call('study_mistake_list', {'kind': 'mistake'})
    assert {m['text'] for m in mis_r['items']} == {'一道错题', '默认还是错题'}
    subj_r = hub.mcp_call('study_mistake_list', {'kind': 'doubt', 'subject': '高数'})
    assert len(subj_r['items']) == 1
    none_r = hub.mcp_call('study_mistake_list', {'kind': 'doubt', 'subject': '线代'})
    assert none_r['items'] == []
    # 筛选 due 只看到期；新建的 next 都是明天，今天不应到期
    assert hub.mcp_call('study_mistake_list', {'due': True})['items'] == []
    # MCP schema 暴露 kind
    tools = {t['name']: t for t in study_hub.MCP_TOOLS}
    for name in ('study_mistake_list', 'study_mistake_add'):
        assert 'kind' in tools[name]['inputSchema']['properties']


def test_mistake_rest_filter_and_snapshot(tmp_path):
    svc, hub = _make(tmp_path)
    svc.apply(_op('mistake_add', subject='高数', text='错题一'))
    svc.apply(_op('mistake_add', subject='高数', text='疑惑一', item_kind='doubt'))
    headers = {'X-Study-Token': hub.token}

    status, _, body = hub.handle('GET', '/api/study/mistakes', headers=headers)
    assert status == 200 and len(json.loads(body)['items']) == 2
    status, _, body = hub.handle('GET', '/api/study/mistakes', headers=headers,
                                 query={'kind': 'doubt', 'token': hub.token})
    items = json.loads(body)['items']
    assert status == 200 and [m['text'] for m in items] == ['疑惑一']
    status, _, body = hub.handle('GET', '/api/study/mistake', headers=headers,
                                 query={'kind': 'mistake', 'subject': '高数'})
    assert status == 200 and [m['text'] for m in json.loads(body)['items']] == ['错题一']
    status, _, body = hub.handle('GET', '/api/study/mistakes')
    assert status == 401
    # study_snapshot 也带 kind
    snap = hub.mcp_call('study_snapshot', {})
    assert {m['kind'] for m in snap['mistakes']} == {'mistake', 'doubt'}
