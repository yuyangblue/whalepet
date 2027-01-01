# -*- coding: utf-8 -*-
"""鲸鱼娘 · 学习平台只读查询层。

只做业务查询与数据整形（状态快照、待办/错题详情、今日提醒、筛选），
不处理鉴权、HTTP 路由、MCP JSON-RPC 或上传。StudyHub 只做薄委托，
外部仍可通过 hub.full_state() / hub.today_overview() 等旧方法访问。
"""
from __future__ import annotations

from datetime import datetime

from domain.domain_service import mistake_kind, mistake_kind_label, mistake_category, mistake_tags


def _week_of_day(week1, day_key):
    """第 1 周周一 + 某天 -> 第几周（1..30），算不出返回 None。"""
    try:
        a = datetime.strptime(str(week1 or "")[:10], "%Y-%m-%d").date()
        b = datetime.strptime(str(day_key or "")[:10], "%Y-%m-%d").date()
        n = (b - a).days // 7 + 1
        return n if 1 <= n <= 30 else None
    except Exception:
        return None


class StudyQuery:
    """只读业务查询门面；绑定 Hub 以读取 dsvc / token / port。"""

    def __init__(self, hub):
        self.hub = hub
        self.dsvc = hub.dsvc

    # ---------- 学习平台完整状态（6 大模块） ----------
    def full_state(self):
        """给独立学习平台窗口的一次性快照：在 dsvc.snapshot() 基础上补齐
        错题本、课表、目标、复盘/自述、打卡连续天数等完整数据。

        写操作仍统一走 /api/study/apply -> DomainService.apply，不另开写入口。
        """
        snap = self.dsvc.snapshot()
        _list = self.dsvc._list
        tk = snap.get('now', {}).get('date') or ''
        data_obj = self.dsvc._data_obj()
        week1 = str(data_obj.get('week1') or '')
        term = str(data_obj.get('whuTerm') or '')

        # 打卡连续天数：每个打卡任务最近连续打了几天
        def streak(days):
            if not isinstance(days, dict):
                return 0
            from datetime import date, timedelta
            try:
                d = date.fromisoformat(tk)
            except Exception:
                return 0
            n = 0
            while days.get(d.isoformat()):
                n += 1
                d -= timedelta(days=1)
            return n

        ck_tasks = []
        for t in _list('checkin_tasks'):
            days = t.get('days') if isinstance(t.get('days'), dict) else {}
            ck_tasks.append({
                'id': t.get('id'), 'name': t.get('name') or '',
                'since': t.get('since') or '', 'days': days,
                'detail': str(t.get('detail') or ''),
                'remindAt': str(t.get('remindAt') or ''),
                'notes': t.get('notes') if isinstance(t.get('notes'), dict) else {},
                'plan': [dict(p) for p in (t.get('plan') or []) if isinstance(p, dict)],
                'planDays': t.get('planDays') if isinstance(t.get('planDays'), dict) else {},
                'done': bool(days.get(tk)), 'streak': streak(days),
                'total': sum(1 for v in days.values() if v),
            })
        ck_tasks.sort(key=lambda x: (1 if x['done'] else 0, -x['streak']))

        mistakes = []
        for m in _list('mistakes'):
            kind = mistake_kind(m.get('kind'))
            mistakes.append({
                'id': m.get('id'), 'subject': m.get('subject') or '未分类',
                'kind': kind, 'kindLabel': mistake_kind_label(kind),
                'category': mistake_category(m.get('category')) or '未分类',
                'tags': mistake_tags(m.get('tags')),
                'text': m.get('text') or '', 'why': m.get('why') or '',
                'stage': int(m.get('stage') or 0), 'hits': int(m.get('hits') or 0),
                'next': m.get('next') or '', 'archived': bool(m.get('archived')),
                'due': bool(m.get('next') and str(m.get('next')) <= tk and not m.get('archived')),
                'at': m.get('at') or '', 'lastAt': m.get('lastAt') or '',
                'updatedAt': m.get('updatedAt') or '',
            })
        mistakes.sort(key=lambda x: (x['archived'], x['next'] or '9999'))

        courses = [dict(c) for c in _list('courses')]
        courses.sort(key=lambda c: (int(c.get('day') or 0), str(c.get('start') or '')))

        goals = []
        for g in _list('goals'):
            steps = [dict(s) for s in (g.get('steps') or []) if isinstance(s, dict)]
            goals.append({
                'id': g.get('id'), 'title': g.get('title') or '',
                'why': g.get('why') or '', 'status': g.get('status') or 'active',
                'steps': steps,
                'doneSteps': sum(1 for s in steps if s.get('done')),
                'totalSteps': len(steps),
            })

        daylog_map = self.dsvc._map('daylog')

        snap.update({
            'checkinTasks': ck_tasks,
            'mistakes': mistakes,
            'courses': courses,
            'goals': goals,
            'daylog': daylog_map,
            'week1': week1,
            'currentWeek': _week_of_day(week1, tk),
            'term': term,
            'token': self.hub.token,
            'apiBase': 'http://127.0.0.1:%d' % getattr(self.hub, 'port', 18761),
        })
        return {'ok': True, 'state': snap}

    def _filter_mistakes(self, items, args):
        """按 kind/subject/category/tag/q/due 过滤错题与疑惑（MCP 与 REST 共用）。"""
        out = list(items or [])
        args = args if isinstance(args, dict) else {}
        kind_raw = str(args.get('kind') or args.get('type') or '').strip()
        if kind_raw and kind_raw.lower() not in ('all', '全部'):
            k = mistake_kind(kind_raw)
            out = [x for x in out if mistake_kind(x.get('kind')) == k]
        subject = str(args.get('subject') or '').strip()
        if subject:
            out = [x for x in out if subject in str(x.get('subject') or '')]
        category = str(args.get('category') or args.get('mistake_category') or '').strip()
        if category and category.lower() not in ('all', '全部'):
            out = [x for x in out if (x.get('category') or '未分类') == category]
        tag = str(args.get('tag') or '').strip().lstrip('#')
        if tag and tag.lower() not in ('all', '全部'):
            out = [x for x in out if tag in (x.get('tags') or [])]
        q = str(args.get('q') or args.get('keyword') or '').strip().lower()
        if q:
            out = [x for x in out if q in ' '.join([
                str(x.get('text') or ''), str(x.get('why') or ''),
                str(x.get('subject') or ''), str(x.get('category') or ''),
                ' '.join(str(t) for t in (x.get('tags') or []))]).lower()]
        due = args.get('due')
        if due is True or str(due or '').strip().lower() in ('1', 'true', 'yes', 'on'):
            out = [x for x in out if x.get('due')]
        return out

    def mistake_detail(self, mid):
        """一条错题/疑惑的完整详情（含分类、标签、复习进度与时间）。"""
        mid = str(mid or '').strip()
        if not mid:
            return {"ok": False, "code": "E_VALIDATION", "err": "缺少 id"}
        st = self.full_state().get("state") or {}
        item = next((m for m in st.get("mistakes") or [] if str(m.get("id") or "") == mid), None)
        if item is None:
            return {"ok": False, "code": "E_NOTFOUND", "err": "没找到这条错题/疑惑"}
        return {"ok": True, "item": item}

    def todo_detail(self, query):
        """一条待办的完整详情：包含全部子项/进展、今天/逾期与时间。"""
        query = query if isinstance(query, dict) else {}
        ident = str(query.get("id") or query.get("todo_id") or "").strip()
        kw = str(query.get("keyword") or query.get("text") or "").strip()
        snap = self.dsvc.snapshot()
        rows = snap.get("todos") or []
        hit = None
        if ident:
            hit = next((t for t in rows if str(t.get("id") or "") == ident), None)
        elif kw:
            exact = [t for t in rows if str(t.get("text") or "") == kw]
            part = [t for t in rows if kw in str(t.get("text") or "")]
            if len(exact) == 1:
                hit = exact[0]
            elif len(exact) > 1 or len(part) > 1:
                return {"ok": False, "code": "E_CONFLICT",
                        "err": "有好几条待办都像「%s」，先给 id" % kw[:20]}
            elif len(part) == 1:
                hit = part[0]
        if hit is None:
            return {"ok": False, "code": "E_NOTFOUND", "err": "没找到这条待办"}
        item = dict(hit)
        raw = next((t for t in self.dsvc._list("todos")
                    if str(t.get("id") or "") == str(hit.get("id") or "")), None) or {}
        entries = raw.get("entries") if isinstance(raw.get("entries"), list) else []
        item["entries"] = [{
            "id": e.get("id"), "text": e.get("text") or "", "done": bool(e.get("done")),
            "at": e.get("at") or "", "createdAt": e.get("createdAt") or 0,
            "doneAt": e.get("doneAt") or 0,
        } for e in entries if isinstance(e, dict)]
        item["entryTotal"] = len(item["entries"])
        item["entryDone"] = sum(1 for e in item["entries"] if e["done"])
        item["today"] = str(item.get("id") or "") in set(snap.get("today") or [])
        item["overdue"] = str(item.get("id") or "") in set(snap.get("overdue") or [])
        item["doneAt"] = raw.get("doneAt") or 0
        item["focusAt"] = raw.get("focusAt") or 0
        return {"ok": True, "item": item}

    def today_overview(self):
        """今日提醒汇总：轻量只读查询（供外部 AI、界面与内部提醒共用）。"""
        snap = self.dsvc.snapshot()
        st = self.full_state().get("state") or {}
        tk = str((snap.get("now") or {}).get("date") or "")
        hm = str((snap.get("now") or {}).get("hm") or "")
        today_ids = set(snap.get("today") or [])
        overdue_ids = set(snap.get("overdue") or [])
        todos_due = []
        for t in snap.get("todos") or []:
            if t.get("done"):
                continue
            tid = str(t.get("id") or "")
            if tid not in today_ids and tid not in overdue_ids:
                continue
            todos_due.append({
                "id": t.get("id"), "text": t.get("text") or "",
                "date": t.get("date") or "", "at": t.get("at") or "",
                "when": t.get("when") or "", "overdue": tid in overdue_ids,
                "entryTotal": int(t.get("entryTotal") or 0),
                "entryDone": int(t.get("entryDone") or 0),
            })
        todos_due.sort(key=lambda x: (0 if x["overdue"] else 1,
                                      x["at"] or x["date"] or "9999", str(x.get("id") or "")))
        cks = st.get("checkinTasks") or []
        ck_pending = [{
            "id": c.get("id"), "name": c.get("name") or "",
            "streak": int(c.get("streak") or 0), "total": int(c.get("total") or 0),
        } for c in cks if not c.get("done")]
        ck_done = len(cks) - len(ck_pending)
        mistakes_due = []
        for m in st.get("mistakes") or []:
            if not m.get("due") or m.get("archived"):
                continue
            mistakes_due.append({
                "id": m.get("id"), "text": m.get("text") or "",
                "kind": m.get("kind") or "mistake",
                "kindLabel": m.get("kindLabel") or mistake_kind_label(m.get("kind")),
                "subject": m.get("subject") or "未分类",
                "category": m.get("category") or "未分类",
                "tags": m.get("tags") or [], "why": m.get("why") or "",
                "next": m.get("next") or "",
            })
        rp = (snap.get("reviewPlans") or {}).get("items") or []
        reviews_due = []
        for r in rp:
            if r.get("done") or not r.get("date") or str(r.get("date")) > tk:
                continue
            stages = r.get("stages") if isinstance(r.get("stages"), list) else []
            reviews_due.append({
                "id": r.get("id"), "subject": r.get("subject") or "",
                "chapter": r.get("chapter") or "",
                "text": " · ".join([x for x in (r.get("subject"), r.get("chapter")) if x]) or "学习计划",
                "date": r.get("date") or "", "at": r.get("at") or "",
                "overdue": bool(str(r.get("date") or "") < tk),
                "note": r.get("note") or "",
                "stageDone": sum(1 for x in stages if x.get("done")),
                "stageTotal": len(stages),
            })
        reviews_due.sort(key=lambda x: (0 if x["overdue"] else 1, x["date"], x["at"] or "99:99"))
        dues_soon = sorted([d for d in (snap.get("dues") or [])
                            if 0 <= int(d.get("diff") or 0) <= 7],
                           key=lambda x: (int(x.get("diff") or 0), str(x.get("date") or "")))
        dues_overdue = [d for d in (snap.get("dues") or []) if int(d.get("diff") or 0) < 0]
        courses = snap.get("coursesToday") or []
        focus = snap.get("focus")
        reminders = []
        for x in todos_due:
            reminders.append({"type": "todo", "overdue": x["overdue"],
                              **{k: x[k] for k in ("id", "text", "date", "at", "when")}})
        for x in reviews_due:
            reminders.append({"type": "review", "overdue": x["overdue"],
                              **{k: x[k] for k in ("id", "text", "subject", "chapter", "date", "at")},
                              "stageDone": x["stageDone"], "stageTotal": x["stageTotal"]})
        for c in ck_pending:
            reminders.append({"type": "checkin", **c})
        for m in mistakes_due:
            reminders.append({"type": "mistake",
                              **{k: m[k] for k in ("id", "text", "kind", "kindLabel",
                                                   "subject", "category", "tags")}})
        for d in dues_soon:
            reminders.append({"type": "due", "id": d.get("id"), "text": d.get("name") or "",
                              "date": d.get("date") or "", "daysLeft": int(d.get("diff") or 0)})
        for c in courses:
            reminders.append({"type": "course", "text": c.get("name") or "",
                              "start": c.get("start") or "", "end": c.get("end") or ""})
        if focus:
            reminders.append({"type": "focus", "id": focus.get("id") or "",
                              "text": focus.get("todo") or "自由专注",
                              "kind": focus.get("kind") or "",
                              "at": focus.get("at") or 0})
        summary = {
            "todoDue": len(todos_due),
            "todoOverdue": sum(1 for x in todos_due if x["overdue"]),
            "reviewDue": len(reviews_due),
            "reviewOverdue": sum(1 for x in reviews_due if x["overdue"]),
            "checkinPending": len(ck_pending),
            "checkinDone": ck_done,
            "checkinTotal": len(cks),
            "mistakeDue": len(mistakes_due),
            "dueSoon": len(dues_soon),
            "dueOverdue": len(dues_overdue),
            "coursesToday": len(courses),
            "focusRunning": bool(focus),
        }
        return {"ok": True, "date": tk, "hm": hm, "summary": summary,
                "reminders": reminders,
                "todos": todos_due,
                "reviews": reviews_due,
                "checkins": {"pending": ck_pending, "done": ck_done, "total": len(cks)},
                "mistakes": mistakes_due,
                "dues": dues_soon, "duesOverdue": dues_overdue,
                "courses": courses,
                "focus": focus}

    def _full_snapshot(self):
        """snapshot 补齐打卡/错题与疑惑/课表/目标/日志等完整数据（MCP/REST 共用）。"""
        snap = dict(self.dsvc.snapshot())
        try:
            full = self.full_state().get('state') or {}
        except Exception:
            full = {}
        for k in ('checkinTasks', 'mistakes', 'courses', 'goals', 'daylog',
                  'dues', 'token', 'apiBase'):
            if k in full:
                snap[k] = full[k]
        return snap

    # ---------- 常用只读列表（供 REST / MCP 共用） ----------
    def review_plans(self):
        rp = self.dsvc.review_plans()
        return {"ok": True, **rp}

    def todo_list(self):
        snap = self.dsvc.snapshot()
        return {"ok": True, "items": snap.get("todos") or [],
                "today": snap.get("today") or [],
                "overdue": snap.get("overdue") or []}

    def checkin_list(self):
        st = self.full_state().get("state") or {}
        return {"ok": True, "items": st.get("checkinTasks") or []}

    def mistake_list(self, args=None):
        st = self.full_state().get("state") or {}
        all_items = st.get("mistakes") or []
        items = self._filter_mistakes(all_items, args or {})
        return {"ok": True, "items": items,
                "counts": {"total": len(all_items),
                           "mistake": sum(1 for x in all_items if x.get("kind") != "doubt"),
                           "doubt": sum(1 for x in all_items if x.get("kind") == "doubt"),
                           "archived": sum(1 for x in all_items if x.get("archived"))}}

    def course_list(self):
        st = self.full_state().get("state") or {}
        return {"ok": True, "items": st.get("courses") or []}

    def goal_list(self):
        st = self.full_state().get("state") or {}
        return {"ok": True, "items": st.get("goals") or []}

    def daylog_list(self):
        st = self.full_state().get("state") or {}
        return {"ok": True, "items": st.get("daylog") or {}}

    def focus_status(self):
        snap = self.dsvc.snapshot()
        return {"ok": True, "focus": snap.get("focus"), "ended": snap.get("ended"),
                "focusToday": snap.get("focusToday") or {},
                "focusRounds": snap.get("focusRounds") or []}

    def checkin_detail(self, cid):
        cid = str(cid or "").strip()
        st = self.full_state().get("state") or {}
        item = next((c for c in (st.get("checkinTasks") or [])
                     if str(c.get("id") or "") == cid), None)
        if item is None:
            return {"ok": False, "code": "E_NOTFOUND", "err": "没找到这个打卡任务"}
        return {"ok": True, "item": item}

    def daylog_entry(self, day):
        logs = self.dsvc._map("daylog")
        day = str(day or "").strip()
        if day:
            return {"ok": True, "day": day, "entry": logs.get(day)}
        return {"ok": True, "items": logs}

    def due_list(self):
        snap = self._full_snapshot()
        return {"ok": True, "items": snap.get("dues") or []}
