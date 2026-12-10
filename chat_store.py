# -*- coding: utf-8 -*-
"""鲸鱼娘 · 聊天原文存储（v144 第 1 阶段第一步）

为什么单独一个文件：现在两个窗口各自把整份 data.json 读进内存再整份写回，
聊天记录只能靠「合并」猜，谁也说不清哪条是新的。这里把聊天原文先挪到
sqlite 里，写入变成「追加一条」，读取变成「翻页 / 搜索」，不再整份覆盖。

契约（前端和测试都按这个来）：

    append(msgs)  -> {'ok': True, 'added': n, 'skipped': k, 'ids': [...]}
    page(limit, before_id=None) -> {'ok': True, 'rows': [...], 'hasMore': bool}
    search(q, limit=40) -> {'ok': True, 'rows': [...]}
    count() -> {'ok': True, 'n': n}
    migrate(chat, chat_old) -> {'ok': True, 'added': n, 'skipped': k, 'total': n}

消息身份：id 为主键。老存档没有 id 的，用 role|at|text 的 sha1 前 16 位顶上，
所以同一份老档重复导入不会重复插入（同一文本、同一时间才算同一条）。
顺序：at_ms 升序、同毫秒按写入序号 seq 排。at 解析不出来就按 0 排到最前。
"""
import hashlib
import json
import os
import sqlite3
import threading
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS msgs (
  id     TEXT PRIMARY KEY,
  seq    INTEGER NOT NULL,
  role   TEXT NOT NULL,
  text   TEXT NOT NULL,
  at     TEXT,
  at_ms  INTEGER NOT NULL DEFAULT 0,
  think  TEXT,
  secs   INTEGER
);
CREATE INDEX IF NOT EXISTS idx_msgs_at ON msgs(at_ms, seq);
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
"""

E_NO_TEXT = 'E_NO_TEXT'
E_BAD_ARG = 'E_BAD_ARG'
E_DB = 'E_DB'


def _hash_id(role, at, text):
    raw = ('%s\x01%s\x01%s' % (role or '', at or '', text or '')).encode('utf-8')
    return 'h' + hashlib.sha1(raw).hexdigest()[:16]


def _at_ms(at):
    """'2026-12-10T10:00:00' / '...Z' 都认；认不出返回 0。"""
    s = str(at or '').strip()
    if not s:
        return 0
    try:
        if s.endswith('Z'):
            s = s[:-1] + '+00:00'
        return int(time.mktime(time.strptime(s[:19], '%Y-%m-%dT%H:%M:%S')) * 1000) \
            if ('+' not in s and s[10] == 'T' and len(s) <= 19) else _iso_ms(s)
    except Exception:
        return 0


def _iso_ms(s):
    from datetime import datetime
    try:
        d = datetime.fromisoformat(s)
        return int(d.timestamp() * 1000)
    except Exception:
        return 0


class ChatStore:
    """一个存档一个库。线程安全：内部用一把锁串行化写入（Python 侧只有一个进程）。"""

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._db = None

    # ---------- 基础设施 ----------
    def _conn(self):
        if self._db is None:
            self._db = sqlite3.connect(str(self.path), timeout=5, check_same_thread=False)
            self._db.row_factory = sqlite3.Row
            try:
                self._db.execute('PRAGMA journal_mode=WAL')
                self._db.execute('PRAGMA synchronous=NORMAL')
            except Exception:
                pass
            self._db.executescript(SCHEMA)
            self._db.commit()
        return self._db

    def close(self):
        with self._lock:
            if self._db is not None:
                try:
                    self._db.close()
                finally:
                    self._db = None

    # ---------- 写入 ----------
    def append(self, msgs):
        """追加若干条。已存在的 id 直接跳过（同一请求重发只有一条结果）。"""
        if not isinstance(msgs, list) or not msgs:
            return {'ok': False, 'err': '要追加的消息不是列表', 'code': E_BAD_ARG}
        rows, added, skipped = [], 0, 0
        with self._lock:
            db = self._conn()
            seq = self._next_seq(db)
            try:
                db.execute('BEGIN IMMEDIATE')
                for m in msgs:
                    if not isinstance(m, dict):
                        continue
                    text = str(m.get('text') or '')
                    if not text.strip():
                        skipped += 1
                        continue
                    role = str(m.get('role') or 'user')
                    at = str(m.get('at') or '')
                    mid = str(m.get('id') or '') or _hash_id(role, at, text)
                    cur = db.execute('SELECT id FROM msgs WHERE id=?', (mid,))
                    if cur.fetchone():
                        skipped += 1
                        continue
                    db.execute(
                        'INSERT INTO msgs(id,seq,role,text,at,at_ms,think,secs) VALUES(?,?,?,?,?,?,?,?)',
                        (mid, seq, role, text[:12000], at, _at_ms(at),
                         (str(m.get('think'))[:2000] if m.get('think') else None),
                         (int(m.get('secs') or 0) if m.get('secs') else None)))
                    seq += 1
                    added += 1
                    rows.append(mid)
                db.commit()
            except Exception as ex:
                db.rollback()
                return {'ok': False, 'err': '写入失败：%s' % ex, 'code': E_DB}
        return {'ok': True, 'added': added, 'skipped': skipped, 'ids': rows}

    def _next_seq(self, db):
        r = db.execute('SELECT COALESCE(MAX(seq),0)+1 AS n FROM msgs').fetchone()
        return int(r['n']) if r else 1

    # ---------- 读取 ----------
    def page(self, limit=60, before_id=None):
        limit = max(1, min(int(limit or 60), 500))
        with self._lock:
            db = self._conn()
            if before_id:
                r = db.execute('SELECT at_ms, seq FROM msgs WHERE id=?', (str(before_id),)).fetchone()
                if not r:
                    return {'ok': False, 'err': '没有这条消息：%s' % before_id, 'code': E_BAD_ARG}
                cur = db.execute(
                    'SELECT * FROM msgs WHERE (at_ms < ?) OR (at_ms = ? AND seq < ?) '
                    'ORDER BY at_ms DESC, seq DESC LIMIT ?', (r['at_ms'], r['at_ms'], r['seq'], limit + 1))
            else:
                cur = db.execute('SELECT * FROM msgs ORDER BY at_ms DESC, seq DESC LIMIT ?', (limit + 1,))
            rows = [self._row(x) for x in cur.fetchall()]
        has = len(rows) > limit
        rows = rows[:limit]
        return {'ok': True, 'rows': list(reversed(rows)), 'hasMore': has,
                'oldest': rows[-1]['id'] if rows else ''}

    def search(self, q, limit=40):
        key = str(q or '').strip()
        if not key:
            return {'ok': False, 'err': '搜索词空着', 'code': E_BAD_ARG}
        limit = max(1, min(int(limit or 40), 200))
        with self._lock:
            db = self._conn()
            cur = db.execute(
                "SELECT * FROM msgs WHERE text LIKE ? ORDER BY at_ms DESC, seq DESC LIMIT ?",
                ('%' + key.replace('%', r'\%').replace('_', r'\_') + '%', limit))
            rows = [self._row(x) for x in cur.fetchall()]
        return {'ok': True, 'rows': list(reversed(rows)), 'n': len(rows)}

    def count(self):
        with self._lock:
            db = self._conn()
            n = db.execute('SELECT COUNT(*) AS n FROM msgs').fetchone()['n']
        return {'ok': True, 'n': int(n)}

    def tail(self, n=60):
        return self.page(n)

    def all(self):
        with self._lock:
            db = self._conn()
            cur = db.execute('SELECT * FROM msgs ORDER BY at_ms ASC, seq ASC')
            return [self._row(x) for x in cur.fetchall()]

    @staticmethod
    def _row(r):
        out = {'id': r['id'], 'role': r['role'], 'text': r['text'], 'at': r['at'] or ''}
        if r['think']:
            out['think'] = r['think']
        if r['secs']:
            out['secs'] = int(r['secs'])
        return out

    # ---------- 老存档迁移 ----------
    def migrate(self, chat, chat_old=None):
        """把 data.json 里的 chat + chatOld 一次性搬进来。重复调用不会翻倍。"""
        old = list(chat_old or [])
        new = list(chat or [])
        merged = old + new
        if not merged:
            return {'ok': True, 'added': 0, 'skipped': 0, 'total': self.count()['n']}
        # 老记录按时间排一遍，保证搬进来以后顺序跟原来一致
        merged.sort(key=lambda m: (_at_ms(m.get('at')), 0))
        r = self.append(merged)
        if not r.get('ok'):
            return r
        with self._lock:
            db = self._conn()
            try:
                db.execute('INSERT OR REPLACE INTO meta(k,v) VALUES(?,?)',
                           ('migrated_at', str(int(time.time() * 1000))))
                db.commit()
            except Exception:
                db.rollback()
        return {'ok': True, 'added': r['added'], 'skipped': r['skipped'], 'total': self.count()['n']}

    def migrated(self):
        with self._lock:
            db = self._conn()
            r = db.execute("SELECT v FROM meta WHERE k='migrated_at'").fetchone()
        return bool(r and r['v'])

    def reset_before(self, at):
        """清空：删掉早于 at 的原文，返回删了几条。

        不整库删是因为清空那一刻可能还有正在传输的回复要落地，
        按时间点切线比「清空整张表」稳：切线之后的照样能追加进来。
        """

        cut = _at_ms(at)
        if not cut:
            return {'ok': False, 'err': '清空时间点认不出来：%r' % (at,), 'code': E_BAD_ARG}
        with self._lock:
            db = self._conn()
            try:
                db.execute('BEGIN IMMEDIATE')
                cur = db.execute('DELETE FROM msgs WHERE at_ms < ?', (cut,))
                n = cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
                db.execute('INSERT OR REPLACE INTO meta(k,v) VALUES(?,?)', ('reset_at', str(int(time.time() * 1000))))
                db.commit()
            except Exception as ex:
                db.rollback()
                return {'ok': False, 'err': '清空失败：%s' % ex, 'code': E_DB}
        return {'ok': True, 'deleted': n}


def default_path(app_dir):
    return Path(app_dir) / 'chat.db'


if __name__ == '__main__':      # 手搓自检：python chat_store.py <app_dir>
    import sys
    p = default_path(sys.argv[1] if len(sys.argv) > 1 else '.')
    st = ChatStore(p)
    print(json.dumps({'path': str(p), 'count': st.count()}, ensure_ascii=False))
