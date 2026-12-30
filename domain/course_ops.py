# -*- coding: utf-8 -*-
"""鲸鱼娘 · 学习域 课表（由 DomainService 组合；对外入口仍是 apply(op)）。"""
from __future__ import annotations

from domain.domain_common import *
from domain.domain_common import today_key as _common_today_key


def today_key():
    """兼容旧测试 monkeypatch domain_service.today_key：运行时优先走 domain_service 模块属性。"""
    import sys
    ds = sys.modules.get('domain.domain_service')
    return getattr(ds, 'today_key', _common_today_key)() if ds is not None else _common_today_key()


class CourseOpsMixin:
    @staticmethod
    def _pad_hm(s):
        p = str(s).split(':')
        return pad2(int(p[0])) + ':' + p[1]

    @staticmethod
    def _weeks(v):
        out = []
        for n in (v if isinstance(v, list) else []):
            try:
                n = int(n)
            except (TypeError, ValueError):
                continue
            if 1 <= n <= 30:
                out.append(n)
        return sorted(set(out))

    @staticmethod
    def _weeks_label(ws):
        ws = sorted(set(int(x) for x in (ws or []) if isinstance(x, int) or str(x).isdigit()))
        ws = [x for x in ws if 1 <= x <= 30]
        if not ws:
            return ''
        parts, start, prev = [], ws[0], ws[0]
        for n in ws[1:] + [None]:
            if n is not None and n == prev + 1:
                prev = n
                continue
            parts.append(str(start) if start == prev else '%d-%d' % (start, prev))
            if n is not None:
                start = prev = n
        return ','.join(parts) + '周'

    @classmethod
    def _course_weeks_from_op(cls, op, prev_weeks=None, prev_raw=''):
        """支持 weeks 数组，也支持 rawWeek / weekText 中文周次文本。"""
        has_weeks = isinstance(op.get('weeks'), list)
        raw = str(op.get('rawWeek') or op.get('weekText') or op.get('weeksText') or '').strip()[:40]
        if has_weeks:
            weeks = cls._weeks(op.get('weeks'))
        elif raw:
            weeks = []
            try:
                from domain.schedule_import import parse_weeks
                weeks = cls._weeks(parse_weeks(raw) or [])
            except Exception:
                weeks = []
        else:
            weeks = cls._weeks(prev_weeks or [])
        if raw:
            raw_out = raw
        elif has_weeks:
            raw_out = cls._weeks_label(weeks) or '每周'
        else:
            raw_out = str(prev_raw or '')
        return weeks, raw_out

    def _op_course_add(self, op):
        name = str(op.get('name') or '').strip()
        if not name:
            msg = '这门课/这件事叫什么？'
            return {'ok': False, 'err': msg, 'summary': msg}
        try:
            day = round(float(op.get('day') or 0))
        except (TypeError, ValueError):
            day = 0
        if not (1 <= day <= 7):
            msg = '周几？1=周一 … 7=周日'
            return {'ok': False, 'err': msg, 'summary': msg}
        start = str(op.get('start') or '').strip()
        if not re.match(r'^\d{1,2}:\d{2}$', start):
            msg = '几点开始？给个 HH:MM'
            return {'ok': False, 'err': msg, 'summary': msg}
        end_raw = str(op.get('end') or '').strip()
        end = self._pad_hm(end_raw) if re.match(r'^\d{1,2}:\d{2}$', end_raw) else ''
        weeks, raw_week = self._course_weeks_from_op(op)
        c = {'id': new_id('c'), 'name': name[:40], 'day': day, 'start': self._pad_hm(start),
             'end': end, 'place': str(op.get('place') or '')[:40],
             'weeks': weeks, 'rawWeek': raw_week, 'from': 'agent'}
        items = self._list('courses')
        items.append(c)
        rev = self._save_domain('courses', items, 'course_add', op.get('op_id'))
        wd = ['', '一', '二', '三', '四', '五', '六', '日'][day]
        summary = '课表加了「%s」周%s %s%s%s%s' % (
            c['name'], wd, c['start'], ('–' + c['end']) if c['end'] else '',
            (' · ' + c['place']) if c['place'] else '',
            (' · ' + raw_week) if raw_week and raw_week != '每周' else '')
        return {'ok': True, 'summary': summary, 'data': {'id': c['id']},
                'sync': {'domain': 'courses', 'items': items, 'rev': rev, 'kind': 'course_add'}}

    def _op_course_update(self, op):
        items = self._list('courses')
        r = self._tool_find(items, op.get('keyword'), 'name', op.get('id'))
        if r['hit'] is None:
            msg = ('有好几门都对得上：' + '、'.join(r['cands'])) if r['many'] else '课表里没这门'
            return {'ok': False, 'err': msg, 'summary': msg,
                    'code': 'E_CONFLICT' if r['many'] else 'E_NOTFOUND'}
        c = r['hit']
        changed = []
        name = str(op.get('name') or '').strip()
        if name and name != c.get('name'):
            c['name'] = name[:40]
            changed.append('名字')
        try:
            day = round(float(op.get('day') or 0))
        except (TypeError, ValueError):
            day = 0
        if 1 <= day <= 7 and day != c.get('day'):
            c['day'] = day
            changed.append('周几')
        if re.match(r'^\d{1,2}:\d{2}$', str(op.get('start') or '').strip()):
            c['start'] = self._pad_hm(str(op.get('start')).strip())
            c.pop('tba', None)
            changed.append('开始')
        if re.match(r'^\d{1,2}:\d{2}$', str(op.get('end') or '').strip()):
            c['end'] = self._pad_hm(str(op.get('end')).strip())
            changed.append('结束')
        if isinstance(op.get('place'), str) and op.get('place') != c.get('place'):
            c['place'] = op.get('place')[:40]
            changed.append('地点')
        if isinstance(op.get('weeks'), list) or any(
                str(op.get(k) or '').strip() for k in ('rawWeek', 'weekText', 'weeksText')):
            c['weeks'], c['rawWeek'] = self._course_weeks_from_op(
                op, c.get('weeks') or [], c.get('rawWeek') or '')
            changed.append('周次')
        if not changed:
            msg = '要改哪一项？'
            return {'ok': False, 'err': msg, 'summary': msg}
        rev = self._save_domain('courses', items, 'course_update', op.get('op_id'))
        summary = '「%s」改了%s' % (c.get('name'), '、'.join(changed))
        return {'ok': True, 'summary': summary,
                'sync': {'domain': 'courses', 'items': items, 'rev': rev, 'kind': 'course_update'}}

    def _op_course_delete(self, op):
        items = self._list('courses')
        r = self._tool_find(items, op.get('keyword'), 'name', op.get('id'))
        if r['hit'] is None:
            msg = ('有好几门都对得上：' + '、'.join(r['cands'])) if r['many'] else '课表里没这门'
            return {'ok': False, 'err': msg, 'summary': msg,
                    'code': 'E_CONFLICT' if r['many'] else 'E_NOTFOUND'}
        hit = r['hit']
        items = [c for c in items if c.get('id') != hit.get('id')]
        rev = self._save_domain('courses', items, 'course_delete', op.get('op_id'))
        summary = '把「%s」从课表删了' % hit.get('name')
        return {'ok': True, 'summary': summary,
                'sync': {'domain': 'courses', 'items': items, 'rev': rev, 'kind': 'course_delete'}}
