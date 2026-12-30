# -*- coding: utf-8 -*-
"""鲸鱼娘 · 学习域 冲刺与周报（由 DomainService 组合；对外入口仍是 apply(op)）。"""
from __future__ import annotations

from domain.domain_common import *
from domain.domain_common import today_key as _common_today_key


def today_key():
    """兼容旧测试 monkeypatch domain_service.today_key：运行时优先走 domain_service 模块属性。"""
    import sys
    ds = sys.modules.get('domain.domain_service')
    return getattr(ds, 'today_key', _common_today_key)() if ds is not None else _common_today_key()


class SprintOpsMixin:
    @staticmethod
    def _sprint_day_parse(value, default=None):
        d = parse_day(str(value or '')[:10])
        if d is not None:
            return ymd(d)
        return default

    def _sprints(self):
        rows = self._list('sprints')
        return [dict(x) for x in rows if isinstance(x, dict)]

    def _sprint_logs(self):
        rows = self._list('sprint_logs')
        return [dict(x) for x in rows if isinstance(x, dict)]

    def _refresh_sprints(self, today=None):
        """过了 end 的进行中计划自动转 done；返回 (sprints, changed)。"""
        tk = today or today_key()
        sprints = self._sprints()
        changed = False
        for s in sprints:
            end = self._sprint_day_parse(s.get('end'))
            if s.get('status') == 'on' and end and end < tk:
                s['status'] = 'done'
                s['closedAt'] = tk
                changed = True
        return sprints, changed

    def _active_sprint(self, sprints, today, sid=None):
        sid = str(sid or '').strip()
        if sid:
            hit = next((s for s in sprints if str(s.get('id') or '') == sid), None)
            if hit is not None:
                return hit
            return None
        running = [s for s in sprints if s.get('status') == 'on'
                   and str(s.get('start') or '') <= today <= str(s.get('end') or '')]
        if running:
            return sorted(running, key=lambda x: (str(x.get('end') or ''), str(x.get('start') or '')))[0]
        on = [s for s in sprints if s.get('status') == 'on']
        if on:
            return sorted(on, key=lambda x: str(x.get('end') or ''), reverse=True)[0]
        return sorted(sprints, key=lambda x: str(x.get('end') or ''), reverse=True)[0] if sprints else None

    def _sprint_report_obj(self, sprint, logs, today=None):
        tk = today or today_key()
        start_s = self._sprint_day_parse(sprint.get('start'), tk)
        end_s = self._sprint_day_parse(sprint.get('end'), start_s)
        start_d = datetime.strptime(start_s, '%Y-%m-%d').date()
        end_d = datetime.strptime(end_s, '%Y-%m-%d').date()
        today_d = datetime.strptime(tk, '%Y-%m-%d').date()
        total_days = max(1, (end_d - start_d).days + 1)
        elapsed = max(0, min(total_days, (today_d - start_d).days + 1))
        by_day = {str(x.get('day') or ''): x for x in logs
                  if str(x.get('sid') or '') == str(sprint.get('id') or '')}
        done_days = 0
        missed_days = 0
        for i in range(elapsed):
            day = ymd(start_d + timedelta(days=i))
            row = by_day.get(day) or {}
            flag = int(row.get('done') if row.get('done') is not None else -1)
            if flag == 1:
                done_days += 1
            elif flag == 0:
                missed_days += 1
        blank_days = max(0, elapsed - done_days - missed_days)
        streak = 0
        cursor = min(today_d, end_d)
        while cursor >= start_d:
            row = by_day.get(ymd(cursor)) or {}
            if int(row.get('done') if row.get('done') is not None else -1) != 1:
                break
            streak += 1
            cursor -= timedelta(days=1)
        remaining = max(0, (end_d - today_d).days)
        day_index = max(0, min(total_days, (today_d - start_d).days + 1)) if today_d >= start_d else 0
        day_rows = []
        for day in sorted(by_day):
            row = by_day[day]
            day_rows.append({'day': day, 'plan': str(row.get('plan') or ''),
                             'note': str(row.get('note') or ''),
                             'done': int(row.get('done') if row.get('done') is not None else -1),
                             'at': str(row.get('at') or '')})
        today_row = by_day.get(tk) or {}
        today_done = int(today_row.get('done') if today_row.get('done') is not None else -1)
        return {
            'id': sprint.get('id'), 'title': sprint.get('title') or '',
            'start': start_s, 'end': end_s, 'daily': sprint.get('daily') or '',
            'why': sprint.get('why') or '', 'status': sprint.get('status') or 'on',
            'today': tk, 'totalDays': total_days, 'dayIndex': day_index,
            'elapsedDays': elapsed, 'doneDays': done_days, 'missedDays': missed_days,
            'blankDays': blank_days, 'streak': streak, 'remainingDays': remaining,
            'todayDone': today_done, 'logs': day_rows,
        }

    def sprint_overview(self, today=None):
        """今天页打卡块使用的轻量列表；没有计划时返回空列表，不新增页面区块。"""
        tk = today or today_key()
        sprints, changed = self._refresh_sprints(tk)
        if changed:
            self._save_domain('sprints', sprints, 'sprint_auto_close', 'snapshot')
        out = []
        for s in sprints:
            if s.get('status') not in ('on', 'done'):
                continue
            logs = [x for x in self._sprint_logs() if str(x.get('sid') or '') == str(s.get('id') or '')]
            rep = self._sprint_report_obj(s, logs, tk)
            if s.get('status') == 'on' or rep['end'] >= tk:
                out.append({k: rep[k] for k in (
                    'id', 'title', 'start', 'end', 'daily', 'status', 'dayIndex',
                    'totalDays', 'doneDays', 'streak', 'remainingDays', 'todayDone')})
        # 总表 §15：同一时间只突出一个当前小计划，避免多计划抢位。
        return out[:1]

    def _sprint_weekly(self, mon, sun, tk):
        """周报区间内每个仍在执行/已结束计划的本周打卡、断档与总进度。"""
        sprints, changed = self._refresh_sprints(tk)
        if changed:
            self._save_domain('sprints', sprints, 'sprint_auto_close', 'weekly_report')
        logs = self._sprint_logs()
        today = parse_day(tk) or date.today()
        out = []
        for s in sprints:
            if s.get('status') == 'dropped':
                continue
            try:
                ss = date.fromisoformat(str(s.get('start') or ''))
                se = date.fromisoformat(str(s.get('end') or ''))
            except ValueError:
                continue
            if se < mon or ss > sun:
                continue
            sid = str(s.get('id') or '')
            by_day = {}
            for row in logs:
                if str(row.get('sid') or '') == sid:
                    by_day[str(row.get('day') or '')] = row
            lo = max(mon, ss)
            hi = min(sun, se, today)
            done_week = missed_week = blank_week = 0
            cur = lo
            while cur <= hi:
                row = by_day.get(ymd(cur)) or {}
                done = int(row.get('done') if row.get('done') is not None else -1)
                if done == 1:
                    done_week += 1
                elif done == 0:
                    missed_week += 1
                else:
                    blank_week += 1
                cur += timedelta(days=1)
            rep = self._sprint_report_obj(s, [x for x in logs if str(x.get('sid') or '') == sid], tk)
            out.append({
                'id': sid,
                'title': str(s.get('title') or '小计划'),
                'status': str(s.get('status') or 'on'),
                'start': s.get('start'), 'end': s.get('end'),
                'week_done': done_week,
                'week_missed': missed_week,
                'week_blank': blank_week,
                'streak': rep.get('streak', 0),
                'done_days': rep.get('doneDays', 0),
                'total_days': rep.get('totalDays', 0),
                'remaining_days': rep.get('remainingDays', 0),
            })
        out.sort(key=lambda x: (x['status'] == 'done', str(x.get('end') or '')), reverse=False)
        return out

    def _op_sprint_start(self, op):
        title = str(op.get('title') or op.get('name') or '').strip()[:60]
        if not title:
            return {'ok': False, 'err': '小计划叫什么？例如“三周把离散过一遍”'}
        tk = today_key()
        start = self._sprint_day_parse(op.get('start'), tk)
        end = self._sprint_day_parse(op.get('end'))
        if end is None:
            return {'ok': False, 'err': '要有结束日期（YYYY-MM-DD），例如三周后是哪天'}
        if end < start:
            return {'ok': False, 'err': '结束日期不能早于开始日期'}
        daily = str(op.get('daily') or '').strip()[:120]
        why = str(op.get('why') or '').strip()[:200]
        sprints = self._sprints()
        sprint = {'id': 's' + secrets.token_hex(7), 'title': title,
                  'start': start, 'end': end, 'daily': daily, 'why': why,
                  'status': 'on', 'createdAt': time.strftime('%Y-%m-%d %H:%M:%S')}
        sprints.append(sprint)
        rev = self._save_domain('sprints', sprints, 'sprint_start', op.get('op_id'))
        days = (datetime.strptime(end, '%Y-%m-%d').date()
                - datetime.strptime(start, '%Y-%m-%d').date()).days + 1
        summary = '小计划立好了：%s，%s 到 %s 共 %d 天%s' % (
            title, start[5:], end[5:], days, ('，每天' + daily) if daily else '')
        return {'ok': True, 'summary': summary, 'data': dict(sprint),
                'sync': {'domain': 'sprints', 'items': sprints, 'rev': rev,
                          'kind': 'sprint_start'}}

    def _sprint_upsert_day(self, op, default_today=None):
        tk = default_today or today_key()
        sprints, changed = self._refresh_sprints(tk)
        sid = str(op.get('sid') or op.get('id') or '').strip()
        sprint = self._active_sprint(sprints, tk, sid)
        if sprint is None:
            if sid:
                return {'ok': False, 'err': '没找到这个小计划'}
            return {'ok': False, 'err': '还没有进行中的小计划，先立一个起止日期吧'}
        day = self._sprint_day_parse(op.get('day'), tk)
        logs = self._sprint_logs()
        row = next((x for x in logs
                    if str(x.get('sid') or '') == str(sprint.get('id') or '')
                    and str(x.get('day') or '') == day), None)
        if row is None:
            row = {'id': 'l' + secrets.token_hex(7), 'sid': sprint['id'], 'day': day,
                   'plan': '', 'note': '', 'done': -1,
                   'at': time.strftime('%Y-%m-%d %H:%M:%S')}
            logs.append(row)
        if 'plan' in op and op.get('plan') is not None:
            row['plan'] = str(op.get('plan') or '').strip()[:300]
        if 'note' in op and op.get('note') is not None:
            row['note'] = str(op.get('note') or '').strip()[:60]
        if op.get('done') is not None and str(op.get('done')) != '':
            raw = op.get('done')
            if isinstance(raw, bool):
                flag = 1 if raw else 0
            else:
                try:
                    flag = int(raw)
                except (TypeError, ValueError):
                    return {'ok': False, 'err': 'done 只接受 1（完成）、0（没做）或 -1（无记录）'}
            if flag not in (-1, 0, 1):
                return {'ok': False, 'err': 'done 只接受 -1/0/1'}
            row['done'] = flag
        row['at'] = time.strftime('%Y-%m-%d %H:%M:%S')
        rev_logs = self._save_domain('sprint_logs', logs, 'sprint_day', op.get('op_id'))
        rev_sprints = self._save_domain('sprints', sprints, 'sprint_auto_close',
                                        op.get('op_id')) if changed else 0
        rep = self._sprint_report_obj(sprint, logs, tk)
        verb = {'1': '打卡', '0': '记下没完成', '-1': '更新'}[str(row['done'])]
        summary = '%s %s已%s%s' % (
            day[5:], str(sprint.get('title') or '小计划'), verb,
            ('：' + row['note']) if row.get('note') else '')
        syncs = [{'domain': 'sprint_logs', 'items': logs, 'rev': rev_logs,
                  'kind': 'sprint_day'}]
        if changed:
            syncs.append({'domain': 'sprints', 'items': sprints, 'rev': rev_sprints,
                          'kind': 'sprint_auto_close'})
        return {'ok': True, 'summary': summary, 'data': rep, 'sync': syncs}

    def _op_sprint_day(self, op):
        return self._sprint_upsert_day(op)

    def _op_sprint_check(self, op):
        payload = dict(op or {})
        payload['day'] = today_key()
        # 高频打卡语法糖：没有显式传 done 时就是完成；只想改备注请走 sprint_day。
        if payload.get('done') in (None, ''):
            payload['done'] = 1
        return self._sprint_upsert_day(payload)

    def sprint_report(self, sid=None, active=False):
        return self._op_sprint_report({'sid': sid, 'active': active})

    def _op_sprint_report(self, op):
        tk = today_key()
        sprints, changed = self._refresh_sprints(tk)
        if changed:
            self._save_domain('sprints', sprints, 'sprint_auto_close', op.get('op_id'))
        sid = str(op.get('sid') or '').strip()
        active_only = bool(op.get('active')) and not sid
        if sid:
            sprint = self._active_sprint(sprints, tk, sid)
        elif active_only:
            sprint = self._active_sprint([s for s in sprints if s.get('status') == 'on'], tk)
        else:
            sprint = self._active_sprint(sprints, tk)
        if sprint is None:
            return {'ok': True, 'summary': '还没有小计划', 'data': None}
        logs = [x for x in self._sprint_logs()
                if str(x.get('sid') or '') == str(sprint.get('id') or '')]
        rep = self._sprint_report_obj(sprint, logs, tk)
        summary = '%s：第 %d/%d 天，已打 %d 天，连打 %d 天，断/空白 %d/%d 天，剩 %d 天' % (
            rep['title'], rep['dayIndex'], rep['totalDays'], rep['doneDays'],
            rep['streak'], rep['missedDays'], rep['blankDays'], rep['remainingDays'])
        return {'ok': True, 'summary': summary, 'data': rep}
