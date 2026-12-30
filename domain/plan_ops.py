# -*- coding: utf-8 -*-
"""鲸鱼娘 · 学习域 今晚计划（由 DomainService 组合；对外入口仍是 apply(op)）。"""
from __future__ import annotations

from domain.domain_common import *
from domain.domain_common import today_key as _common_today_key


def today_key():
    """兼容旧测试 monkeypatch domain_service.today_key：运行时优先走 domain_service 模块属性。"""
    import sys
    ds = sys.modules.get('domain.domain_service')
    return getattr(ds, 'today_key', _common_today_key)() if ds is not None else _common_today_key()


class PlanOpsMixin:
    def _courses_on_date(self, ds):
        """port 自 app.js coursesOnDate：目标日期那天生效的课（含单次事件）。"""
        d = parse_day(ds)
        if d is None:
            return []
        week1 = str(self._data_obj().get('week1') or '')
        wk = week_of_only_date(ds, week1)
        dow = d.isoweekday()
        out = []
        for c in self._list('courses'):
            if not isinstance(c, dict) or c.get('tba') or not c.get('start'):
                continue
            if int(c.get('day') or 0) != dow:
                continue
            if not course_active(c, wk, ds, week1):
                continue
            out.append({'name': c.get('name') or '', 'start': c.get('start') or '',
                        'end': c.get('end') or ''})
        return out

    def _class_minutes_on_date(self, ds):
        """当天实际上课分钟：把命中课程的 [start,end] 时段做并集合并。

        同一时段可能因调课/合班/多周次边界存在多条记录，直接相加会重复计；
        合并重叠区间后再求和。用户口径是“上课 + 自述自习 + 专注直接相加”，
        这里只负责课表内部不被重复行双算。
        """
        spans = []
        for c in self._courses_on_date(ds):
            a, z = hm2min(c.get('start')), hm2min(c.get('end'))
            if a < 0 or z <= a:
                continue
            spans.append((a, z))
        if not spans:
            return 0
        spans.sort()
        total = 0
        ca, cz = spans[0]
        for a, z in spans[1:]:
            if a <= cz:
                if z > cz:
                    cz = z
            else:
                total += cz - ca
                ca, cz = a, z
        total += cz - ca
        return total

    def _focus_rows_between(self, k0, k1):
        out = []
        for r in self._list('focus'):
            if not isinstance(r, dict):
                continue
            d = str(r.get('d') or r.get('day') or '')[:10]
            if k0 <= d <= k1:
                out.append(r)
        return out

    @staticmethod
    def _focus_min(r):
        try:
            return max(0, int(round(float(r.get('min') if r.get('min') is not None
                                         else r.get('minutes')) or 0)))
        except (TypeError, ValueError):
            return 0

    def _plan_validate(self, ds, rows):
        """port 自 app.js planValidate（snap=null 分支）：日期/时段/重叠/课程冲突。"""
        if not rows:
            return '至少留一项，或者点取消。'
        if not _DAY_RE.match(ds):
            return '计划的日期不对，重新生成一次。'
        d = parse_day(ds)
        if d is None or ymd(d) != ds:
            return '计划的日期无效，重新生成一次。'
        now = datetime.now()
        now_min = now.hour * 60 + now.minute
        tk = today_key()
        if ds < tk:
            return '计划的日期已经过去了，重新生成一次。'
        is_today = ds == tk
        todo_list = self._todos()
        span = []
        for i, b in enumerate(rows):
            a, z = hm2min(b.get('start')), hm2min(b.get('end'))
            if a < 0 or z < 0:
                return '第 %d 项的时间没填完整。' % (i + 1)
            if z > 1440:
                return '第 %d 项跨过了午夜，拆成两天再排。' % (i + 1)
            if z <= a:
                return '第 %d 项的结束时间要晚于开始；跨午夜请拆成两天。' % (i + 1)
            if not str(b.get('text') or '').strip():
                return '第 %d 项还没写做什么。' % (i + 1)
            tid = b.get('todo_id')
            if tid and not any(t and t.get('id') == tid for t in todo_list):
                return '第 %d 项对应的待办已经不在了，重新生成一次再写。' % (i + 1)
            if is_today and a < now_min:
                return '第 %d 项 %s 已经过去了，改成 %s:%s 之后的时间。' % (
                    i + 1, b.get('start'), pad2(now.hour), pad2(now.minute))
            span.append((a, z, b, i))
        for i in range(len(span)):
            for j in range(i + 1, len(span)):
                if span[i][0] < span[j][1] and span[j][0] < span[i][1]:
                    return '第 %d 项和第 %d 项时间重叠了。' % (span[i][3] + 1, span[j][3] + 1)
        courses = self._courses_on_date(ds)
        for a, z, b, i in span:
            for c in courses:
                ca, cz = hm2min(c.get('start')), hm2min(c.get('end'))
                if ca < 0 or cz <= ca:
                    continue
                if a < cz and ca < z:
                    return '「%s」和 %s %s–%s 冲突了。' % (
                        b.get('text'), c.get('name'), c.get('start'), c.get('end') or '')
        return ''

    def _op_plan_apply(self, op):
        """port 自 app.js TOOL_IMPL.plan_apply：把今晚草案写进待办（事务落库）。"""
        blocks = op.get('blocks')
        blocks = blocks if isinstance(blocks, list) else []
        if not blocks:
            return {'ok': False, 'err': '没有要写的块，先把草案拿出来'}
        raw_date = str(op.get('date') or '')
        if raw_date and not _DAY_RE.match(raw_date):
            return {'ok': False, 'err': '日期不是 YYYY-MM-DD，重新生成一次。'}
        ds = raw_date if _DAY_RE.match(raw_date) else today_key()
        rows = []
        for b in blocks:
            b = dict(b) if isinstance(b, dict) else {}
            if not b.get('end'):
                a = hm2min(b.get('start'))
                if a >= 0:
                    z = a + 45
                    b['end'] = pad2(z // 60) + ':' + pad2(z % 60)
                else:
                    b['end'] = ''
            rows.append(b)
        bad = self._plan_validate(ds, rows)
        if bad:
            return {'ok': False, 'err': bad}
        items = self._todos()
        applied, skipped, forget = [], [], []
        for b in rows:
            s = str(b.get('start') or '').strip()
            m = _SHORT_AT_RE.match(s)
            if not m:
                skipped.append('时间不是 HH:MM')
                continue
            at = ds + 'T' + pad2(int(m.group(1))) + ':' + m.group(2)
            text = str(b.get('text') or '').strip()
            tid = b.get('todo_id')
            hit = next((t for t in items if t.get('id') == tid), None) if tid else None
            if hit is not None:
                hit['date'] = ds
                hit['at'] = at
                hit['done'] = False
                hit['rev'] = int(hit.get('rev') or 0) + 1
                forget.append(hit.get('id'))
                applied.append({'text': hit.get('text'), 'at': at, 'updated': True})
                continue
            if not text:
                skipped.append('空条目')
                continue
            mids = b.get('mistake_ids')
            if isinstance(mids, list) and mids:
                joined = ','.join(str(x) for x in mids)
                if any(t.get('at') == at and isinstance(t.get('mkIds'), list)
                       and ','.join(str(x) for x in t['mkIds']) == joined and not t.get('done')
                       for t in items):
                    applied.append({'text': text, 'at': at, 'existed': True})
                    continue
                items.append({'id': new_id('t'), 'text': text[:120], 'date': ds, 'at': at,
                              'done': False, 'plan': True, 'mkIds': mids[:8],
                              'goalId': b.get('goalId') or '', 'stepIndex': b.get('stepIndex'),
                              'rev': 1})
                applied.append({'text': text, 'at': at, 'mistakes': len(mids)})
                continue
            if any(t.get('text') == text and t.get('at') == at and not t.get('done') for t in items):
                applied.append({'text': text, 'at': at, 'existed': True})
                continue
            items.append({'id': new_id('t'), 'text': text[:120], 'date': ds, 'at': at,
                          'done': False, 'plan': True,
                          'goalId': b.get('goalId') or '', 'stepIndex': b.get('stepIndex'),
                          'rev': 1})
            applied.append({'text': text, 'at': at})
        if not applied:
            return {'ok': False, 'err': '一条都没写进去：' + ('、'.join(skipped) or '参数不对')}
        rev = self._save_todos(items, 'plan_apply', op.get('op_id'))
        summary = '写进待办 %d 条（%s），到点会提醒' % (len(applied), ds[5:])
        if skipped:
            summary += '；跳过 %d 条' % len(skipped)
        return {'ok': True, 'summary': summary,
                'data': {'date': ds, 'applied': applied, 'skipped': skipped},
                'sync': {'domain': 'todos', 'items': items, 'rev': rev,
                         'touched': forget, 'kind': 'plan_apply'}}

    def plan_draft(self, args=None):
        a = dict(args or {}) if isinstance(args, dict) else {}
        now = datetime.now()
        today = ymd(now.date())
        raw = str(a.get('date') or '')
        is_today = (not raw) or raw == today
        week1 = str(self._data_obj().get('week1') or '')
        week = current_week(week1)
        courses = self._list('courses')
        ctx = {
            'now': {'date': today if is_today else raw, 'dow': now.isoweekday(),
                    'hm': pad2(now.hour) + ':' + pad2(now.minute)},
            'isToday': is_today,
            'date': today if is_today else raw,
            'window': {'from': a.get('from') or '19:30', 'to': a.get('to') or '22:30'},
            'todos': [{'id': t.get('id'), 'text': t.get('text') or '',
                       'date': t.get('date') or '', 'at': t.get('at') or '',
                       'done': bool(t.get('done'))} for t in self._todos()],
            'courses': [{'name': c.get('name') or '', 'day': int(c.get('day') or 0),
                         'start': c.get('start') or '', 'end': c.get('end') or ''}
                        for c in courses
                        if not c.get('tba') and c.get('start')
                        and course_active(c, week, today, week1)],
            'mistakes': [{'id': m.get('id'), 'subject': m.get('subject') or '',
                          'kind': mistake_kind(m.get('kind')),
                          'kindLabel': mistake_kind_label(m.get('kind')),
                          'text': m.get('text') or ''}
                         for m in mistake_due(self._list('mistakes'), raw or today)],
            'goals': [{'id': g.get('id') or '', 'title': g.get('title') or '',
                       'status': g.get('status') or 'active',
                       'steps': [{'text': s.get('text') or '', 'done': bool(s.get('done'))}
                                 for s in (g.get('steps') or [])]}
                      for g in self._list('goals')],
        }
        out = plan_evening(ctx)
        out['source'] = 'python'
        return out
