# -*- coding: utf-8 -*-
"""鲸鱼娘 · 学习域 错题与疑惑（由 DomainService 组合；对外入口仍是 apply(op)）。"""
from __future__ import annotations

from domain.domain_common import *
from domain.domain_common import today_key as _common_today_key


def today_key():
    """兼容旧测试 monkeypatch domain_service.today_key：运行时优先走 domain_service 模块属性。"""
    import sys
    ds = sys.modules.get('domain.domain_service')
    return getattr(ds, 'today_key', _common_today_key)() if ds is not None else _common_today_key()


class MistakeOpsMixin:
    def _op_mistake_add(self, op):
        text = str(op.get('text') or '').strip()
        if not text:
            msg = '得先说清是哪道题或疑惑是什么'
            return {'ok': False, 'err': msg, 'summary': msg}
        subject = str(op.get('subject') or '').strip()[:12] or '未分类'
        # apply 顶层的 kind 是操作名，条目类型用 item_kind（兼容 type / 旧 category 别名）
        raw_kind = op.get('item_kind') if op.get('item_kind') is not None else op.get('type')
        raw_cat = op.get('mistake_category') if op.get('mistake_category') is not None else op.get('category')
        if raw_kind in (None, '') and str(raw_cat or '').strip().lower() in (
                'mistake', 'doubt', 'question', '错题', '疑惑', '疑问', '不会'):
            kind = mistake_kind(raw_cat)
            category = ''
        else:
            kind = mistake_kind(raw_kind)
            category = mistake_category(raw_cat)
        label = mistake_kind_label(kind)
        tags = mistake_tags(op.get('tags') if op.get('tags') is not None else op.get('tag'))
        tk = today_key()
        m = {'id': new_id('mk'), 'subject': subject, 'kind': kind, 'text': text[:4000],
             'why': str(op.get('why') or '').strip()[:4000],
             'category': category, 'tags': tags, 'stage': 0, 'hits': 0,
             'at': datetime.now().isoformat(timespec='milliseconds'),
             'next': mistake_next(0, tk)}
        items = self._list('mistakes')
        items.append(m)
        rev = self._save_domain('mistakes', items, 'mistake_add', op.get('op_id'))
        catHint = (' · ' + category) if category else ''
        summary = '记进%s本了（%s%s），%s 再来过一遍' % (label, subject, catHint, m['next'][5:])
        return {'ok': True, 'summary': summary,
                'data': {'id': m['id'], 'kind': kind, 'kindLabel': label,
                         'category': category, 'tags': tags, 'next': m['next']},
                'sync': {'domain': 'mistakes', 'items': items, 'rev': rev, 'kind': 'mistake_add'}}

    def _op_mistake_update(self, op):
        mid = str(op.get('id') or '')
        items = self._list('mistakes')
        m = next((x for x in items if str(x.get('id') or '') == mid), None)
        if m is None:
            msg = '没找到这条记录'
            return {'ok': False, 'code': 'E_NOTFOUND', 'err': msg, 'summary': msg}
        if 'text' in op:
            text = str(op.get('text') or '').strip()
            if not text:
                msg = '内容不能空着'
                return {'ok': False, 'code': 'E_VALIDATION', 'err': msg, 'summary': msg}
            m['text'] = text[:4000]
        if 'why' in op:
            m['why'] = str(op.get('why') or '').strip()[:4000]
        if 'subject' in op:
            m['subject'] = str(op.get('subject') or '').strip()[:12] or '未分类'
        raw_kind = op.get('item_kind') if op.get('item_kind') is not None else op.get('type')
        if raw_kind is not None:
            m['kind'] = mistake_kind(raw_kind)
        if 'category' in op or 'mistake_category' in op:
            raw_cat = op.get('mistake_category') if 'mistake_category' in op else op.get('category')
            m['category'] = mistake_category(raw_cat)
        if 'tags' in op or 'tag' in op:
            m['tags'] = mistake_tags(op.get('tags') if 'tags' in op else op.get('tag'))
        m['updatedAt'] = datetime.now().isoformat(timespec='milliseconds')
        m['kind'] = mistake_kind(m.get('kind'))
        rev = self._save_domain('mistakes', items, 'mistake_update', op.get('op_id'))
        label = mistake_kind_label(m['kind'])
        return {'ok': True, 'summary': '已更新这条%s' % label,
                'data': {'id': m.get('id'), 'kind': m['kind'], 'kindLabel': label,
                         'subject': m.get('subject') or '未分类',
                         'category': mistake_category(m.get('category')),
                         'tags': mistake_tags(m.get('tags')),
                         'text': m.get('text') or '', 'why': m.get('why') or ''},
                'sync': {'domain': 'mistakes', 'items': items, 'rev': rev,
                         'kind': 'mistake_update'}}

    def _op_mistake_delete(self, op):
        mid = str(op.get('id') or '')
        items = self._list('mistakes')
        hit = next((m for m in items if m.get('id') == mid), None)
        if hit is None:
            msg = '没找到这条记录'
            return {'ok': False, 'err': msg, 'summary': msg}
        items = [m for m in items if m.get('id') != mid]
        rev = self._save_domain('mistakes', items, 'mistake_delete', op.get('op_id'))
        summary = '划掉了「%s」' % str(hit.get('text') or '')[:16]
        return {'ok': True, 'summary': summary,
                'sync': {'domain': 'mistakes', 'items': items, 'rev': rev, 'kind': 'mistake_delete'}}

    def _op_mistake_review(self, op):
        mid = str(op.get('id') or '')
        items = self._list('mistakes')
        m = next((x for x in items if x.get('id') == mid), None)
        if m is None:
            msg = '没找到这条记录'
            return {'ok': False, 'err': msg, 'summary': msg}
        m['kind'] = mistake_kind(m.get('kind'))
        r = mistake_review(m, today_key())
        m['stage'] = r['stage']
        m['hits'] = int(m.get('hits') or 0) + 1
        m['lastAt'] = datetime.now().isoformat(timespec='milliseconds')
        if r['done']:
            m['archived'] = True
            m['next'] = ''
        else:
            m['next'] = r['next']
        rev = self._save_domain('mistakes', items, 'mistake_review', op.get('op_id'))
        summary = ('「%s」翻满五遍了，收进记住的' % str(m.get('text') or '')[:10]) if r['done'] \
            else ('过了一遍，%d 天后再来：%s' % (r['gap'], str(m.get('text') or '')[:14]))
        return {'ok': True, 'summary': summary,
                'data': {'stage': m['stage'], 'next': m['next'], 'archived': bool(m.get('archived'))},
                'sync': {'domain': 'mistakes', 'items': items, 'rev': rev, 'kind': 'mistake_review'}}
