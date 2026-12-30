# -*- coding: utf-8 -*-
"""鲸鱼娘 · 学习域 学习日志与日报（由 DomainService 组合；对外入口仍是 apply(op)）。"""
from __future__ import annotations

from domain.domain_common import *
from domain.domain_common import today_key as _common_today_key


def today_key():
    """兼容旧测试 monkeypatch domain_service.today_key：运行时优先走 domain_service 模块属性。"""
    import sys
    ds = sys.modules.get('domain.domain_service')
    return getattr(ds, 'today_key', _common_today_key)() if ds is not None else _common_today_key()


class DaylogOpsMixin:
    @staticmethod
    def _daylog_row(day, raw=None):
        row = raw if isinstance(raw, dict) else {}
        topics = row.get('topics')
        return {
            'id': str(row.get('id') or new_id('d')),
            'day': day,
            'study_min': max(0, int(row.get('study_min') or 0)),
            'play_min': max(0, int(row.get('play_min') or 0)),
            'topics': [str(t) for t in topics if str(t or '').strip()]
                      if isinstance(topics, list) else [],
            'note': str(row.get('note') or ''),
            'at': str(row.get('at') or ''),
        }

    def _op_day_log(self, op):
        if all(op.get(k) in (None, '', []) for k in
               ('study_min', 'play_min', 'topics', 'note')):
            return {'ok': False, 'err': '要记点什么？学习/娱乐分钟、学了什么或一句话都行'}
        day = str(op.get('day') or '')[:10]
        if parse_day(day) is None:
            day = today_key()
        mode = 'set' if str(op.get('mode') or 'add') == 'set' else 'add'

        def _mins(key):
            if op.get(key) in (None, ''):
                return None
            try:
                v = int(round(float(op.get(key))))
            except (TypeError, ValueError):
                return None
            return max(0, min(v, 24 * 60))

        study = _mins('study_min')
        play = _mins('play_min')
        topics_in = op.get('topics') if isinstance(op.get('topics'), list) else None
        note_in = op.get('note')
        if study is None and play is None and topics_in is None and not (
                note_in is not None and str(note_in).strip()):
            return {'ok': False, 'err': '分钟数没认出来，记得用分钟（3 小时=180）'}

        days = self._map('daylog')
        if not isinstance(days, dict):
            days = {}
        row = self._daylog_row(day, days.get(day))

        if study is not None:
            row['study_min'] = study if mode == 'set' else row['study_min'] + study
        if play is not None:
            row['play_min'] = play if mode == 'set' else row['play_min'] + play
        if topics_in is not None:
            clean = []
            for t in topics_in:
                s = str(t or '').strip()[:12]
                if s and s not in clean:
                    clean.append(s)
            if mode == 'set':
                row['topics'] = clean[:8]
            else:
                merged = list(row['topics'])
                for s in clean:
                    if s not in merged:
                        merged.append(s)
                row['topics'] = merged[:8]
        if note_in is not None and str(note_in).strip():
            row['note'] = str(note_in).strip()[:60]
        row['at'] = time.strftime('%Y-%m-%d %H:%M:%S')

        days[day] = row
        rev = self._save_domain('daylog', days, 'day_log', op.get('op_id'))
        verb = '改成' if mode == 'set' else '记下了'
        summary = '%s %s：学习 %d 分钟、娱乐 %d 分钟' % (
            verb, day[5:], row['study_min'], row['play_min'])
        if row['topics']:
            summary += '（%s）' % '、'.join(row['topics'][:5])
        return {'ok': True, 'summary': summary, 'data': dict(row),
                'sync': {'domain': 'daylog', 'items': days, 'rev': rev, 'kind': 'day_log'}}

    def _op_daylog_add(self, op):
        """daylog_add 别名：与 day_log 同义，兼容外部文档/客户端的命名。"""
        o = dict(op)
        if o.get('date') and not o.get('day'):
            o['day'] = o.get('date')
        return self._op_day_log(o)

    def day_report(self, scope='week', day=None, start=None):
        """只读汇总：scope=day 看某一天，否则看所在周（周一起）。

        v218 口径（用户拍板“直接相加”）：学习总时长 total_min =
        上课 class_min + 自述自习 study_min + 专注计时 focus_min。
        三者可能描述同一批学习时间（例如开着专注自习），相加会重复计，
        这是用户明确选择的口径；返回里同时保留三个分项，便于界面标注。
        课表内部重叠时段已在 _class_minutes_on_date 做并集去重。
        start 可直接传区间起始日（周一口径），供周报翻周按任意周查询。
        """
        days = self._map('daylog')
        if not isinstance(days, dict):
            days = {}

        def _sum(keys):
            rows = [days[k] for k in keys if isinstance(days.get(k), dict)]
            study = sum(int(r.get('study_min') or 0) for r in rows)
            play = sum(int(r.get('play_min') or 0) for r in rows)
            freq = {}
            for r in rows:
                for t in (r.get('topics') or []):
                    t = str(t or '').strip()
                    if t:
                        freq[t] = freq.get(t, 0) + 1
            top = sorted(freq.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
            return rows, study, play, top

        def _calendar(keys):
            """7 天（或单日）的上课/专注/自述对照，即使没有自述也返回。"""
            frows = self._focus_rows_between(keys[0], keys[-1])
            cal = []
            for k in keys:
                fr = [r for r in frows
                      if str(r.get('d') or r.get('day') or '')[:10] == k]
                focus_min = sum(self._focus_min(r) for r in fr)
                class_min = self._class_minutes_on_date(k)
                raw = days.get(k)
                lr = self._daylog_row(k, raw) if isinstance(raw, dict) else None
                study_min = lr['study_min'] if lr else 0
                play_min = lr['play_min'] if lr else 0
                cal.append({
                    'day': k,
                    'class_min': class_min,
                    'focus_min': focus_min,
                    'study_min': study_min,
                    'play_min': play_min,
                    'total_min': class_min + focus_min + study_min,
                    'topics': lr['topics'] if lr else [],
                    'note': lr['note'] if lr else '',
                    'has_log': lr is not None,
                })
            return cal, frows

        if str(scope or 'week') == 'day':
            d = parse_day(str(day or start or '')) or date.today()
            key = ymd(d)
            cal, frows = _calendar([key])
            c0 = cal[0]
            r = self._daylog_row(key, days[key]) if isinstance(days.get(key), dict) else None
            empty = r is None and not c0['focus_min'] and not c0['class_min']
            return {'ok': True, 'scope': 'day', 'day': key, 'start': key, 'end': key,
                    'empty': empty,
                    'days': [r] if r else [],
                    'calendar': cal,
                    'focus_rounds': self._focus_round_view(frows),
                    'study_min': c0['study_min'], 'play_min': c0['play_min'],
                    'class_min': c0['class_min'], 'focus_min': c0['focus_min'],
                    'total_min': c0['total_min'],
                    'active_days': 1 if r else 0, 'avg_min': c0['total_min'],
                    'top_topics': [(t, 1) for t in (r['topics'] if r else [])[:3]],
                    'summary': ('这一天还没有学习记录' if empty else
                                '上课 %d、自述 %d、专注 %d，合计 %d 分钟'
                                % (c0['class_min'], c0['study_min'],
                                   c0['focus_min'], c0['total_min']))}

        base = parse_day(str(start or day or '')) or date.today()
        mon, sun = week_bounds(base)
        keys = [ymd(mon + timedelta(days=i)) for i in range(7)]
        rows, study, play, top = _sum(keys)
        cal, frows = _calendar(keys)
        class_min = sum(x['class_min'] for x in cal)
        focus_min = sum(x['focus_min'] for x in cal)
        total_min = class_min + study + focus_min
        pmon, _ = week_bounds(mon - timedelta(days=1))
        pkeys = [ymd(pmon + timedelta(days=i)) for i in range(7)]
        _, prev_study, _, _ = _sum(pkeys)
        sprint_week = self._sprint_weekly(mon, sun, today_key())
        return {
            'ok': True, 'scope': 'week',
            'start': keys[0], 'end': keys[-1], 'keys': keys,
            'sprints': sprint_week,
            'empty': not rows and not focus_min and not class_min,
            'days': [self._daylog_row(k, days[k]) for k in keys
                     if isinstance(days.get(k), dict)],
            'calendar': cal,
            'focus_rounds': self._focus_round_view(frows),
            'study_min': study, 'play_min': play,
            'class_min': class_min, 'focus_min': focus_min,
            'total_min': total_min,
            'active_days': len(rows), 'avg_min': round(total_min / 7),
            'active_avg_min': round(study / len(rows)) if rows else 0,
            'top_topics': top,
            'prev_study_min': prev_study, 'delta_min': study - prev_study,
            'summary': ('这周还没有学习记录' if (not rows and not focus_min and not class_min) else
                        '本周上课 %d、自述自习 %d、专注 %d，合计学习 %d 分钟；娱乐 %d 分钟，自述记录 %d 天'
                        % (class_min, study, focus_min, total_min, play, len(rows))),
        }
