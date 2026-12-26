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
  secs   INTEGER,
  hidden INTEGER NOT NULL DEFAULT 0,
  sticker TEXT,
  image  TEXT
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


def _files_json(files):
    """附件只留名字/路径/大小/类型，最多 6 条；不存正文，别把库撑大。"""
    if not isinstance(files, list) or not files:
        return None
    out = []
    for f in files[:6]:
        if not isinstance(f, dict):
            continue
        name = str(f.get('name') or '')[:200]
        path = str(f.get('path') or '')[:500]
        if not name and not path:
            continue
        out.append({'name': name, 'path': path, 'kb': int(f.get('kb') or 0),
                    'kind': str(f.get('kind') or 'other')[:20]})
    return json.dumps(out, ensure_ascii=False) if out else None


def _sticker_json(st):
    """v240：表情包元数据跟消息一起落库，回看历史时不能只剩空文本。"""
    if not isinstance(st, dict):
        return None
    sid = str(st.get('id') or '').strip()[:80]
    name = str(st.get('name') or '').strip()[:40]
    if not sid and not name:
        return None
    out = {
        'id': sid,
        'name': name or '表情包',
        'mood': str(st.get('mood') or '')[:20],
        'tags': [str(x)[:20] for x in (st.get('tags') or [])][:6],
        'thumb': str(st.get('thumb') or '')[:180000],
    }
    return json.dumps(out, ensure_ascii=False)


def _image_json(im):
    if not isinstance(im, dict):
        return None
    src = str(im.get('src') or im.get('url') or '').strip()[:180000]
    if not src:
        return None
    return json.dumps({'src': src, 'caption': str(im.get('caption') or '')[:120]},
                      ensure_ascii=False)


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
            try:
                cols = [r['name'] for r in self._db.execute('PRAGMA table_info(msgs)').fetchall()]
                if 'hidden' not in cols:
                    self._db.execute('ALTER TABLE msgs ADD COLUMN hidden INTEGER NOT NULL DEFAULT 0')
                # v184：附件的名字/路径跟着消息存一份，重开窗口和搜索都还能看到当时发了什么
                if 'files' not in cols:
                    self._db.execute('ALTER TABLE msgs ADD COLUMN files TEXT')
                # v240：表情包/图片消息落库，重开窗口按历史读回也还能显示图和占位
                if 'sticker' not in cols:
                    self._db.execute('ALTER TABLE msgs ADD COLUMN sticker TEXT')
                if 'image' not in cols:
                    self._db.execute('ALTER TABLE msgs ADD COLUMN image TEXT')
                self._db.execute('CREATE INDEX IF NOT EXISTS idx_msgs_visible ON msgs(hidden, at_ms, seq)')
            except Exception:
                pass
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
                        'INSERT INTO msgs(id,seq,role,text,at,at_ms,think,secs,files,sticker,image) '
                        'VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                        (mid, seq, role, text[:12000], at, _at_ms(at),
                         (str(m.get('think'))[:2000] if m.get('think') else None),
                         (int(m.get('secs') or 0) if m.get('secs') else None),
                         _files_json(m.get('files')), _sticker_json(m.get('sticker')),
                         _image_json(m.get('image'))))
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
                    'SELECT * FROM msgs WHERE hidden=0 AND ((at_ms < ?) OR (at_ms = ? AND seq < ?)) '
                    'ORDER BY at_ms DESC, seq DESC LIMIT ?', (r['at_ms'], r['at_ms'], r['seq'], limit + 1))
            else:
                cur = db.execute('SELECT * FROM msgs WHERE hidden=0 ORDER BY at_ms DESC, seq DESC LIMIT ?', (limit + 1,))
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
        pattern = key.replace('!', '!!').replace('%', '!%').replace('_', '!_')
        with self._lock:
            db = self._conn()
            cur = db.execute(
                "SELECT * FROM msgs WHERE hidden=0 AND text LIKE ? ESCAPE '!' "
                "ORDER BY at_ms DESC, seq DESC LIMIT ?",
                ('%' + pattern + '%', limit))
            rows = [self._row(x) for x in cur.fetchall()]
        return {'ok': True, 'rows': list(reversed(rows)), 'n': len(rows)}

    def count(self):
        with self._lock:
            db = self._conn()
            n = db.execute('SELECT COUNT(*) AS n FROM msgs WHERE hidden=0').fetchone()['n']
        return {'ok': True, 'n': int(n)}

    def tail(self, n=60):
        return self.page(n)

    def all(self):
        with self._lock:
            db = self._conn()
            cur = db.execute('SELECT * FROM msgs WHERE hidden=0 ORDER BY at_ms ASC, seq ASC')
            return [self._row(x) for x in cur.fetchall()]

    @staticmethod
    def _row(r):
        out = {'id': r['id'], 'role': r['role'], 'text': r['text'], 'at': r['at'] or ''}
        if r['think']:
            out['think'] = r['think']
        if r['secs']:
            out['secs'] = int(r['secs'])
        try:
            files = json.loads(r['files']) if ('files' in r.keys() and r['files']) else None
        except Exception:
            files = None
        if files:
            out['files'] = files
        for col in ('sticker', 'image'):
            try:
                val = json.loads(r[col]) if (col in r.keys() and r[col]) else None
            except Exception:
                val = None
            if isinstance(val, dict) and val:
                out[col] = val
        return out

    # ---------- 分支撤下（v167） ----------
    def hide_ids(self, ids):
        """按稳定 id 撤下旧分支消息。记录还在库里，只从普通历史/搜索/导出里隐藏。"""
        if isinstance(ids, str):
            ids = [ids]
        ids = [str(x) for x in (ids or []) if str(x or '').strip()]
        if not ids:
            return {'ok': True, 'hidden': 0}
        with self._lock:
            db = self._conn()
            try:
                db.execute('BEGIN IMMEDIATE')
                marks = ','.join('?' for _ in ids)
                cur = db.execute('UPDATE msgs SET hidden=1 WHERE hidden=0 AND id IN (%s)' % marks, ids)
                n = cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
                db.commit()
            except Exception as ex:
                db.rollback()
                return {'ok': False, 'err': '撤下失败：%s' % ex, 'code': E_DB}
        return {'ok': True, 'hidden': n}

    def hide_after(self, mid):
        """编辑某条后撤下它和它之后的整条旧分支。按 (at_ms, seq) 定顺序。"""
        mid = str(mid or '')
        if not mid:
            return {'ok': False, 'err': '没有消息 id', 'code': E_BAD_ARG}
        with self._lock:
            db = self._conn()
            r = db.execute('SELECT at_ms, seq FROM msgs WHERE id=?', (mid,)).fetchone()
            if not r:
                return {'ok': True, 'hidden': 0, 'missing': True}
            try:
                db.execute('BEGIN IMMEDIATE')
                cur = db.execute(
                    'UPDATE msgs SET hidden=1 WHERE hidden=0 AND '
                    '((at_ms > ?) OR (at_ms = ? AND seq >= ?))',
                    (r['at_ms'], r['at_ms'], r['seq']))
                n = cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
                db.commit()
            except Exception as ex:
                db.rollback()
                return {'ok': False, 'err': '撤下失败：%s' % ex, 'code': E_DB}
        return {'ok': True, 'hidden': n}

    def replace_branch(self, mid, msg):
        """编辑上游：同一事务里撤下 mid 及之后，并写入重发的新用户消息。"""
        mid = str(mid or '')
        if not mid:
            return {'ok': False, 'err': '没有消息 id', 'code': E_BAD_ARG}
        if not isinstance(msg, dict):
            return {'ok': False, 'err': '新消息格式不对', 'code': E_BAD_ARG}
        text = str(msg.get('text') or '')
        if not text.strip():
            return {'ok': False, 'err': '新消息是空的', 'code': E_NO_TEXT}
        role = str(msg.get('role') or 'user')
        at = str(msg.get('at') or '')
        new_id = str(msg.get('id') or '') or _hash_id(role, at, text)
        receipt_key = 'branch_edit:' + new_id
        request = [mid, role, at, text, msg.get('think'), msg.get('secs'),
                   msg.get('files'), msg.get('sticker'), msg.get('image')]
        fingerprint = hashlib.sha256(
            json.dumps(request, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        ).hexdigest()
        with self._lock:
            db = self._conn()
            hidden_ids = []
            try:
                db.execute('BEGIN IMMEDIATE')
                cached = db.execute('SELECT v FROM meta WHERE k=?', (receipt_key,)).fetchone()
                if cached:
                    receipt = json.loads(cached['v'])
                    db.commit()
                    if receipt['fingerprint'] != fingerprint:
                        return {'ok': False, 'err': '编辑标识已用于另一条操作。', 'code': E_BAD_ARG}
                    return receipt['result']
                r = db.execute('SELECT at_ms, seq, hidden FROM msgs WHERE id=?', (mid,)).fetchone()
                if r and r['hidden']:
                    db.rollback()
                    return {'ok': False, 'err': '这条消息的分支已经被更新，刷新后再编辑。', 'code': E_BAD_ARG}
                if db.execute('SELECT id FROM msgs WHERE id=?', (new_id,)).fetchone():
                    db.rollback()
                    return {'ok': False, 'err': '新消息标识已存在，刷新后再编辑。', 'code': E_BAD_ARG}
                if r:
                    rows = db.execute(
                        'SELECT id FROM msgs WHERE hidden=0 AND '
                        '((at_ms > ?) OR (at_ms = ? AND seq >= ?))',
                        (r['at_ms'], r['at_ms'], r['seq'])).fetchall()
                    hidden_ids = [x['id'] for x in rows]
                    db.execute(
                        'UPDATE msgs SET hidden=1 WHERE hidden=0 AND '
                        '((at_ms > ?) OR (at_ms = ? AND seq >= ?))',
                        (r['at_ms'], r['at_ms'], r['seq']))
                seq = self._next_seq(db)
                db.execute(
                    'INSERT INTO msgs(id,seq,role,text,at,at_ms,think,secs,hidden,files,sticker,image) '
                    'VALUES(?,?,?,?,?,?,?,?,0,?,?,?)',
                    (new_id, seq, role, text[:12000], at, _at_ms(at),
                     (str(msg.get('think'))[:2000] if msg.get('think') else None),
                     (int(msg.get('secs') or 0) if msg.get('secs') else None),
                     _files_json(msg.get('files')), _sticker_json(msg.get('sticker')),
                     _image_json(msg.get('image'))))
                result = {'ok': True, 'hidden': len(hidden_ids), 'hidden_ids': hidden_ids,
                          'added': 1, 'id': new_id}
                db.execute('INSERT INTO meta(k,v) VALUES(?,?)', (
                    receipt_key, json.dumps({'fingerprint': fingerprint, 'result': result}, ensure_ascii=False)))
                db.commit()
            except Exception as ex:
                db.rollback()
                return {'ok': False, 'err': '编辑分支失败：%s' % ex, 'code': E_DB}
        return result

    def unhide_ids(self, ids):
        """失败回滚：把刚撤下的分支重新放回普通历史。"""
        if isinstance(ids, str):
            ids = [ids]
        ids = [str(x) for x in (ids or []) if str(x or '').strip()]
        if not ids:
            return {'ok': True, 'shown': 0}
        with self._lock:
            db = self._conn()
            try:
                db.execute('BEGIN IMMEDIATE')
                marks = ','.join('?' for _ in ids)
                cur = db.execute('UPDATE msgs SET hidden=0 WHERE hidden=1 AND id IN (%s)' % marks, ids)
                n = cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
                db.commit()
            except Exception as ex:
                db.rollback()
                return {'ok': False, 'err': '恢复失败：%s' % ex, 'code': E_DB}
        return {'ok': True, 'shown': n}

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
