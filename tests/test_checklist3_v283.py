# -*- coding: utf-8 -*-
"""v283 实现清单 #14：错题/疑惑字号、Markdown、AI 标签分类。"""
from __future__ import annotations

from pathlib import Path

import domain_service
import domain_store
import main
from study_hub import StudyHub

BASE = Path(__file__).resolve().parents[1]


def _svc(tmp_path):
    dsvc = domain_service.DomainService(domain_store.DomainStore(tmp_path / 'domain.db'))
    return dsvc, StudyHub(dsvc, tmp_path)


def test_mistake_card_font_and_markdown_styles():
    css = (BASE / 'study.css').read_text(encoding='utf-8')
    view = (BASE / 'study' / 'views' / 'mistake.js').read_text(encoding='utf-8')
    assert '.mk-card .t{font-size:16px' in css
    assert '.spread-page .mk-section-t' in css and 'font-size:16px' in css
    assert '.mk-detail-block{' in css and 'font-size:14.5px' in css
    assert 'mdInline(m.text)' in view and 'mdInline(m.why)' in view
    assert 'mdBlock(m.text' in view and 'mdBlock(m.why)' in view
    assert 'Markdown（**粗体**' in view


def test_mistake_long_markdown_roundtrip(tmp_path):
    svc, hub = _svc(tmp_path)
    text = '**题干**\n\n- 第一步\n- 第二步\n\n' + ('长内容' * 300)
    why = '```text\nx = 1\n```\n\n**错因**'
    r = svc.apply({'kind': 'mistake_add', 'op_id': 'md-long-1',
                   'subject': '高数', 'text': text, 'why': why,
                   'item_kind': 'doubt', 'category': '概念', 'tags': ['极限']})
    assert r['ok'], r
    item = hub.mcp_call('study_mistake_detail', {'id': r['data']['id']})['item']
    assert item['text'] == text and item['why'] == why
    assert item['category'] == '概念' and item['tags'] == ['极限']


def test_external_mcp_can_write_and_update_tags_category(tmp_path):
    svc, hub = _svc(tmp_path)
    r = hub.mcp_call('study_mistake_add', {
        'text': '施密特正交化为什么两步？', 'kind': 'doubt',
        'category': '思路', 'tags': ['正交化', '易错']})
    assert r['ok'] and r['data']['kind'] == 'doubt', r
    mid = r['data']['id']
    assert r['data']['category'] == '思路' and r['data']['tags'] == ['正交化', '易错']
    upd = hub.mcp_call('study_mistake_update', {
        'id': mid, 'category': '概念', 'tags': ['中值定理']})
    assert upd['ok'], upd
    item = hub.mcp_call('study_mistake_detail', {'id': mid})['item']
    assert item['category'] == '概念' and item['tags'] == ['中值定理']


def test_builtin_agent_forwards_mistake_kind_category_tags():
    api = main.Api.__new__(main.Api)
    captured = {}

    def fake_apply(op):
        captured.update(op)
        return {'ok': True}

    api.learn_apply = fake_apply
    api._learn_apply_op('mistake_add', {
        'text': '一条疑惑', 'kind': 'doubt', 'category': '概念', 'tags': ['极限']}, 'op-1')
    assert captured['item_kind'] == 'doubt'
    assert captured['category'] == '概念' and captured['tags'] == ['极限']
    captured.clear()
    api._learn_apply_op('mistake_update', {
        'id': 'm1', 'kind': 'mistake', 'category': '', 'tags': []}, 'op-2')
    assert captured['item_kind'] == 'mistake'
    assert captured['category'] == '' and captured['tags'] == []
    names = {x['function']['name'] for x in main.AGENT_TOOLS}
    assert 'mistake_update' in names and 'mistake_update' in main.Api.LEARN_TOOLS
