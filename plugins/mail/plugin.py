# -*- coding: utf-8 -*-
"""邮箱提醒插件（v284）。

武大邮箱 IMAP 只读检查新邮件：
  - 首次只建立 UID 基线（UIDVALIDITY + UIDNEXT），不弹历史；之后只对"新到的 UID"提醒；
  - 用当前聊天模型判断这封邮件是否广告 / 有没有用，再交给糯米气泡说出来；
  - 只通过糯米气泡提醒——**不发 Windows 系统通知**（走前端 kind='mail' 分支）；
  - 授权码用主程序 DPAPI 加密存 plugins_secret.bin，绝不写进 data.json / plugins.json；
  - 正文只在内存里读来给模型判断，判断完即弃，不落盘保存。

参考成熟做法（imap_tools 等）：只读用 readonly select + BODY.PEEK[]，增量用 UID，
基线用 UIDVALIDITY/UIDNEXT，避免把历史邮件全弹出来、也不改邮件已读状态。
"""
from __future__ import annotations

import email
import email.header
import html as _html
import imaplib
import json
import re
import threading
import time
from pathlib import Path

_DEFAULT_NOON = "12:00"      # 默认中午检查时间
_DEFAULT_EVENING = "19:00"   # 默认晚上检查时间
_BODY_LIMIT = 1500           # 交给模型的正文上限（字符）
_SEEN_KEEP = 200           # 已提醒 UID 保留条数

_STARTED = threading.Event()


def _cfg(ctx):
    return ctx.get_cfg() or {}


def _data_dir(ctx):
    d = ctx.data_dir / "plugin_data" / "mail"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _read_json(path, default):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else default
    except Exception:
        return default


def _write_json(path, data):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(p)


def _decode_header(value):
    """把可能被 encode 的邮件头解码成正常字符串。"""
    if not value:
        return ""
    try:
        parts = email.header.decode_header(value)
    except Exception:
        return str(value)
    out = []
    for text, enc in parts:
        if isinstance(text, bytes):
            try:
                out.append(text.decode(enc or "utf-8", "replace"))
            except Exception:
                out.append(text.decode("utf-8", "replace"))
        else:
            out.append(str(text))
    return "".join(out).strip()


def _strip_html(s):
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", s or "")
    s = re.sub(r"(?s)<[^>]+>", " ", s)
    s = _html.unescape(s)
    return re.sub(r"[ \t\r\f\v]+", " ", s).strip()


def _payload(part):
    try:
        raw = part.get_payload(decode=True)
        if raw is None:
            return ""
        charset = part.get_content_charset() or "utf-8"
        return raw.decode(charset, "replace")
    except Exception:
        try:
            return str(part.get_payload())
        except Exception:
            return ""


def _body_text(msg):
    """取正文纯文本：text/plain 优先，text/html 去标签兜底。只在内存里用。"""
    plain, html_part = "", ""
    if msg.is_multipart():
        for part in msg.walk():
            ctype = (part.get_content_type() or "").lower()
            disp = (part.get("Content-Disposition") or "").lower()
            if "attachment" in disp:
                continue
            if ctype == "text/plain" and not plain:
                plain = _payload(part)
            elif ctype == "text/html" and not html_part:
                html_part = _payload(part)
    else:
        ctype = (msg.get_content_type() or "").lower()
        if ctype == "text/html":
            html_part = _payload(msg)
        else:
            plain = _payload(msg)
    text = plain if plain.strip() else _strip_html(html_part)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()[:_BODY_LIMIT]


def _parse_message(raw):
    """把 IMAP fetch 到的原始字节解析成 {from, subject, date, body}。"""
    msg = email.message_from_bytes(raw)
    return {
        "from": _decode_header(msg.get("From")),
        "subject": _decode_header(msg.get("Subject")),
        "date": _decode_header(msg.get("Date")),
        "body": _body_text(msg),
    }


class _ImapError(Exception):
    pass


def _connect(cfg):
    host = str(cfg.get("imapHost") or "imap.whu.edu.cn").strip()
    try:
        port = int(cfg.get("imapPort") or 993)
    except Exception:
        port = 993
    return imaplib.IMAP4_SSL(host, port, timeout=20)


def _status(M, folder):
    """用 STATUS 拿 UIDVALIDITY/UIDNEXT/UNSEEN，不改变当前选中态。"""
    typ, data = M.status(folder, "(UIDVALIDITY UIDNEXT UNSEEN)")
    if typ != "OK" or not data:
        raise _ImapError("STATUS 失败")
    raw = data[0]
    line = raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else str(raw)

    def num(key):
        m = re.search(key + r"\s+(\d+)", line)
        return int(m.group(1)) if m else 0

    return {"uidvalidity": num("UIDVALIDITY"), "uidnext": num("UIDNEXT"), "unseen": num("UNSEEN")}


def _max_uid(M, folder):
    """当前文件夹最大 UID；STATUS 不返回 UIDNEXT 的服务器（武大邮箱就是这样）用它当基线。"""
    typ, _ = M.select(folder, readonly=True)
    if typ != "OK":
        raise _ImapError("SELECT 失败")
    typ, data = M.uid("SEARCH", None, "ALL")
    if typ != "OK":
        return 0
    best = 0
    if data and data[0]:
        for x in data[0].split():
            try:
                u = int(x)
            except Exception:
                continue
            if u > best:
                best = u
    return best


def _check_once(ctx, cfg, state):
    """跑一轮只读检查，就地更新 state（由调用方负责落盘），返回本轮结果。"""
    address = str(cfg.get("address") or "").strip()
    auth = ctx.secret_get("authcode")
    if not address or not auth:
        return {"ok": False, "err": "还没填邮箱地址或授权码", "new": []}
    folder = "INBOX"
    M = _connect(cfg)
    try:
        M.login(address, auth)
        st = _status(M, folder)
        cur_valid = st["uidvalidity"]
        last_valid = int(state.get("uidvalidity") or 0)
        baseline = int(state.get("lastUid") or 0)
        initialized = bool(state.get("initialized"))
        if not last_valid or last_valid != cur_valid or not initialized:
            # 首次 / 邮箱重建 / 旧状态缺 initialized：只建基线，不把历史邮件弹出来。
            # 不能只信 STATUS 的 UIDNEXT：部分服务器（如武大邮箱）根本不回这个字段，
            # 之前因此基线恒为 0、每轮都当成首次而永远发现不了新邮件。
            uid_next = int(st.get("uidnext") or 0)
            if uid_next > 1:
                baseline = uid_next - 1
            else:
                baseline = _max_uid(M, folder)
            state["uidvalidity"] = cur_valid
            state["lastUid"] = max(0, baseline)
            state["seenUids"] = []
            state["baselineAt"] = int(time.time())
            state["initialized"] = True
            return {"ok": True, "baseline": True, "new": []}

        typ, _ = M.select(folder, readonly=True)
        if typ != "OK":
            raise _ImapError("SELECT 失败")
        typ, data = M.uid("SEARCH", None, "UID %d:*" % (baseline + 1))
        if typ != "OK":
            raise _ImapError("SEARCH 失败")
        uids = []
        if data and data[0]:
            for x in data[0].split():
                try:
                    u = int(x)
                except Exception:
                    continue
                if u > baseline:
                    uids.append(u)
        seen = set(int(x) for x in (state.get("seenUids") or []) if str(x).isdigit())
        uids = sorted(u for u in uids if u not in seen)
        new = []
        for u in uids:
            typ, d = M.uid("FETCH", str(u), "(BODY.PEEK[])")
            if typ != "OK" or not d:
                continue
            raw = None
            for item in d:
                if isinstance(item, tuple) and len(item) >= 2 and isinstance(item[1], (bytes, bytearray)):
                    raw = bytes(item[1])
                    break
            if raw is None:
                continue
            info = _parse_message(raw)
            info["uid"] = u
            new.append(info)
        if uids:
            # 推进基线到本轮看到的最大 UID（即使没取到正文也推进，避免卡住反复拉同一封）
            state["lastUid"] = max(baseline, max(uids))
            state["seenUids"] = sorted(seen | set(uids))[-_SEEN_KEEP:]
        return {"ok": True, "baseline": False, "new": new}
    finally:
        try:
            M.logout()
        except Exception:
            pass


def _judge(ctx, cfg, info):
    """让糯米判断这封邮件是否广告 / 有没有用，返回一句给主人看的提醒。"""
    sender = info.get("from") or "未知发件人"
    subject = info.get("subject") or "(无主题)"
    base_line = "来自 %s，主题「%s」" % (sender, subject)
    if not bool(cfg.get("judge", True)):
        return base_line
    body = (info.get("body") or "").strip()
    prompt = (
        "请判断下面这封邮件对主人有没有用、是不是广告或营销垃圾，"
        "然后用一句第一人称、亲切简短的话告诉主人（不超过40字）：先说来自谁/什么事，再给结论。"
        "只输出这一句话，不要解释，不要加引号。\n\n"
        "发件人：%s\n主题：%s\n正文摘要：\n%s"
    ) % (sender, subject, body[:_BODY_LIMIT])
    r = ctx.chat([
        {"role": "system", "content": "你是糯米，说话简短、亲切、不谄媚；只输出一句给主人看的邮件提醒。"},
        {"role": "user", "content": prompt},
    ], cfg=None)
    if isinstance(r, dict) and r.get("ok") and str(r.get("text") or "").strip():
        say = re.sub(r"\s+", " ", str(r["text"]).strip())
        say = say.strip("\u201c\u201d\"' ")
        return say[:120] or base_line
    return base_line


def _notify_new(ctx, cfg, news):
    """把本轮新邮件合成一条糯米气泡（不发系统通知）。"""
    if not news:
        return
    news = sorted(news, key=lambda x: x.get("uid") or 0)
    if len(news) == 1:
        text = _judge(ctx, cfg, news[0])
    else:
        latest = news[-1]
        text = "有 %d 封新邮件。最新一封：%s" % (len(news), _judge(ctx, cfg, latest))
    ms = max(9000, min(24000, 2200 + len(text) * 60))
    items = [{
        "from": str(it.get("from") or "未知发件人"),
        "subject": str(it.get("subject") or "(无主题)"),
    } for it in news[-5:]]
    ctx.to_pet({
        "kind": "mail", "text": text, "bubble": text, "ms": ms,
        "count": len(news), "items": items,
    })


def _due_slots(state, hm, today, noon, eve):
    """当前时刻应触发的时段（今天还没跑过的 中午/晚上）。纯函数，便于测试。"""
    due = []
    if hm >= noon and state.get("lastNoonDate") != today:
        due.append("noon")
    if hm >= eve and state.get("lastEveningDate") != today:
        due.append("evening")
    return due


def _run_slot(ctx, slot):
    """跑一次检查：读配置→只读检查→落盘→有新邮件就气泡。"""
    cfg = _cfg(ctx)
    if not bool(cfg.get("enable", True)):
        return
    if not (str(cfg.get("address") or "").strip() and ctx.secret_has("authcode")):
        return
    state = _read_json(_data_dir(ctx) / "state.json", {})
    try:
        res = _check_once(ctx, cfg, state)
    except Exception as e:  # noqa: BLE001
        ctx.log("[mail] %s 检查异常：%r" % (slot, e))
        return
    if res.get("ok"):
        _write_json(_data_dir(ctx) / "state.json", state)
        if res.get("new"):
            _notify_new(ctx, cfg, res["new"])
    else:
        ctx.log("[mail] %s 检查未完成：%s" % (slot, res.get("err")))


def _loop(ctx):
    """每天三段：早上=当天第一次打开糯米，中午/晚上按配置时间；其余每分钟巡检。"""
    today = time.strftime("%Y-%m-%d")
    try:
        st = _read_json(_data_dir(ctx) / "state.json", {})
        if st.get("lastMorningDate") != today:
            _run_slot(ctx, "早上")
            st = _read_json(_data_dir(ctx) / "state.json", {})
            st["lastMorningDate"] = today
            _write_json(_data_dir(ctx) / "state.json", st)
    except Exception as e:  # noqa: BLE001
        ctx.log("[mail] 早上检查异常：%r" % (e,))
    while True:
        time.sleep(60)
        try:
            cfg = _cfg(ctx)
            if not bool(cfg.get("enable", True)):
                continue
            now = time.localtime()
            hm = time.strftime("%H:%M", now)
            today = time.strftime("%Y-%m-%d", now)
            noon = str(cfg.get("noonTime") or _DEFAULT_NOON).strip() or _DEFAULT_NOON
            eve = str(cfg.get("eveningTime") or _DEFAULT_EVENING).strip() or _DEFAULT_EVENING
            st = _read_json(_data_dir(ctx) / "state.json", {})
            due = _due_slots(st, hm, today, noon, eve)
            if not due:
                continue
            _run_slot(ctx, "中午" if due[0] == "noon" else "晚上")
            st = _read_json(_data_dir(ctx) / "state.json", {})
            for slot in due:
                st["lastNoonDate" if slot == "noon" else "lastEveningDate"] = today
            _write_json(_data_dir(ctx) / "state.json", st)
        except Exception as e:  # noqa: BLE001
            ctx.log("[mail] 时段巡检异常：%r" % (e,))


def setup(ctx):
    def _tool_check(a):
        cfg = _cfg(ctx)
        state = _read_json(_data_dir(ctx) / "state.json", {})
        try:
            res = _check_once(ctx, cfg, state)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "summary": "检查邮箱失败：%s" % str(e)[:160]}
        if not res.get("ok"):
            return {"ok": False, "summary": res.get("err") or "检查失败"}
        _write_json(_data_dir(ctx) / "state.json", state)
        if res.get("baseline"):
            return {"ok": True, "summary": "已建立基线：邮箱里现有邮件不会提醒，之后有新邮件会告诉你。"}
        news = res.get("new") or []
        if not news:
            return {"ok": True, "summary": "暂时没有新邮件。"}
        _notify_new(ctx, cfg, news)
        lines = ["· %s｜%s" % (it.get("from") or "?", it.get("subject") or "(无主题)")
                 for it in sorted(news, key=lambda x: x.get("uid") or 0)]
        return {"ok": True, "summary": "有 %d 封新邮件：\n%s" % (len(news), "\n".join(lines)[:1200])}

    ctx.register_tool(
        "mail_check",
        "立即检查一次武大邮箱新邮件（IMAP 只读）；有的话让糯米判断是否广告/有用并气泡提醒",
        {"type": "object", "properties": {}, "required": []},
        _tool_check)

    def _on_ready():
        if _STARTED.is_set():
            return
        _STARTED.set()
        threading.Thread(target=_loop, args=(ctx,), daemon=True, name="whalepet-mail-loop").start()

    ctx.on_ready(_on_ready)
