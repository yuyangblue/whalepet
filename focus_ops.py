# -*- coding: utf-8 -*-
"""鲸鱼娘 · 学习域 专注计时与成果（由 DomainService 组合；对外入口仍是 apply(op)）。"""
from __future__ import annotations

from domain_common import *
from domain_common import today_key as _common_today_key


def today_key():
    """兼容旧测试 monkeypatch domain_service.today_key：运行时优先走 domain_service 模块属性。"""
    import sys
    ds = sys.modules.get('domain_service')
    return getattr(ds, 'today_key', _common_today_key)() if ds is not None else _common_today_key()


class FocusOpsMixin:
    def _op_focus_recall(self, op):
        """port 自 app.js learnApplyLocal 的 focus_recall：改某轮回顾，带 base_rev 守卫。"""
        items = self._list('focus')
        at = op.get('at')
        rec = None
        if at not in (None, ''):
            try:
                atn = int(at)
                rec = next((r for r in items if int(r.get('at') or 0) == atn), None)
            except Exception:
                rec = None
        else:
            tk = today_key()
            today = [r for r in items if str(r.get('d') or '') == tk]
            rec = today[-1] if today else None
        if rec is None:
            return {'ok': False, 'err': '这一轮记录找不到了'}
        cur_rev = int(rec.get('rev') or 0)
        base = op.get('base_rev')
        if base not in (None, ''):
            try:
                if int(base) != cur_rev:
                    return {'ok': False, 'code': 'E_STALE', 'rev': cur_rev,
                            'err': '这轮回顾已在别处改过，先用「用对方的 / 保留我的」确认'}
            except Exception:
                pass
        rec['recall'] = str(op.get('text') or '').strip()[:200]
        rec['rev'] = cur_rev + 1
        saved = self.store.replace_domain('focus', items, source='learn_apply',
                                          action='focus_recall', note=str(op.get('op_id') or '')[:40],
                                          bump=True)
        rev = self._saved_rev(saved, '专注回顾')
        out = {'ok': True, 'at': rec.get('at'), 'rev': rec['rev'],
               'summary': ('回顾记下了：' + rec['recall'][:20]) if rec['recall'] else '回顾清空了',
               'sync': {'domain': 'focus', 'items': items, 'rev': rev,
                        'touched': [], 'kind': 'focus_recall'}}
        # 关联学习计划的专注：同步更新计划记录里的那条反馈
        if rec.get('planId') and op.get('sync_plan', True):
            pitems = self._list('review_plans')
            plan = next((p for p in pitems if isinstance(p, dict)
                         and str(p.get('id') or '') == str(rec.get('planId'))), None)
            if plan is not None:
                recs = plan.get('records') if isinstance(plan.get('records'), list) else []
                for e in recs:
                    if isinstance(e, dict) and e.get('type') == 'focus' \
                            and int(e.get('atMs') or 0) == int(rec.get('at') or 0):
                        m = int(rec.get('min') or 0)
                        sec = int(rec.get('sec') or (m * 60))
                        e['text'] = rec['recall'] or ((('专注 %d 分钟' % m) if m else ('专注 %d 秒' % sec)))
                plan['records'] = recs[-120:]
                prev = self._save_domain('review_plans', pitems, 'focus_recall', op.get('op_id'))
                out['plan_sync'] = {'domain': 'review_plans', 'items': pitems, 'rev': prev,
                                    'touched': [plan.get('id')], 'kind': 'focus_recall'}
        return out

    def _op_focus_result_save(self, op):
        """v264：记录/修改/清空某轮专注的成果（文字 + 图片均可选）。"""
        focus_items = self._list('focus')
        live = self._live_round()
        live_active = bool(live and live.get('status') in ('running', 'paused'))
        at_raw = op.get('at')
        rec, at = None, None
        if at_raw not in (None, ''):
            try:
                at = int(at_raw)
            except Exception:
                return {'ok': False, 'err': '这轮专注的时间不对'}
            rec = next((r for r in focus_items
                        if int(r.get('at') or 0) == at), None)
            live_at = int(live.get('at') or 0) if live else 0
            if rec is None and not (live and live_at == at
                                    and live.get('status') in ('running', 'paused', 'ended')):
                return {'ok': False, 'code': 'E_NOTFOUND',
                        'err': '这一轮专注已找不到，没法记录成果'}
        else:
            if live_active:
                at = int(live.get('at') or 0)
            else:
                tk = today_key()
                todays = [r for r in focus_items if str(r.get('d') or '') == tk]
                if todays:
                    rec = todays[-1]
                    at = int(rec.get('at') or 0)
                else:
                    return {'ok': False, 'code': 'E_NOTFOUND',
                            'err': '还没有可记录成果的专注轮次'}
        cleaned = clean_focus_result({'text': op.get('text'),
                                      'images': op.get('images') or []})
        if cleaned:
            cleaned['updatedAt'] = datetime.now().isoformat(timespec='seconds')
        view = focus_result_view(cleaned)
        syncs = []
        did = False
        if rec is not None:
            if cleaned:
                rec['result'] = dict(cleaned)
            else:
                rec.pop('result', None)
            rec['rev'] = int(rec.get('rev') or 0) + 1
            saved = self.store.replace_domain('focus', focus_items, source='learn_apply',
                                              action='focus_result_save',
                                              note=str(op.get('op_id') or '')[:40], bump=True)
            rev = self._saved_rev(saved, '专注成果')
            syncs.append({'domain': 'focus', 'items': focus_items, 'rev': rev,
                          'touched': [], 'kind': 'focus_result_save'})
            did = True
            pid = str(rec.get('planId') or '')
            if pid:
                pitems = self._list('review_plans')
                plan = next((p for p in pitems if isinstance(p, dict)
                             and str(p.get('id') or '') == pid), None)
                if plan is not None:
                    recs = plan.get('records') if isinstance(plan.get('records'), list) else []
                    changed = False
                    for e in recs:
                        if isinstance(e, dict) and e.get('type') == 'focus' \
                                and int(e.get('atMs') or 0) == int(rec.get('at') or 0):
                            if cleaned:
                                e['result'] = dict(cleaned)
                            else:
                                e.pop('result', None)
                            changed = True
                    if changed:
                        plan['records'] = recs[-120:]
                        prev = self._save_domain('review_plans', pitems,
                                                 'focus_result_save', op.get('op_id'))
                        syncs.append({'domain': 'review_plans', 'items': pitems, 'rev': prev,
                                      'touched': [plan.get('id')], 'kind': 'focus_result_save'})
        if live and int(live.get('at') or 0) == at \
                and live.get('status') in ('running', 'paused', 'ended'):
            if cleaned:
                live['result'] = dict(cleaned)
            else:
                live.pop('result', None)
            lrev = self._save_live(live, 'focus_result_save', op.get('op_id'))
            syncs.append(self._live_sync(live, lrev, 'focus_result_save'))
            did = True
        if not did:
            return {'ok': False, 'code': 'E_NOTFOUND',
                    'err': '这一轮专注已找不到，没法记录成果'}
        if cleaned:
            if view.get('text'):
                summary = '已记录本轮成果：' + trim_text(view['text'], 20)
            else:
                summary = '已记录本轮成果（%d 张图片）' % len(view.get('images') or [])
        else:
            summary = '本轮成果留空，专注记录没加内容'
        return {'ok': True, 'at': at, 'result': view, 'summary': summary, 'sync': syncs}

    def _live_round(self):
        r = self._map('focus_live')
        return r if r.get('at') and r.get('status') else {}

    def _save_live(self, round_obj, action, op_id):
        saved = self.store.replace_domain('focus_live', round_obj or {}, source='learn_apply',
                                          action=action, note=str(op_id or '')[:40], bump=True)
        return self._saved_rev(saved, '专注计时')

    def _live_sync(self, round_obj, rev, kind):
        return {'domain': 'focus_live', 'items': round_obj or {}, 'rev': rev,
                'touched': [], 'kind': kind}

    def _live_focus_view(self, r):
        """快照里 focus 字段的形状，与旧 __liveFocus 保持一致。

        正计时（countup）轮次没有终点：下发给前端累计毫秒 elapsedMs 与快照时刻
        syncedAt，前端按下标不断往上加；暂停时 elapsedMs 冻结。
        """
        now_ms = int(time.time() * 1000)
        if r.get('countup') or r.get('mode') == 'countup':
            elapsed = max(0, int(r.get('elapsedMs') or 0))
            if r.get('status') == 'running':
                elapsed += max(0, now_ms - int(r.get('startedAt') or now_ms))
            return {'todo': r.get('todo') or '', 'id': r.get('todoId') or '',
                    'kind': r.get('kind') or '', 'left': 0,
                    'totalSec': 0, 'minutes': 0,
                    'elapsedMs': elapsed, 'elapsedSec': elapsed // 1000,
                    'syncedAt': now_ms, 'countup': True, 'mode': 'countup',
                    'paused': r.get('status') == 'paused',
                    'planId': r.get('planId') or '',
                    'status': r.get('status') or '',
                    'endsAt': 0, 'startedAt': int(r.get('startedAt') or 0),
                    'at': int(r.get('at') or 0),
                    'result': focus_result_view(r.get('result'))}
        left = int(r.get('left') or 0)
        if r.get('status') == 'running':
            ms = int(r.get('endsAt') or 0) - now_ms
            left = max(0, (ms + 999) // 1000)
        return {'todo': r.get('todo') or '', 'id': r.get('todoId') or '',
                'kind': r.get('kind') or '', 'left': left,
                'totalSec': int(r.get('min') or 0) * 60, 'minutes': int(r.get('min') or 0),
                'mode': 'work', 'countup': False, 'paused': r.get('status') == 'paused',
                'planId': r.get('planId') or '',
                'status': r.get('status') or '',
                'endsAt': int(r.get('endsAt') or 0), 'syncedAt': now_ms,
                'at': int(r.get('at') or 0),
                'result': focus_result_view(r.get('result'))}

    def _live_at_match(self, live, op):
        at = op.get('at')
        if at in (None, ''):
            return True
        try:
            return int(at) == int(live.get('at') or 0)
        except Exception:
            return False

    def _op_focus_start(self, op):
        live = self._live_round()
        if live.get('status') in ('running', 'paused'):
            return {'ok': False, 'code': 'E_RUNNING', 'err': '已经有一轮在走了',
                    'focus': self._live_focus_view(live)}
        bind_id, bind_text, bind_kind, bind_plan = '', '', '', ''
        free_raw = op.get('free')
        is_free = (free_raw is True or str(free_raw).strip().lower() in ('1', 'true', 'yes', 'on')) \
            if free_raw is not None else False
        plan_id = str(op.get('plan_id') or op.get('planId') or op.get('review_id') or '').strip()
        ck_id = str(op.get('ck_id') or op.get('checkin_id') or '').strip()
        ck_kw = str(op.get('ck_keyword') or op.get('checkin_keyword') or '').strip()
        if ck_id or ck_kw:
            cks = [c for c in self._list('checkin_tasks') if isinstance(c, dict)]
            ck = None
            if ck_id:
                ck = next((c for c in cks if str(c.get('id') or '') == ck_id), None)
            elif ck_kw:
                exact = [c for c in cks if str(c.get('name') or '') == ck_kw]
                part = [c for c in cks if ck_kw in str(c.get('name') or '')]
                if len(exact) == 1:
                    ck = exact[0]
                elif len(exact) > 1 or len(part) > 1:
                    return {'ok': False, 'code': 'E_CONFLICT',
                            'err': '有好几个打卡都像「%s」，先说是哪一个' % ck_kw[:20]}
                elif len(part) == 1:
                    ck = part[0]
            if ck is None:
                return {'ok': False, 'code': 'E_NOTFOUND', 'err': '这个打卡已经不在了'}
            bind_id, bind_text, bind_kind = str(ck.get('id')), str(ck.get('name') or ''), 'ck'
        elif not is_free and plan_id:
            plan = next((p for p in self._list('review_plans') if isinstance(p, dict)
                         and str(p.get('id') or '') == plan_id), None)
            if plan is None:
                return {'ok': False, 'code': 'E_NOTFOUND', 'err': '这条学习计划已经不在了'}
            label = ' · '.join(x for x in (str(plan.get('subject') or '').strip(),
                                            str(plan.get('chapter') or '').strip()) if x) or '学习计划'
            bind_id, bind_text, bind_kind, bind_plan = plan_id, label, 'plan', plan_id
        elif not is_free and (op.get('id') or op.get('keyword') or op.get('task') or op.get('text')):
            t, fuzzy = self._pick(self._todos(), op)
            if t is None:
                return self._miss(op, fuzzy)
            bind_id, bind_text = str(t.get('id')), str(t.get('text') or '')
        elif not is_free:
            return {'ok': False, 'code': 'E_NOTFOUND', 'err': '这条待办已经不在了'}
        try:
            mins = int(op.get('minutes') or 0)
        except Exception:
            mins = 0
        raw_cu = op.get('countup', op.get('count_up'))
        is_countup = raw_cu is True \
            or str(raw_cu).strip().lower() in ('1', 'true', 'yes', 'on') \
            or str(op.get('mode') or '').strip().lower() in ('countup', 'count_up', 'stopwatch')
        now_ms = int(time.time() * 1000)
        if is_countup:
            r = {'at': now_ms, 'min': 0, 'mode': 'countup', 'countup': True,
                 'elapsedMs': 0, 'startedAt': now_ms, 'todo': bind_text[:40],
                 'todoId': bind_id, 'kind': bind_kind, 'planId': bind_plan,
                 'status': 'running', 'endsAt': 0, 'left': 0, 'decision': ''}
            rev = self._save_live(r, 'focus_start', op.get('op_id'))
            summary = (('开始打卡专注「%s」（正计时）' if bind_kind == 'ck' else '开始专注「%s」（正计时）') % bind_text) if bind_text \
                else '开始自由专注（正计时）'
            return {'ok': True, 'id': bind_id, 'text': bind_text, 'minutes': 0,
                    'countup': True, 'mode': 'countup', 'elapsedMs': 0,
                    'startedAt': now_ms, 'at': now_ms, 'planId': bind_plan,
                    'kind': bind_kind, 'summary': summary,
                    'sync': self._live_sync(r, rev, 'focus_start')}
        if mins <= 0:
            mins = 25
        mins = max(1, min(120, mins))
        r = {'at': now_ms, 'min': mins, 'todo': bind_text[:40], 'todoId': bind_id,
             'kind': bind_kind, 'planId': bind_plan,
             'status': 'running', 'endsAt': now_ms + mins * 60000,
             'left': mins * 60, 'decision': ''}
        rev = self._save_live(r, 'focus_start', op.get('op_id'))
        summary = ((('开始打卡专注「%s」（%d 分钟）' if bind_kind == 'ck' else '开始专注「%s」（%d 分钟）') % (bind_text, mins))
                   if bind_text else ('开始自由专注（%d 分钟）' % mins))
        return {'ok': True, 'id': bind_id, 'text': bind_text, 'minutes': mins,
                'at': now_ms, 'planId': bind_plan, 'kind': bind_kind,
                'summary': summary, 'sync': self._live_sync(r, rev, 'focus_start')}

    def _op_focus_pause(self, op):
        live = self._live_round()
        if not live or live.get('status') != 'running':
            return {'ok': False, 'code': 'E_NO_ROUND', 'err': '现在没有正在走的一轮'}
        if not self._live_at_match(live, op):
            return {'ok': False, 'code': 'E_STALE', 'err': '这一轮已经换过了'}
        now_ms = int(time.time() * 1000)
        if live.get('countup') or live.get('mode') == 'countup':
            elapsed = max(0, int(live.get('elapsedMs') or 0)) \
                + max(0, now_ms - int(live.get('startedAt') or now_ms))
            live.update(status='paused', elapsedMs=elapsed, startedAt=0,
                        left=0, endsAt=0)
            rev = self._save_live(live, 'focus_pause', op.get('op_id'))
            return {'ok': True, 'at': live.get('at'), 'left': 0,
                    'elapsedMs': elapsed, 'seconds': elapsed // 1000,
                    'countup': True, 'summary': '计时暂停了',
                    'sync': self._live_sync(live, rev, 'focus_pause')}
        ms = int(live.get('endsAt') or 0) - now_ms
        left = max(0, (ms + 999) // 1000)
        if left <= 0:
            return self._op_focus_end(op)      # 时间其实已经到了，直接收尾
        live.update(status='paused', left=left, endsAt=0)
        rev = self._save_live(live, 'focus_pause', op.get('op_id'))
        return {'ok': True, 'at': live.get('at'), 'left': left, 'summary': '计时暂停了',
                'sync': self._live_sync(live, rev, 'focus_pause')}

    def _op_focus_resume(self, op):
        live = self._live_round()
        if not live or live.get('status') != 'paused':
            return {'ok': False, 'code': 'E_NO_ROUND', 'err': '现在没有暂停着的一轮'}
        if not self._live_at_match(live, op):
            return {'ok': False, 'code': 'E_STALE', 'err': '这一轮已经换过了'}
        now_ms = int(time.time() * 1000)
        if live.get('countup') or live.get('mode') == 'countup':
            live.update(status='running', startedAt=now_ms, endsAt=0, left=0)
            rev = self._save_live(live, 'focus_resume', op.get('op_id'))
            elapsed = max(0, int(live.get('elapsedMs') or 0))
            return {'ok': True, 'at': live.get('at'), 'left': 0,
                    'elapsedMs': elapsed, 'seconds': elapsed // 1000,
                    'countup': True, 'summary': '继续这一轮',
                    'sync': self._live_sync(live, rev, 'focus_resume')}
        left = max(1, int(live.get('left') or 0))
        live.update(status='running', endsAt=now_ms + left * 1000)
        rev = self._save_live(live, 'focus_resume', op.get('op_id'))
        return {'ok': True, 'at': live.get('at'), 'left': left, 'summary': '继续这一轮',
                'sync': self._live_sync(live, rev, 'focus_resume')}

    def _op_focus_end(self, op):
        live = self._live_round()
        if not live or live.get('status') not in ('running', 'paused'):
            return {'ok': False, 'code': 'E_NO_ROUND', 'err': '这一轮已经不在走了'}
        if not self._live_at_match(live, op):
            return {'ok': False, 'code': 'E_STALE', 'err': '这一轮已经换过了'}
        items = self._list('focus')
        feedback = str(op.get('feedback') or op.get('recall') or op.get('text') or '').strip()[:200]
        now_ms = int(time.time() * 1000)
        if live.get('countup') or live.get('mode') == 'countup':
            if live.get('status') == 'paused':
                elapsed_ms = max(0, int(live.get('elapsedMs') or 0))
            else:
                elapsed_ms = max(0, int(live.get('elapsedMs') or 0)) \
                    + max(0, now_ms - int(live.get('startedAt') or now_ms))
            elapsed_sec = elapsed_ms // 1000
        else:
            total_sec = max(0, int(live.get('min') or 0) * 60)
            total_ms = total_sec * 1000
            if live.get('status') == 'paused':
                left_sec = max(0, min(total_sec, int(live.get('left') or 0)))
                elapsed_ms = (total_sec - left_sec) * 1000
            else:
                rem_ms = int(live.get('endsAt') or 0) - now_ms
                elapsed_ms = max(0, min(total_ms, total_ms - max(0, rem_ms)))
            elapsed_sec = max(0, min(total_sec, int((elapsed_ms + 500) // 1000)))
        rec = {'d': today_key(), 'min': int(elapsed_sec // 60), 'sec': int(elapsed_sec),
               'at': int(live.get('at') or 0), 'recall': feedback}
        live_result = clean_focus_result(live.get('result'))
        if live_result:
            rec['result'] = dict(live_result)
        if live.get('todo'):
            rec['todo'] = str(live['todo'])[:40]
            rec['todoId'] = live.get('todoId') or ''
        if live.get('planId'):
            rec['planId'] = live.get('planId') or ''
            rec['kind'] = 'plan'
        elif live.get('kind'):
            rec['kind'] = live.get('kind') or ''
        items.append(rec)
        cut = ymd((datetime.now() - timedelta(days=365)).date())
        items = [x for x in items if str(x.get('d') or '') >= cut]
        saved = self.store.replace_domain('focus', items, source='learn_apply',
                                          action='focus_end', note=str(op.get('op_id') or '')[:40],
                                          bump=True)
        frev = self._saved_rev(saved, '专注记录')
        syncs = [{'domain': 'focus', 'items': items, 'rev': frev,
                  'touched': [], 'kind': 'focus_end'}]
        # 关联学习计划的专注：把这一轮与反馈记到计划记录里（计划详情能看到）
        if live.get('planId'):
            pitems = self._list('review_plans')
            plan = next((p for p in pitems if isinstance(p, dict)
                         and str(p.get('id') or '') == str(live.get('planId'))), None)
            if plan is not None:
                recs = plan.get('records') if isinstance(plan.get('records'), list) else []
                entry = {'at': datetime.now().isoformat(timespec='seconds'),
                         'type': 'focus', 'min': int(rec.get('min') or 0),
                         'sec': int(elapsed_sec), 'atMs': rec['at'],
                         'text': feedback or ((('专注 %d 分钟' % rec['min']) if rec['min']
                                                else ('专注 %d 秒' % elapsed_sec)))}
                if live_result:
                    entry['result'] = dict(live_result)
                recs.append(entry)
                plan['records'] = recs[-120:]
                prev = self._save_domain('review_plans', pitems, 'focus_end', op.get('op_id'))
                syncs.append({'domain': 'review_plans', 'items': pitems, 'rev': prev,
                              'touched': [plan.get('id')], 'kind': 'focus_end'})
        # 自由专注没有待办可决定，落完记录就收掉活跃轮次（与旧版无结束卡一致）
        if live.get('todo') or live.get('todoId'):
            live.update(status='ended', left=0, endsAt=0, recAt=rec['at'],
                        min=int(rec.get('min') or 0), sec=int(rec.get('sec') or elapsed_sec),
                        recall=feedback)
            lrev = self._save_live(live, 'focus_end', op.get('op_id'))
            live_payload = live
        else:
            lrev = self._save_live({}, 'focus_end', op.get('op_id'))
            live_payload = {}
        syncs.append(self._live_sync(live_payload, lrev, 'focus_end'))
        dur = ('%d 分钟' % rec['min']) if rec['min'] else ('%d 秒' % elapsed_sec)
        return {'ok': True, 'at': rec['at'], 'rec': rec, 'minutes': rec['min'],
                'seconds': elapsed_sec, 'planId': rec.get('planId') or '',
                'summary': '这轮专注结束了（%s）%s' % (
                    dur, ('，反馈已记下：' + feedback[:24]) if feedback else ''),
                'sync': syncs}

    def _op_focus_cancel(self, op):
        live = self._live_round()
        if not live:
            return {'ok': True, 'already': True, 'summary': '本来就没有在走的一轮'}
        if not self._live_at_match(live, op):
            return {'ok': False, 'code': 'E_STALE', 'err': '这一轮已经换过了'}
        rev = self._save_live({}, 'focus_cancel', op.get('op_id'))
        return {'ok': True, 'summary': '这一轮放下了',
                'sync': self._live_sync({}, rev, 'focus_cancel')}

    def _op_focus_decide(self, op):
        action = str(op.get('action') or '')
        if action not in ('done', 'again', 'later'):
            return {'ok': False, 'err': '这个决定不认识：' + action}
        live = self._live_round()
        if not live or live.get('status') != 'ended':
            return {'ok': False, 'code': 'E_NO_END', 'err': '现在没有刚结束、等你决定的一轮'}
        at = op.get('at')
        if at not in (None, ''):
            try:
                if int(at) != int(live.get('recAt') or live.get('at') or 0):
                    return {'ok': False, 'code': 'E_STALE', 'err': '这轮已经处理过了'}
            except Exception:
                pass
        syncs = []
        oid = op.get('op_id')
        if action == 'done':
            tid = live.get('todoId')
            if tid and live.get('kind') == 'plan':
                pitems = self._list('review_plans')
                plan = next((p for p in pitems if isinstance(p, dict)
                             and str(p.get('id') or '') == str(tid)), None)
                if plan is not None and not plan.get('done'):
                    plan['done'] = True
                    plan['doneAt'] = datetime.now().isoformat(timespec='milliseconds')
                    prev = self._save_domain('review_plans', pitems, 'focus_done', oid)
                    syncs.append({'domain': 'review_plans', 'items': pitems, 'rev': prev,
                                  'touched': [tid], 'kind': 'review_done'})
            elif tid and live.get('kind') != 'ck':
                items = self._todos()
                t = next((x for x in items if str(x.get('id') or '') == str(tid)), None)
                if t is not None and not t.get('done'):
                    t['done'] = True
                    t['doneAt'] = int(time.time() * 1000)
                    t['focusAt'] = int(live.get('recAt') or live.get('at') or 0)
                    t['rev'] = int(t.get('rev') or 0) + 1
                    trev = self._save_todos(items, 'focus_done', oid)
                    syncs.append({'domain': 'todos', 'items': items, 'rev': trev,
                                  'touched': [tid], 'kind': 'todo_done'})
            elif tid and live.get('kind') == 'ck':
                ck_syncs, ck_msg = self._mark_checkin_for_focus(
                    tid, oid, sec=int(live.get('sec') or 0), note=str(live.get('recall') or ''))
                syncs.extend(ck_syncs)
            rev = self._save_live({}, 'focus_decide', oid)
            syncs.append(self._live_sync({}, rev, 'focus_decide'))
            if live.get('kind') == 'ck':
                summary = ('专注结束，' + ck_msg) if ck_msg else '这轮专注完成了'
            elif live.get('todo'):
                summary = '好，把「%s」划掉了' % live.get('todo')
            else:
                summary = '这轮完成了'
            return {'ok': True, 'action': action, 'summary': summary, 'sync': syncs}
        if action == 'again':
            now_ms = int(time.time() * 1000)
            if live.get('countup') or live.get('mode') == 'countup':
                nr = {'at': now_ms, 'min': 0, 'mode': 'countup', 'countup': True,
                      'elapsedMs': 0, 'startedAt': now_ms, 'todo': live.get('todo') or '',
                      'todoId': live.get('todoId') or '', 'kind': live.get('kind') or '',
                      'planId': live.get('planId') or '',
                      'status': 'running', 'endsAt': 0, 'left': 0, 'decision': ''}
                rev = self._save_live(nr, 'focus_decide', oid)
                summary = ('再来一轮正计时：%s' % live.get('todo')) if live.get('todo') \
                    else '再来一轮正计时'
                return {'ok': True, 'action': action, 'minutes': 0, 'countup': True,
                        'at': now_ms, 'summary': summary,
                        'sync': self._live_sync(nr, rev, 'focus_decide')}
            mins = max(1, int(live.get('min') or 25))
            nr = {'at': now_ms, 'min': mins, 'todo': live.get('todo') or '',
                  'todoId': live.get('todoId') or '', 'kind': live.get('kind') or '',
                  'planId': live.get('planId') or '',
                  'status': 'running', 'endsAt': now_ms + mins * 60000,
                  'left': mins * 60, 'decision': ''}
            rev = self._save_live(nr, 'focus_decide', oid)
            summary = ('再来一轮：%s（%d 分钟）' % (live.get('todo'), mins)) if live.get('todo') \
                else ('再来一轮专注（%d 分钟）' % mins)
            return {'ok': True, 'action': action, 'minutes': mins, 'at': now_ms,
                    'summary': summary, 'sync': self._live_sync(nr, rev, 'focus_decide')}
        rev = self._save_live({}, 'focus_decide', oid)
        return {'ok': True, 'action': action, 'summary': '行，先放着，待办还在',
                'sync': self._live_sync({}, rev, 'focus_decide')}

    @staticmethod
    def _focus_round_view(rows):
        def _m(r):
            try:
                v = r.get('min') if r.get('min') is not None else r.get('minutes')
                return max(0, int(round(float(v or 0))))
            except (TypeError, ValueError):
                return 0
        out = []
        for r in rows or []:
            if not isinstance(r, dict):
                continue
            out.append({
                'day': str(r.get('d') or r.get('day') or '')[:10],
                'min': _m(r),
                'todo': str(r.get('todo') or ''),
                'recall': str(r.get('recall') or ''),
                'at': r.get('at') or 0,
            })
        out.sort(key=lambda x: str(x.get('at') or 0), reverse=True)
        return out
