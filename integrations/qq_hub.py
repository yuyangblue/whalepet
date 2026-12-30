# -*- coding: utf-8 -*-
"""QQ 独立侧边栏的后端：查 OneBot 登录态、打开/启动 LLBot、返回 WebUI 地址。

不 import 插件代码，直接读 plugins.json.cfg.qq 并用 HTTP 问 OneBot（get_login_info）。
"""
from __future__ import annotations

import json
from pathlib import Path

from core.local_api import json_response, token_ok

DEFAULT = {
    "port": 8720,
    "api": "http://127.0.0.1:3000",
    "token": "",
    "stickerWebui": "http://127.0.0.1:3080",
    "llbotExe": "",
}


class QqHub:
    def __init__(self, app_dir, token):
        self.app_dir = Path(app_dir)
        self.token = str(token or "")

    def _cfg(self):
        cfg = dict(DEFAULT)
        try:
            raw = json.loads((self.app_dir / "plugins.json").read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                qq = (raw.get("cfg") or {}).get("qq")
                if isinstance(qq, dict):
                    for key in cfg:
                        if key in qq and qq[key] not in (None, ""):
                            cfg[key] = qq[key]
        except Exception:  # noqa: BLE001
            pass
        return cfg

    def _status(self):
        cfg = self._cfg()
        api = str(cfg.get("api") or DEFAULT["api"]).rstrip("/")
        token = str(cfg.get("token") or "")
        headers = {"Authorization": "Bearer " + token} if token else {}
        try:
            import urllib.request
            req = urllib.request.Request(api + "/get_login_info", headers=headers)
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
            body = data.get("data") if isinstance(data.get("data"), dict) else {}
            if data.get("retcode") == 0 and (body.get("user_id") or body.get("nickname")):
                nickname = body.get("nickname") or ""
                uin = body.get("user_id") or ""
                return {
                    "ok": True, "loggedIn": True,
                    "msg": ("登录的是 %s(%s)" % (nickname, uin)).strip(),
                    "nickname": nickname, "uin": uin, "api": api,
                }
            reason = str(data.get("message") or data.get("wording") or "未登录")[:80]
            return {"ok": False, "loggedIn": False, "msg": "OneBot 已响应但未登录：" + reason, "api": api}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "loggedIn": False,
                    "msg": "未连接到 OneBot（%s）：%s" % (api, str(exc)[:100]), "api": api}

    def _open(self):
        cfg = self._cfg()
        webui = str(cfg.get("stickerWebui") or DEFAULT["stickerWebui"])
        status = self._status()
        started = False
        exe = str(cfg.get("llbotExe") or "").strip().strip('"')
        if exe and not status.get("loggedIn"):
            path = Path(exe).expanduser()
            if not path.is_file():
                return {"ok": False, "msg": "LLBot 路径不存在：" + str(path),
                        "webui": webui, "started": False, "loggedIn": False}
            try:
                import subprocess
                flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | \
                    getattr(subprocess, "DETACHED_PROCESS", 0)
                subprocess.Popen([str(path)], cwd=str(path.parent), creationflags=flags, close_fds=True)
                started = True
            except Exception as exc:  # noqa: BLE001
                return {"ok": False, "msg": "启动 LLBot 失败：" + str(exc)[:120],
                        "webui": webui, "started": False, "loggedIn": False}
        if status.get("loggedIn"):
            message = "QQ 已经登录：%s；已打开 LLBot WebUI" % status.get("msg")
        elif started:
            message = "已启动 LLBot 并打开 WebUI（%s）。请在窗口扫码登录，完成后点「检查登录状态」。" % webui
        else:
            message = ("已打开 LLBot WebUI（%s）。请确认 LLBot 已启动并登录；"
                       "想让糯米自动启动，可在 QQ 设置里填 LLBot 可执行文件路径。" % webui)
        return {"ok": True, "msg": message, "webui": webui,
                "started": started, "loggedIn": bool(status.get("loggedIn"))}

    # ---------------- 表情包库（LLBot WebUI） ----------------
    def _sticker_conf(self):
        return {"stickerWebui": str(self._cfg().get("stickerWebui") or "http://127.0.0.1:3080")}

    def _stickers(self, query):
        try:
            from integrations import sticker_hub
        except Exception:  # noqa: BLE001
            return json_response(200, {"ok": False, "err": "本版本无表情包模块", "items": []})
        q = str(query.get("q") or query.get("query") or "").strip()[:60]
        mood = str(query.get("mood") or "").strip()[:24]
        try:
            lim = max(1, min(80, int(query.get("limit") or 48)))
        except (TypeError, ValueError):
            lim = 48
        try:
            got = sticker_hub.search_stickers(self._sticker_conf(), query=q, mood=mood, limit=lim)
            return json_response(200, {"ok": True, "items": got.get("items") or [],
                                       "total": got.get("total") or 0, "moods": got.get("moods") or []})
        except Exception as exc:  # noqa: BLE001
            return json_response(200, {"ok": False, "err": "读表情包失败：%s" % str(exc)[:120], "items": []})

    def _sticker_thumb(self, sid):
        if isinstance(sid, list):
            sid = sid[0] if sid else ""
        sid = str(sid or "").strip()
        if not sid:
            return json_response(400, {"ok": False, "err": "没给表情包 id"})
        try:
            from integrations import sticker_hub
            raw, mime = sticker_hub.get_sticker_bytes(sid, self._sticker_conf())
            thumb = sticker_hub.thumb_data_url(raw, mime)
        except Exception as exc:  # noqa: BLE001
            return json_response(200, {"ok": False, "err": str(exc)[:120]})
        if not thumb:
            return json_response(200, {"ok": False, "err": "缩略图压不出来"})
        return json_response(200, {"ok": True, "id": sid, "dataUrl": thumb})

    def _sticker_upload(self, body):
        try:
            payload = json.loads(body or b"{}")
        except Exception:  # noqa: BLE001
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        b64 = str(payload.get("b64") or payload.get("dataUrl") or payload.get("data") or "").strip()
        if b64.startswith("data:") and "," in b64:
            b64 = b64.split(",", 1)[1]
        import base64 as _b64
        import re as _re
        try:
            raw = _b64.b64decode(_re.sub(r"\s+", "", b64))
        except Exception:  # noqa: BLE001
            return json_response(200, {"ok": False, "err": "图片内容解不开"})
        if not raw:
            return json_response(200, {"ok": False, "err": "图片内容是空的"})
        try:
            from integrations import sticker_hub
            if len(raw) > getattr(sticker_hub, "MAX_BYTES", 10 * 1024 * 1024):
                return json_response(200, {"ok": False, "err": "图片超过上限"})
            meta = {k: payload.get(k) for k in ("name", "mood", "tags", "caption", "scene", "category")}
            res = sticker_hub.upload_sticker_bytes(
                raw, str(payload.get("filename") or "sticker.png")[:120], meta, self._sticker_conf())
        except Exception as exc:  # noqa: BLE001
            return json_response(200, {"ok": False, "err": "存表情包失败：%s" % str(exc)[:120]})
        return json_response(200, {"ok": True, "duplicate": bool(res.get("duplicate")), "id": res.get("id")})

    def handle(self, method, path, body=b"", headers=None, query=None):
        path = str(path or "").split("?", 1)[0]
        method = str(method or "GET").upper()
        if not token_ok(headers, query or {}, self.token):
            return json_response(401, {"ok": False, "code": "E_AUTH", "err": "需要本机 token"})
        if path == "/api/qq/status":
            return json_response(200, self._status())
        if path == "/api/qq/open":
            if method != "POST":
                return json_response(405, {"ok": False, "err": "只支持 POST"})
            return json_response(200, self._open())
        if path == "/api/qq/stickers":
            return self._stickers(query)
        if path == "/api/qq/sticker":
            return self._sticker_thumb(query.get("id"))
        if path == "/api/qq/sticker_upload":
            if method != "POST":
                return json_response(405, {"ok": False, "err": "只支持 POST"})
            return self._sticker_upload(body)
        if path == "/api/qq/cfg":
            cfg = self._cfg()
            return json_response(200, {"ok": True, "api": cfg.get("api"),
                                       "stickerWebui": cfg.get("stickerWebui"),
                                       "llbotExe": cfg.get("llbotExe")})
        return json_response(404, {"ok": False, "code": "E_NOTFOUND", "err": "没有这个 QQ 接口"})
