# -*- coding: utf-8 -*-
"""鲸鱼娘 · 学习域 打卡习惯（由 DomainService 组合；对外入口仍是 apply(op)）。"""
from __future__ import annotations

from domain_common import *
from domain_common import today_key as _common_today_key


def today_key():
    """兼容旧测试 monkeypatch domain_service.today_key：运行时优先走 domain_service 模块属性。"""
    import sys
    ds = sys.modules.get('domain_service')
    return getattr(ds, 'today_key', _common_today_key)() if ds is not None else _common_today_key()


class CheckinOpsMixin:
    def _mark_checkin_for_focus(self, cid, op_id):
        """打卡专注结束选「完成」时顺带打今天的卡；已打过不重复写。返回 (syncs, msg)。"""
        items = self._list('checkin_tasks')
        t = next((x for x in items if str(x.get('id') or '') == str(cid)), None)
        if t is None:
            return [], ''
        tk = today_key()
        days = t.get('days') if isinstance(t.get('days'), dict) else {}
        if days.get(tk):
            return [], '打卡「%s」今天已经打过了' % str(t.get('name') or '')
        days[tk] = True
        t['days'] = days
        rev1 = self._save_domain('checkin_tasks', items, 'focus_checkin_done', op_id)
        merged = {}
        for x in items:
            for k, v in (x.get('days') or {}).items():
                if v:
                    merged[k] = True
        saved = self.store.replace_domain('checkins', merged, source='learn_apply',
                                          action='focus_checkin_done',
                                          note=str(op_id or '')[:40], bump=True)
        rev2 = self._saved_rev(saved, '打卡汇总')
        return [{'domain': 'checkin_tasks', 'items': items, 'rev': rev1,
                 'touched': [t.get('id')], 'kind': 'focus_checkin_done'},
                {'domain': 'checkins', 'items': merged, 'rev': rev2,
                 'kind': 'focus_checkin_done'}], '打卡「%s」也打上了' % str(t.get('name') or '')

    def _op_checkin_add(self, op):
        name = str(op.get('name') or '').strip()
        if not name:
            msg = '这个打卡任务叫什么？'
            return {'ok': False, 'err': msg, 'summary': msg}
        items = self._list('checkin_tasks')
        if any(str(t.get('name') or '') == name for t in items):
            msg = '已经有「%s」这个打卡了' % name
            return {'ok': False, 'err': msg, 'summary': msg}
        t = {'id': new_id('ck'), 'name': name[:30], 'since': today_key(), 'days': {}}
        items.append(t)
        rev = self._save_domain('checkin_tasks', items, 'checkin_add', op.get('op_id'))
        summary = '加了打卡「%s」，今天就能打' % name
        return {'ok': True, 'summary': summary, 'data': {'id': t['id']},
                'sync': {'domain': 'checkin_tasks', 'items': items, 'rev': rev, 'kind': 'checkin_add'}}

    def _op_checkin_mark(self, op):
        items = self._list('checkin_tasks')
        r = self._tool_find(items, op.get('keyword'), 'name', op.get('id'))
        if r['hit'] is None:
            msg = ('有好几个打卡任务像：' + '、'.join(r['cands'])) if r['many'] else '没这个打卡任务'
            return {'ok': False, 'err': msg, 'summary': msg}
        t = r['hit']
        tk = today_key()
        days = t.get('days') if isinstance(t.get('days'), dict) else {}
        if days.get(tk):
            return {'ok': True, 'already': True, 'summary': '「%s」今天已经打过了' % t.get('name'),
                    'data': {'already': True}}
        days[tk] = True
        t['days'] = days
        rev1 = self._save_domain('checkin_tasks', items, 'checkin_mark', op.get('op_id'))
        merged = {}
        for x in items:
            for k, v in (x.get('days') or {}).items():
                if v:
                    merged[k] = True
        saved = self.store.replace_domain('checkins', merged, source='learn_apply',
                                          action='checkin_mark',
                                          note=str(op.get('op_id') or '')[:40], bump=True)
        rev2 = self._saved_rev(saved, '打卡汇总')
        summary = '「%s」今天打上了' % t.get('name')
        return {'ok': True, 'summary': summary, 'data': {'id': t.get('id'), 'day': tk},
                'sync': [{'domain': 'checkin_tasks', 'items': items, 'rev': rev1, 'kind': 'checkin_mark'},
                         {'domain': 'checkins', 'items': merged, 'rev': rev2, 'kind': 'checkin_mark'}]}

    def _op_checkin_rename(self, op):
        items = self._list('checkin_tasks')
        kw = op.get('keyword') or op.get('old_name') or op.get('from')
        r = self._tool_find(items, kw, 'name', op.get('id'))
        if r['hit'] is None:
            msg = ('有好几个打卡任务像：' + '、'.join(r['cands'])) if r['many'] else '没这个打卡任务'
            return {'ok': False, 'code': 'E_CONFLICT' if r['many'] else 'E_NOTFOUND',
                    'err': msg, 'summary': msg}
        t = r['hit']
        new = str(op.get('name') or op.get('new_name') or op.get('to') or '').strip()
        if not new:
            msg = '改成什么名字？'
            return {'ok': False, 'code': 'E_VALIDATION', 'err': msg, 'summary': msg}
        new = new[:30]
        if new == str(t.get('name') or ''):
            return {'ok': True, 'summary': '名字没变，还是「%s」' % new,
                    'data': {'id': t.get('id'), 'name': new}}
        if any(str(c.get('name') or '') == new and c.get('id') != t.get('id') for c in items):
            msg = '已经有「%s」这个打卡了' % new
            return {'ok': False, 'code': 'E_CONFLICT', 'err': msg, 'summary': msg}
        old = str(t.get('name') or '')
        t['name'] = new
        rev = self._save_domain('checkin_tasks', items, 'checkin_rename', op.get('op_id'))
        return {'ok': True, 'summary': '把打卡「%s」改成了「%s」' % (old, new),
                'data': {'id': t.get('id'), 'name': new, 'oldName': old},
                'sync': {'domain': 'checkin_tasks', 'items': items, 'rev': rev,
                         'kind': 'checkin_rename'}}

    def _op_checkin_delete(self, op):
        cid = str(op.get('id') or '').strip()
        items = self._list('checkin_tasks')
        hit = next((c for c in items if str(c.get('id') or '') == cid), None)
        if hit is None:
            return {'ok': False, 'err': '没找到这个打卡任务', 'summary': '没找到这个打卡任务'}
        items = [c for c in items if str(c.get('id') or '') != cid]
        rev1 = self._save_domain('checkin_tasks', items, 'checkin_delete', op.get('op_id'))
        # 重算 checkins 合并表：只保留还存在的任务打过的日子
        merged = {}
        for x in items:
            for k, v in (x.get('days') or {}).items():
                if v:
                    merged[k] = True
        saved = self.store.replace_domain('checkins', merged, source='learn_apply',
                                          action='checkin_delete',
                                          note=str(op.get('op_id') or '')[:40], bump=True)
        rev2 = self._saved_rev(saved, '打卡汇总')
        return {'ok': True, 'summary': '删掉了打卡「%s」' % str(hit.get('name') or ''),
                'data': {'id': cid},
                'sync': [{'domain': 'checkin_tasks', 'items': items, 'rev': rev1, 'kind': 'checkin_delete'},
                         {'domain': 'checkins', 'items': merged, 'rev': rev2, 'kind': 'checkin_delete'}]}
