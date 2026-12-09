# -*- coding: utf-8 -*-
"""QQ 消息桥 + 登录态读取（OneBot v11 / NapCat）。

两条线：
  · 消息线（v128）：NapCat 把新消息 POST 过来，转给页面；回话按同样协议发回去。
  · 读取线（v129）：主动调 OneBot 接口看好友、群、最近会话、历史消息；
    再拿 get_cookies 的 skey 算 g_tk，去拉 QQ 空间的好友动态。

登录、扫码、风控都在用户自己的 NapCat 里，这个进程不碰 QQ 客户端内存。
"""
import hashlib
import json
import re
import urllib.parse
import urllib.request

DEFAULTS = {"port": 8720, "api": "http://127.0.0.1:3000", "token": "", "allow": "",
            "autoReply": False, "qzoneApi": ""}

QZONE_URL = ("https://h5.qzone.qq.com/proxy/domain/taotao.qq.com/cgi-bin/"
             "emotion_cgi_msglist_v6?uin=%s&ftype=0&sort=0&pos=0&num=%d&replynum=0"
             "&g_tk=%d&callback=_preloadCallback&code=1&format=jsonp&need_private_comment=1")
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 "
       "(KHTML, like Gecko) Mobile/15E148 MicroMessenger/8.0")


def _cfg(ctx):
    c = dict(DEFAULTS)
    c.update(ctx.get_cfg() or {})
    return c


def _text_of(ev):
    raw = ev.get("raw_message") or ""
    msg = ev.get("message")
    if isinstance(msg, list):
        parts = []
        for seg in msg:
            if isinstance(seg, dict) and seg.get("type") == "text":
                parts.append(str((seg.get("data") or {}).get("text") or ""))
        raw = "".join(parts) or raw
    elif isinstance(msg, str) and msg:
        raw = msg
    raw = re.sub(r"\[CQ:[^\]]+\]", "", str(raw)).strip()
    return raw[:400]


def _allowed(cfg, ev):
    allow = [x.strip() for x in str(cfg.get("allow") or "").replace("，", ",").split(",") if x.strip()]
    if not allow:
        return True
    return str(ev.get("user_id")) in allow or str(ev.get("group_id")) in allow


def gtk(skey):
    """QQ 空间接口要的 g_tk：skey 的经典 hash。"""
    h = 5381
    for ch in str(skey or ""):
        h += (h << 5) + ord(ch)
    return h & 0x7FFFFFFF


def _jsonp(text):
    s = str(text or "").strip()
    m = re.search(r"^[^(]*\(\s*(.*?)\s*\)\s*;?\s*$", s, re.S)
    if m:
        s = m.group(1)
    try:
        return json.loads(s)
    except Exception:
        return None


def setup(ctx):
    def conf():
        return _cfg(ctx)

    def call(action, params=None, timeout=10):
        """调 OneBot HTTP API，返回 (ok, data|err)。每次读配置，改地址立刻生效。"""
        base = str(conf().get("api") or "").rstrip("/")
        if not base:
            return False, "没有配 OneBot 接口地址"
        token = str(conf().get("token") or "").strip()
        hdr = {"Authorization": "Bearer " + token} if token else {}
        try:
            r = ctx.http_post(base + "/" + action, params or {}, headers=hdr, timeout=timeout)
        except Exception as e:      # noqa: BLE001
            return False, "连不上 NapCat：%s" % str(e)[:100]
        if not isinstance(r, dict):
            return False, "接口返回看不懂"
        if r.get("status") not in ("ok", "async") and r.get("retcode") not in (0, None):
            return False, "NapCat 说：%s（retcode %s）" % (r.get("message") or r.get("wording") or "失败",
                                                          r.get("retcode"))
        return True, r.get("data")

    def send(to, text):
        to = to if isinstance(to, dict) else {"type": "private", "id": str(to)}
        if to.get("type") == "group":
            ok, _ = call("send_group_msg", {"group_id": to.get("id"), "message": str(text)}, timeout=8)
        else:
            ok, _ = call("send_private_msg", {"user_id": to.get("id"), "message": str(text)}, timeout=8)
        return ok

    def handler(path, body, headers):
        if body.get("post_type") != "message":
            return {"ok": True, "skip": "not-message"}
        if not _allowed(conf(), body):
            return {"ok": True, "skip": "not-allowed"}
        text = _text_of(body)
        if not text:
            return {"ok": True, "skip": "no-text"}
        mt = body.get("message_type")
        to = {"type": "group" if mt == "group" else "private",
              "id": str(body.get("group_id") if mt == "group" else body.get("user_id"))}
        ctx.to_pet({"src": "qq", "from": str(body.get("user_id")),
                    "name": str((body.get("sender") or {}).get("nickname") or body.get("user_id")),
                    "text": text, "to": to, "reply": bool(conf().get("autoReply", False))})
        return {"ok": True, "got": text[:60]}

    port = int(conf().get("port") or 8720)
    real = ctx.run_http(port, handler)
    if real != port:
        ctx.set_cfg({"port": real})
    ctx.on_reply(send)

    # ---- 读取：好友 / 群 / 最近会话 / 历史 ----
    def tool_status(args):
        ok, data = call("get_login_info")
        if not ok:
            return {"ok": False, "summary": "NapCat 没连上：%s" % data}
        me = data or {}
        ok2, ck = call("get_cookies")
        has = bool(ck and ck.get("cookies"))
        return {"ok": True, "summary": "NapCat 在跑，登录的是 %s（QQ %s）；%s" % (
            me.get("nickname") or "?", me.get("user_id") or "?",
            "能拿到 cookies，空间可以读" if has else
            "拿不到 cookies（NapCat 版本太老或没开 get_cookies），只能读消息")}

    def tool_friends(args):
        ok, data = call("get_friend_list")
        if not ok:
            return {"ok": False, "summary": data}
        rows = []
        for f in (data or []):
            nm = f.get("remark") or f.get("nickname") or f.get("user_id")
            rows.append("%s（%s）" % (nm, f.get("user_id")))
        try:
            n = max(5, min(200, int(args.get("limit") or 60)))
        except Exception:
            n = 60
        return {"ok": True, "summary": "好友 %d 个%s：\n%s" % (
            len(rows), "，只列前 %d" % n if len(rows) > n else "", "\n".join(rows[:n]))}

    def tool_groups(args):
        ok, data = call("get_group_list")
        if not ok:
            return {"ok": False, "summary": data}
        rows = ["%s（群 %s，%s 人）" % (g.get("group_name") or "?", g.get("group_id"),
                                     g.get("member_count") or "?") for g in (data or [])]
        try:
            n = max(5, min(200, int(args.get("limit") or 60)))
        except Exception:
            n = 60
        return {"ok": True, "summary": "群 %d 个%s：\n%s" % (
            len(rows), "，只列前 %d" % n if len(rows) > n else "", "\n".join(rows[:n]))}

    def _chat_name(c):
        info = c.get("chatInfo") or {}
        if c.get("type") == "group":
            return info.get("groupName") or info.get("group_name") or str(info.get("groupCode") or "")
        return info.get("userName") or info.get("nickname") or str(info.get("uid") or "")

    def _last_text(c):
        m = c.get("lastestMsg") or c.get("latestMsg") or {}
        t = _text_of({"message": m.get("message"), "raw_message": m.get("raw_message")})
        who = (m.get("sender") or {}).get("nickname") or ""
        return (("%s：%s" % (who, t)) if who and t else t)[:80]

    def tool_recent(args):
        ok, data = call("get_recent_contact", {"count": int(args.get("limit") or 15)})
        if not ok:
            return {"ok": False, "summary": "拿不到最近会话：%s" % data}
        chats = data if isinstance(data, list) else (data or {}).get("list") or []
        rows = []
        for c in chats:
            nm = _chat_name(c)
            if not nm:
                continue
            last = _last_text(c)
            rows.append("%s%s\n  %s" % ("[群] " if c.get("type") == "group" else "", nm, last or "（没有文字）"))
        if not rows:
            return {"ok": True, "summary": "最近没有新会话"}
        return {"ok": True, "summary": "最近 %d 个会话：\n%s" % (len(rows), "\n".join(rows))}

    def tool_history(args):
        kind = "group" if str(args.get("kind") or "").lower() == "group" else "private"
        cid = str(args.get("id") or "").strip()
        if not cid:
            return {"ok": False, "summary": "要给 QQ 号或群号"}
        try:
            n = max(1, min(50, int(args.get("count") or 15)))
        except Exception:
            n = 15
        act = "get_group_msg_history" if kind == "group" else "get_friend_msg_history"
        key = "group_id" if kind == "group" else "user_id"
        ok, data = call(act, {key: cid, "count": n})
        if not ok:
            return {"ok": False, "summary": "拉不到历史：%s" % data}
        msgs = (data or {}).get("messages") or (data if isinstance(data, list) else [])
        rows = []
        for m in msgs[-n:]:
            who = (m.get("sender") or {}).get("nickname") or str(m.get("user_id") or "")
            t = _text_of({"message": m.get("message"), "raw_message": m.get("raw_message")})
            if not t:
                continue
            rows.append("%s：%s" % (who or "?", t[:120]))
        if not rows:
            return {"ok": True, "summary": "%s 里没有可读的文字消息" % cid}
        return {"ok": True, "summary": "%s 最近 %d 条：\n%s" % (cid, len(rows), "\n".join(rows))}

    # ---- 读取：QQ 空间 ----
    def _cookies():
        ok, data = call("get_cookies")
        if not ok or not isinstance(data, dict):
            return "", "拿不到 cookies：%s" % (data if not ok else "返回为空")
        s = str(data.get("cookies") or "").strip()
        if not s:
            return "", "NapCat 没给 cookies（版本太老？）"
        return s, ""

    def _cookie_one(cookie, key):
        m = re.search(r"(?:^|;)\s*%s=([^;]+)" % key, cookie)
        return m.group(1).strip() if m else ""

    def qzone_fetch(uin, num):
        cookie, err = _cookies()
        if err:
            return None, err
        skey = _cookie_one(cookie, "skey") or _cookie_one(cookie, "p_skey")
        if not skey:
            return None, "cookies 里没有 skey"
        target = str(conf().get("qzoneApi") or "").strip() or QZONE_URL % (uin, num, gtk(skey))
        if "%s" in target:
            target = target % (uin, num, gtk(skey))
        req = urllib.request.Request(target, headers={
            "User-Agent": UA,
            "Cookie": ("uin=o%s; skey=%s; " % (uin, skey)) + cookie,
            "Referer": "https://h5.qzone.qq.com/",
        })
        try:
            with urllib.request.urlopen(req, timeout=12) as r:
                body = r.read(400 * 1024).decode("utf-8", "replace")
        except Exception as e:      # noqa: BLE001
            return None, "空间接口抓不到：%s" % str(e)[:120]
        d = _jsonp(body)
        if not isinstance(d, dict):
            return None, "空间返回不是 JSON（可能登录态失效或被风控）"
        if d.get("code") not in (0, None) and not d.get("msglist"):
            return None, "空间返回 code=%s %s" % (d.get("code"), d.get("message") or "")
        return d, ""

    def tool_qzone(args):
        ok, me = call("get_login_info")
        if not ok:
            return {"ok": False, "summary": "NapCat 没连上：%s" % me}
        uin = str((me or {}).get("user_id") or args.get("uin") or "")
        if not uin:
            return {"ok": False, "summary": "拿不到自己的 QQ 号"}
        try:
            n = max(3, min(30, int(args.get("count") or 10)))
        except Exception:
            n = 10
        d, err = qzone_fetch(uin, n)
        if err:
            return {"ok": False, "summary": err}
        items = d.get("msglist") or []
        if not items:
            return {"ok": True, "summary": "空间里最近没有新动态（也可能是权限设成了仅自己可见）"}
        rows = []
        for it in items[:n]:
            txt = (it.get("content") or "").strip().replace("\n", " ")
            t = it.get("createTime") or it.get("create_time") or ""
            nm = it.get("name") or it.get("nickname") or ""
            extra = ""
            if it.get("pic"):
                extra += " [图×%d]" % len(it.get("pic") or [])
            if it.get("commentlist"):
                extra += " [评%d]" % len(it.get("commentlist") or [])
            rows.append("%s %s：%s%s" % (nm, t, txt[:120], extra))
        return {"ok": True, "summary": "好友动态 %d 条：\n%s" % (len(rows), "\n".join(rows))}

    def tool_send(args):
        to = args.get("to") or ""
        text = str(args.get("text") or "").strip()
        if not text:
            return {"ok": False, "summary": "没有要发的内容"}
        if str(args.get("group") or "").lower() in ("1", "true", "yes"):
            to = {"type": "group", "id": str(to)}
        ok = send(to, text)
        return {"ok": bool(ok), "summary": ("已发到 QQ：" + text[:40]) if ok else "没发出去，检查 OneBot 接口地址"}

    ctx.register_tool(
        "qq_send", "往 QQ 发一条消息（私聊或群）。用户说「在 QQ 上告诉谁…」时用。",
        {"type": "object", "properties": {
            "to": {"type": "string", "description": "QQ 号或群号"},
            "text": {"type": "string", "description": "要发的内容"},
            "group": {"type": "string", "enum": ["true", "false"], "description": "发群就填 true，私聊不填"},
        }, "required": ["to", "text"]}, tool_send)

    ctx.register_tool("qq_status", "检查 QQ 登录态：NapCat 通不通、登的哪个号、能不能读空间", {
        "type": "object", "properties": {}, "required": []}, tool_status)
    ctx.register_tool("qq_friends", "拉 QQ 好友列表（备注优先）", {
        "type": "object", "properties": {"limit": {"type": "integer", "description": "最多几个，默认 60"}},
        "required": []}, tool_friends)
    ctx.register_tool("qq_groups", "拉 QQ 群列表（群名、群号、人数）", {
        "type": "object", "properties": {"limit": {"type": "integer", "description": "最多几个，默认 60"}},
        "required": []}, tool_groups)
    ctx.register_tool("qq_recent", "看 QQ 最近有哪些会话、每个会话最后一句是什么", {
        "type": "object", "properties": {"limit": {"type": "integer", "description": "默认 15 个会话"}},
        "required": []}, tool_recent)
    ctx.register_tool("qq_history", "拉某个好友或群最近的历史消息", {
        "type": "object", "properties": {
            "kind": {"type": "string", "enum": ["private", "group"], "description": "私聊还是群"},
            "id": {"type": "string", "description": "QQ 号或群号"},
            "count": {"type": "integer", "description": "要几条，默认 15"}},
        "required": ["id"]}, tool_history)
    ctx.register_tool("qq_qzone", "读 QQ 空间里好友的最新动态（文字、时间、图片数、评论数）", {
        "type": "object", "properties": {"count": {"type": "integer", "description": "要几条，默认 10"}},
        "required": []}, tool_qzone)
