# -*- coding: utf-8 -*-
"""统一动作台账：草案 -> 确认/取消 -> 执行 -> 回执。

这一层只管状态，不碰页面数据：真正的写入仍由执行回调完成（当前是
`Api._action_apply_op`，学习动作落到主窗的 `learn_apply`，文件动作落到
`_do_write`）。学习写入、文件写入、本地快捷入口、Agent 工具和计划卡都能
共用同一份 action_id / run_id / status / 结果。
"""
from __future__ import annotations

import copy
import hashlib
import json
import threading
import time


class ActionCenter:
    def __init__(self, ttl=900, store=None):
        self.ttl = max(1, int(ttl or 900))
        self._lock = threading.RLock()
        self._items = {}
        self._by_op = {}
        self._store = store
        self._load()

    # ---------- 工具 ----------
    @staticmethod
    def _sig(value):
        try:
            return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
        except Exception:
            return repr(value)

    def _persist(self, rec):
        if self._store is None or not isinstance(rec, dict):
            return
        try:
            self._store.save_action(rec)
        except Exception:
            pass

    def _load(self):
        """重启后把回执捡回来；执行中的算中断，不假装成功。"""
        if self._store is None:
            return
        try:
            rows = self._store.load_actions()
        except Exception:
            return
        now = time.time()
        for raw in rows:
            if not isinstance(raw, dict) or not raw.get("action_id"):
                continue
            rec = dict(raw)
            rec["event"] = threading.Event()
            if rec.get("status") == "executing":
                rec["status"] = "failed"
                rec["summary"] = "上次执行到一半应用退出了，重新确认一次再试"
                rec["finished"] = now
            elif rec.get("status") == "pending" and now - float(rec.get("at") or 0) > self.ttl:
                rec["status"] = "expired"
                rec["summary"] = "等太久了，重新让它写一次"
            if rec.get("status") in ("done", "failed", "cancelled", "expired"):
                rec["event"].set()
            aid = rec["action_id"]
            self._items[aid] = rec
            op = rec.get("op_id") or aid
            self._by_op.setdefault(op, rec)
            if rec.get("status") in ("failed", "expired"):
                self._persist(rec)

    def _expire(self, rec):
        if rec.get("status") == "pending" and time.time() - float(rec.get("at") or 0) > self.ttl:
            rec["status"] = "expired"
            rec["summary"] = "等太久了，重新让它写一次"
            self._persist(rec)
        return rec

    def _public(self, rec, created=False, dedup=False):
        out = {
            'ok': True,
            'action_id': rec['action_id'],
            'token': rec['action_id'],
            'run_id': rec.get('run_id') or '',
            'step': int(rec.get('step') or 0),
            'kind': rec.get('kind') or '',
            'status': rec.get('status') or 'pending',
            'desc': rec.get('desc') or '',
            'at': int(rec.get('at') or 0),
            'created': bool(created),
        }
        if rec.get('status') == 'expired':
            out['ok'] = False
            out['err'] = '这条已经过期了，重新让它写一次'
            out['code'] = 'E_EXPIRED'
        elif rec.get('status') == 'failed':
            out['ok'] = False
            out['err'] = str(rec.get('summary') or '这次没做成')
            out['code'] = 'E_FAILED'
        if rec.get('summary'):
            out['summary'] = rec['summary']
        if rec.get('result'):
            out['result'] = copy.deepcopy(rec['result'])
        if dedup:
            out['dedup'] = True
        return out

    # ---------- 草案 ----------
    def propose(self, kind, args, desc='', run_id='', step=0, action_id='', op_id='', guard=None):
        kind = str(kind or '').strip()
        args = copy.deepcopy(args if isinstance(args, dict) else {})
        guard = copy.deepcopy(guard if isinstance(guard, dict) else {})
        if not kind:
            return {'ok': False, 'code': 'E_KIND', 'err': '缺少动作类型'}
        sig = self._sig([kind, args, guard])
        aid = str(action_id or op_id or '').strip()
        if not aid:
            raw = '%s|%s|%s|%s|%s' % (kind, sig, run_id, step, time.time())
            aid = 'a' + hashlib.sha1(raw.encode('utf-8')).hexdigest()[:12]
        op = str(op_id or aid).strip()
        with self._lock:
            old = self._items.get(aid)
            if old is not None:
                self._expire(old)
                if old.get('sig') != sig:
                    return {'ok': False, 'code': 'E_ACTION_CONFLICT',
                            'err': '这个动作 ID 已经用于另一份内容了'}
                return self._public(old, created=False, dedup=True)
            other = self._by_op.get(op)
            if other is not None and other.get('action_id') != aid:
                return {'ok': False, 'code': 'E_OP_CONFLICT',
                        'err': '这个操作 ID 已经用于另一个动作了'}
            rec = {
                'action_id': aid,
                'op_id': op,
                'run_id': str(run_id or ''),
                'step': int(step or 0),
                'kind': kind,
                'args': args,
                'guard': guard,
                'desc': str(desc or ''),
                'status': 'pending',
                'at': time.time(),
                'attempts': 0,
                'sig': sig,
                'result': None,
                'summary': '',
                'event': threading.Event(),
            }
            self._items[aid] = rec
            self._by_op[op] = rec
            self._persist(rec)
            return self._public(rec, created=True)

    # ---------- 状态 ----------
    def record(self, action_id):
        aid = str(action_id or '').strip()
        with self._lock:
            rec = self._items.get(aid)
            if rec is None:
                return None
            self._expire(rec)
            return copy.deepcopy({k: v for k, v in rec.items() if k != 'event'})

    def status(self, action_id):
        aid = str(action_id or '').strip()
        with self._lock:
            rec = self._items.get(aid)
            if rec is None:
                return {'ok': False, 'code': 'E_EXPIRED', 'err': '这条已经过期了'}
            self._expire(rec)
            return self._public(rec)

    def wait_for(self, action_id, timeout=180, cancel_check=None):
        """阻塞到动作进入终态或超时；返回终态 record（不含 Event），超时返回 pending record。

        轮询等待期间可传 cancel_check() 让 Agent 的「停止」及时生效，而不是死等 180 秒。
        """
        aid = str(action_id or '').strip()
        with self._lock:
            rec = self._items.get(aid)
            if rec is None:
                return None
            ev = rec.get('event')
            status = rec.get('status')
        if status in ('done', 'failed', 'cancelled', 'expired'):
            return self.record(aid)
        deadline = time.time() + max(1.0, float(timeout or 180))
        while True:
            if callable(cancel_check):
                try:
                    if cancel_check():
                        return self.record(aid)
                except Exception:
                    pass
            remaining = deadline - time.time()
            if remaining <= 0:
                break
            if ev is not None:
                if ev.wait(min(0.25, remaining)):
                    break
            else:
                time.sleep(min(0.25, remaining))
            with self._lock:
                cur = self._items.get(aid)
                if cur is None:
                    return None
                if cur.get('status') in ('done', 'failed', 'cancelled', 'expired'):
                    break
        return self.record(aid)

    def pending(self):
        now = time.time()
        with self._lock:
            out = []
            for rec in self._items.values():
                self._expire(rec)
                if rec.get('status') in ('pending', 'executing') and now - float(rec.get('at') or 0) <= self.ttl:
                    out.append(self._public(rec))
            out.sort(key=lambda x: (int(x.get('at') or 0), x.get('action_id') or ''))
            return out

    # ---------- 取消 ----------
    def cancel(self, action_id, summary='先不做'):
        aid = str(action_id or '').strip()
        with self._lock:
            rec = self._items.get(aid)
            if rec is None:
                return {'ok': False, 'code': 'E_EXPIRED', 'err': '这条已经过期了'}
            self._expire(rec)
            if rec.get('status') == 'pending':
                rec['status'] = 'cancelled'
                rec['summary'] = summary
                rec['finished'] = time.time()
                rec['event'].set()
                self._persist(rec)
                out = self._public(rec, created=False, dedup=False)
                out['summary'] = summary
                return out
            if rec.get('status') == 'executing':
                return {'ok': False, 'code': 'E_BUSY', 'err': '这次动作已经在执行，等结果就好',
                        'action_id': aid, 'status': 'executing'}
            return self._public(rec, created=False, dedup=True)

    # ---------- 执行 ----------
    def reset(self, action_id, args=None, guard=None, desc=None):
        '''计划卡写入失败后，允许用户改完再点一次：保留 action_id，换新内容重跑。'''
        aid = str(action_id or '').strip()
        with self._lock:
            rec = self._items.get(aid)
            if rec is None or rec.get('status') not in ('failed', 'cancelled', 'expired'):
                return self._public(rec) if rec is not None else {'ok': False, 'code': 'E_EXPIRED',
                                                                  'err': '这条已经过期了'}
            if args is not None:
                rec['args'] = copy.deepcopy(args if isinstance(args, dict) else {})
            if guard is not None:
                rec['guard'] = copy.deepcopy(guard if isinstance(guard, dict) else {})
            if desc is not None:
                rec['desc'] = str(desc or '')
            rec['status'] = 'pending'
            rec['result'] = None
            rec['summary'] = ''
            rec['at'] = time.time()
            rec['sig'] = self._sig([rec.get('kind'), rec.get('args'), rec.get('guard')])
            rec['event'].clear()
            self._persist(rec)
            return self._public(rec)

    def apply(self, action_id, executor, yes=True):
        aid = str(action_id or '').strip()
        wait = None
        with self._lock:
            rec = self._items.get(aid)
            if rec is None:
                return {'ok': False, 'code': 'E_EXPIRED', 'err': '这条已经过期了',
                        'action_id': aid, 'status': 'expired'}
            self._expire(rec)
            status = rec.get('status')
            if status in ('done', 'failed', 'cancelled', 'expired'):
                return self._public(rec, created=False, dedup=True)
            if status == 'executing':
                wait = rec.get('event')
            else:
                if not yes:
                    return self.cancel(aid)
                rec['status'] = 'executing'
                rec['attempts'] = int(rec.get('attempts') or 0) + 1
                rec['started'] = time.time()
                rec['event'].clear()
                rec['executor'] = True
                self._persist(rec)
        if wait is not None:
            # 同一个 action 被两个窗口同时点：等第一次的结果，不重复执行。
            wait.wait(30)
            with self._lock:
                rec = self._items.get(aid)
                if rec is not None and rec.get('status') in ('done', 'failed', 'cancelled', 'expired'):
                    return self._public(rec, created=False, dedup=True)
            return {'ok': False, 'code': 'E_BUSY', 'err': '这次动作还在执行', 'status': 'executing',
                    'action_id': aid}
        try:
            result = executor(rec['kind'], copy.deepcopy(rec.get('args') or {}), rec.get('op_id') or aid)
        except Exception as ex:
            result = {'ok': False, 'err': '执行出错：%s' % ex, 'code': 'E_EXEC'}
        if not isinstance(result, dict):
            result = {'ok': bool(result), 'summary': str(result)[:160]}
        with self._lock:
            rec['result'] = copy.deepcopy(result)
            rec['summary'] = str(result.get('summary') or result.get('err') or '')
            rec['status'] = 'done' if result.get('ok') else 'failed'
            rec['finished'] = time.time()
            rec['event'].set()
            self._persist(rec)
            return self._public(rec, created=False, dedup=False)

    def execute(self, kind, args, executor, op_id='', action_id='', run_id='', step=0, desc='', guard=None):
        """直接执行一个已经由用户确认的动作（例如计划卡「写入」）。"""
        aid = str(action_id or op_id or '').strip()
        if aid:
            old = self.record(aid)
            if old and old.get('status') in ('failed', 'cancelled', 'expired'):
                self.reset(aid, args=args, guard=guard, desc=desc)
        rec = self.propose(kind, args, desc=desc, run_id=run_id, step=step,
                           action_id=action_id, op_id=op_id, guard=guard)
        if not rec.get('ok'):
            return rec
        if rec.get('status') in ('done', 'failed', 'cancelled', 'expired'):
            return rec
        return self.apply(rec['action_id'], executor, True)
