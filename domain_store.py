# -*- coding: utf-8 -*-
"""鲸鱼娘 · 分域 SQLite 存储（v174）

聊天仍留在 `chat.db`。这里只接有明确域边界的状态：记忆、目标、待办、
倒数日、专注、定时、课表、打卡、错题、信箱、完成日，以及 ActionCenter
的动作回执。每个域独立记账，迁移时逐域核对数量，不把整份 data.json
塞进一个黑盒字段。

设计取舍：
- `data.json` 继续作为前端兼容出口；启动时先把老档逐域搬进 `domain.db`，
  再把库里的域覆盖回内存，之后 `save_data` 同步回库。
- 首次迁移前备份 data.json 和已有 domain.db；每个域一个事务，失败回滚。
- 重复启动不重复导入；域摘要没变就只核对数量。用户后来在前端改过的域，
  由 `save_data` 显式同步，不会被旧 data.json 反灌。
- 动作回执单独存 `action_receipts`，重启后未完成的 pending 还在，执行中
  被中断的标成 failed，让用户重新确认，不假装成功。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import threading
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS domain_records (
  domain     TEXT NOT NULL,
  record_id  TEXT NOT NULL,
  ord        INTEGER NOT NULL DEFAULT 0,
  payload    TEXT NOT NULL,
  updated_at REAL NOT NULL,
  PRIMARY KEY (domain, record_id)
);
CREATE INDEX IF NOT EXISTS idx_domain_ord ON domain_records(domain, ord);
CREATE TABLE IF NOT EXISTS domain_meta (
  domain       TEXT PRIMARY KEY,
  version      INTEGER NOT NULL DEFAULT 1,
  source       TEXT NOT NULL DEFAULT '',
  record_count INTEGER NOT NULL DEFAULT 0,
  digest       TEXT NOT NULL DEFAULT '',
  imported_at  REAL NOT NULL DEFAULT 0,
  updated_at   REAL NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS domain_revisions (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  domain       TEXT NOT NULL,
  action       TEXT NOT NULL,
  at           REAL NOT NULL,
  source       TEXT NOT NULL DEFAULT '',
  record_count INTEGER NOT NULL DEFAULT 0,
  digest       TEXT NOT NULL DEFAULT '',
  note         TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS action_receipts (
  action_id  TEXT PRIMARY KEY,
  payload    TEXT NOT NULL,
  updated_at REAL NOT NULL
);
"""

# 字段级索引表：保留 domain_records 的完整 JSON，同时把常查字段单列出来。
# 表名和列名都写死，查询接口只接受这里的白名单，不拼用户传入的 SQL 标识符。
TYPED_SCHEMA = """
CREATE TABLE IF NOT EXISTS todo_rows (
  id TEXT PRIMARY KEY, text TEXT, date TEXT, at TEXT, done INTEGER, done_at INTEGER, extra TEXT
);
CREATE INDEX IF NOT EXISTS idx_todo_date ON todo_rows(date, done);
CREATE INDEX IF NOT EXISTS idx_todo_done ON todo_rows(done, date);
CREATE TABLE IF NOT EXISTS due_rows (
  id TEXT PRIMARY KEY, name TEXT, date TEXT, extra TEXT
);
CREATE INDEX IF NOT EXISTS idx_due_date ON due_rows(date);
CREATE TABLE IF NOT EXISTS focus_rows (
  id TEXT PRIMARY KEY, day TEXT, minutes INTEGER, at INTEGER, extra TEXT
);
CREATE INDEX IF NOT EXISTS idx_focus_day ON focus_rows(day);
CREATE TABLE IF NOT EXISTS course_rows (
  id TEXT PRIMARY KEY, name TEXT, day INTEGER, start TEXT, end TEXT,
  weeks TEXT, place TEXT, teacher TEXT, extra TEXT
);
CREATE INDEX IF NOT EXISTS idx_course_day ON course_rows(day, start);
CREATE INDEX IF NOT EXISTS idx_course_name ON course_rows(name);
CREATE TABLE IF NOT EXISTS checkin_rows (
  day TEXT PRIMARY KEY, done INTEGER
);
CREATE TABLE IF NOT EXISTS checkin_task_rows (
  id TEXT PRIMARY KEY, name TEXT, since TEXT, days TEXT, extra TEXT
);
CREATE INDEX IF NOT EXISTS idx_checkin_task_name ON checkin_task_rows(name);
CREATE TABLE IF NOT EXISTS mistake_rows (
  id TEXT PRIMARY KEY, subject TEXT, text TEXT, next_due TEXT,
  level INTEGER, archived INTEGER, extra TEXT
);
CREATE INDEX IF NOT EXISTS idx_mistake_subject ON mistake_rows(subject, next_due);
CREATE INDEX IF NOT EXISTS idx_mistake_due ON mistake_rows(next_due, archived);
CREATE TABLE IF NOT EXISTS schedule_rows (
  id TEXT PRIMARY KEY, title TEXT, kind TEXT, time TEXT, enabled INTEGER, extra TEXT
);
CREATE INDEX IF NOT EXISTS idx_schedule_kind ON schedule_rows(kind, enabled);
CREATE TABLE IF NOT EXISTS goal_rows (
  id TEXT PRIMARY KEY, title TEXT, status TEXT, steps TEXT, extra TEXT
);
CREATE TABLE IF NOT EXISTS inbox_rows (
  id TEXT PRIMARY KEY, text TEXT, at TEXT, ack INTEGER, extra TEXT
);
CREATE INDEX IF NOT EXISTS idx_inbox_ack ON inbox_rows(ack, at);
CREATE TABLE IF NOT EXISTS memory_rows (
  id TEXT PRIMARY KEY, text TEXT, source TEXT, weight INTEGER,
  expires_at TEXT, extra TEXT
);
CREATE INDEX IF NOT EXISTS idx_memory_source ON memory_rows(source);
CREATE INDEX IF NOT EXISTS idx_memory_expires ON memory_rows(expires_at);
CREATE TABLE IF NOT EXISTS done_day_rows (
  day TEXT PRIMARY KEY, n INTEGER
);
"""

# domain -> (table, columns)
TYPED = {
    "todos": ("todo_rows", ("id", "text", "date", "at", "done", "done_at", "extra")),
    "dues": ("due_rows", ("id", "name", "date", "extra")),
    "focus": ("focus_rows", ("id", "day", "minutes", "at", "extra")),
    "courses": ("course_rows", ("id", "name", "day", "start", "end", "weeks", "place", "teacher", "extra")),
    "checkins": ("checkin_rows", ("day", "done")),
    "checkin_tasks": ("checkin_task_rows", ("id", "name", "since", "days", "extra")),
    "mistakes": ("mistake_rows", ("id", "subject", "text", "next_due", "level", "archived", "extra")),
    "schedules": ("schedule_rows", ("id", "title", "kind", "time", "enabled", "extra")),
    "goals": ("goal_rows", ("id", "title", "status", "steps", "extra")),
    "inbox": ("inbox_rows", ("id", "text", "at", "ack", "extra")),
    "memory": ("memory_rows", ("id", "text", "source", "weight", "expires_at", "extra")),
    "done_days": ("done_day_rows", ("day", "n")),
}

MISSING = object()


class DomainSpec:
    __slots__ = ("name", "path", "kind", "id_key")

    def __init__(self, name, path, kind, id_key=None):
        self.name = name
        self.path = tuple(path)
        self.kind = kind          # list / map / blob
        self.id_key = id_key

    def get(self, data):
        cur = data
        for key in self.path:
            if not isinstance(cur, dict) or key not in cur:
                return MISSING
            cur = cur[key]
        return cur


DOMAINS = (
    DomainSpec("memory", ("mem", "items"), "list", "id"),
    DomainSpec("memory_core", ("mem", "core"), "blob"),
    DomainSpec("memory_file", ("memFile",), "blob"),
    DomainSpec("goals", ("goals",), "list", "id"),
    DomainSpec("todos", ("todos",), "list", "id"),
    DomainSpec("dues", ("dues",), "list", "id"),
    DomainSpec("focus", ("focus",), "list"),
    # v197：正在走/刚结束待决定的那一轮，业务层独占写，界面只照着显示。
    # 空 map = 没有活跃轮次；轮次结束后记录仍落 focus 域，统计口径不变。
    DomainSpec("focus_live", ("focusLive",), "map"),
    DomainSpec("schedules", ("sched",), "list", "id"),
    DomainSpec("courses", ("courses",), "list", "id"),
    DomainSpec("checkins", ("checkins",), "map"),
    DomainSpec("checkin_tasks", ("ckTasks",), "list", "id"),
    DomainSpec("mistakes", ("mistakes",), "list", "id"),
    DomainSpec("inbox", ("inbox",), "list", "id"),
    DomainSpec("done_days", ("doneDays",), "map"),
    # v211 / 总表第 14 节：按天一条的学习自述（学/玩分钟、主题、一句话），
    # key=YYYY-MM-DD；与 focus 计时器分开存，不合并口径。
    DomainSpec("daylog", ("daylog",), "map"),
    # 总表 §15：有起止日期的小计划与每日进度。计划和当天安排/总结分两个列表域，
    # 业务层按 sid+day upsert，前端只读取快照，不直接写。
    DomainSpec("sprints", ("sprints",), "list", "id"),
    DomainSpec("sprint_logs", ("sprintLogs",), "list", "id"),
    # v192：性格四件套以前只在 data.json 里，谁后写谁赢；现在当正式域，
    # 由 `domain_service.persona_set` 在事务里改，独立窗和桌宠不会再互相盖掉。
    DomainSpec("persona", ("persona",), "blob"),
    # v242：人格日记独立存 diary 域（key=YYYY-MM-DD），不再混进长期记忆/memory.md。
    # 这样「它记得的事」只放长期事实，睡前日记不会被当成 episode 召回。
    DomainSpec("diary", ("diary",), "map"),
    # v246：学习平台 · 复习计划（手动排期日历 + AI 批量排期），与桌宠/外部 AI 共用同一份数据。
    DomainSpec("review_plans", ("reviewPlans",), "list", "id"),
)
SPECS = {s.name: s for s in DOMAINS}


def _canon(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _digest(value):
    return hashlib.sha256(_canon(value).encode("utf-8")).hexdigest()


def _set_path(data, path, value):
    cur = data
    for key in path[:-1]:
        nxt = cur.get(key)
        if not isinstance(nxt, dict):
            nxt = {}
            cur[key] = nxt
        cur = nxt
    cur[path[-1]] = value


def _record_id(spec, item, ordinal):
    if spec.kind == "blob":
        return "self"
    if spec.kind == "map":
        return str(item[0])
    key = None
    if isinstance(item, dict) and spec.id_key:
        key = item.get(spec.id_key)
    if key is None or str(key).strip() == "":
        key = "h" + hashlib.sha1(_canon(item).encode("utf-8")).hexdigest()[:16]
    return str(key)


class DomainStore:
    """一个存档一个 domain.db；读写都用短连接，方便测试和恢复。"""

    def __init__(self, path, data_path=None):
        self.path = Path(path)
        self.data_path = Path(data_path) if data_path else None
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._ensure()

    # ---------- 基础设施 ----------
    def _conn(self):
        db = sqlite3.connect(str(self.path), timeout=8, check_same_thread=False)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=NORMAL")
        except Exception:
            pass
        return db

    def _ensure(self):
        with self._lock:
            db = self._conn()
            try:
                db.executescript(SCHEMA)
                db.executescript(TYPED_SCHEMA)
                db.commit()
            finally:
                db.close()
            self._backfill_typed()

    def close(self):
        # 短连接实现，没有常驻句柄；保留方法给调用方统一收尾。
        return None

    def backup(self, backup_dir=None, tag="pre-v174"):
        """迁移前备份 data.json 和现有 domain.db，返回备份路径。"""
        backup_dir = Path(backup_dir) if backup_dir else self.path.parent / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        base = "%s-%s" % (tag, stamp)
        out = {}
        if self.data_path and self.data_path.exists():
            dst = backup_dir / (base + "-data.json")
            shutil.copy2(self.data_path, dst)
            out["data"] = str(dst)
        if self.path.exists() and self.path.stat().st_size > 0:
            dst = backup_dir / (base + "-domain.db")
            shutil.copy2(self.path, dst)
            out["db"] = str(dst)
        return out

    # ---------- 内部：域写入 ----------
    def _expected_count(self, spec, value):
        if value is MISSING or value is None:
            return 0
        if spec.kind == "list":
            return len(value) if isinstance(value, list) else 0
        if spec.kind == "map":
            return len(value) if isinstance(value, dict) else 0
        return 1

    def _rows_for(self, spec, value):
        rows = []
        if spec.kind == "blob":
            rows.append(("self", 0, _canon({"v": value})))
            return rows
        if spec.kind == "list":
            if not isinstance(value, list):
                return rows
            for i, item in enumerate(value):
                rows.append((_record_id(spec, item, i), i, _canon(item)))
            return rows
        if spec.kind == "map":
            if not isinstance(value, dict):
                return rows
            for i, (key, item) in enumerate(value.items()):
                rows.append((str(key), i, _canon(item)))
        return rows

    # ---------- 字段级表 ----------
    def _typed_rows(self, spec, value):
        """把域值拆成字段级行；完整原文仍放进 extra，字段只做索引。"""
        if spec.name not in TYPED or value is MISSING:
            return []
        table, cols = TYPED[spec.name]
        rows = []
        if spec.kind == "map":
            if not isinstance(value, dict):
                return rows
            if spec.name == "checkins":
                rows = [(str(k), 1 if v else 0) for k, v in value.items()]
            elif spec.name == "done_days":
                rows = [(str(k), int(v or 0)) for k, v in value.items()]
            return rows
        if spec.kind != "list" or not isinstance(value, list):
            return rows
        for item in value:
            if not isinstance(item, dict):
                item = {"value": item}
            rid = _record_id(spec, item, len(rows))
            extra = _canon(item)
            if spec.name == "todos":
                rows.append((rid, str(item.get("text") or ""), str(item.get("date") or ""),
                             str(item.get("at") or ""), 1 if item.get("done") else 0,
                             int(item.get("doneAt") or 0), extra))
            elif spec.name == "dues":
                rows.append((rid, str(item.get("name") or item.get("text") or ""),
                             str(item.get("date") or ""), extra))
            elif spec.name == "focus":
                rows.append((rid, str(item.get("d") or item.get("day") or ""),
                             int(item.get("min") or item.get("minutes") or 0),
                             int(item.get("at") or 0), extra))
            elif spec.name == "courses":
                rows.append((rid, str(item.get("name") or ""), int(item.get("day") or 0),
                             str(item.get("start") or ""), str(item.get("end") or ""),
                             _canon(item.get("weeks")), str(item.get("place") or ""),
                             str(item.get("teacher") or ""), extra))
            elif spec.name == "checkin_tasks":
                rows.append((rid, str(item.get("name") or ""), str(item.get("since") or ""),
                             _canon(item.get("days") or {}), extra))
            elif spec.name == "mistakes":
                rows.append((rid, str(item.get("subject") or item.get("course") or ""),
                             str(item.get("text") or item.get("q") or ""),
                             str(item.get("next") or item.get("nextDue") or item.get("due") or ""),
                             int(item.get("level") or item.get("lv") or 0),
                             1 if (item.get("archived") or item.get("done")) else 0, extra))
            elif spec.name == "schedules":
                rows.append((rid, str(item.get("title") or ""), str(item.get("kind") or ""),
                             str(item.get("time") or ""),
                             1 if item.get("enabled", True) else 0, extra))
            elif spec.name == "goals":
                rows.append((rid, str(item.get("title") or ""),
                             str(item.get("status") or "active"),
                             _canon(item.get("steps") or []), extra))
            elif spec.name == "inbox":
                rows.append((rid, str(item.get("text") or ""), str(item.get("at") or ""),
                             1 if (item.get("ack") or item.get("read") or item.get("done")) else 0,
                             extra))
            elif spec.name == "memory":
                rows.append((rid, str(item.get("text") or ""), str(item.get("source") or ""),
                             int(item.get("weight") or 0), str(item.get("expiresAt") or ""), extra))
        return rows

    def _replace_typed(self, db, spec, value):
        if spec.name not in TYPED:
            return 0
        table, cols = TYPED[spec.name]
        rows = self._typed_rows(spec, value)
        db.execute("DELETE FROM %s" % table)
        if rows:
            marks = ",".join("?" for _ in cols)
            db.executemany("INSERT INTO %s(%s) VALUES(%s)" % (table, ",".join(cols), marks), rows)
        got = db.execute("SELECT COUNT(*) AS n FROM %s" % table).fetchone()["n"]
        expected = self._expected_count(spec, value)
        if int(got) != int(expected):
            raise RuntimeError("字段表 %s 数量不符：写入 %d，应有 %d" % (table, got, expected))
        return int(got)

    def _backfill_typed(self):
        """旧版只有 domain_records 时，把字段表补齐；已有且数量对得上就跳过。"""
        db = self._conn()
        try:
            metas = {r["domain"] for r in db.execute("SELECT domain FROM domain_meta").fetchall()}
            for name, (table, _cols) in TYPED.items():
                if name not in metas:
                    continue
                spec = SPECS[name]
                want = db.execute("SELECT COUNT(*) AS n FROM %s" % table).fetchone()["n"]
                meta = self._meta(db, name)
                if meta and int(want) == int(meta["record_count"]):
                    continue
                rows = db.execute(
                    "SELECT record_id,payload FROM domain_records WHERE domain=? ORDER BY ord,record_id",
                    (name,),
                ).fetchall()
                values = []
                for row in rows:
                    try:
                        values.append(json.loads(row["payload"]))
                    except Exception:
                        continue
                if spec.kind == "list":
                    value = values
                elif spec.kind == "map":
                    value = {row["record_id"]: item for row, item in zip(rows, values)}
                else:
                    continue
                db.execute("BEGIN IMMEDIATE")
                try:
                    self._replace_typed(db, spec, value)
                    db.commit()
                except Exception:
                    db.rollback()
                    raise
        finally:
            db.close()

    def _replace_domain(self, spec, value, source, action, note="", bump=False):
        """整域替换，一个事务。bump=True 时域版本 +1（业务写入用）。"""
        rows = self._rows_for(spec, value)
        expected = self._expected_count(spec, value)
        digest = _digest(value)
        now = time.time()
        db = self._conn()
        try:
            db.execute("BEGIN IMMEDIATE")
            cur = db.execute("SELECT version FROM domain_meta WHERE domain=?", (spec.name,)).fetchone()
            version = (int(cur["version"]) + 1) if (cur and bump) else int(cur["version"] if cur else 1)
            db.execute("DELETE FROM domain_records WHERE domain=?", (spec.name,))
            db.executemany(
                "INSERT INTO domain_records(domain,record_id,ord,payload,updated_at) VALUES(?,?,?,?,?)",
                [(spec.name, rid, ord_, payload, now) for rid, ord_, payload in rows],
            )
            got = db.execute("SELECT COUNT(*) AS n FROM domain_records WHERE domain=?", (spec.name,)).fetchone()["n"]
            if int(got) != int(expected):
                raise RuntimeError("域 %s 数量不符：写入 %d，应有 %d" % (spec.name, got, expected))
            self._replace_typed(db, spec, value)
            db.execute(
                "INSERT INTO domain_meta(domain,version,source,record_count,digest,imported_at,updated_at) "
                "VALUES(?,?,?,?,?,?,?) ON CONFLICT(domain) DO UPDATE SET "
                "version=excluded.version,source=excluded.source,record_count=excluded.record_count,"
                "digest=excluded.digest,updated_at=excluded.updated_at",
                (spec.name, version, str(source or ""), expected, digest, now, now),
            )
            db.execute(
                "INSERT INTO domain_revisions(domain,action,at,source,record_count,digest,note) VALUES(?,?,?,?,?,?,?)",
                (spec.name, str(action or "sync"), now, str(source or ""), expected, digest, str(note or "")),
            )
            db.commit()
            return {"ok": True, "domain": spec.name, "count": expected, "digest": digest,
                    "action": action, "version": version}
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def _meta(self, db, name):
        row = db.execute("SELECT * FROM domain_meta WHERE domain=?", (name,)).fetchone()
        return dict(row) if row else None

    def _verify_domain(self, db, spec, expected_digest=None):
        meta = self._meta(db, spec.name)
        if not meta:
            return {"ok": False, "domain": spec.name, "err": "没有迁移记录"}
        got = db.execute("SELECT COUNT(*) AS n FROM domain_records WHERE domain=?", (spec.name,)).fetchone()["n"]
        if int(got) != int(meta["record_count"]):
            return {"ok": False, "domain": spec.name, "err": "数量不符：库 %d，记录 %d" % (got, meta["record_count"])}
        if expected_digest is not None and meta["digest"] != expected_digest:
            return {"ok": False, "domain": spec.name, "err": "摘要不符"}
        return {"ok": True, "domain": spec.name, "count": int(got), "digest": meta["digest"]}

    # ---------- 迁移 / 加载 / 同步 ----------
    def migrate(self, data, backup_dir=None, source="data.json"):
        """把老档逐域搬进库；已有迁移记录的域只核对，不覆盖。"""
        if not isinstance(data, dict):
            return {"ok": False, "err": "data 不是对象"}
        db0 = self._conn()
        try:
            have = {r["domain"] for r in db0.execute("SELECT domain FROM domain_meta").fetchall()}
        finally:
            db0.close()
        # 只有还有域没迁过时才留迁移前备份；正常启动不再反复复制大文件。
        backup = self.backup(backup_dir, "pre-v174") if (backup_dir and any(s.name not in have for s in DOMAINS)) else {}
        results = []
        ok_all = True
        for spec in DOMAINS:
            value = spec.get(data)
            if value is MISSING:
                results.append({"ok": True, "domain": spec.name, "skipped": True, "count": 0})
                continue
            digest = _digest(value)
            db = self._conn()
            try:
                meta = self._meta(db, spec.name)
                if meta:
                    chk = self._verify_domain(db, spec, None)
                    # 老档和迁移时不一样：不反灌，库里的版本优先。
                    chk["stale_source"] = bool(meta.get("digest") != digest)
                    chk["skipped"] = True
                    results.append(chk)
                    ok_all = ok_all and bool(chk.get("ok"))
                    continue
            finally:
                db.close()
            try:
                res = self._replace_domain(spec, value, source, "migrate", "首次迁移")
                results.append(res)
            except Exception as ex:
                ok_all = False
                results.append({"ok": False, "domain": spec.name, "err": str(ex)})
        return {"ok": ok_all, "backup": backup, "domains": results}

    def load_into(self, data):
        """把库里的域覆盖回 data；没有迁移记录的域不动。"""
        if not isinstance(data, dict):
            return {"ok": False, "err": "data 不是对象"}
        loaded = []
        db = self._conn()
        try:
            metas = {r["domain"]: dict(r) for r in db.execute("SELECT * FROM domain_meta").fetchall()}
            for spec in DOMAINS:
                meta = metas.get(spec.name)
                if not meta:
                    continue
                rows = db.execute(
                    "SELECT record_id,ord,payload FROM domain_records WHERE domain=? ORDER BY ord,record_id",
                    (spec.name,),
                ).fetchall()
                values = []
                for row in rows:
                    try:
                        values.append(json.loads(row["payload"]))
                    except Exception:
                        continue
                if spec.kind == "blob":
                    value = values[0].get("v") if values and isinstance(values[0], dict) else None
                elif spec.kind == "list":
                    value = values
                else:
                    value = {}
                    for row, item in zip(rows, values):
                        value[row["record_id"]] = item
                _set_path(data, spec.path, value)
                loaded.append({"domain": spec.name, "count": int(meta["record_count"])})
        finally:
            db.close()
        return {"ok": True, "domains": loaded}

    def sync_from_data(self, data, source="save_data", guard=True):
        """前端保存后，把有变化的域同步进库；空列表也能正确清空。

        v183：带域的版本守卫。`data["domainRev"]` 是这份存档写下来时网页手里
        每个域的版本；库里的版本比它新，说明业务层（`domain_service`）在那之后
        已经改过这个域，这次整份存档里的旧值不再写回去，记进 `stale` 交给调用方
        提示并重新拉一次权威数据。同步本身不涨版本，只有业务写入才涨。
        """
        if not isinstance(data, dict):
            return {"ok": False, "err": "data 不是对象"}
        revs = data.get("domainRev") if guard else None
        revs = revs if isinstance(revs, dict) else {}
        out, stale = [], []
        ok_all = True
        for spec in DOMAINS:
            value = spec.get(data)
            if value is MISSING:
                continue
            digest = _digest(value)
            db = self._conn()
            try:
                meta = self._meta(db, spec.name)
            finally:
                db.close()
            seen = revs.get(spec.name)
            if guard and meta and seen is not None:
                try:
                    seen = int(seen)
                except Exception:
                    seen = None
                if seen is not None and int(meta.get("version") or 0) > seen:
                    stale.append({"domain": spec.name, "have": int(meta.get("version") or 0),
                                  "sent": seen})
                    out.append({"ok": False, "domain": spec.name, "stale": True,
                                "version": int(meta.get("version") or 0)})
                    ok_all = False
                    continue
            if meta and meta.get("digest") == digest:
                chk_db = self._conn()
                try:
                    chk = self._verify_domain(chk_db, spec, digest)
                finally:
                    chk_db.close()
                out.append({"ok": chk.get("ok", False), "domain": spec.name, "skipped": True,
                            "count": int(meta.get("record_count") or 0),
                            "version": int(meta.get("version") or 0)})
                ok_all = ok_all and bool(chk.get("ok"))
                continue
            try:
                out.append(self._replace_domain(spec, value, source, "sync", "前端保存"))
            except Exception as ex:
                ok_all = False
                out.append({"ok": False, "domain": spec.name, "err": str(ex)})
                # 同步失败时撤掉该域的迁移记录，下次启动会从 data.json 重建，
                # 不让旧库一直挡着新档。
                db = self._conn()
                try:
                    db.execute("DELETE FROM domain_meta WHERE domain=?", (spec.name,))
                    db.commit()
                except Exception:
                    db.rollback()
                finally:
                    db.close()
        now_revs = {}
        for row in out:
            name = row.get("domain")
            if name and row.get("version") is not None:
                now_revs[name] = int(row["version"])
        return {"ok": ok_all, "domains": out, "stale": [s["domain"] for s in stale],
                "staleDetail": stale, "revs": now_revs}

    # ---------- v183：业务层直接读写的公开入口 ----------
    def read_domain(self, name, default=None):
        """把一个域的记录读回来（list / map / blob），没有迁移记录时给 default。"""
        spec = SPECS.get(str(name or ""))
        if spec is None:
            return default
        db = self._conn()
        try:
            rows = db.execute(
                "SELECT record_id,payload FROM domain_records WHERE domain=? ORDER BY ord,record_id",
                (spec.name,),
            ).fetchall()
        finally:
            db.close()
        values = []
        for row in rows:
            try:
                values.append(json.loads(row["payload"]))
            except Exception:
                continue
        if spec.kind == "blob":
            return values[0].get("v") if values and isinstance(values[0], dict) else default
        if spec.kind == "list":
            return values
        out = {}
        for row, item in zip(rows, values):
            out[row["record_id"]] = item
        return out

    def domain_version(self, name):
        db = self._conn()
        try:
            meta = self._meta(db, str(name or ""))
            return int((meta or {}).get("version") or 0)
        finally:
            db.close()

    def domain_versions(self, names=None):
        """一次连接读多个域的当前版本，供跨进程同步轮询用。"""
        db = self._conn()
        try:
            if names is None:
                rows = db.execute("SELECT domain,version FROM domain_meta").fetchall()
                return {r["domain"]: int(r["version"] or 0) for r in rows}
            keys = [str(n) for n in names]
            out = {k: 0 for k in keys}
            if not keys:
                return out
            marks = ",".join("?" for _ in keys)
            rows = db.execute(
                "SELECT domain,version FROM domain_meta WHERE domain IN (%s)" % marks,
                keys,
            ).fetchall()
            for r in rows:
                out[r["domain"]] = int(r["version"] or 0)
            return out
        finally:
            db.close()

    def read_domain_versioned(self, name, default=None):
        """在同一读事务里同时取域数据与版本，返回 (value, version)。

        跨进程轮询时，若版本和内容分两次读，中间可能被别的进程写入，
        导致「旧内容配新版本」或「新内容配旧版本」；WAL 读事务保证一致。
        """
        spec = SPECS.get(str(name or ""))
        if spec is None:
            return default, 0
        db = self._conn()
        try:
            db.execute("BEGIN")
            meta = self._meta(db, spec.name)
            rows = db.execute(
                "SELECT record_id,payload FROM domain_records WHERE domain=? ORDER BY ord,record_id",
                (spec.name,),
            ).fetchall()
            db.commit()
        finally:
            db.close()
        values = []
        for row in rows:
            try:
                values.append(json.loads(row["payload"]))
            except Exception:
                continue
        if spec.kind == "blob":
            value = values[0].get("v") if values and isinstance(values[0], dict) else default
        elif spec.kind == "list":
            value = values
        else:
            value = {}
            for row, item in zip(rows, values):
                value[row["record_id"]] = item
        return value, int((meta or {}).get("version") or 0)

    def replace_domain(self, name, value, source="domain_service", action="", note="", bump=False):
        """按域整块替换（一个事务），bump=True 时域版本 +1。"""
        spec = SPECS.get(str(name or ""))
        if spec is None:
            return {"ok": False, "err": "没有这个域：%s" % name}
        try:
            return self._replace_domain(spec, value, source, action, note, bump=bump)
        except Exception as ex:
            return {"ok": False, "err": str(ex), "domain": spec.name}

    def get_action(self, action_id):
        db = self._conn()
        try:
            row = db.execute("SELECT payload FROM action_receipts WHERE action_id=?",
                             (str(action_id or ""),)).fetchone()
        finally:
            db.close()
        if not row:
            return None
        try:
            rec = json.loads(row["payload"])
        except Exception:
            return None
        return rec if isinstance(rec, dict) else None

    # ---------- 状态 / 备份恢复 ----------
    def status(self):
        db = self._conn()
        try:
            metas = [dict(r) for r in db.execute("SELECT * FROM domain_meta ORDER BY domain").fetchall()]
            for m in metas:
                got = db.execute("SELECT COUNT(*) AS n FROM domain_records WHERE domain=?", (m["domain"],)).fetchone()["n"]
                m["actual_count"] = int(got)
                m["ok"] = int(got) == int(m.get("record_count") or 0)
                if m["domain"] in TYPED:
                    table = TYPED[m["domain"]][0]
                    typed = db.execute("SELECT COUNT(*) AS n FROM %s" % table).fetchone()["n"]
                    m["typed_count"] = int(typed)
                    m["ok"] = m["ok"] and int(typed) == int(m.get("record_count") or 0)
            actions = db.execute("SELECT COUNT(*) AS n FROM action_receipts").fetchone()["n"]
            return {"ok": True, "db": str(self.path), "domains": metas, "actions": int(actions)}
        finally:
            db.close()

    def query(self, domain, filters=None, limit=50):
        """按字段白名单查一个域；只做等值过滤，不拼 SQL 标识符。"""
        domain = str(domain or "")
        if domain not in TYPED:
            return {"ok": False, "err": "这个域没有字段级表"}
        table, cols = TYPED[domain]
        where, args = [], []
        for key, value in (filters or {}).items():
            if key not in cols:
                return {"ok": False, "err": "不能按字段 %s 查" % key}
            where.append("%s=?" % key)
            args.append(value)
        sql = "SELECT %s FROM %s" % (",".join(cols), table)
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " LIMIT ?"
        args.append(max(1, min(int(limit or 50), 500)))
        db = self._conn()
        try:
            rows = [dict(r) for r in db.execute(sql, args).fetchall()]
            return {"ok": True, "domain": domain, "rows": rows, "n": len(rows)}
        finally:
            db.close()

    def restore(self, backup_db):
        """把备份库原子换回来；调用前应确认应用已停。"""
        src = Path(backup_db)
        if not src.exists():
            return {"ok": False, "err": "备份不存在"}
        tmp = self.path.with_suffix(".restore.tmp")
        shutil.copy2(src, tmp)
        os.replace(tmp, self.path)
        self._ensure()
        return {"ok": True, "restored": str(src)}

    # ---------- 动作回执 ----------
    def save_action(self, rec):
        if not isinstance(rec, dict) or not rec.get("action_id"):
            return False
        clean = {k: v for k, v in rec.items() if k != "event"}
        try:
            payload = json.dumps(clean, ensure_ascii=False, sort_keys=True)
        except Exception:
            return False
        db = self._conn()
        try:
            db.execute(
                "INSERT INTO action_receipts(action_id,payload,updated_at) VALUES(?,?,?) "
                "ON CONFLICT(action_id) DO UPDATE SET payload=excluded.payload,updated_at=excluded.updated_at",
                (str(clean["action_id"]), payload, time.time()),
            )
            db.commit()
            return True
        except Exception:
            db.rollback()
            return False
        finally:
            db.close()

    def load_actions(self):
        db = self._conn()
        try:
            out = []
            for row in db.execute("SELECT payload FROM action_receipts ORDER BY updated_at").fetchall():
                try:
                    rec = json.loads(row["payload"])
                    if isinstance(rec, dict) and rec.get("action_id"):
                        out.append(rec)
                except Exception:
                    continue
            return out
        finally:
            db.close()

    def delete_action(self, action_id):
        db = self._conn()
        try:
            db.execute("DELETE FROM action_receipts WHERE action_id=?", (str(action_id),))
            db.commit()
            return True
        except Exception:
            db.rollback()
            return False
        finally:
            db.close()
