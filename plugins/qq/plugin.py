# -*- coding: utf-8 -*-
"""QQ 消息桥 + 登录态读取（OneBot v11 / NapCat）。

两条线：
  · 消息线（v128）：NapCat 把新消息 POST 过来，转给页面；回话按同样协议发回去。
  · 读取线（v129）：主动调 OneBot 接口看好友、群、最近会话、历史消息；
    再拿 get_cookies 的 skey 算 g_tk，去拉 QQ 空间的好友动态。

登录、扫码、风控都在用户自己的 NapCat 里，这个进程不碰 QQ 客户端内存。
"""
import base64
import hashlib
import html
import json
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

DEFAULTS = {"port": 8720, "api": "http://127.0.0.1:3000", "token": "", "allow": "",
            "autoReply": False, "readOnly": True, "hideSend": True, "qzoneApi": "",
            "qzoneCookie": "",
            # v216 群免打扰：QQ 自身的「消息免打扰」名单不经过 OneBot 暴露，
            # 这里用桌宠侧规则实现。命中群的普通消息不实时推送，但历史仍可主动拉；
            # 被直接 @ 本人一定穿透，@全体默认不穿透（可单独开）。
            "muteAllGroups": False, "muteGroups": "", "muteAtAllBypass": False,
            # v234 LLBot 表情包插件 WebUI：口令留空会自动去常见安装位置找 webui_token.txt
            "stickerWebui": "http://127.0.0.1:3080", "stickerToken": "",
            # v247 收到的 QQ 表情包自动收藏进 LLBot 表情包库（可关）
            "autoSaveStickers": True}

# v200 只读巡检：白名单内的接口才允许调；下面 mark_* 是「吞消息」唯一成因，
# 任何模式都永不注册、永不调用（一调，红点就没了）。
ALLOWED_ACTIONS = {
    "get_login_info", "get_status", "get_friend_list", "get_group_list",
    "get_friend_msg_history", "get_group_msg_history", "get_msg",
    # v213：get_cookies 只取本机登录态凭据用于算 g_tk 读空间，不发消息、不清未读，
    # 属于只读动作；v200 收紧白名单时漏掉会导致只读模式下 qq_qzone 永远被本地拦下。
    "get_cookies",
}
BLACKLIST_ACTIONS = {
    "mark_msg_as_read", "mark_private_msg_as_read", "mark_group_msg_as_read",
    "_mark_all_as_read", "mark_all_as_read", "api/mark_message_as_read",
}

QZONE_URL = ("https://h5.qzone.qq.com/proxy/domain/taotao.qq.com/cgi-bin/"
             "emotion_cgi_msglist_v6?uin=%s&ftype=0&sort=0&pos=0&num=%s&replynum=0"
             "&g_tk=%s&callback=_preloadCallback&code=1&format=jsonp&need_private_comment=1")
# 好友动态（不是单个人的说说列表）：feeds3_html_more 是 H5 空间首页「好友动态」的接口。
QZONE_FRIENDS_URL = ("https://h5.qzone.qq.com/proxy/domain/ic2.qzone.qq.com/cgi-bin/feeds/"
                     "feeds3_html_more?uin=%s&scope=0&filter=all&flag=1&applist=all"
                     "&pagenum=1&aisort=0&format=jsonp&g_tk=%s&callback=_Callback")
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 "
       "(KHTML, like Gecko) Mobile/15E148 MicroMessenger/8.0")


def _sticker_hub_module():
    """插件可能在用户 plugins 目录或内置目录运行，按需把根目录加进 sys.path。"""
    try:
        import sticker_hub
        return sticker_hub
    except Exception:
        import sys
        root = str(Path(__file__).resolve().parents[2])
        if root not in sys.path:
            sys.path.insert(0, root)
        import sticker_hub
        return sticker_hub


def _cfg(ctx):
    c = dict(DEFAULTS)
    c.update(ctx.get_cfg() or {})
    return c


# v214：非文字消息段也要留下可读占位。旧实现把 CQ 码整段删光，
# 导致纯图片、纯 @ 的消息文本为空，在入口被当成 no-text 丢弃（群@提醒因此失效）。
_SEG_PLACE = {
    "image": "[图片]", "face": "[表情]", "record": "[语音]", "video": "[视频]",
    "file": "[文件]", "reply": "[回复]", "json": "[卡片]", "forward": "[合并转发]",
    "poke": "[戳一戳]", "redbag": "[红包]", "gift": "[礼物]", "voice": "[语音]",
    "video_file": "[视频]", "mface": "[表情包]", "marketface": "[表情包]",
}


def _at_text(data, self_id=""):
    qq = str((data or {}).get("qq") or "")
    if qq in ("all", "@all"):
        return "@全体成员"
    if self_id and qq == str(self_id):
        return "@我"
    return ("@" + qq) if qq else ""


def _clean_face_summary(v):
    """表情包摘要/商城表情名清理成短标签。"""
    s = html.unescape(str(v or "")).strip()
    s = s.strip("[]【】()（） \"'")
    return s[:24]


def _is_one(v):
    return str(v or "").strip().lower() in ("1", "true", "yes")


def _is_face_image(data):
    """OneBot/LLBot 里 picElement.picSubType=1 的图片就是 QQ 收藏表情（表情包）。"""
    if not isinstance(data, dict):
        return False
    for k in ("subType", "sub_type", "subtype", "picSubType"):
        if k in data and _is_one(data.get(k)):
            return True
    return False


def _is_face_segment(seg):
    if not isinstance(seg, dict):
        return False
    typ = seg.get("type")
    if typ in ("mface", "marketface"):
        return True
    return typ == "image" and _is_face_image(seg.get("data") or {})


def _face_label(summary=""):
    s = _clean_face_summary(summary)
    return "[表情包" + (("：" + s) if s else "") + "]"


def _cq_attrs(body):
    """解析 CQ 码属性（key 统一小写）；值做 HTML/URL 解码。"""
    out = {}
    s = str(body or "")
    if "," in s:
        s = s[s.find(",") + 1:]
    s = s.rstrip("]")
    for part in s.split(","):
        if "=" not in part:
            continue
        k, v = part.split("=", 1)
        k = k.strip().lower()
        if k:
            out[k] = html.unescape(urllib.parse.unquote(v.strip()))
    return out


def _seg_text(seg, self_id=""):
    if not isinstance(seg, dict):
        return ""
    typ = seg.get("type")
    data = seg.get("data") or {}
    if typ == "text":
        return str(data.get("text") or "")
    if typ == "at":
        return _at_text(data, self_id)
    if typ == "image" and _is_face_image(data):
        return _face_label(data.get("summary") or data.get("text") or "")
    if typ in ("mface", "marketface"):
        return _face_label(data.get("summary") or data.get("text") or data.get("name") or "")
    return _SEG_PLACE.get(typ, "")


def _cq_text(match, self_id=""):
    """字符串形态的 CQ 码（raw_message）转同样的占位/表情包标签。"""
    typ = match.group(1)
    body = match.group(0)
    if typ == "at":
        qm = re.search(r"qq=([^,\]\s]+)", body)
        return _at_text({"qq": qm.group(1) if qm else ""}, self_id)
    attrs = _cq_attrs(body)
    if typ == "image" and _is_one(attrs.get("subtype") or attrs.get("sub_type")
                                 or attrs.get("picsubtype")):
        return _face_label(attrs.get("summary") or attrs.get("text") or "")
    if typ in ("mface", "marketface"):
        return _face_label(attrs.get("summary") or attrs.get("text") or attrs.get("name") or "")
    return _SEG_PLACE.get(typ, "")


def _text_of(ev, self_id=""):
    raw = ev.get("raw_message") or ""
    msg = ev.get("message")
    if isinstance(msg, list):
        parts = [_seg_text(seg, self_id) for seg in msg]
        joined = "".join(parts).strip()
        raw = joined or raw
    elif isinstance(msg, str) and msg:
        raw = msg
    raw = re.sub(r"\[CQ:([A-Za-z0-9_]+)(?:,[^\]]*)?\]",
                 lambda m: _cq_text(m, self_id), str(raw))
    return raw.strip()[:400]


def _media_items_of(ev):
    """从 OneBot 事件里抠出图片/表情包地址，保留类型标记。

    返回 [{url, type, sticker, summary}]，兼容数组段和 raw_message CQ 码。
    收藏表情图片（image.subType=1）和商城/超级表情（mface）标记为 sticker=True，
    普通聊天图片 sticker=False。
    """
    items = []

    def add(u, typ="image", sticker=False, summary=""):
        u = html.unescape(str(u or "").strip()).replace("\\/", "/")
        if not u:
            return
        if (not u.startswith(("http://", "https://", "base64://", "data:image/"))
                or len(u) >= 4000000):
            return
        if any(x.get("url") == u for x in items):
            # 同一张图同时出现在 raw_message 和数组段时，保留带表情包标记的那条。
            if sticker:
                for x in items:
                    if x.get("url") == u:
                        x["sticker"] = True
                        x["type"] = typ
                        if summary and not x.get("summary"):
                            x["summary"] = _clean_face_summary(summary)
            return
        items.append({"url": u, "type": typ, "sticker": bool(sticker),
                      "summary": _clean_face_summary(summary)})

    if not isinstance(ev, dict):
        return items
    segs = ev.get("message")
    if isinstance(segs, list):
        for seg in segs:
            if not isinstance(seg, dict):
                continue
            typ = seg.get("type")
            if typ not in ("image", "mface", "marketface"):
                continue
            d = seg.get("data") if isinstance(seg.get("data"), dict) else {}
            is_face = typ in ("mface", "marketface") or _is_face_image(d)
            add(d.get("url") or d.get("file"), typ=typ, sticker=is_face,
                summary=d.get("summary") or d.get("text") or d.get("name") or "")
    raw = str(ev.get("raw_message") or "")
    for block in re.finditer(r"\[CQ:(image|mface|marketface),([^\]]*)\]", raw):
        typ = block.group(1)
        attrs = _cq_attrs(block.group(2))
        is_face = typ in ("mface", "marketface") or _is_one(
            attrs.get("subtype") or attrs.get("sub_type") or attrs.get("picsubtype"))
        src = attrs.get("url") or attrs.get("file") or ""
        add(src, typ=typ, sticker=is_face,
            summary=attrs.get("summary") or attrs.get("text") or attrs.get("name") or "")
    return items[:6]


def _image_urls_of(ev):
    """从 OneBot 消息事件里抠出图片/表情包地址（数组段 / CQ 码两种形态），供存表情包用。"""
    return [x["url"] for x in _media_items_of(ev)]


def _sticker_items_of(ev):
    """只取消息里的表情包项（收藏表情/商城表情），普通图片不算。"""
    return [x for x in _media_items_of(ev) if x.get("sticker")]


def qzone_image_urls(pic, limit=9):
    """从 QQ 空间说说的 pic 字段抠出真实图片地址。

    空间接口给的不是简单字符串，而是含 url1/url2/url3/bigurl 的对象；
    以前只数了个个数就把地址丢了，这里留下来给「看图」工具用。
    """
    urls = []

    def add(u):
        u = html.unescape(str(u or '').strip()).replace('\\/', '/')
        if u.startswith('//'):
            u = 'https:' + u
        if u.startswith(('http://', 'https://')) and u not in urls:
            urls.append(u)

    if isinstance(pic, dict):
        pic = [pic]
    if not isinstance(pic, list):
        return []
    for item in pic:
        if isinstance(item, str):
            add(item)
            continue
        if not isinstance(item, dict):
            continue
        for k in ('url3', 'bigurl', 'url2', 'url1', 'url', 'imageUrl', 'picUrl'):
            if item.get(k):
                add(item[k])
        if len(urls) >= limit:
            break
    return urls[:limit]


def _allowed(cfg, ev):
    allow = [x.strip() for x in str(cfg.get("allow") or "").replace("，", ",").split(",") if x.strip()]
    if not allow:
        return True
    return str(ev.get("user_id")) in allow or str(ev.get("group_id")) in allow


def _id_set(raw):
    """逗号/空白/中文逗号分隔的 QQ 号、群号集合。"""
    return {x for x in re.split(r"[,，\s]+", str(raw or "")) if x}


def _at_flags(ev, self_id=""):
    """返回 (是否直接@我, 是否@全体)。数组消息段和 CQ 码字符串两种形态都认。"""
    at_me = at_all = False
    segs = ev.get("message")
    if isinstance(segs, list):
        for seg in segs:
            if isinstance(seg, dict) and seg.get("type") == "at":
                qq = str((seg.get("data") or {}).get("qq") or "")
                if qq in ("all", "@all"):
                    at_all = True
                elif self_id and qq == str(self_id):
                    at_me = True
    else:
        raw = str(ev.get("raw_message") or "")
        if re.search(r"\[CQ:at,qq=(?:all|@all)\b", raw):
            at_all = True
        if self_id and re.search(r"\[CQ:at,qq=%s\b" % re.escape(str(self_id)), raw):
            at_me = True
    return at_me, at_all


def _mute_reason(cfg, gid, at_me, at_all):
    """命中群免打扰返回原因串（"all"/"list"），否则返回 ""。

    @我永远穿透；@全体仅在 muteAtAllBypass 打开时穿透，避免大群 @全体 把免打扰冲垮。
    """
    if at_me:
        return ""
    if at_all and bool(cfg.get("muteAtAllBypass", False)):
        return ""
    if bool(cfg.get("muteAllGroups", False)):
        return "all"
    if str(gid or "") and str(gid) in _id_set(cfg.get("muteGroups")):
        return "list"
    return ""


SUMMARY_LIMIT = 50
SUMMARY_PENDING_TTL = 1800


def qq_msg_time(msg):
    """OneBot v11 通常是秒级时间戳；兼容个别实现给毫秒。"""
    if not isinstance(msg, dict):
        return 0.0
    raw = msg.get("time")
    if raw is None:
        raw = msg.get("timestamp")
    try:
        t = float(raw or 0)
    except (TypeError, ValueError):
        return 0.0
    if t > 1e12:
        t /= 1000.0
    return t


def qq_msg_id(msg):
    if not isinstance(msg, dict):
        return ""
    mid = msg.get("id")
    if mid is None:
        mid = msg.get("message_id")
    if mid is None:
        mid = msg.get("msg_id")
    mid = str(mid or "").strip()
    if mid:
        return mid
    # 极少数历史实现不回 message_id；用时间/发送者/正文生成稳定指纹，仅用于水位比较。
    basis = "|".join([
        str(qq_msg_time(msg)),
        str((msg.get("sender") or {}).get("user_id") or msg.get("user_id") or ""),
        str(msg.get("text") or ""),
    ])
    return "fp:" + hashlib.sha1(basis.encode("utf-8", "replace")).hexdigest()[:20]


def normalize_qq_messages(data, self_id=""):
    """把 OneBot 历史返回统一成按时间升序、去重的轻量结构。"""
    if isinstance(data, dict):
        raw = data.get("messages")
        if raw is None:
            raw = data.get("data")
    else:
        raw = data
    if not isinstance(raw, list):
        return []
    by_id = {}
    for m in raw:
        if not isinstance(m, dict):
            continue
        text = _text_of({"message": m.get("message"), "raw_message": m.get("raw_message")}, self_id)
        if not text:
            continue
        sender = m.get("sender") if isinstance(m.get("sender"), dict) else {}
        mid = qq_msg_id(m)
        item = {
            "id": mid,
            "time": qq_msg_time(m),
            "userId": str(m.get("user_id") or sender.get("user_id") or ""),
            "name": str(sender.get("card") or sender.get("nickname") or m.get("user_id") or "?"),
            "text": text,
        }
        # 同一消息重复出现时保留信息更完整的后一条。
        by_id[mid] = item
    return sorted(by_id.values(), key=lambda x: (x["time"], x["id"]))


def select_summary_window(messages, cursor=None, limit=SUMMARY_LIMIT):
    """选择“上次成功总结之后”的消息。

    返回 gap=True 表示旧水位不在最近一批里，中间可能有未拉全的消息；此时不能
    静默把水位跳到最新。首次无水位时只覆盖最近 limit 条，这是用户已确认的默认。
    """
    try:
        limit = max(1, min(int(limit or SUMMARY_LIMIT), SUMMARY_LIMIT))
    except (TypeError, ValueError):
        limit = SUMMARY_LIMIT
    msgs = list(messages or [])
    total = len(msgs)
    cur = cursor if isinstance(cursor, dict) else None
    last_id = str((cur or {}).get("lastMessageId") or "").strip()
    last_time = float((cur or {}).get("lastTime") or 0)

    if not cur or not last_id:
        items = msgs[-limit:]
        return {
            "items": items, "initial": True, "gap": total > limit,
            "truncated": total > limit, "cursorFound": False,
            "committable": bool(items), "timeFallback": False,
            "reason": "initial",
        }

    idx = None
    for i, m in enumerate(msgs):
        if str(qq_msg_id(m) or "") == last_id:
            idx = i
            break

    if idx is not None:
        items = msgs[idx + 1:]
        return {
            "items": items[-limit:], "initial": False, "gap": False,
            "truncated": len(items) > limit, "cursorFound": True,
            "committable": len(items) <= limit, "timeFallback": False,
            "reason": "after_id",
        }

    # 接口只返回最近 limit 条；若最旧一条仍明显新于水位时间，说明水位之前可能
    # 还有大量消息把旧游标挤出窗口。
    if len(msgs) >= limit and msgs and qq_msg_time(msgs[0]) > last_time + 1:
        return {
            "items": msgs[-limit:], "initial": False, "gap": True,
            "truncated": True, "cursorFound": False,
            "committable": False, "timeFallback": False,
            "reason": "cursor_before_window",
        }

    # 消息被撤回/ID 缺失但时间仍在窗口内：按时间过滤。同一秒的边界消息可能重复，
    # 重复总结比漏掉更安全，因此保留 time >= lastTime 的消息。
    items = [m for m in msgs if qq_msg_time(m) >= last_time] if last_time else msgs
    return {
        "items": items[-limit:], "initial": False, "gap": False,
        "truncated": len(items) > limit, "cursorFound": False,
        "committable": len(items) <= limit, "timeFallback": True,
        "reason": "time_fallback",
    }


def format_qq_time(t):
    try:
        return time.strftime("%m-%d %H:%M", time.localtime(float(t))) if t else "时间未知"
    except Exception:  # noqa: BLE001
        return "时间未知"


class QQSummaryCursorStore:
    """每个群/私聊一个总结水位；只存消息定位，不存聊天正文。"""

    VERSION = 1

    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.RLock()
        self.data = {"version": self.VERSION, "cursors": {}}
        self.pending = {}
        self.load()

    @staticmethod
    def key(kind, peer_id):
        kind = "group" if str(kind or "").lower() == "group" else "private"
        return "%s:%s" % (kind, str(peer_id or "").strip())

    def load(self):
        with self.lock:
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                cursors = raw.get("cursors") if isinstance(raw, dict) else None
                if isinstance(cursors, dict):
                    clean = {}
                    for k, v in cursors.items():
                        if not isinstance(v, dict):
                            continue
                        mid = str(v.get("lastMessageId") or "").strip()
                        if not mid:
                            continue
                        clean[str(k)] = {
                            "lastMessageId": mid,
                            "lastTime": float(v.get("lastTime") or 0),
                            "updatedAt": int(v.get("updatedAt") or 0),
                            "lastSummaryAt": int(v.get("lastSummaryAt") or 0),
                            "count": int(v.get("count") or 0),
                        }
                    self.data = {"version": self.VERSION, "cursors": clean}
            except FileNotFoundError:
                pass
            except Exception:  # noqa: BLE001
                # 损坏文件不阻断 QQ 读取；保留现场为 .corrupt 后重建。
                try:
                    if self.path.exists():
                        self.path.replace(self.path.with_suffix(".corrupt.json"))
                except Exception:  # noqa: BLE001
                    pass

    def save_locked(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    def get(self, key):
        with self.lock:
            v = self.data.get("cursors", {}).get(key)
            return dict(v) if isinstance(v, dict) else None

    def issue(self, key, selection):
        with self.lock:
            self._cleanup_pending_locked()
            items = (selection or {}).get("items") or []
            if not items:
                return ""
            last = items[-1]
            token = secrets.token_hex(10)
            now = int(time.time() * 1000)
            self.pending[token] = {
                "key": key,
                "lastMessageId": str(qq_msg_id(last) or ""),
                "lastTime": float(qq_msg_time(last) or 0),
                "count": len(items),
                "gap": bool((selection or {}).get("gap")),
                "initial": bool((selection or {}).get("initial")),
                "createdAt": now,
            }
            return token

    def _cleanup_pending_locked(self):
        now = int(time.time() * 1000)
        expired = [t for t, v in self.pending.items()
                   if now - int(v.get("createdAt") or 0) > SUMMARY_PENDING_TTL * 1000]
        for t in expired:
            self.pending.pop(t, None)

    def commit(self, token, allow_gap=False):
        with self.lock:
            rec = self.pending.get(str(token or ""))
            if not rec:
                raise ValueError("提交令牌不存在或已过期，请重新拉取增量消息")
            if rec.get("gap") and not bool(allow_gap):
                raise ValueError("这段消息存在未覆盖缺口；需用户明确同意只按最近内容重置水位")
            now = int(time.time() * 1000)
            key = str(rec.get("key") or "")
            self.data.setdefault("cursors", {})[key] = {
                "lastMessageId": rec["lastMessageId"],
                "lastTime": float(rec.get("lastTime") or 0),
                "updatedAt": now,
                "lastSummaryAt": now,
                "count": int(rec.get("count") or 0),
            }
            self.save_locked()
            # 保留令牌一小段时间，模型/网络重试同一提交时幂等成功。
            rec["committedAt"] = now
            return dict(self.data["cursors"][key])


def cursor_path_for_ctx(ctx):
    settings_path = getattr(getattr(ctx, "host", None), "settings_path", None)
    if settings_path:
        return Path(settings_path).parent / "qq_summary_cursors.json"
    appdata = os.environ.get("APPDATA") or str(Path.home())
    return Path(appdata) / "WhalePet" / "qq_summary_cursors.json"


def archive_path_for_ctx(ctx):
    settings_path = getattr(getattr(ctx, "host", None), "settings_path", None)
    if settings_path:
        return Path(settings_path).parent / "qq_messages.jsonl"
    appdata = os.environ.get("APPDATA") or str(Path.home())
    return Path(appdata) / "WhalePet" / "qq_messages.jsonl"


class QQMessageArchive:
    """QQ 实时消息本地留档（append-only JSONL，最多保留最近 2000 条）。

    只归档插件运行后实际收到的新消息，不读取 QQ 本地加密库。
    """

    VERSION = 1
    MAX_RECORDS = 2000

    def __init__(self, path, max_records=MAX_RECORDS):
        self.path = Path(path)
        self.max_records = max(1, int(max_records or self.MAX_RECORDS))
        self.lock = threading.RLock()
        self.records = []
        self.load()

    def load(self):
        with self.lock:
            try:
                lines = self.path.read_text(encoding="utf-8").splitlines()
            except FileNotFoundError:
                return
            except Exception:  # noqa: BLE001
                return
            records = []
            for line in lines[-self.max_records:]:
                try:
                    rec = json.loads(line)
                except Exception:  # noqa: BLE001
                    continue
                item = self._normalize(rec)
                if item:
                    records.append(item)
            self.records = records[-self.max_records:]

    @staticmethod
    def _kind(kind):
        return "group" if str(kind or "").lower() == "group" else "private"

    def _normalize(self, rec):
        if not isinstance(rec, dict):
            return None
        kind = self._kind(rec.get("kind"))
        peer_id = str(rec.get("peerId") or "").strip()
        text = str(rec.get("text") or "").strip()[:400]
        media = []
        for item in (rec.get("media") or [])[:6]:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url") or "").strip()
            if not url.startswith(("http://", "https://")) or len(url) > 2000:
                continue
            media.append({
                "url": url,
                "type": str(item.get("type") or "image"),
                "sticker": bool(item.get("sticker")),
                "summary": str(item.get("summary") or "")[:40],
            })
        if not peer_id or (not text and not media):
            return None
        try:
            ts = float(rec.get("time") or 0)
        except (TypeError, ValueError):
            ts = 0.0
        return {
            "time": ts,
            "kind": kind,
            "peerId": peer_id,
            "peerName": str(rec.get("peerName") or peer_id)[:80],
            "senderId": str(rec.get("senderId") or "")[:40],
            "senderName": str(rec.get("senderName") or "?")[:80],
            "msgId": str(rec.get("msgId") or "")[:80],
            "text": text,
            "media": media,
        }

    def append(self, rec):
        item = self._normalize(rec)
        if not item:
            return False
        with self.lock:
            # 同一消息重投/重试不重复写。
            if item.get("msgId"):
                for old in reversed(self.records[-20:]):
                    if (old.get("kind") == item["kind"] and old.get("peerId") == item["peerId"]
                            and old.get("msgId") == item["msgId"]):
                        return False
            self.records.append(item)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if len(self.records) > self.max_records:
                self.records = self.records[-self.max_records:]
                self._rewrite_locked()
            else:
                with self.path.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(item, ensure_ascii=False) + "\n")
        return True

    def _rewrite_locked(self):
        tmp = self.path.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as handle:
            for item in self.records:
                handle.write(json.dumps(item, ensure_ascii=False) + "\n")
        os.replace(tmp, self.path)

    def count(self):
        with self.lock:
            return len(self.records)

    def recent(self, kind, peer_id, limit=15):
        kind = self._kind(kind)
        peer_id = str(peer_id or "").strip()
        limit = max(1, min(200, int(limit or 15)))
        with self.lock:
            rows = [dict(x) for x in self.records
                    if x.get("kind") == kind and x.get("peerId") == peer_id]
        return rows[-limit:]

    def latest_media(self):
        with self.lock:
            for rec in reversed(self.records):
                for item in reversed(rec.get("media") or []):
                    if item.get("url"):
                        out = dict(item)
                        out["kind"] = rec.get("kind")
                        out["peerId"] = rec.get("peerId")
                        out["senderName"] = rec.get("senderName")
                        out["time"] = rec.get("time")
                        return out
        return None

    @staticmethod
    def format_lines(records):
        return ["[%s] %s：%s" % (
            format_qq_time(r.get("time")),
            str(r.get("senderName") or r.get("peerName") or "?"),
            str(r.get("text") or "")[:200]) for r in (records or [])]
def gtk(skey):
    """QQ 空间接口要的 g_tk：skey/p_skey 的经典 hash。"""
    h = 5381
    for ch in str(skey or ""):
        h += (h << 5) + ord(ch)
    return h & 0x7FFFFFFF


def cookie_value(cookie, key):
    m = re.search(r"(?:^|;)\s*%s=([^;]+)" % re.escape(key), str(cookie or ""))
    return m.group(1).strip() if m else ""


def normalize_cookies(raw):
    """OneBot 实现可能返回 Cookie 字符串、dict 或 Chromium 风格 cookie 列表。"""
    if not raw:
        return ""
    if isinstance(raw, str):
        return raw.strip()
    if isinstance(raw, dict):
        # 有些实现把 cookie 放在 {"cookies": "..."}，有些直接把键值摊在 data 里。
        if "cookies" in raw and not any(k in raw for k in ("p_skey", "skey", "p_uin")):
            return normalize_cookies(raw.get("cookies"))
        return "; ".join("%s=%s" % (k, v) for k, v in raw.items()
                         if k not in ("bkn", "g_tk") and v is not None)
    if isinstance(raw, list):
        pairs = []
        for it in raw:
            if isinstance(it, dict) and it.get("name"):
                pairs.append("%s=%s" % (it.get("name"), it.get("value") or ""))
        return "; ".join(pairs)
    return str(raw)


def is_not_logged_in_error(text):
    """v240：LLBot 的 get_cookies 在协议端离线/未登录时会报 Direct client not logged in。

    此时 get_login_info 仍可能返回缓存昵称，看起来像“QQ 登录正常”，但空间侧拿不到
    会话，不是缺 Cookie。识别出来给出准确原因，别让用户去手动翻空间 Cookie。
    """
    t = str(text or "").lower()
    return any(k in t for k in (
        "direct client not logged in", "not logged in", "未登录", "登录已失效",
        "offline", "dropped", "connection closed", "disconnected", "未连接", "连接断开",
        "session expired", "relogin", "重新登录"))


def qzone_auth(cookie, bkn=""):
    """返回 (g_tk, skey, p_uin)；优先用 qzone 域的 p_skey 现算 g_tk。

    OneBot 的 bkn 常由普通 skey（而非 p_skey）算出，例如 LLBot 的 get_cookies；
    拿它访问空间会被拒绝（403），所以只有 cookie 里没有可用 skey 时才退回 bkn。
    """
    skey = cookie_value(cookie, "p_skey") or cookie_value(cookie, "skey")
    uin = cookie_value(cookie, "p_uin") or cookie_value(cookie, "uin")
    if uin and not str(uin).startswith("o") and str(uin).isdigit():
        uin = "o" + uin
    g_tk = str(gtk(skey)) if skey else str(bkn or "").strip()
    return g_tk, skey, uin


def _jsonp(text):
    s = str(text or "").strip()
    m = re.search(r"^[^(]*\(\s*(.*?)\s*\)\s*;?\s*$", s, re.S)
    if m:
        s = m.group(1)
    try:
        return json.loads(s)
    except Exception:
        return None


def _js_skip_string(s, i):
    """s[i] 是引号，返回闭合引号后的下标（处理反斜杠转义）。"""
    q = s[i]
    i += 1
    n = len(s)
    while i < n:
        c = s[i]
        if c == "\\":
            i += 2
            continue
        if c == q:
            return i + 1
        i += 1
    return n


def _js_skip_balanced(s, i):
    """s[i] 是 { 或 [，返回配对闭合后的下标。"""
    stack = []
    n = len(s)
    while i < n:
        c = s[i]
        if c in "'\"":
            i = _js_skip_string(s, i)
            continue
        if c in "{[":
            stack.append("}" if c == "{" else "]")
        elif c in "}]":
            if stack and c == stack[-1]:
                stack.pop()
            elif not stack:
                return i + 1
            if not stack:
                return i + 1
        i += 1
    return n


def _js_unescape(raw):
    out = []
    i = 0
    n = len(raw)
    while i < n:
        c = raw[i]
        if c != "\\":
            out.append(c)
            i += 1
            continue
        i += 1
        if i >= n:
            break
        e = raw[i]
        i += 1
        if e in ("x", "u"):
            width = 2 if e == "x" else 4
            hx = raw[i:i + width]
            if len(hx) == width and all(ch in "0123456789abcdefABCDEF" for ch in hx):
                cp = int(hx, 16)
                i += width
                # UTF-16 代理对：\uD83D\uDE00 合成一个字符
                if e == "u" and 0xD800 <= cp <= 0xDBFF and raw[i:i + 2] == "\\u":
                    low_hex = raw[i + 2:i + 6]
                    if len(low_hex) == 4 and all(ch in "0123456789abcdefABCDEF" for ch in low_hex):
                        low = int(low_hex, 16)
                        if 0xDC00 <= low <= 0xDFFF:
                            cp = 0x10000 + ((cp - 0xD800) << 10) + (low - 0xDC00)
                            i += 6
                try:
                    out.append(chr(cp))
                except ValueError:
                    out.append("?")
            else:
                out.append(e)
            continue
        mapping = {"n": "\n", "r": "\r", "t": "\t", "b": "\b", "f": "\f", "v": "\v", "0": "\0"}
        if e in mapping:
            out.append(mapping[e])
        elif e in ("'", '"', "\\", "/"):
            out.append(e)
        else:
            out.append(e)
    return "".join(out)


def _js_top_fields(obj_src):
    """只读 JS 对象字面量的第一层字段；嵌套值跳过，不执行任何脚本。"""
    out = {}
    s = str(obj_src or "")
    n = len(s)
    if not s.startswith("{"):
        return out
    i = 1
    while i < n - 1:
        while i < n and s[i] in " \t\r\n,":
            i += 1
        if i >= n - 1 or s[i] == "}":
            break
        if s[i] in "'\"":
            end = _js_skip_string(s, i)
            key = _js_unescape(s[i + 1:end - 1])
            i = end
        else:
            m = re.match(r"[A-Za-z_$][\w$]*", s[i:])
            if not m:
                i += 1
                continue
            key = m.group(0)
            i += len(key)
        while i < n and s[i] in " \t\r\n":
            i += 1
        if i >= n or s[i] != ":":
            continue
        i += 1
        while i < n and s[i] in " \t\r\n":
            i += 1
        if i >= n:
            break
        c = s[i]
        if c in "'\"":
            end = _js_skip_string(s, i)
            inner = s[i + 1:end - 1]
            # 多数顶层字段是字符串；只有 html/title 等长文本才需要解码，解码统一处理即可
            out[key] = _js_unescape(inner)
            i = end
        elif c in "{[":
            end = _js_skip_balanced(s, i)
            out[key] = None
            i = end
        else:
            j = i
            while j < n and s[j] not in ",}":
                if s[j] in "'\"":
                    j = _js_skip_string(s, j)
                elif s[j] in "{[":
                    j = _js_skip_balanced(s, j)
                else:
                    j += 1
            raw = s[i:j].strip()
            if raw == "true":
                out[key] = True
            elif raw == "false":
                out[key] = False
            elif raw in ("null", "undefined"):
                out[key] = None
            else:
                out[key] = raw
            i = j
    return out


def _js_feed_array(s, start):
    """s[start] 是 [，按第一层元素切出所有 {...} 片段（支持嵌套对象/字符串）。"""
    items = []
    i = start + 1
    n = len(s)
    while i < n:
        while i < n and s[i] in " \t\r\n,":
            i += 1
        if i >= n or s[i] == "]":
            break
        if s[i] == "{":
            end = _js_skip_balanced(s, i)
            items.append(s[i:end])
            i = end
        elif s[i] in "'\"":
            i = _js_skip_string(s, i)
        elif s[i] in "{[":
            i = _js_skip_balanced(s, i)
        else:
            while i < n and s[i] not in ",]":
                i += 1
    return items


class _QzoneFeedHTMLParser(HTMLParser):
    """从好友动态 item.html 里取正文/转发语和图片，不把点赞评论区混进正文。"""
    VOID = {"img", "br", "hr", "input", "meta", "link", "source"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.txt = []
        self.info = []
        self.images = []

    def _has_class(self, name):
        return any(name in classes for _tag, classes in self.stack)

    def _has_tag(self, tag):
        return any(t == tag for t, _classes in self.stack)

    def _add_image(self, attrs):
        if not (self._has_class("img-box") or self._has_class("img-item")
                or self._has_class("video-box") or self._has_class("photo-box")):
            return
        u = (attrs.get("src") or attrs.get("data-src") or attrs.get("data-originurl")
             or attrs.get("data-url") or "").strip()
        if not u:
            return
        u = html.unescape(u.replace("\\/", "/"))
        if not u.startswith(("http://", "https://")):
            return
        if "/ac/" in u or "qzonestyle.gtimg.cn" in u or "qlogo" in u:
            return
        if u not in self.images:
            self.images.append(u)

    def handle_starttag(self, tag, attrs):
        d = dict(attrs or [])
        classes = (d.get("class") or "").split()
        if tag in self.VOID:
            if tag == "img":
                self._add_image(d)
            elif tag == "br":
                if self._has_class("txt-box"):
                    self.txt.append("\n")
                elif self._has_class("f-info"):
                    self.info.append(" ")
            return
        self.stack.append((tag, classes))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag in self.VOID:
            return
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if not data or self._has_class("qzonestyle") or self._has_tag("script") or self._has_tag("style"):
            return
        if self._has_class("txt-box") or self._has_class("txt-box-title"):
            self.txt.append(data)
        elif self._has_class("f-info") or self._has_class("f-ct-text"):
            self.info.append(data)


def _feed_clean(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def _extract_qzone_feed_html(raw_html):
    p = _QzoneFeedHTMLParser()
    try:
        p.feed(str(raw_html or ""))
        p.close()
    except Exception:
        pass
    raw_text = " ".join(p.txt)
    info_text = " ".join(p.info)
    text = _feed_clean(raw_text)
    info = _feed_clean(info_text)
    if info and info not in text:
        text = (info + " " + text).strip()
    had_url = bool(re.search(r"https?://", text))
    text = _feed_clean(re.sub(r"https?://\S+", "", text))
    if not text and had_url:
        text = "分享了一个链接"
    if not text and p.images:
        text = "分享了图片"
    imgs = p.images[:9]
    return text[:600], imgs


def _qzone_feed_time(fields):
    raw = fields.get("abstime") or fields.get("feedstime") or fields.get("time") or ""
    try:
        ts = float(str(raw).strip())
        if ts > 1e12:
            ts /= 1000.0
        if ts > 1e8:
            return time.strftime("%m-%d %H:%M", time.localtime(ts))
    except Exception:
        pass
    s = _feed_clean(raw)
    # feedstime 形如 "12-21 09:30"；截掉多余字段
    m = re.search(r"(?:\d{4}-)?\d{1,2}-\d{1,2}\s+\d{1,2}:\d{2}", s)
    if m:
        return m.group(0)
    m = re.search(r"\d{1,2}:\d{2}", s)
    return m.group(0) if m else s[:24]


def parse_qzone_friends(text):
    """解析 feeds3_html_more 返回（JS 字面量，也兼容 JSON）；返回 (feeds, err)。"""
    raw = str(text or "").strip()
    if not raw:
        return [], "好友动态返回为空"
    m = re.search(r"^[^(]*\(\s*(.*?)\s*\)\s*;?\s*$", raw, re.S)
    js = m.group(1).strip() if m else raw
    data_obj = None
    try:
        data_obj = json.loads(js)
    except Exception:
        data_obj = None
    if isinstance(data_obj, dict):
        code = data_obj.get("code")
        if code not in (0, None, "0"):
            return [], "好友动态返回 code=%s %s" % (code, data_obj.get("message") or "")
        inner = data_obj.get("data")
        items = inner.get("data") if isinstance(inner, dict) else (inner if isinstance(inner, list) else [])
        raw_items = []
        for it in items if isinstance(items, list) else []:
            if isinstance(it, dict):
                raw_items.append(it)
    else:
        cm = re.search(r"(?:^|[,{\s])[\"']?code[\"']?\s*:\s*(-?\d+)", js)
        if cm and int(cm.group(1)) not in (0,):
            mm = re.search(r"[\"']?message[\"']?\s*:\s*(['\"])(.*?)\1", js)
            return [], "好友动态返回 code=%s %s" % (cm.group(1), _feed_clean(mm.group(2)) if mm else "")
        main_m = re.search(r"\bmain\s*:\s*\{", js)
        pos = main_m.start() if main_m else 0
        am = re.search(r",\s*data\s*:\s*\[", js[pos:])
        if not am:
            am = re.search(r"(?:^|[,{\s])[\"']?data[\"']?\s*:\s*\[", js)
            arr_start = am.end() - 1 if am else -1
        else:
            arr_start = pos + am.end() - 1
        if arr_start < 0 or arr_start >= len(js) or js[arr_start] != "[":
            return [], "好友动态返回格式没看懂"
        raw_items = _js_feed_array(js, arr_start)
    feeds = []
    for it in raw_items:
        if isinstance(it, dict):
            fields = it
            raw_html = it.get("html") or ""
        else:
            fields = _js_top_fields(it)
            raw_html = fields.get("html") or ""
        uin = str(fields.get("uin") or fields.get("uid") or "").strip()
        name = _feed_clean(fields.get("nickname") or fields.get("remark") or fields.get("name") or "")
        appid = str(fields.get("appid") or "").strip()
        # 广告位/系统推荐的 uin 为 0 或没有昵称，跳过，避免“好友动态”里混广告
        if not uin or uin == "0" or not name:
            continue
        if appid in ("6600",) and not raw_html:
            continue
        text_one, imgs = _extract_qzone_feed_html(raw_html)
        if not text_one:
            direct = _feed_clean(fields.get("content") or fields.get("summary") or fields.get("title") or "")
            text_one = _feed_clean(re.sub(r"https?://\S+", "", direct))
        if not text_one and not imgs:
            text_one = "分享了一条动态"
        feeds.append({
            "uin": uin,
            "name": name,
            "time": _qzone_feed_time(fields),
            "text": text_one,
            "images": imgs,
        })
    return feeds, ""


def setup(ctx):
    def conf():
        return _cfg(ctx)

    def call(action, params=None, timeout=10):
        """调 OneBot HTTP API，返回 (ok, data|err)。每次读配置，改地址立刻生效。"""
        if action in BLACKLIST_ACTIONS:
            return False, "该接口被永久禁用（会吞掉未读红点）"
        ro = bool(conf().get("readOnly", True))
        if ro and action not in ALLOWED_ACTIONS:
            return False, "只读模式下不允许调该接口"
        base = str(conf().get("api") or "").rstrip("/")
        if not base:
            return False, "没有配 LLOneBot 接口地址"
        token = str(conf().get("token") or "").strip()
        hdr = {"Authorization": "Bearer " + token} if token else {}
        try:
            r = ctx.http_post(base + "/" + action, params or {}, headers=hdr, timeout=timeout)
        except Exception as e:      # noqa: BLE001
            return False, "连不上 LLOneBot：%s" % str(e)[:100]
        if not isinstance(r, dict):
            return False, "接口返回看不懂"
        status_ok = r.get("status") in ("ok", "async")
        ret_ok = r.get("retcode") in (0, None)
        if not (status_ok and ret_ok):
            return False, "LLOneBot 说：%s（retcode %s）" % (
                r.get("message") or r.get("wording") or r.get("msg") or "失败",
                r.get("retcode"))
        return True, r.get("data")

    def send_result(to, text):
        """真正调 OneBot 发送；返回 (ok, detail)，失败时保留协议端原因。"""
        to = to if isinstance(to, dict) else {"type": "private", "id": str(to)}
        if to.get("type") == "group":
            gid = str(to.get("id") or "").strip()
            if not gid.isdigit():
                resolved = resolve_group_id(gid)
                if not resolved:
                    return False, "群号或群名没匹配到：%s" % gid[:40]
                gid = resolved
            return call("send_group_msg", {"group_id": gid, "message": str(text)}, timeout=10)
        uid = str(to.get("id") or "").strip()
        if not uid.isdigit():
            return False, "私聊需要 QQ 号，暂不支持按昵称自动解析：%s" % uid[:40]
        return call("send_private_msg", {"user_id": uid, "message": str(text)}, timeout=10)

    def send(to, text):
        return send_result(to, text)[0]

    def resolve_group_id(name_or_id):
        """模型偶尔会把群显示名而不是群号传进来；精确/包含匹配一次群列表。"""
        key = str(name_or_id or "").strip()
        if key.isdigit():
            return key
        ok, data = call("get_group_list", timeout=8)
        if not ok or not isinstance(data, list):
            return ""
        exact = [g for g in data if str(g.get("group_name") or "").strip() == key]
        fuzzy = [g for g in data if key and key in str(g.get("group_name") or "")]
        for g in (exact or fuzzy):
            gid = g.get("group_id")
            if gid:
                return str(gid)
        return ""

    def resolve_friend_id(name_or_id):
        """把好友 QQ 号或备注/昵称解析成 QQ 号，供看别人空间时兜底。"""
        key = str(name_or_id or "").strip()
        if key.isdigit():
            return key
        ok, data = call("get_friend_list", timeout=8)
        if not ok or not isinstance(data, list):
            return ""
        exact = []
        fuzzy = []
        for f in data:
            if not isinstance(f, dict):
                continue
            uid = str(f.get("user_id") or "").strip()
            if not uid:
                continue
            remark = str(f.get("remark") or "").strip()
            nick = str(f.get("nickname") or "").strip()
            if key in (remark, nick):
                exact.append(uid)
            elif key and (key in remark or key in nick):
                fuzzy.append(uid)
        for uid in exact or fuzzy:
            return uid
        return ""

    # v214：群名缓存。OneBot 群消息事件只带 group_id 不带群名，
    # 用 get_group_list 拉一次，10 分钟内复用；刷新放后台线程，不阻塞事件上报响应。
    group_cache = {"map": {}, "at": 0.0, "loading": False}
    # v216：免打扰群静默计数（仅本次运行，供 qq_status 说明，不写库、不丢消息）
    mute_stat = {}
    # v230：“上次成功总结到哪”的本地水位；与 QQ 官方已读状态完全分离。
    summary_store = QQSummaryCursorStore(cursor_path_for_ctx(ctx))
    # v282：QQ 实时消息本地留档；只存插件运行后收到的新消息，用于历史接口为空时回退。
    message_archive = QQMessageArchive(archive_path_for_ctx(ctx))
    # v234：最近在 QQ 里见到的图片 URL（存表情包时没给 source 就用它）和最近会话（发 QQ 表情包时没给 to 就用它）
    recent_images = []
    last_chat = {}
    recent_lock = threading.Lock()
    # v247：收到的 QQ 表情包自动收藏进 LLBot 表情包库（后台线程，不阻塞消息上报）
    auto_seen_stickers = {}
    auto_sticker_stat = {"saved": 0, "duplicate": 0, "failed": 0, "last": ""}

    def auto_collect_stickers(items):
        if not items:
            return
        c0 = conf()
        if not c0.get("autoSaveStickers", True):
            return
        todo = []
        now = time.time()
        with recent_lock:
            for it in items:
                u = str((it or {}).get("url") or "").strip()
                if not u or u in auto_seen_stickers:
                    continue
                auto_seen_stickers[u] = now
                todo.append(dict(it))
            if len(auto_seen_stickers) > 400:
                old = sorted(auto_seen_stickers.items(), key=lambda kv: kv[1])
                for k, _ in old[:len(auto_seen_stickers) - 400]:
                    auto_seen_stickers.pop(k, None)
        if not todo:
            return
        sc = {"stickerWebui": c0.get("stickerWebui") or "",
              "stickerToken": c0.get("stickerToken") or ""}

        def work():
            try:
                hub = _sticker_hub_module()
            except Exception:
                with recent_lock:
                    auto_sticker_stat["failed"] += len(todo)
                return
            for it in todo:
                try:
                    buf, filename = hub.load_image_source(it.get("url"))
                    summary = _clean_face_summary(it.get("summary") or "")
                    meta = {}
                    if summary:
                        meta["name"] = summary
                        meta["caption"] = summary
                    elif filename and not re.fullmatch(r"[0-9a-fA-F_-]{16,}(?:\.\w+)?", filename):
                        meta["name"] = Path(filename).stem[:40]
                    else:
                        meta["name"] = "QQ表情"
                    res = hub.upload_sticker_bytes(buf, filename, meta, sc) or {}
                    item = res.get("item") if isinstance(res.get("item"), dict) else {}
                    with recent_lock:
                        if res.get("duplicate"):
                            auto_sticker_stat["duplicate"] += 1
                        else:
                            auto_sticker_stat["saved"] += 1
                        auto_sticker_stat["last"] = str(item.get("name") or meta.get("name") or "")
                except Exception:      # noqa: BLE001
                    with recent_lock:
                        auto_sticker_stat["failed"] += 1
        try:
            threading.Thread(target=work, daemon=True, name="qq-sticker-autosave").start()
        except Exception:      # noqa: BLE001
            with recent_lock:
                auto_sticker_stat["failed"] += len(todo)

    def refresh_group_names():
        if group_cache["loading"]:
            return
        if group_cache["map"] and time.time() - group_cache["at"] < 600:
            return
        group_cache["loading"] = True

        def work():
            try:
                ok, data = call("get_group_list")
                if ok and isinstance(data, list):
                    group_cache["map"] = {
                        str(g.get("group_id")): str(g.get("group_name") or "").strip()
                        for g in data
                        if isinstance(g, dict) and g.get("group_id") is not None}
                    group_cache["at"] = time.time()
            except Exception:      # noqa: BLE001
                pass
            finally:
                group_cache["loading"] = False

        threading.Thread(target=work, daemon=True).start()

    def source_label(mt, gid, uid, sender, gname=""):
        card = str(sender.get("card") or sender.get("nickname") or uid or "").strip()
        if mt == "group":
            name = gname or group_cache["map"].get(str(gid)) or ""
            if name:
                return "群「%s」(%s) · %s" % (name, gid, card)
            return "群 %s · %s" % (gid, card)
        return "私聊 %s(%s)" % (card, uid)

    def handler(path, body, headers):
        if body.get("post_type") != "message":
            return {"ok": True, "skip": "not-message"}
        if not _allowed(conf(), body):
            return {"ok": True, "skip": "not-allowed"}
        # v234：先记下最近会话与消息里的图片地址（纯图片消息下面仍按 no-text 跳过，但图已留给存表情包）
        try:
            mt0 = body.get("message_type")
            gid0 = str(body.get("group_id") or "")
            uid0 = str(body.get("user_id") or "")
            imgs0 = _image_urls_of(body)
            with recent_lock:
                if mt0 == "group" and gid0:
                    last_chat.clear()
                    last_chat.update({"type": "group", "id": gid0,
                                      "label": group_cache["map"].get(gid0, gid0)})
                elif uid0:
                    last_chat.clear()
                    last_chat.update({"type": "private", "id": uid0, "label": uid0})
                for u in imgs0:
                    if u in recent_images:
                        recent_images.remove(u)
                    recent_images.append(u)
                del recent_images[:-16]
        except Exception:      # noqa: BLE001
            pass
        self_id = str(body.get("self_id") or "")
        text = _text_of(body, self_id)
        if not text:
            return {"ok": True, "skip": "no-text"}
        mt = body.get("message_type")
        is_group = mt == "group"
        gid = str(body.get("group_id") or "")
        uid = str(body.get("user_id") or "")
        to = {"type": "group" if is_group else "private", "id": gid if is_group else uid}
        sender = body.get("sender") if isinstance(body.get("sender"), dict) else {}
        if is_group and gid:
            refresh_group_names()
        gname = group_cache["map"].get(gid, "") if is_group else ""
        label = source_label(mt, gid, uid, sender, gname)
        try:
            message_archive.append({
                "time": qq_msg_time(body) or time.time(),
                "kind": "group" if is_group else "private",
                "peerId": gid if is_group else uid,
                "peerName": gname or label,
                "senderId": uid,
                "senderName": str(sender.get("card") or sender.get("nickname") or uid),
                "msgId": qq_msg_id(body),
                "text": text,
                "media": _media_items_of(body),
            })
        except Exception:      # noqa: BLE001
            pass
        ro = bool(conf().get("readOnly", True))
        # 只读模式下 autoReply 强制关，不在值守里接回话
        allow_reply = bool(conf().get("autoReply", False)) and not ro
        # 解析被 @ 自己：直接 @我 / @全体 分开记，免打扰穿透策略不一样
        at_me, at_all = _at_flags(body, self_id)
        mentioned = at_me or at_all
        # v216：免打扰群的普通消息不实时推给桌宠（不进聊天/信箱/值守），
        # 消息仍在协议端，用户或模型可随时用 qq_history 主动翻；@我（及可选的 @全体）穿透。
        if is_group:
            reason = _mute_reason(conf(), gid, at_me, at_all)
            if reason:
                st = mute_stat.setdefault(gid, {"count": 0, "name": gname})
                st["count"] += 1
                if gname:
                    st["name"] = gname
                return {"ok": True, "skip": "group-muted", "group": gid,
                        "reason": reason, "atAll": at_all}
        # v247：收藏表情（image.subType=1）和商城表情（mface）当场标记为表情包，
        # 并在后台自动收藏进 LLBot 表情包库；普通图片仍按 [图片] 处理。
        sticker_items = _sticker_items_of(body)
        auto_collect_stickers(sticker_items)
        ev_time = body.get("time") or body.get("timestamp") or 0
        ctx.to_pet({"src": "qq", "from": uid,
                    "name": str(sender.get("card") or sender.get("nickname") or uid),
                    "text": text, "to": to, "msg_id": str(body.get("message_id") or body.get("msg_id") or ""),
                    "message_type": mt, "mentionMe": mentioned, "atMe": at_me,
                    "group": is_group, "reply": allow_reply,
                    "hasSticker": bool(sticker_items),
                    # v214：明确来源（群名/群号/群名片，或私聊昵称/QQ号）与事件时间
                    "sourceLabel": label, "groupName": gname,
                    "groupId": gid if is_group else "", "userId": uid,
                    "senderCard": str(sender.get("card") or ""), "time": ev_time})
        return {"ok": True, "got": text[:60], "source": label[:80],
                "autoSticker": len(sticker_items)}

    port = int(conf().get("port") or 8720)
    real = ctx.run_http(port, handler)
    if real != port:
        ctx.set_cfg({"port": real})
    ro = bool(conf().get("readOnly", True))
    if not ro:
        # 只读时不挂回话回调，模型侧连发送工具都看不到
        ctx.on_reply(send)

    # ---- 读取：好友 / 群 / 最近会话 / 历史 ----
    def tool_status(args):
        ok, data = call("get_login_info")
        if not ok:
            return {"ok": False, "summary": "LLOneBot 没连上：%s" % data}
        me = data or {}
        qcfg0 = conf()
        manual_cookie = bool(str(qcfg0.get("qzoneCookie") or "").strip())
        ok2, ck = call("get_cookies", {"domain": "qzone.qq.com"})
        cookie_text = normalize_cookies((ck or {}).get("cookies") if isinstance(ck, dict) else ck)
        has = manual_cookie or bool(cookie_value(cookie_text, "p_skey") or cookie_value(cookie_text, "skey"))
        if manual_cookie:
            cookie_state = "已配置 QQ 空间网页 Cookie"
        elif has:
            cookie_state = "能拿到空间登录态"
        elif not ok2:
            if is_not_logged_in_error(str(ck)):
                # v240：get_login_info 可能只是缓存；协议端真离线时不会自动带空间 Cookie。
                cookie_state = ("LLBot 协议端当前未登录或连接已断开（%s），"
                                "空间 Cookie 取不到；这不是缺空间 Cookie，"
                                "请先在 LLBot 窗口重新登录/恢复连接" % str(ck)[:80])
            else:
                cookie_state = "协议端没有空间网页登录态（%s），只能读消息；可在 qzoneCookie 配置浏览器 Cookie" % str(ck)[:80]
        else:
            cookie_state = "拿不到空间 cookies，只能读消息；可在 qzoneCookie 配置浏览器 Cookie"
        if not ok2 and is_not_logged_in_error(str(ck)):
            summary = "LLOneBot 接口能连上，但协议端未登录/连接已断开（缓存显示 %s / QQ %s）；%s" % (
                me.get("nickname") or "?", me.get("user_id") or "?", cookie_state)
        else:
            summary = "LLOneBot 在跑，登录的是 %s（QQ %s）；%s" % (
                me.get("nickname") or "?", me.get("user_id") or "?", cookie_state)
        qcfg = conf()
        mute_all = bool(qcfg.get("muteAllGroups"))
        mute_ids = _id_set(qcfg.get("muteGroups"))
        if mute_all or mute_ids:
            parts = []
            if mute_all:
                parts.append("所有群按免打扰处理，仅 @你 实时提醒")
            if mute_ids:
                parts.append("单独免打扰群 %d 个" % len(mute_ids))
            silenced = sum(int(v.get("count") or 0) for v in mute_stat.values())
            extra = "；".join(parts)
            if silenced:
                extra += "，本次已静默 %d 条普通群消息" % silenced
            extra += "；这些群可用 qq_history 主动翻记录"
            summary += "；" + extra
        with recent_lock:
            ast = dict(auto_sticker_stat)
        if ast["saved"] or ast["duplicate"] or ast["failed"]:
            bits = []
            if ast["saved"]:
                bits.append("已自动收藏 %d 张" % ast["saved"])
            if ast["duplicate"]:
                bits.append("重复 %d 张" % ast["duplicate"])
            if ast["failed"]:
                bits.append("失败 %d 张" % ast["failed"])
            summary += "；QQ 表情包自动收藏：" + "、".join(bits)
        return {"ok": True, "summary": summary}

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

    def fetch_history(kind, cid, n):
        act = "get_group_msg_history" if kind == "group" else "get_friend_msg_history"
        key = "group_id" if kind == "group" else "user_id"
        ok, data = call(act, {key: cid, "count": n})
        if not ok:
            return False, data
        return True, normalize_qq_messages(data)

    def tool_history(args):
        kind = "group" if str(args.get("kind") or "").lower() == "group" else "private"
        cid = str(args.get("id") or "").strip()
        if not cid:
            return {"ok": False, "summary": "要给 QQ 号或群号"}
        try:
            n = max(1, min(50, int(args.get("count") or 15)))
        except Exception:
            n = 15
        ok, msgs = fetch_history(kind, cid, n)
        local_lines = QQMessageArchive.format_lines(message_archive.recent(kind, cid, n))
        if not ok:
            if local_lines:
                return {"ok": True, "summary": "协议端历史读不到：%s\n本地实时留档最近 %d 条：\n%s"
                        % (msgs, len(local_lines), "\n".join(local_lines))}
            return {"ok": False, "summary": (
                "拉不到历史：%s\n排查：1) 确认 LLBot 已登录且连接正常；"
                "2) 私聊先在 QQ 客户端打开该会话；3) 更早历史由协议端读取，读不到时插件会从当前起本地留档。"
                % msgs)}
        rows = ["%s：%s" % (m.get("name") or "?", str(m.get("text") or "")[:120])
                for m in msgs[-n:]]
        if not rows:
            if local_lines:
                return {"ok": True, "summary": "%s 协议端暂无历史；以下是本地实时留档最近 %d 条：\n%s\n"
                        "（本地留档从插件开始接收消息后生效）"
                        % (cid, len(local_lines), "\n".join(local_lines))}
            return {"ok": True, "summary": "%s 里暂时没有可读文字消息。若协议端历史为空，"
                    "请先在 QQ 客户端打开该会话；插件会从当前起本地留档新消息。" % cid}
        return {"ok": True, "summary": "%s 最近 %d 条：\n%s" % (cid, len(rows), "\n".join(rows))}

    def tool_summary_new(args):
        """拉取自上次成功总结后的消息；本动作只发只读历史请求，不推进水位。"""
        kind = "group" if str(args.get("kind") or "").lower() == "group" else "private"
        cid = str(args.get("id") or "").strip()
        if not cid:
            return {"ok": False, "summary": "要给 QQ 号或群号"}
        try:
            n = max(1, min(SUMMARY_LIMIT, int(args.get("count") or SUMMARY_LIMIT)))
        except Exception:
            n = SUMMARY_LIMIT

        ok, msgs = fetch_history(kind, cid, n)
        if not ok:
            return {"ok": False, "summary": "拉不到可总结的 QQ 历史：%s" % msgs}

        key = QQSummaryCursorStore.key(kind, cid)
        cursor = summary_store.get(key)
        sel = select_summary_window(msgs, cursor, n)
        items = sel.get("items") or []
        if not items:
            if cursor:
                when = format_qq_time(cursor.get("lastTime"))
                return {"ok": True, "count": 0, "commitAllowed": False,
                        "summary": "%s 自上次总结位置（%s）后没有新的可读消息；本次不移动总结水位。"
                                   % (cid, when)}
            return {"ok": True, "count": 0, "commitAllowed": False,
                    "summary": "%s 最近没有可读消息，暂不能建立总结水位。" % cid}

        token = summary_store.issue(key, sel)
        first_t = format_qq_time(items[0].get("time"))
        last_t = format_qq_time(items[-1].get("time"))
        lines = ["[%s] %s：%s" % (format_qq_time(m.get("time")), m.get("name") or "?",
                                  str(m.get("text") or "")[:240]) for m in items]
        head = "%s 本次可总结消息 %d 条（%s–%s）。" % (cid, len(items), first_t, last_t)

        warnings = []
        if sel.get("initial"):
            warnings.append("这是第一次建立总结水位，只覆盖接口返回的最近 %d 条，不代表更早历史。" % len(items))
        if sel.get("gap"):
            warnings.append("旧总结位置不在最近 %d 条内，中间可能有未拉全的消息；在用户明确同意跳过缺口前，不要提交水位。" % n)
        elif sel.get("timeFallback"):
            warnings.append("未匹配到旧消息 ID，已按时间过滤，边界附近可能有少量重复。")

        instruction = ("请先完成群聊/私聊总结；只有总结内容已经生成后，才调用 "
                        "qq_summary_commit 并传入 token=%s。普通搜索或翻历史不要提交。" % token)
        if sel.get("gap"):
            instruction += " 若用户明确表示旧缺口不用补、只从这批继续，提交时再传 acknowledgeGap=true。"

        return {
            "ok": True,
            "count": len(items),
            "firstTime": items[0].get("time"),
            "lastTime": items[-1].get("time"),
            "gap": bool(sel.get("gap")),
            "initial": bool(sel.get("initial")),
            "commitAllowed": bool(token) and not sel.get("gap"),
            "commitToken": token,
            "summary": "\n".join([head] + warnings + [""] + lines + ["", instruction]),
        }

    def tool_summary_commit(args):
        token = str(args.get("token") or "").strip()
        allow_gap = bool(args.get("acknowledgeGap") or args.get("allow_gap"))
        if not token:
            return {"ok": False, "summary": "缺少总结提交令牌 token"}
        try:
            cur = summary_store.commit(token, allow_gap=allow_gap)
        except ValueError as e:
            return {"ok": False, "summary": str(e)}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "summary": "总结水位保存失败：%s" % str(e)[:120]}
        return {
            "ok": True,
            "summary": "已记录本次 QQ 总结水位：%s，共 %d 条；QQ 官方未读状态未被修改。"
                        % (format_qq_time(cur.get("lastTime")), int(cur.get("count") or 0)),
        }

    # ---- 读取：QQ 空间 ----
    def _cookies():
        manual = str(conf().get("qzoneCookie") or "").strip()
        if manual:
            return manual, "", ""
        # LLBot/LuckyLillia 协议端可能不提供 get_cookies；失败时不能再把 403 当成偶发接口错误。
        ok, data = call("get_cookies", {"domain": "qzone.qq.com"})
        if not ok:
            detail = str(data)[:160]
            if is_not_logged_in_error(detail):
                # v240：Direct client not logged in 是协议端离线/未登录，不是缺空间 Cookie。
                return "", "", (
                    "NO_WEB_COOKIE:LLBot 协议端当前未登录或连接已断开（%s）。"
                    "get_login_info 仍可能返回缓存资料，看着像 QQ 在线，但协议端拿不到网页会话；"
                    "请先在 LLBot 窗口重新登录/恢复连接，再试一次。"
                    "这不是缺 QQ 空间 Cookie，不用手动粘贴 Cookie。" % detail[:100])
            if "请求失败" in detail:
                return "", "", (
                    "NO_WEB_COOKIE:连不上 LLBot 协议端（%s）。请先确认 LLBot 已启动并在运行，"
                    "再试一次；不需要手动粘贴 Cookie。" % detail[:100])
            return "", "", "NO_WEB_COOKIE:%s" % detail
        if not isinstance(data, dict):
            text = normalize_cookies(data)
            return (text, "", "") if text else ("", "", "NO_WEB_COOKIE:返回为空")
        s = normalize_cookies(data.get("cookies") if data.get("cookies") is not None else data)
        if not s:
            return "", "", "NO_WEB_COOKIE:协议端未返回 QQ 空间网页 Cookie"
        bkn = str(data.get("bkn") or data.get("g_tk") or "").strip()
        return s, bkn, ""

    def _cookie_one(cookie, key):
        return cookie_value(cookie, key)

    def qzone_fetch(uin, num):
        cookie, bkn, err = _cookies()
        if err:
            return None, err
        g_tk, skey, cookie_uin = qzone_auth(cookie, bkn)
        if not g_tk:
            return None, "cookies 里既没有 bkn 也没有 p_skey/skey，算不出 g_tk"
        # bkn/g_tk 是数字字符串（如 "1262634842"），URL 模板统一用 %s：
        # 旧模板对 g_tk 用 %d，会抛 “%d format: a real number is required, not str”。
        def _fill(tpl):
            return tpl % (str(uin), str(int(num)), str(g_tk))

        custom_api = str(conf().get("qzoneApi") or "").strip()
        if custom_api:
            try:
                target = _fill(custom_api) if "%" in custom_api else custom_api
            except (TypeError, ValueError):
                target = _fill(QZONE_URL)
        else:
            target = _fill(QZONE_URL)
        header_uin = cookie_uin or ("o" + str(uin) if str(uin).isdigit() else str(uin))
        cookie_header = cookie
        if skey and "skey=" not in cookie_header:
            cookie_header = "skey=%s; %s" % (skey, cookie_header)
        if header_uin and "uin=" not in cookie_header:
            cookie_header = "uin=%s; %s" % (header_uin, cookie_header)
        req = urllib.request.Request(target, headers={
            "User-Agent": UA,
            "Cookie": cookie_header,
            "Referer": "https://h5.qzone.qq.com/mqzone/index",
        })
        try:
            with urllib.request.urlopen(req, timeout=12) as r:
                body = r.read(400 * 1024).decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                return None, ("QQ 空间拒绝访问（HTTP %s）：网页登录态缺失或过期。"
                              "请在插件 qzoneCookie 中粘贴已登录 qzone.qq.com 的 Cookie；"
                              "协议端 QQ 在线不等于有空间网页登录态。" % e.code)
            return None, "空间接口 HTTP %s：%s" % (e.code, e.read(160).decode("utf-8", "replace"))
        except Exception as e:      # noqa: BLE001
            return None, "空间接口抓不到：%s" % str(e)[:120]
        d = _jsonp(body)
        if not isinstance(d, dict):
            return None, "空间返回不是 JSON（可能登录态失效或被风控）"
        if d.get("code") not in (0, None) and not d.get("msglist"):
            code = d.get("code")
            msg = str(d.get("message") or "")
            if code == -110 or "保密" in msg or "权限" in msg:
                return None, "对方 QQ 空间设置了访问权限（%s），当前登录的 QQ 看不到" % (msg or "无权限")
            if code in (-3000, -10000) or "登录" in msg:
                return None, ("QQ 空间登录态无效或过期（code=%s %s）；"
                              "请在插件 qzoneCookie 配置浏览器空间 Cookie" % (code, msg))
            return None, "空间返回 code=%s %s" % (code, msg)
        return d, ""

    def qzone_friends_fetch(num):
        cookie, bkn, err = _cookies()
        if err:
            return None, err
        g_tk, skey, cookie_uin = qzone_auth(cookie, bkn)
        if not g_tk:
            return None, "cookies 里既没有 bkn 也没有 p_skey/skey，算不出 g_tk"
        ok, me = call("get_login_info")
        if not ok:
            return None, "LLOneBot 没连上：%s" % me
        uin = str((me or {}).get("user_id") or "").strip()
        if not uin:
            return None, "拿不到自己的 QQ 号"
        target = QZONE_FRIENDS_URL % (str(uin), str(g_tk))
        header_uin = cookie_uin or ("o" + uin if uin.isdigit() else uin)
        cookie_header = cookie
        if skey and "skey=" not in cookie_header:
            cookie_header = "skey=%s; %s" % (skey, cookie_header)
        if header_uin and "uin=" not in cookie_header:
            cookie_header = "uin=%s; %s" % (header_uin, cookie_header)
        req = urllib.request.Request(target, headers={
            "User-Agent": UA,
            "Cookie": cookie_header,
            "Referer": "https://h5.qzone.qq.com/mqzone/index",
        })
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                body = r.read(1024 * 1024).decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                return None, ("QQ 空间拒绝访问好友动态（HTTP %s）：网页登录态缺失或过期。"
                              "请在插件 qzoneCookie 中粘贴已登录 qzone.qq.com 的 Cookie；"
                              "协议端 QQ 在线不等于有空间网页登录态。" % e.code)
            return None, "空间好友动态接口 HTTP %s：%s" % (
                e.code, e.read(160).decode("utf-8", "replace"))
        except Exception as e:      # noqa: BLE001
            return None, "空间好友动态抓不到：%s" % str(e)[:120]
        feeds, perr = parse_qzone_friends(body)
        if perr:
            return None, perr
        return feeds[:num], ""

    def tool_qzone_friends(args):
        try:
            n = max(3, min(30, int(args.get("count") or 10)))
        except Exception:
            n = 10
        feeds, err = qzone_friends_fetch(n)
        if err:
            return {"ok": False, "summary": err}
        if not feeds:
            return {"ok": True, "summary": "好友最近没有可见的 QQ 空间动态（也可能空间好友动态为空）"}
        rows = []
        all_images = []
        for f in feeds:
            extra = " [图×%d]" % len(f.get("images") or []) if f.get("images") else ""
            rows.append("%s %s：%s%s" % (
                f.get("name") or "?", f.get("time") or "", (f.get("text") or "")[:120], extra))
            for u in f.get("images") or []:
                if u not in all_images and len(all_images) < 40:
                    all_images.append(u)
        hint = "\n图片链接已放在 data 里；想看某张图就让我看它的链接。" if all_images else ""
        return {
            "ok": True,
            "summary": "QQ 空间好友最近动态 %d 条：\n%s%s" % (
                len(rows), "\n".join(rows), hint),
            "data": {"owner": "QQ 空间好友动态", "feeds": feeds, "images": all_images},
        }

    def tool_mute(args):
        qcfg = conf()
        raw_ids = str(qcfg.get("muteGroups") or "")
        ids = []
        for x in re.split(r"[,，\s]+", raw_ids):
            x = x.strip()
            if x and x not in ids:
                ids.append(x)
        en = args.get("enable", True)
        enable = not (en is False or str(en).strip().lower() in ("0", "false", "no", "off", "关", "关闭", "取消"))
        all_groups = bool(args.get("all"))
        group = str(args.get("group") or args.get("id") or "").strip()
        group_id = ""
        group_name = ""
        if group:
            m = re.match(r"^\s*(\d{5,12})(?:群|群聊|的群)?\s*$", group)
            if m:
                group_id = m.group(1)
            else:
                ok, data = call("get_group_list")
                if not ok:
                    return {"ok": False, "summary": "查群列表失败，没法按群名找群：%s" % str(data)[:120]}
                groups = data if isinstance(data, list) else []
                exact = [g for g in groups
                         if str(g.get("group_name") or "").strip() == group
                         or str(g.get("group_id") or "").strip() == group]
                cand = exact or [g for g in groups if group in str(g.get("group_name") or "")]
                if not cand:
                    return {"ok": False, "summary": "没在 QQ 群列表里找到「%s」；可以说群号再试" % group[:40]}
                if len(cand) > 1:
                    opts = "、".join("%s(%s)" % (g.get("group_name") or "?", g.get("group_id"))
                                    for g in cand[:6])
                    return {"ok": False, "summary": "「%s」匹配到多个群：%s；请告诉我要哪一个群号" % (
                        group[:40], opts)}
                group_id = str(cand[0].get("group_id") or "").strip()
                group_name = str(cand[0].get("group_name") or "").strip()
        patch = {}
        msgs = []
        if all_groups:
            patch["muteAllGroups"] = enable
            qcfg["muteAllGroups"] = enable
            msgs.append("已开启所有群的免打扰（仅 @我 时提醒）" if enable
                        else "已关闭所有群的免打扰")
        if group:
            if not group_id:
                return {"ok": False, "summary": "没解析出群号，请用群号或群名再试"}
            if enable:
                if group_id not in ids:
                    ids.append(group_id)
            else:
                ids = [x for x in ids if x != group_id]
            patch["muteGroups"] = ",".join(ids)
            label = "群 %s%s" % (group_id, "（%s）" % group_name if group_name else "")
            msgs.append(("已把%s 加入免打扰（仅 @我 时提醒）" % label) if enable
                        else ("已把%s 移出免打扰，恢复普通提醒" % label))
        if "bypass_at_all" in args and args.get("bypass_at_all") is not None:
            bypass = bool(args.get("bypass_at_all"))
            patch["muteAtAllBypass"] = bypass
            qcfg["muteAtAllBypass"] = bypass
            msgs.append("免打扰群里 @全体成员 会提醒" if bypass else "免打扰群里 @全体成员 也不提醒")
        if not patch:
            return {"ok": False, "summary": "要指定群（group=群号或群名）或 all=true 才能设置免打扰"}
        ctx.set_cfg(patch)
        cur_all = bool(patch.get("muteAllGroups", qcfg.get("muteAllGroups")))
        cur_ids = ids if group else [
            x.strip() for x in re.split(r"[,，\s]+", str(patch.get("muteGroups", raw_ids))) if x.strip()]
        extra = "；当前全群免打扰=%s，单独免打扰群 %d 个" % ("开" if cur_all else "关", len(cur_ids))
        return {
            "ok": True,
            "summary": "；".join(msgs) + extra,
            "data": {"muteGroups": cur_ids, "muteAllGroups": cur_all,
                     "muteAtAllBypass": bool(patch.get("muteAtAllBypass", qcfg.get("muteAtAllBypass")))},
        }

    def tool_qzone(args):
        target = str(args.get("uin") or args.get("qq") or "").strip()
        ok, me = call("get_login_info")
        me_id = str((me or {}).get("user_id") or "") if ok else ""
        if target:
            if not target.isdigit():
                resolved = resolve_friend_id(target)
                if not resolved:
                    return {"ok": False, "summary": (
                        "没在好友里找到「%s」；看别人空间请先用 qq_friends 查对方 QQ 号，"
                        "再传给 qq_qzone 的 uin" % target[:40])}
                target = resolved
            uin = target
        else:
            if not ok:
                return {"ok": False, "summary": "LLOneBot 没连上：%s" % me}
            uin = me_id
            if not uin:
                return {"ok": False, "summary": "拿不到自己的 QQ 号"}
        try:
            n = max(3, min(30, int(args.get("count") or 10)))
        except Exception:
            n = 10
        d, err = qzone_fetch(uin, n)
        if err:
            return {"ok": False, "summary": err}
        is_self = bool(me_id and uin == me_id)
        owner = "自己的空间" if is_self else ("QQ %s 的空间" % uin)
        items = d.get("msglist") or []
        if not items:
            return {"ok": True, "summary": "%s最近没有可见动态（也可能对方设了仅自己或部分好友可见）" % owner}
        rows = []
        feeds = []
        all_images = []
        for it in items[:n]:
            txt = (it.get("content") or "").strip().replace("\n", " ")
            t = it.get("createTime") or it.get("create_time") or ""
            nm = it.get("name") or it.get("nickname") or ""
            pic = it.get("pic")
            imgs = qzone_image_urls(pic, 9)
            extra = ""
            if pic:
                cnt = len(pic) if isinstance(pic, list) else 1
                extra += " [图×%d]" % cnt
            if it.get("commentlist"):
                extra += " [评%d]" % len(it.get("commentlist") or [])
            rows.append("%s %s：%s%s" % (nm, t, txt[:120], extra))
            feeds.append({"time": t, "name": nm, "text": txt[:600],
                          "images": imgs, "comments": len(it.get("commentlist") or [])})
            for u in imgs:
                if u not in all_images:
                    all_images.append(u)
        hint = "\n图片链接已放在 data 里；想看某张图就让我看它的链接。" if all_images else ""
        return {"ok": True, "summary": "%s动态 %d 条：\n%s%s" % (
                    owner, len(rows), "\n".join(rows), hint),
                "data": {"owner": owner, "feeds": feeds, "images": all_images[:40]}}

    def tool_send(args):
        to = args.get("to") or ""
        text = str(args.get("text") or "").strip()
        if not text:
            return {"ok": False, "summary": "没有要发的内容"}
        if str(args.get("group") or "").lower() in ("1", "true", "yes"):
            to = {"type": "group", "id": str(to)}
        ok, detail = send_result(to, text)
        if ok:
            return {"ok": True, "summary": "已发到 QQ：" + text[:40]}
        reason = detail if isinstance(detail, str) else "OneBot 接口拒绝或超时"
        return {"ok": False, "summary": "QQ 消息没发出去：%s" % reason[:180]}

    # ---- v234：LLBot 表情包（发 QQ 表情包 / 把 QQ 里刚看到的图存进表情包库）----
    def _sticker_hub():
        return _sticker_hub_module()

    def _sticker_conf():
        c = conf()
        return {"stickerWebui": c.get("stickerWebui") or "",
                "stickerToken": c.get("stickerToken") or "",
                "llbotExe": c.get("llbotExe") or ""}

    def tool_sticker_list(args):
        hub = _sticker_hub()
        query = str(args.get("query") or "").strip()
        mood = str(args.get("mood") or "").strip()
        try:
            limit = max(1, min(24, int(args.get("limit") or 12)))
        except (TypeError, ValueError):
            limit = 12
        try:
            got = hub.search_stickers(_sticker_conf(), query=query, mood=mood, limit=limit)
        except hub.StickerError as e:
            return {"ok": False, "summary": str(e)}
        items = got.get("items") or []
        compact = [{
            "id": it.get("id"), "name": it.get("name"), "mood": it.get("mood"),
            "tags": (it.get("tags") or [])[:4], "caption": it.get("caption"),
            "scene": it.get("scene"),
        } for it in items]
        return {"ok": True, "summary": hub.list_summary(got, limit),
                "data": {"items": compact, "total": int(got.get("total") or len(items)),
                         "moods": got.get("moods") or []}}

    def tool_sticker_send(args):
        hub = _sticker_hub()
        to = str(args.get("to") or "").strip()
        is_group = str(args.get("group") or "").lower() in ("1", "true", "yes")
        if not to:
            with recent_lock:
                last = dict(last_chat)
            if last:
                to = str(last.get("id") or "")
                is_group = last.get("type") == "group"
            else:
                return {"ok": False, "summary": "要发到哪个 QQ/群？给 to 参数；最近也没收到 QQ 消息可参考"}
        if is_group:
            gid = to if to.isdigit() else resolve_group_id(to)
            if not gid:
                return {"ok": False, "summary": "群号或群名没匹配到：%s" % to[:40]}
            target = {"type": "group", "id": gid}
        else:
            uid = to if to.isdigit() else resolve_friend_id(to)
            if not uid:
                return {"ok": False, "summary": "好友 QQ 号或备注没匹配到：%s" % to[:40]}
            target = {"type": "private", "id": uid}
        sid = str(args.get("id") or "").strip()
        query = str(args.get("query") or "").strip()
        mood = str(args.get("mood") or "").strip()
        if not sid:
            # 没指定真实 id 时不直接乱发：先返回库里匹配到的候选让模型挑选
            try:
                cand = hub.search_stickers(_sticker_conf(), query=query, mood=mood, limit=8)
            except hub.StickerError as e:
                return {"ok": False, "summary": str(e)}
            items = cand.get("items") or []
            if not items:
                return {"ok": False, "summary": hub.list_summary(cand, 8) + "；没有可发的表情包，先别发。"}
            return {"ok": False,
                    "summary": "还没指定要发哪一张，这次没有发送。请从下面真实存在的候选里选一个 id，"
                               "再调用 px_qq_sticker_send 并带上 id：\n" + hub.list_summary(cand, 8),
                    "data": {"candidates": [{
                        "id": it.get("id"), "name": it.get("name"), "mood": it.get("mood"),
                        "tags": (it.get("tags") or [])[:4], "caption": it.get("caption"),
                    } for it in items]}}
        try:
            got = hub.pick_sticker(_sticker_conf(), sid=sid, query=query, mood=mood)
        except hub.StickerError as e:
            return {"ok": False, "summary": str(e)}
        meta = got.get("meta") or {}
        seg = [{"type": "image", "data": {
            "file": "base64://" + base64.b64encode(got.get("bytes") or b"").decode("ascii")}}]
        if target["type"] == "group":
            ok, detail = call("send_group_msg", {"group_id": target["id"], "message": seg}, timeout=20)
        else:
            ok, detail = call("send_private_msg", {"user_id": target["id"], "message": seg}, timeout=20)
        name = str(meta.get("name") or "表情包")
        if ok:
            return {"ok": True, "summary": "已往 QQ 发出表情包「%s」（id=%s）%s" % (
                name, sid, ("到群 " + target["id"]) if target["type"] == "group" else ("给 " + target["id"]))}
        reason = detail if isinstance(detail, str) else "OneBot 接口拒绝或超时"
        return {"ok": False, "summary": "QQ 表情包没发出去：%s" % reason[:180]}

    def tool_sticker_add(args):
        hub = _sticker_hub()
        src = str(args.get("source") or args.get("url") or args.get("path") or "").strip()
        src_note = ""
        latest_media = None
        if not src:
            with recent_lock:
                src = recent_images[-1] if recent_images else ""
            if not src:
                latest_media = message_archive.latest_media()
                if latest_media and latest_media.get("url"):
                    src = latest_media.get("url")
                    src_note = "（来自本地 QQ 实时留档）"
            if not src:
                return {"ok": False, "summary": "最近没在 QQ 里看到可保存的图片；给 source（图片链接/本地路径），"
                        "或等群里有人发图；插件会从当前起本地留档实时图片。"}
        meta = {k: args.get(k) for k in ("name", "mood", "tags", "caption", "scene", "category")}
        if latest_media and not meta.get("name") and latest_media.get("summary"):
            meta["name"] = latest_media.get("summary")
        try:
            buf, filename = hub.load_image_source(src)
            res = hub.upload_sticker_bytes(buf, filename, meta, _sticker_conf())
        except hub.StickerError as e:
            return {"ok": False, "summary": str(e)}
        item = res.get("item") or {}
        return {"ok": True, "summary": (res.get("message") or ("存进表情包库了：" + str(item.get("name") or ""))) + src_note,
                "data": {"sticker": item, "duplicate": bool(res.get("duplicate")), "source": src}}

    # 只读模式：不注册发送工具，模型侧连这个工具都看不到
    if not ro:
        ctx.register_tool(
            "qq_send", "往 QQ 发一条消息（私聊或群）。用户说「在 QQ 上告诉谁…」时用。",
            {"type": "object", "properties": {
                "to": {"type": "string", "description": "QQ 号或群号"},
                "text": {"type": "string", "description": "要发的内容"},
                "group": {"type": "string", "enum": ["true", "false"], "description": "发群就填 true，私聊不填"},
            }, "required": ["to", "text"]}, tool_send)
        ctx.register_tool(
            "qq_sticker_send", (
                "往 QQ 发一张表情包/GIF。必须先用 px_qq_sticker_list 查询本机 LLBot 表情包库里真实存在的候选，"
                "再从返回结果里选一个 id 传给本工具；不要编造 id/名字。没带 id 调用时只会返回候选、不会发送；"
                "id 不在库里会直接拒绝。用户说「在 QQ 上发个表情包/回个表情/斗图」或聊天氛围合适时用。"
                "to/group 不填就发给最近那条 QQ 消息的私聊或群。库里没有匹配的别硬发，如实说。"),
            {"type": "object", "properties": {
                "to": {"type": "string", "description": "QQ 号、好友备注、群号或群名；不填=最近会话"},
                "group": {"type": "string", "enum": ["true", "false"], "description": "发群填 true，私聊不填"},
                "query": {"type": "string", "description": "想发的画面/心情/配字关键词，比如开心、摸鱼、晚安（不带 id 时用于返回候选）"},
                "mood": {"type": "string", "description": "心情，可空"},
                "id": {"type": "string", "description": "px_qq_sticker_list 返回的真实表情包 id；必须带 id 才会发送"},
            }, "required": []}, tool_sticker_send)
    ctx.register_tool("qq_sticker_list", (
        "查询本机 LLBot 表情包库里真实存在的表情包，返回 id、名字、心情、标签、配字等候选列表。"
        "发 QQ 表情包前先调这个，从结果里选一个存在的 id 再传给 px_qq_sticker_send；"
        "也可以用它回答「库里有哪些表情包」。"), {
        "type": "object", "properties": {
            "query": {"type": "string", "description": "关键词，比如开心、摸鱼、晚安；留空=列出库里全部"},
            "mood": {"type": "string", "description": "心情标签，可空"},
            "limit": {"type": "integer", "description": "最多返回几条，默认 12，上限 24"},
        }, "required": []}, tool_sticker_list)

    ctx.register_tool("qq_status", "检查 QQ 登录态：LLOneBot 通不通、登的哪个号、能不能读空间", {
        "type": "object", "properties": {}, "required": []}, tool_status)
    ctx.register_tool("qq_friends", "拉 QQ 好友列表（备注优先）", {
        "type": "object", "properties": {"limit": {"type": "integer", "description": "最多几个，默认 60"}},
        "required": []}, tool_friends)
    ctx.register_tool("qq_groups", "拉 QQ 群列表（群名、群号、人数）", {
        "type": "object", "properties": {"limit": {"type": "integer", "description": "最多几个，默认 60"}},
        "required": []}, tool_groups)
    ctx.register_tool("qq_history", "拉某个好友或群最近的历史消息；协议端历史为空或失败时回退到本地实时留档（插件运行后收到的新消息）；不会移动“上次总结”水位", {
        "type": "object", "properties": {
            "kind": {"type": "string", "enum": ["private", "group"], "description": "私聊还是群"},
            "id": {"type": "string", "description": "QQ 号或群号"},
            "count": {"type": "integer", "description": "要几条，默认 15"}},
        "required": ["id"]}, tool_history)
    ctx.register_tool("qq_summary_new", "总结 QQ 群/私聊上次总结后的新消息：拉取增量并返回总结提交令牌；首次无水位时取最近50条", {
        "type": "object", "properties": {
            "kind": {"type": "string", "enum": ["private", "group"], "description": "私聊还是群，默认私聊"},
            "id": {"type": "string", "description": "QQ 号或群号"},
            "count": {"type": "integer", "description": "最多覆盖最近多少条，上限50，默认50"}},
        "required": ["id"]}, tool_summary_new)
    ctx.register_tool("qq_summary_commit", "QQ 增量总结已经生成后提交本地总结水位；只能使用 qq_summary_new 返回的令牌，不标记 QQ 已读", {
        "type": "object", "properties": {
            "token": {"type": "string", "description": "qq_summary_new 返回的一次性提交令牌"},
            "acknowledgeGap": {"type": "boolean", "description": "存在未覆盖缺口时，只有用户明确同意跳过旧消息才传 true"}},
        "required": ["token"]}, tool_summary_commit)
    ctx.register_tool("qq_qzone", (
        "读某个 QQ 号（好友或自己）的 QQ 空间说说：文字、时间、图片数、评论数，"
        "并在 data.images 里给出说说图片的真实链接（想看内容就用 px_shot_see 看那个链接）。"
        "看别人的空间就在 uin 填对方 QQ 号，或直接填好友备注/昵称（会先在好友列表匹配；"
        "找不到再用 qq_friends 查 QQ 号）；不填 uin 看自己的空间。"), {
        "type": "object", "properties": {
            "uin": {"type": "string", "description": "要看的空间主人 QQ 号或好友备注/昵称；留空=自己的空间"},
            "count": {"type": "integer", "description": "要几条，默认 10"}},
        "required": []}, tool_qzone)
    ctx.register_tool("qq_qzone_friends", (
        "看 QQ 空间最近好友动态：好友们最新发的说说/图片/转发，按时间列出文字和图数，"
        "data.images 里带真实图片链接（想看就用 px_shot_see）。"
        "用户说“看看空间动态/好友最近发了什么/朋友圈/空间好友动态”时用这个；"
        "只看某一个人（或自己的空间）才用 qq_qzone。"),
        {"type": "object", "properties": {
            "count": {"type": "integer", "description": "最多看几条，默认 10"}},
        "required": []}, tool_qzone_friends)
    ctx.register_tool("qq_mute", (
        "设置 QQ 群免打扰（本机 QQ 插件过滤普通群消息，仅 @我 仍提醒）："
        "group 填群号或群名，enable=true 开免打扰（默认），enable=false 取消；"
        "all=true 对全部群开/关免打扰；bypass_at_all 控制免打扰群里 @全体成员 是否提醒。"
        "这是写配置的动作，会先弹确认卡；没拿到执行结果前别跟用户说已经设置好了。"),
        {"type": "object", "properties": {
            "group": {"type": "string", "description": "群号或群名；设单个群必填，all=true 时可不填"},
            "enable": {"type": "boolean", "description": "true=加入免打扰，false=移出免打扰；默认 true"},
            "all": {"type": "boolean", "description": "true=对全部群开启/关闭免打扰"},
            "bypass_at_all": {"type": "boolean", "description": "免打扰群里 @全体成员 是否仍然提醒，可空"},
        }, "required": []}, tool_mute)
    ctx.register_tool("qq_sticker_add", (
        "把一张图存进本机 LLBot 表情包库（以后聊天和 QQ 都能发）。"
        "用户说「把这张/刚才群里的图存成表情包」时用；source 不填先取最近 QQ 图片，"
        "内存没有则取本地实时留档的最后一张。也可以传图片链接或本地路径。"),
        {"type": "object", "properties": {
            "source": {"type": "string", "description": "图片链接/本地路径/dataUrl；不填=最近 QQ 图片"},
            "name": {"type": "string", "description": "给表情包起的短名，可空"},
            "mood": {"type": "string", "description": "心情，比如开心/happy，可空"},
            "tags": {"type": "string", "description": "标签，逗号分隔，可空"},
            "caption": {"type": "string", "description": "配字/配文，可空"},
            "scene": {"type": "string", "description": "适用场景，比如聊天/群聊/晚安，可空"},
        }, "required": []}, tool_sticker_add)
