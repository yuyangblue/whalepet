# -*- coding: utf-8 -*-
"""鲸鱼娘 · 学习域 定时日程（由 DomainService 组合；对外入口仍是 apply(op)）。"""
from __future__ import annotations

from domain.domain_common import *
from domain.domain_common import today_key as _common_today_key


def today_key():
    """兼容旧测试 monkeypatch domain_service.today_key：运行时优先走 domain_service 模块属性。"""
    import sys
    ds = sys.modules.get('domain.domain_service')
    return getattr(ds, 'today_key', _common_today_key)() if ds is not None else _common_today_key()


class ScheduleOpsMixin:
    def _op_schedule_add(self, op):
        title = str(op.get('title') or '').strip()
        if not title:
            msg = '这条规则叫什么？'
            return {'ok': False, 'err': msg, 'summary': msg}
        kind = str(op.get('sched_kind') or 'daily')
        if kind not in ('daily', 'weekly', 'once', 'interval'):
            kind = 'daily'
        t = str(op.get('time') or '').strip()
        if kind in ('daily', 'weekly', 'once') and not _hm_ok(t):
            msg = '几点？给个 HH:MM'
            return {'ok': False, 'err': msg, 'summary': msg}
        if kind == 'weekly' and not (isinstance(op.get('days'), list) and op.get('days')):
            msg = '每周几？1 是周一'
            return {'ok': False, 'err': msg, 'summary': msg}
        day = str(op.get('date') or '')
        if kind == 'once' and (not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', day)
                               or parse_day(day) is None):
            msg = '哪一天？YYYY-MM-DD'
            return {'ok': False, 'err': msg, 'summary': msg}
        rule = sched_norm({'title': title, 'kind': kind, 'time': t, 'date': op.get('date'),
                           'days': op.get('days'), 'every': op.get('every'),
                           'prompt': op.get('prompt'), 'action': 'say', 'from': 'agent'})
        items = self._list('schedules')
        items.append(rule)
        rev = self._save_domain('schedules', items, 'schedule_add', op.get('op_id'))
        summary = '定好了「%s」%s' % (rule['title'], sched_when(rule))
        return {'ok': True, 'summary': summary, 'data': {'id': rule['id'], 'when': sched_when(rule)},
                'sync': {'domain': 'schedules', 'items': items, 'rev': rev, 'kind': 'schedule_add'}}

    def _op_schedule_update(self, op):
        kw = str(op.get('keyword') or '').strip()
        if not kw:
            msg = '改哪一条？给个关键词'
            return {'ok': False, 'err': msg, 'summary': msg}
        items = self._list('schedules')
        hits = [r for r in items if kw in str(r.get('title') or '')]
        if not hits:
            msg = '没有叫「%s」的定时任务' % kw
            return {'ok': False, 'err': msg, 'summary': msg}
        if len(hits) > 1:
            msg = '有好几条都对得上：' + '、'.join(str(r.get('title') or '') for r in hits[:4])
            return {'ok': False, 'err': msg, 'summary': msg}
        r = hits[0]
        changed = []
        title = str(op.get('title') or '').strip()
        if title and title != r.get('title'):
            r['title'] = title[:30]
            changed.append('名字')
        if _hm_ok(op.get('time')):
            r['time'] = _hm_pad(op.get('time'))
            changed.append('时间 ' + r['time'])
        if isinstance(op.get('days'), list):
            days = []
            for n in op.get('days'):
                try:
                    n = int(n)
                except (TypeError, ValueError):
                    continue
                if 1 <= n <= 7:
                    days.append(n)
            r['days'] = days
            changed.append('星期')
        try:
            ev = float(op.get('every') or 0)
        except (TypeError, ValueError):
            ev = 0
        if ev > 0:
            r['every'] = max(15, int(round(ev)))
            changed.append('间隔')
        if isinstance(op.get('prompt'), str) and op.get('prompt').strip():
            r['prompt'] = op.get('prompt').strip()[:300]
            changed.append('要做的事')
        if isinstance(op.get('enabled'), bool) and bool(r.get('enabled')) != op.get('enabled'):
            r['enabled'] = op.get('enabled')
            changed.append('恢复' if op.get('enabled') else '停用')
        if not changed:
            msg = '要改什么？时间、星期、内容都没给'
            return {'ok': False, 'err': msg, 'summary': msg}
        # 时间类改动要重新给机会，否则今天那把钥匙已经用掉
        for k in ('lastKey', 'retryPending', 'retryKey', 'retryTries', 'retryAt', 'inFlightAt'):
            r.pop(k, None)
        items = [r if x.get('id') == r.get('id') else x for x in items]
        rev = self._save_domain('schedules', items, 'schedule_update', op.get('op_id'))
        summary = '「%s」改了%s' % (r.get('title'), '、'.join(changed))
        return {'ok': True, 'summary': summary, 'data': {'id': r.get('id'), 'when': sched_when(r)},
                'sync': {'domain': 'schedules', 'items': items, 'rev': rev, 'kind': 'schedule_update'}}

    def _op_schedule_delete(self, op):
        kw = str(op.get('keyword') or '').strip()
        if not kw:
            msg = '撤哪一条？给个关键词'
            return {'ok': False, 'err': msg, 'summary': msg}
        items = self._list('schedules')
        hits = [r for r in items if kw in str(r.get('title') or '')]
        if not hits:
            msg = '没有叫「%s」的定时任务' % kw
            return {'ok': False, 'err': msg, 'summary': msg}
        if len(hits) > 1:
            msg = '有好几条都对得上：' + '、'.join(str(r.get('title') or '') for r in hits[:4])
            return {'ok': False, 'err': msg, 'summary': msg}
        hit = hits[0]
        items = [r for r in items if r.get('id') != hit.get('id')]
        rev = self._save_domain('schedules', items, 'schedule_delete', op.get('op_id'))
        summary = '撤掉了「%s」' % hit.get('title')
        return {'ok': True, 'summary': summary,
                'sync': {'domain': 'schedules', 'items': items, 'rev': rev, 'kind': 'schedule_delete'}}
