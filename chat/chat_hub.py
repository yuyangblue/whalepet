# -*- coding: utf-8 -*-
"""糯米聊天历史只读接口。

只读复用旧应用的 chat.db；不复制数据、不迁入新表、不提供写路由。
"""
from __future__ import annotations

import json
from pathlib import Path

from chat.chat_store import ChatStore
from core.local_api import json_response, token_ok

CHAT_API_VERSION = 1


class ChatHub:
    """把 ChatStore 的读接口暴露成本机 HTTP，可观测但不可写。"""

    def __init__(self, app_dir, token):
        self.app_dir = Path(app_dir)
        self.token = str(token or "")
        self.store = ChatStore(self.app_dir / "chat.db")
        self._boot()

    @staticmethod
    def _arg_int(query, name, default, minimum, maximum):
        try:
            value = int((query or {}).get(name) or default)
        except (TypeError, ValueError):
            value = default
        return max(minimum, min(value, maximum))

    @classmethod
    def _slim_row(cls, row):
        out = {
            "id": row.get("id") or "",
            "role": row.get("role") or "pet",
            "text": str(row.get("text") or ""),
            "at": row.get("at") or "",
        }
        if row.get("think"):
            out["think"] = str(row["think"])
        if row.get("secs"):
            out["secs"] = int(row["secs"])
        files = row.get("files")
        if isinstance(files, list):
            out["files"] = [
                {
                    "name": str(item.get("name") or ""),
                    "kb": item.get("kb") or 0,
                    "kind": str(item.get("kind") or ""),
                }
                for item in files
                if isinstance(item, dict)
            ]
        sticker = row.get("sticker")
        if isinstance(sticker, dict):
            out["sticker"] = {
                "id": str(sticker.get("id") or ""),
                "name": str(sticker.get("name") or "表情"),
                "mood": str(sticker.get("mood") or ""),
            }
        if row.get("image"):
            out["hasImage"] = True
            image = row["image"] if isinstance(row["image"], dict) else {}
            if image.get("caption"):
                out["imageCaption"] = str(image["caption"])
        return out

    def _boot(self):
        """开库 + 必要时把 data.json 里的 chat/chatOld 老档一次性搬迁进 chat.db。"""
        try:
            if self.store.migrated():
                return {"ok": True, "added": 0, "migrated": True, "n": self.store.count().get("n", 0)}
            chat, old = [], []
            path = self.app_dir / "data.json"
            if path.exists():
                try:
                    data = json.loads(path.read_text(encoding="utf-8-sig") or "{}")
                    if isinstance(data.get("chat"), list):
                        chat = data["chat"]
                    if isinstance(data.get("chatOld"), list):
                        old = data["chatOld"]
                except Exception:  # noqa: BLE001
                    pass
            out = self.store.migrate(chat, old)
            if out.get("ok"):
                out.setdefault("migrated", True)
            return out
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "err": str(exc)[:200], "code": "E_DB"}

    def handle(self, method, path, body=b"", headers=None, query=None):
        """GET 读历史；POST 支持编辑分支/隐藏/恢复/清空（P0 补齐写路由）。"""
        query = query or {}
        path = str(path or "").split("?", 1)[0]
        method = str(method or "GET").upper()
        resp = json_response

        if not token_ok(headers, query, self.token):
            return resp(401, {
                "ok": False,
                "code": "E_AUTH",
                "err": "需要本机 token（X-Study-Token 或 ?token=）",
            })

        if path == "/api/chat/boot":
            return resp(200, self._boot())

        if method == "GET":
            if path == "/api/chat/health":
                return resp(200, {"ok": True, "service": "whalepet-chat",
                                  "version": CHAT_API_VERSION})
            if path == "/api/chat/count":
                out = self.store.count()
                return resp(200 if out.get("ok") else 500, out)
            if path == "/api/chat/messages":
                limit = self._arg_int(query, "limit", 50, 1, 200)
                before_id = str(query.get("before_id") or "").strip() or None
                out = self.store.page(limit=limit, before_id=before_id)
                if not out.get("ok"):
                    return resp(400, out)
                return resp(200, {
                    "ok": True,
                    "rows": [self._slim_row(row) for row in out.get("rows") or []],
                    "hasMore": bool(out.get("hasMore")),
                    "oldest": out.get("oldest") or "",
                })
            if path == "/api/chat/search":
                q = str(query.get("q") or "").strip()
                if not q:
                    return resp(400, {"ok": False, "code": "E_VALIDATION", "err": "搜索词空着"})
                limit = self._arg_int(query, "limit", 40, 1, 200)
                out = self.store.search(q, limit=limit)
                if not out.get("ok"):
                    return resp(400, out)
                return resp(200, {
                    "ok": True,
                    "rows": [self._slim_row(row) for row in out.get("rows") or []],
                    "n": int(out.get("n") or 0),
                })
            return resp(404, {"ok": False, "code": "E_NOTFOUND", "err": "没有这个聊天接口"})

        if method == "POST":
            if path in ("/api/chat/messages", "/api/chat/search", "/api/chat/count", "/api/chat/health"):
                return resp(405, {"ok": False, "code": "E_READONLY", "err": "这个聊天接口只读"})
            try:
                payload = json.loads(body or b"{}")
            except Exception:  # noqa: BLE001
                payload = {}
            if not isinstance(payload, dict):
                payload = {}
            if path == "/api/chat/edit_branch":
                out = self.store.replace_branch(payload.get("mid"), payload.get("msg"))
            elif path == "/api/chat/hide":
                out = self.store.hide_ids(payload.get("ids"))
            elif path == "/api/chat/unhide":
                out = self.store.unhide_ids(payload.get("ids"))
            elif path == "/api/chat/hide_after":
                out = self.store.hide_after(payload.get("mid"))
            elif path == "/api/chat/reset":
                out = self.store.reset_before(payload.get("at"))
            else:
                return resp(404, {"ok": False, "code": "E_NOTFOUND", "err": "没有这个聊天写接口"})
            return resp(200 if out.get("ok") else 400, out)

        return resp(405, {"ok": False, "code": "E_METHOD", "err": "不支持的方法"})
