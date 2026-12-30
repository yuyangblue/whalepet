# -*- coding: utf-8 -*-
"""鲸鱼娘 · 学习域业务服务（v183）

把「待办 / 提醒 / 今晚计划」的读取和写入从网页脚本搬到 Python，主窗只负责渲染：

- 读：`snapshot()` 从 `domain.db` 组装学习快照，每条记录带稳定 ID 和 rev，
  每个域带版本号。只有专注计时器那一小段实时态（还剩多少秒、结束后待决定）
  仍由网页提供，走 `window.__liveFocus()` 这个窄接口。
- 写：`apply(op)` 在一个 SQLite 事务里改一条待办，动作 ID 去重，回执落
  `action_receipts`；重启后拿同一个 op_id 重放，回的是第一次那份结果。
- 计划：`plan_draft()` 是 `pure.js` 里 `planEvening` 的逐行移植，同一份输入
  必须得到同一份输出（`v183_plan_parity.py` 用 Python 和网页各算一遍对照）。

域版本的用法：只有这里执行的操作会 `bump` 版本；网页整份存档同步（`save_data`）
不改版本。于是网页带着旧版本号写回时能被认出来并拒绝，旧窗晚写不会盖掉新数据。
"""
from __future__ import annotations

import threading
import time
from datetime import datetime

# 原辅助函数/常量从 domain_common 重导出，保持 `from domain_service import ...` 兼容
from domain.domain_common import *

# 按领域拆出的 Mixin（无状态方法，统一由 DomainService 组合；apply(op) 入口不变）
from domain.todo_ops import TodoOpsMixin
from domain.focus_ops import FocusOpsMixin
from domain.checkin_ops import CheckinOpsMixin
from domain.mistake_ops import MistakeOpsMixin
from domain.review_ops import ReviewOpsMixin
from domain.course_ops import CourseOpsMixin
from domain.goal_ops import GoalOpsMixin
from domain.schedule_ops import ScheduleOpsMixin
from domain.daylog_ops import DaylogOpsMixin
from domain.sprint_ops import SprintOpsMixin
from domain.diary_ops import DiaryOpsMixin
from domain.plan_ops import PlanOpsMixin
from domain.memory_ops import MemoryOpsMixin
from domain.persona_ops import PersonaOpsMixin
from domain.misc_ops import MiscOpsMixin


class DomainService(TodoOpsMixin, FocusOpsMixin, CheckinOpsMixin, MistakeOpsMixin, ReviewOpsMixin, CourseOpsMixin, GoalOpsMixin, ScheduleOpsMixin, DaylogOpsMixin, SprintOpsMixin, DiaryOpsMixin, PlanOpsMixin, MemoryOpsMixin, PersonaOpsMixin, MiscOpsMixin):
    """学习域业务门面：负责读写核心、幂等 apply 分发；各领域操作在对应 Mixin 中。"""

    def __init__(self, store, data_provider=None, mem_writer=None, goal_writer=None):
        self.store = store
        self._data = data_provider or (lambda: {})
        self._lock = threading.RLock()
        # v188：记忆写入要落 memory.md，由 main.py 注入原子写文件的回调
        self._mem_writer = mem_writer
        # v191：目标写入要同步 goals.json 镜像
        self._goal_writer = goal_writer
        # v242：旧版把人格日记放在 memory 域（category=pet_diary），启动时一次性迁到 diary 域
        try:
            self._migrate_legacy_diaries()
        except Exception:
            pass

    def _migrate_legacy_diaries(self):
        items = self._list('memory')
        legacy = [it for it in items if isinstance(it, dict)
                  and (it.get('category') == 'pet_diary' or it.get('diaryKey'))]
        if not legacy:
            return 0
        days = self._map('diary')
        moved = 0
        for it in legacy:
            day = str(it.get('diaryDay') or '')[:10]
            dk = str(it.get('diaryKey') or '')
            if not day and dk.startswith('pet-diary:'):
                day = dk[len('pet-diary:'):len('pet-diary:') + 10]
            if parse_day(day) is None:
                day = today_key()
            if day not in days:
                days[day] = {
                    'id': str(it.get('id') or new_id('diary')),
                    'day': day,
                    'diaryKey': dk or ('pet-diary:' + day),
                    'kind': 'companion',
                    'text': str(it.get('text') or ''),
                    'facts': it.get('facts') if isinstance(it.get('facts'), dict) else {},
                    'at': str(it.get('createdAt') or datetime.now().isoformat()),
                }
            if not it.get('deleted'):
                it['deleted'] = True
                it['deletedAt'] = datetime.now().isoformat()
                moved += 1
        if moved:
            mem_file = mem_norm_text(mem_strip_deleted(self._mem_file(), items))
            self.store.replace_domain('memory', items, source='migrate',
                                      action='diary_separate', bump=True)
            self.store.replace_domain('memory_file', mem_file, source='migrate',
                                      action='diary_separate', bump=True)
            self.store.replace_domain('diary', days, source='migrate',
                                      action='diary_separate', bump=True)
        return moved

    def _list(self, name):
        try:
            value = self.store.read_domain(name, [])
        except Exception:
            return []
        if not isinstance(value, list):
            return []
        return [dict(x) for x in value if isinstance(x, dict)]

    def _map(self, name):
        try:
            value = self.store.read_domain(name, {})
        except Exception:
            return {}
        return dict(value) if isinstance(value, dict) else {}

    def _data_obj(self):
        try:
            d = self._data()
        except Exception:
            return {}
        return d if isinstance(d, dict) else {}

    def revs(self):
        out = {}
        for name in ('todos', 'dues', 'focus', 'courses', 'checkins', 'checkin_tasks'):
            try:
                out[name] = int(self.store.domain_version(name))
            except Exception:
                out[name] = 0
        return out

    def snapshot(self, live=None):
        """给独立窗和 Agent 的学习快照。v197 起计时器实时态也来自已提交的
        focus_live 域，不再问主窗网页（live 参数仅为兼容保留，忽略）。"""
        now = datetime.now()
        tk = ymd(now.date())
        week1 = str(self._data_obj().get('week1') or '')
        week = current_week(week1)
        mon, sun = week_bounds(now.date())
        wmon, wend = ymd(mon), ymd(sun)

        todos = self._list('todos')
        rows = []
        for t in todos:
            entries = self._todo_entries(t)
            rows.append({'id': t.get('id'), 'text': t.get('text') or '',
                         'date': t.get('date') or '', 'at': t.get('at') or '',
                         'done': bool(t.get('done')), 'when': todo_when(t),
                         'mk': len(t.get('mkIds') or []), 'rev': int(t.get('rev') or 0),
                         'entryTotal': len(entries),
                         'entryDone': sum(1 for e in entries if e.get('done')),
                         'entries': [{'id': e.get('id'), 'text': e.get('text') or '',
                                      'done': bool(e.get('done')), 'at': e.get('at') or ''}
                                     for e in entries[-20:]]})

        def is_overdue(t):
            if t.get('done'):
                return False
            d, at = str(t.get('date') or ''), str(t.get('at') or '')
            return bool((d and d < tk) or (at and at[:10] < tk))

        today_ids = [t.get('id') for t in todos
                     if not t.get('done') and (
                         (t.get('date') and str(t.get('date')) <= tk)
                         or (not t.get('date') and not t.get('at'))
                         or (t.get('at') and str(t.get('at'))[:10] <= tk))]
        overdue_ids = [t.get('id') for t in todos if is_overdue(t)]

        dues = []
        for d in self._list('dues'):
            dues.append({'id': d.get('id'), 'name': d.get('name') or d.get('text') or '',
                         'date': d.get('date') or '', 'diff': day_diff(d.get('date'))})
        next_due = None
        for d in sorted([x for x in dues if x['diff'] >= 0], key=lambda x: x['diff']):
            next_due = d
            break

        nx = next_class_info(self._list('courses'), week1, now)
        next_class = None
        if nx:
            when = '今天' if nx['off'] == 0 else ('明天' if nx['off'] == 1 else WD_NAMES[(nx['day'] - 1) % 7])
            c = nx['c']
            next_class = {'name': c.get('name') or '', 'today': nx['off'] == 0,
                          'meta': when + ' ' + str(c.get('start') or '')
                          + ((' · ' + str(c['place'])) if c.get('place') else '')}

        focus_rows = self._list('focus')
        # v197：活跃轮次/刚结束待决定都从 focus_live 域推导，双窗同一份已提交状态
        lr = self._live_round()
        focus_view, ended_view = None, None
        if lr.get('status') in ('running', 'paused'):
            focus_view = self._live_focus_view(lr)
        elif lr.get('status') == 'ended':
            rec_at = int(lr.get('recAt') or lr.get('at') or 0)
            rec = next((r for r in focus_rows if int(r.get('at') or 0) == rec_at), None) or {}
            ended_view = {'id': lr.get('todoId') or '', 'todo': lr.get('todo') or '',
                          'kind': lr.get('kind') or '', 'mins': int(lr.get('min') or 0),
                          'recAt': rec_at, 'recRev': int(rec.get('rev') or 0),
                          'recall': rec.get('recall') or '',
                          'result': focus_result_view(rec.get('result')),
                          'planId': lr.get('planId') or rec.get('planId') or ''}
        today_rounds = [r for r in focus_rows if str(r.get('d') or '') == tk]
        week_rows = [r for r in focus_rows if wmon <= str(r.get('d') or '') <= wend]
        focus_today = {
            'rounds': len(today_rounds),
            'mins': sum(int(r.get('min') or 0) for r in today_rounds),
            'week': sum(int(r.get('min') or 0) for r in week_rows),
        }

        cks = []
        for t in self._list('checkin_tasks'):
            cks.append({'id': t.get('id'), 'name': t.get('name') or '',
                        'done': bool((t.get('days') or {}).get(tk))})
        cks.sort(key=lambda x: 1 if x['done'] else 0)

        courses_today = []
        dow = now.isoweekday()
        for c in self._list('courses'):
            if c.get('tba') or not c.get('start'):
                continue
            if int(c.get('day') or 0) != dow:
                continue
            if not course_active(c, week, tk, week1):
                continue
            courses_today.append({'name': c.get('name') or '', 'start': c.get('start') or '',
                                  'end': c.get('end') or ''})

        return {
            'ok': True,
            'now': {'date': tk, 'hm': pad2(now.hour) + ':' + pad2(now.minute)},
            'todos': rows,
            'today': today_ids,
            'overdue': overdue_ids,
            'dues': dues,
            'next': next_class,
            'due': next_due,
            'focus': focus_view,
            'focusToday': focus_today,
            'weekStart': wmon,
            'weekEnd': wend,
            'weekRounds': [{'d': r.get('d') or '', 'min': int(r.get('min') or 0),
                            'sec': int(r.get('sec') or (int(r.get('min') or 0) * 60)),
                            'at': r.get('at') or 0, 'todo': r.get('todo') or '',
                            'todoId': r.get('todoId') or '', 'recall': r.get('recall') or '',
                            'planId': r.get('planId') or '', 'kind': r.get('kind') or ''}
                           for r in week_rows],
            'focusRounds': [{'todo': r.get('todo') or '', 'min': int(r.get('min') or 0),
                             'sec': int(r.get('sec') or (int(r.get('min') or 0) * 60)),
                             'recall': r.get('recall') or '', 'at': r.get('at') or 0,
                             'rev': int(r.get('rev') or 0), 'planId': r.get('planId') or '',
                             'kind': r.get('kind') or '',
                             'result': focus_result_view(r.get('result'))}
                            for r in reversed(today_rounds)],
            'ended': ended_view,
            'cks': cks,
            'sprints': self.sprint_overview(tk),
            'reviewPlans': self.review_plans(tk),
            'coursesToday': courses_today,
            'revs': self.revs(),
            'source': 'python',
        }

    def apply(self, op):
        op = op if isinstance(op, dict) else {}
        oid = str(op.get('op_id') or '').strip()
        if not oid:
            return {'ok': False, 'err': '缺少操作 ID'}
        kind = str(op.get('kind') or '')
        if kind not in PY_KINDS:
            return {'ok': False, 'err': '这个操作还没搬到 Python：' + kind, 'code': 'E_NOT_MIGRATED'}
        rid = 'learn:' + oid
        try:
            got = self.store.get_action(rid)
        except Exception:
            got = None
        if got:
            res = dict(got.get('result') or {})
            res['dedup'] = True
            return res
        with self._lock:
            try:
                got = self.store.get_action(rid)
            except Exception:
                got = None
            if got:
                res = dict(got.get('result') or {})
                res['dedup'] = True
                return res
            handler = getattr(self, '_op_' + kind, None)
            if handler is None:
                return {'ok': False, 'err': '这个操作还没接上：' + kind,
                        'code': 'E_NOT_MIGRATED'}
            try:
                res = handler(op)
            except StoreWriteError as e:
                return {'ok': False, 'code': 'E_STORE', 'err': str(e)[:160],
                        'summary': str(e)[:160]}
            except Exception as e:
                return {'ok': False, 'code': 'E_INTERNAL',
                        'err': ('操作出错：' + str(e))[:160],
                        'summary': ('操作出错：' + str(e))[:160]}
            if not isinstance(res, dict):
                return {'ok': False, 'code': 'E_INTERNAL', 'err': '操作返回结果异常'}
            if not res.get('ok'):
                if not res.get('code'):
                    res['code'] = self._guess_error_code(res)
                return res
            sync = res.get('sync') or {}
            # v188：记忆写入推多个域，sync 是列表；取最大域版本作回执 rev
            if isinstance(sync, list):
                sync_rev = max([int(s.get('rev') or 0) for s in sync] or [0])
            else:
                sync_rev = int(sync.get('rev') or 0)
            try:
                self.store.save_action({'action_id': rid, 'kind': kind, 'at': time.time(),
                                        'rev': sync_rev,
                                        'result': {k: v for k, v in res.items() if k != 'sync'}})
            except Exception:
                pass
            # 待办等 handler 不带 rev，这里补域版本；focus_recall 自带记录修订号，保留它
            if 'rev' not in res:
                res['rev'] = sync_rev
            return res

    @staticmethod
    def _guess_error_code(res):
        msg = str((res or {}).get('err') or (res or {}).get('summary') or '')
        if any(k in msg for k in ('没找到', '没有这', '没这', '不在了', '找不到', '没有了')):
            return 'E_NOTFOUND'
        if any(k in msg for k in ('已经有', '已有', '重复', '都对得上')):
            return 'E_CONFLICT'
        if any(k in msg for k in ('写进去', '没落盘', '数据库')):
            return 'E_STORE'
        return 'E_VALIDATION'

    def _saved_rev(self, saved, what='写入'):
        """落盘结果必须 ok；失败抛 StoreWriteError，由 apply 转成失败回执。"""
        if not isinstance(saved, dict) or not saved.get('ok'):
            err = str((saved or {}).get('err') or '数据库拒绝写入')[:100]
            raise StoreWriteError('%s没落盘：%s' % (what, err))
        return int(saved.get('version') or 0)

    def _tool_find(self, items, kw, field='text', target_id=None):
        """移植 app.js toolFind：ID 精确命中优先，再全等/包含唯一命中，否则报多条候选。"""
        tid = str(target_id or '').strip()
        if tid:
            by_id = next((x for x in items if isinstance(x, dict) and str(x.get('id') or '') == tid), None)
            if by_id is not None:
                return {'hit': by_id, 'many': 1, 'cands': []}
        k = str(kw or '').strip()
        if not k:
            return {'hit': None, 'many': 0, 'cands': []}
        fld = field or 'text'
        exact = [x for x in items if str(x.get(fld) or '') == k]
        if len(exact) == 1:
            return {'hit': exact[0], 'many': 1, 'cands': []}
        part = [x for x in items if k in str(x.get(fld) or '')]
        if len(part) == 1:
            return {'hit': part[0], 'many': 1, 'cands': []}
        return {'hit': None, 'many': len(part),
                'cands': [str(x.get(fld) or '') for x in part[:4]]}

    def _save_domain(self, name, items, action, op_id):
        saved = self.store.replace_domain(name, items, source='learn_apply',
                                          action=action, note=str(op_id or '')[:40], bump=True)
        return self._saved_rev(saved, '数据')
