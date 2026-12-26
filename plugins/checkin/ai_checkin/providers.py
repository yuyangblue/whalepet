# -*- coding: utf-8 -*-
"""各平台适配器：从本机已登录的客户端读取凭证 → 查询签到状态/积分余额 → 一键签到。

已实测接入：
  * Trae CN（字节跳动）——签到状态、领取、积分余额均已调通
  * Qoder CN（阿里巴巴）——积分余额已调通；每日签到活动（活动中心/活动页）按官方客户端逻辑领取
  * WorkBuddy（腾讯）——借客户端运行时解密 $wbEncrypted 凭证，调官方签到状态/领取接口
  * 豆包（字节跳动）——独立 profile 启动签到专用实例 + CDP 读「可用额度」并自动点击签到入口
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import sqlite3
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

from Crypto.Cipher import AES
from Crypto.Util.Padding import unpad

from .win_crypto import load_os_crypt_key, oscrypt_decrypt

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36"
)

# 状态枚举
DONE = "done"            # 今日已签到
READY = "ready"          # 待签到 / 有可领奖励
WAIT = "wait"            # 新一轮还没刷新（如 Qoder 每日 10:00 刷新）
NONE = "none"            # 无签到活动
NOLOGIN = "nologin"      # 未登录 / 登录失效
UNSUPPORTED = "unsupported"  # 暂未接入
ERROR = "error"          # 异常


class NotLoggedIn(Exception):
    """本机没有找到登录态。"""


@dataclass
class PlatformState:
    key: str
    name: str
    vendor: str
    color: str
    icon: str
    account: str = ""
    status: str = NOLOGIN
    status_text: str = "未检测"
    balance: Optional[float] = None      # 可用余额（用于合计）
    balance_text: str = "—"              # 主显示
    balance_sub: str = ""                # 副说明
    expiry_text: str = ""                # 到期提醒（如积分最早何时到期）
    note: str = ""                       # 备注/原因
    updated_at: float = 0.0
    cycle_day: str = ""                  # 本轮签到周期标记（Qoder 每日 10:00 刷新）

    def to_dict(self) -> dict:
        return dict(self.__dict__)

    @classmethod
    def from_dict(cls, d: dict) -> "PlatformState":
        return cls(**{k: d[k] for k in cls.__dataclass_fields__ if k in d})


# --------------------------------------------------------------------------- #
# HTTP 小工具
# --------------------------------------------------------------------------- #
def _request(url: str, method: str = "GET", body=None, headers: Optional[dict] = None, timeout: int = 20):
    """返回 (http_status, json_obj_or_None, raw_text)。网络异常时 http_status=0。"""
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
    h = {"Accept": "application/json", "User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"}
    h.update(headers or {})
    if data is not None:
        h.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
            status = resp.status
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        status = exc.code
    except Exception as exc:  # 超时、断网、DNS 失败……
        return 0, None, "网络请求失败：%s" % exc
    try:
        obj = json.loads(raw) if raw.strip() else None
    except Exception:
        obj = None
    return status, obj, raw


# --------------------------------------------------------------------------- #
# Trae CN
# --------------------------------------------------------------------------- #
_TRAE_V1E = bytes([
    82, 9, 106, 213, 48, 54, 165, 56, 191, 64, 163, 158, 129, 243, 215, 251,
    124, 227, 57, 130, 155, 47, 255, 135, 52, 142, 67, 68, 196, 222, 233, 203,
    84, 123, 148, 50, 166, 194, 35, 61, 238, 76, 149, 11, 66, 250, 195, 78,
    8, 46, 161, 102, 40, 217, 36, 178, 118, 91, 162, 73, 109, 139, 209, 37,
])
_TRAE_W1E = bytes([
    31, 221, 168, 51, 136, 7, 199, 49, 177, 18, 16, 89, 39, 128, 236, 95,
    96, 81, 127, 169, 25, 181, 74, 13, 45, 229, 122, 159, 147, 201, 156, 239,
    160, 224, 59, 77, 174, 42, 245, 176, 200, 235, 187, 60, 131, 83, 153, 97,
    23, 43, 4, 126, 186, 119, 214, 38, 225, 105, 20, 99, 85, 33, 12, 125,
])


def _trae_decrypt_auth(b64_text: str) -> str:
    """解开 Trae 存在 storage.json 里的 iCubeAuthInfo（字节系 ttEncrypt 变体）。"""
    raw = base64.b64decode(b64_text)
    if raw[:6] != bytes([116, 99, 5, 16, 0, 0]):
        raise ValueError("未知的 Trae 凭证格式")
    rnd, ct = raw[6:38], raw[38:]
    n = bytearray(128)
    n[0:64] = hashlib.sha512(rnd).digest()
    n[64:128] = bytes(a ^ b for a, b in zip(_TRAE_V1E, _TRAE_W1E))
    n[0:64] = hashlib.sha512(bytes(n)).digest()
    key, iv = bytes(n[0:16]), bytes(n[16:32])
    plain = unpad(AES.new(key, AES.MODE_CBC, iv).decrypt(ct), 16)
    if hashlib.sha512(plain[64:]).digest() != plain[:64]:
        raise ValueError("Trae 凭证完整性校验失败")
    return plain[64:].decode("utf-8")


class TraeProvider:
    key = "trae"
    name = "Trae CN"
    vendor = "字节跳动 · AI 编程 IDE"
    color = "#2B6BFF"
    icon = "T"

    BASE = "https://api.trae.cn"
    STORAGE = r"%APPDATA%\Trae CN\User\globalStorage\storage.json"
    LOG_DIR = r"%APPDATA%\Trae CN\logs"

    def _state(self) -> PlatformState:
        return PlatformState(self.key, self.name, self.vendor, self.color, self.icon)

    # ---- 凭证 ---------------------------------------------------------- #
    def _load_identity(self):
        path = os.path.expandvars(self.STORAGE)
        if not os.path.exists(path):
            raise NotLoggedIn("未找到 Trae CN 的本地数据（请先安装并登录 Trae CN）")
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as exc:
            raise NotLoggedIn("读取 Trae CN 本地数据失败：%s" % exc)
        blob = data.get("iCubeAuthInfo://icube.cloudide")
        if not blob:
            for k, v in data.items():
                if k.startswith("iCubeAuthInfo://"):
                    blob = v
                    break
        if not blob:
            raise NotLoggedIn("Trae CN 尚未登录")
        try:
            info = json.loads(_trae_decrypt_auth(blob))
        except Exception as exc:
            raise NotLoggedIn("Trae CN 凭证解密失败：%s" % exc)
        token = info.get("token")
        if not token:
            raise NotLoggedIn("Trae CN 登录凭证为空，请重新登录")
        return info, token

    def _device_id(self) -> str:
        """签到接口会校验 x-device-id，从 Trae 自己的日志里取真实设备号。"""
        root = os.path.expandvars(self.LOG_DIR)
        candidates = []
        if os.path.isdir(root):
            for dp, _dns, fns in os.walk(root):
                for fn in fns:
                    if fn.startswith("main") and fn.endswith(".log"):
                        fp = os.path.join(dp, fn)
                        try:
                            candidates.append((os.path.getmtime(fp), fp))
                        except OSError:
                            pass
        candidates.sort(reverse=True)
        pat = re.compile(r"initialization done, did: (\w+)")
        for _mtime, fp in candidates[:6]:
            try:
                with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                    txt = f.read()
            except OSError:
                continue
            found = pat.findall(txt)
            if found:
                return found[-1]
        return ""

    @staticmethod
    def _headers(token: str, device_id: str) -> dict:
        return {"Authorization": "Cloud-IDE-JWT " + token, "x-device-id": device_id or ""}

    @staticmethod
    def _account_name(info: dict) -> str:
        acc = info.get("account") or {}
        name = str(acc.get("username") or acc.get("name") or acc.get("email") or "").strip()
        phone = str(acc.get("nonPlainTextMobile") or "").strip()
        if name and phone:
            return "%s · %s" % (name, phone)
        if name or phone:
            return name or phone
        uid = str(info.get("userId") or "")
        return ("UID …%s" % uid[-6:]) if uid else "已登录"

    # ---- 对外接口 ------------------------------------------------------ #
    def refresh(self) -> PlatformState:
        st = self._state()
        st.updated_at = time.time()
        try:
            info, token = self._load_identity()
        except NotLoggedIn as exc:
            st.status, st.status_text, st.note = NOLOGIN, "未登录", str(exc)
            return st
        st.account = self._account_name(info)
        base = (info.get("host") or self.BASE).rstrip("/")
        did = self._device_id()
        hdr = self._headers(token, did)

        status, obj, raw = _request(
            base + "/trae/api/v2/ug/checkin_credits/status", "POST", {"req_source": 1}, hdr, 15
        )
        if status in (401, 403):
            st.status, st.status_text = NOLOGIN, "登录失效"
            st.note = "Trae CN 登录已失效，请打开客户端重新登录"
            return st
        if status != 200 or not isinstance(obj, dict) or obj.get("code", 0) != 0:
            st.status, st.status_text = ERROR, "查询失败"
            st.note = "签到状态接口返回异常（HTTP %s）" % (status or "无响应")
            return st

        enable = bool(obj.get("enable"))
        checked = bool(obj.get("checked_in"))
        credits = obj.get("credits") or 0
        extra = obj.get("extra_credits") or 0
        if not enable:
            st.status, st.status_text = NONE, "活动未开启"
            st.note = "Trae CN 今日签到活动未开启"
        elif checked:
            st.status, st.status_text = DONE, "已签到"
            st.note = "今日已领取%s" % (" +%s 积分" % credits if credits else "签到奖励")
        else:
            st.status, st.status_text = READY, "待签到"
            st.note = "今日签到可得 %s 积分%s" % (credits, "（另有额外奖励 %s）" % extra if extra else "")

        # 积分余额与到期时间
        s2, u, _ = _request(
            base + "/trae/api/v2/pay/ide_user_ent_usage", "POST",
            {"require_usage": True, "req_source": 1}, hdr, 15,
        )
        if s2 == 200 and isinstance(u, dict):
            total = u.get("total_balance")
            quota = u.get("total_quota")
            consumed = (u.get("usage_summary") or {}).get("consumed_amount")
            if isinstance(total, (int, float)):
                st.balance = float(total)
                st.balance_text = ("%.2f" % total).rstrip("0").rstrip(".")
            if quota is not None and consumed is not None:
                st.balance_sub = "总配额 %s · 已用 %s" % (_fmt_num(quota), _fmt_num(consumed))

            # user_entitlement_pack_list：每个积分包剩余 = credits_limit - usage.credits_amount，
            # expire_time 为该包到期时间（秒级时间戳）。
            now = time.time()
            buckets: dict[str, float] = {}
            groups: dict[str, float] = {}
            for pk in u.get("user_entitlement_pack_list") or []:
                if not isinstance(pk, dict) or pk.get("is_hide"):
                    continue
                st_code = pk.get("status")
                if st_code not in (None, 1, "1"):
                    continue
                bi = pk.get("entitlement_base_info") or {}
                q = bi.get("quota") or {}
                limit = q.get("credits_limit")
                if limit is None:
                    continue  # 「免费」基础权益包不含积分额度
                try:
                    limit = float(limit)
                    used_pk = float((pk.get("usage") or {}).get("credits_amount") or 0)
                except Exception:
                    continue
                rem = limit - used_pk
                if rem <= 0.005:
                    continue
                exp = pk.get("expire_time") or bi.get("end_time") or pk.get("yearly_expire_time") or 0
                try:
                    exp = float(exp)
                except Exception:
                    exp = 0.0
                if exp > 1e12:
                    exp /= 1000.0
                gname = str(pk.get("display_desc") or pk.get("group_name") or "积分").strip()
                groups[gname] = groups.get(gname, 0.0) + rem
                if exp > now:
                    day = datetime.fromtimestamp(exp).strftime("%Y-%m-%d")
                    buckets[day] = buckets.get(day, 0.0) + rem

            # 兜底：用 credit_category_summaries 的最早到期日与最早到期积分
            if not buckets:
                for cat in u.get("credit_category_summaries") or []:
                    if not isinstance(cat, dict):
                        continue
                    try:
                        amt = float(cat.get("earliest_expiring_credits") or 0)
                        ts = float(cat.get("earliest_expire_time_ms") or 0)
                    except Exception:
                        continue
                    if ts > 1e12:
                        ts /= 1000.0
                    if amt <= 0.005 or ts <= now:
                        continue
                    day = datetime.fromtimestamp(ts).strftime("%Y-%m-%d")
                    buckets[day] = buckets.get(day, 0.0) + amt

            if groups:
                st.balance_sub = " · ".join(
                    "%s %s" % (name, _fmt_num(round(amt, 2)))
                    for name, amt in sorted(groups.items(), key=lambda kv: -kv[1])
                )

            if buckets:
                ordered = sorted(buckets.items())
                first_date, first_amt = ordered[0]
                try:
                    days = (datetime.strptime(first_date, "%Y-%m-%d").date() - datetime.now().date()).days
                except Exception:
                    days = 0
                when = ("还有 %d 天" % days) if days > 0 else ("今天到期" if days == 0 else "已过期")
                text = "积分到期：%s 到期 %s 分（%s）" % (first_date, _fmt_num(round(first_amt, 2)), when)
                if len(ordered) > 1:
                    text += "；另有 %d 笔，最晚 %s" % (len(ordered) - 1, ordered[-1][0])
                st.expiry_text = text
        return st

    def claim(self) -> tuple[PlatformState, str]:
        before = self.refresh()
        if before.status == DONE:
            return before, "Trae CN 今日已签到过"
        if before.status == READY:
            try:
                info, token = self._load_identity()
            except NotLoggedIn as exc:
                return before, str(exc)
            hdr = self._headers(token, self._device_id())
            base = (info.get("host") or self.BASE).rstrip("/")
            last_msg = "领取失败"
            for attempt in range(3):
                status, obj, raw = _request(
                    base + "/trae/api/v2/ug/checkin_credits/claim", "POST", {"req_source": 2}, hdr, 15
                )
                if status == 200 and isinstance(obj, dict) and obj.get("code") == 0:
                    after = self.refresh()
                    gained = ""
                    if before.balance is not None and after.balance is not None:
                        diff = after.balance - before.balance
                        if diff > 0:
                            gained = "，+%s 积分" % _fmt_num(diff)
                    return after, "Trae CN 签到成功%s" % gained
                if isinstance(obj, dict):
                    last_msg = str(obj.get("message") or obj.get("msg") or raw[:120] or "领取失败")
                    if obj.get("code") == 9074 and attempt < 2:  # 服务端限流，稍等重试
                        time.sleep(1.5)
                        continue
                break
            return before, "Trae CN 领取失败：%s" % last_msg
        return before, "Trae CN 当前无可领取的签到（%s）" % before.status_text


# --------------------------------------------------------------------------- #
# Qoder CN
# --------------------------------------------------------------------------- #
class QoderProvider:
    key = "qoder"
    name = "Qoder CN"
    vendor = "阿里巴巴 · AI 编程 IDE"
    color = "#7B5CFF"
    icon = "Q"

    APP_DIR = r"%APPDATA%\QoderCN"
    OPENAPI = "https://openapi.qoder.com.cn"
    SECRET_KEY = "secret://aicoding.auth.userInfo"
    REWARDS_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "qoder_rewards.json")
    CYCLE_HOUR = 10  # 每日 10:00 刷新新一轮签到活动（到次日 09:59 结束）

    def _state(self) -> PlatformState:
        return PlatformState(self.key, self.name, self.vendor, self.color, self.icon)

    @staticmethod
    def _cycle_day(now_ts=None) -> str:
        return datetime.fromtimestamp(time.time() if now_ts is None else now_ts).strftime("%Y-%m-%d")

    @classmethod
    def _campaign_day(cls, c: dict) -> str:
        ts = cls._to_ts((c or {}).get("startAt"))
        if not ts:
            return ""
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d")

    def _load_token(self) -> str:
        appdir = os.path.expandvars(self.APP_DIR)
        db = os.path.join(appdir, "User", "globalStorage", "state.vscdb")
        if not os.path.exists(db):
            raise NotLoggedIn("未找到 Qoder CN 的本地数据（请先安装并登录 Qoder CN）")
        try:
            con = sqlite3.connect("file:%s?mode=ro&immutable=1" % db.replace("?", "%3f").replace("#", "%23"), uri=True)
            try:
                row = con.execute("select value from ItemTable where key=?", (self.SECRET_KEY,)).fetchone()
            finally:
                con.close()
        except Exception as exc:
            raise NotLoggedIn("读取 Qoder CN 本地数据库失败：%s" % exc)
        if not row:
            raise NotLoggedIn("Qoder CN 尚未登录")
        try:
            val = json.loads(row[0])
            blob = bytes(val["data"])
            key = load_os_crypt_key(appdir)
            info = json.loads(oscrypt_decrypt(blob, key).decode("utf-8"))
        except Exception as exc:
            raise NotLoggedIn("Qoder CN 凭证解密失败：%s" % exc)
        token = info.get("token")
        if not token:
            raise NotLoggedIn("Qoder CN 登录凭证为空，请重新登录")
        return token

    @staticmethod
    def _headers(token: str) -> dict:
        # 服务端靠 Cosy-ClientType 识别「Qoder CN 官方客户端」请求；
        # 不带这个头时 /sash/api/v1/me/campaigns 会返回空列表，看起来像账号没有签到活动。
        return {
            "Authorization": "Bearer " + token,
            "Cosy-ClientType": "0",
            "Accept-Language": "zh-CN",
        }

    def _get_usage(self, token: str):
        st, obj, _raw = _request(self.OPENAPI + "/sash/api/v2/me/usage", "GET", None, self._headers(token), 15)
        return st, obj

    def _get_campaigns(self, token: str):
        st, obj, _raw = _request(
            self.OPENAPI + "/sash/api/v1/me/campaigns", "GET", None, self._headers(token), 15
        )
        if st == 200 and isinstance(obj, dict):
            return obj
        return {}

    # ---- 活动结构解析 -------------------------------------------------- #
    @staticmethod
    def _campaign_title(c: dict) -> str:
        for pl in c.get("placements") or []:
            if not isinstance(pl, dict):
                continue
            content = pl.get("content") or {}
            for lang in ("zh", "en"):
                block = content.get(lang) or {}
                title = str(block.get("title") or "").strip()
                if title:
                    return title
        return ""

    @classmethod
    def _campaign_amount(cls, c: dict):
        benefit = c.get("benefit") or {}
        try:
            amt = float(benefit.get("amount") or 0)
        except Exception:
            amt = 0.0
        return amt

    @classmethod
    def _is_benefit_campaign(cls, c: dict) -> bool:
        """真正的领奖活动（每日 100 Credits 就是 CLAIM_BENEFIT + CREDITS）；其它 VIEW_DETAILS 只是推广入口。"""
        if not isinstance(c, dict):
            return False
        action = str(c.get("actionType") or "").upper()
        benefit = c.get("benefit") or {}
        kind = str(benefit.get("kind") or "").upper()
        if action == "CLAIM_BENEFIT":
            return kind in ("", "CREDITS")
        # 兼容没有 actionType 的旧结构
        return bool(c.get("claimable")) and kind == "CREDITS" and bool(c.get("claimStatus") or c.get("claimable"))

    @staticmethod
    def _campaign_claimable(c: dict) -> bool:
        if str(c.get("claimStatus") or "").upper() == "CLAIMABLE":
            return True
        return bool(c.get("claimable"))

    @staticmethod
    def _campaign_claimed(c: dict) -> bool:
        return str(c.get("claimStatus") or "").upper() == "CLAIMED"

    @classmethod
    def _is_daily_campaign(cls, c: dict) -> bool:
        title = cls._campaign_title(c).lower()
        return ("每天" in title) or ("每日" in title) or ("daily" in title) or ("claim" in title and "credits" in title)

    # ---- 本地记录领取到的签到奖励（用于展示到期时间）------------------ #
    @staticmethod
    def _to_ts(v):
        if v in (None, ""):
            return None
        try:
            if isinstance(v, (int, float)) or re.fullmatch(r"\d+(?:\.\d+)?", str(v).strip()):
                n = float(v)
                return n / 1000.0 if n > 1e12 else n
            return datetime.fromisoformat(str(v).strip().replace("Z", "+00:00")).timestamp()
        except Exception:
            return None

    @classmethod
    def _load_rewards(cls) -> list:
        try:
            with open(cls.REWARDS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            items = data.get("rewards") if isinstance(data, dict) else data
            return [x for x in (items or []) if isinstance(x, dict)]
        except Exception:
            return []

    @classmethod
    def _save_rewards(cls, items: list) -> None:
        try:
            tmp = cls.REWARDS_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"rewards": items}, f, ensure_ascii=False, indent=2)
            os.replace(tmp, cls.REWARDS_FILE)
        except Exception:
            pass

    @classmethod
    def _record_reward(cls, obj: dict, campaign: dict) -> None:
        if not isinstance(obj, dict):
            return
        exp_ts = cls._to_ts(obj.get("expiresAt"))
        if not exp_ts:
            return
        now = time.time()
        items = [x for x in cls._load_rewards() if (cls._to_ts(x.get("expiresAt")) or 0) > now]
        gid = str(obj.get("grantId") or obj.get("campaignId") or campaign.get("campaignId") or "")
        if gid:
            items = [x for x in items if str(x.get("grantId") or "") != gid]
        benefit = obj.get("benefit") if isinstance(obj.get("benefit"), dict) else (campaign.get("benefit") or {})
        try:
            amount = float(benefit.get("amount") or 0)
        except Exception:
            amount = 0.0
        if amount <= 0:
            amount = cls._campaign_amount(campaign) or 100.0
        items.append({
            "grantId": gid,
            "campaignId": str(campaign.get("campaignId") or obj.get("campaignId") or ""),
            "amount": amount,
            "claimedAt": obj.get("claimedAt") or "",
            "expiresAt": obj.get("expiresAt") or "",
        })
        cls._save_rewards(items)

    @classmethod
    def _rewards_expiry_text(cls) -> str:
        now = time.time()
        buckets: dict[str, float] = {}
        for x in cls._load_rewards():
            ts = cls._to_ts(x.get("expiresAt"))
            if not ts or ts <= now:
                continue
            day = datetime.fromtimestamp(ts).strftime("%Y-%m-%d")
            try:
                amt = float(x.get("amount") or 0)
            except Exception:
                amt = 0.0
            if amt > 0:
                buckets[day] = buckets.get(day, 0.0) + amt
        if not buckets:
            return ""
        ordered = sorted(buckets.items())
        first_date, first_amt = ordered[0]
        try:
            days = (datetime.strptime(first_date, "%Y-%m-%d").date() - datetime.now().date()).days
        except Exception:
            days = 0
        when = ("还有 %d 天" % days) if days > 0 else ("今天到期" if days == 0 else "已过期")
        text = "积分到期：%s 到期 %s Credits（%s）" % (first_date, _fmt_num(first_amt), when)
        if len(ordered) > 1:
            text += "；另有 %d 笔，最晚 %s" % (len(ordered) - 1, ordered[-1][0])
        return text

    # ---- 对外接口 ------------------------------------------------------ #
    def refresh(self) -> PlatformState:
        st = self._state()
        st.updated_at = time.time()
        st.cycle_day = self._cycle_day()
        try:
            token = self._load_token()
        except NotLoggedIn as exc:
            st.status, st.status_text, st.note = NOLOGIN, "未登录", str(exc)
            return st

        # 账号信息 + 登录有效性
        s0, user, _ = _request(self.OPENAPI + "/api/v3/user/status", "GET", None, self._headers(token), 15)
        if s0 in (401, 403):
            st.status, st.status_text = NOLOGIN, "登录失效"
            st.note = "Qoder CN 登录已失效，请打开客户端重新登录"
            return st
        if s0 == 200 and isinstance(user, dict):
            name = user.get("name") or ""
            tag = user.get("userTag") or ""
            st.account = ("%s · %s" % (name, tag)).strip(" ·") if (name or tag) else "已登录"
        else:
            st.account = "已登录"

        # 积分
        s1, usage = self._get_usage(token)
        if s1 in (401, 403):
            st.status, st.status_text = NOLOGIN, "登录失效"
            st.note = "Qoder CN 登录已失效，请打开客户端重新登录"
            return st
        if s1 == 200 and isinstance(usage, dict):
            q = (usage.get("qoderUsage") or {})
            uq = q.get("userQuota") or {}
            aq = q.get("addOnQuota") or {}
            try:
                rem = float(uq.get("remaining") or 0)
                addon_rem = float(aq.get("remaining") or 0)
                st.balance = rem + addon_rem
                st.balance_text = _fmt_num(st.balance)
                sub = "套餐剩余 %s/%s" % (_fmt_num(uq.get("remaining") or 0), _fmt_num(uq.get("total") or 0))
                if aq:
                    sub += " · 加量包 %s/%s" % (_fmt_num(aq.get("remaining") or 0), _fmt_num(aq.get("total") or 0))
                st.balance_sub = sub
            except Exception:
                pass

        # 签到活动（活动中心 campaigns；服务端只给带 Cosy-ClientType 的客户端下发）
        campaigns = self._get_campaigns(token)
        camp_list = campaigns.get("campaigns") if isinstance(campaigns, dict) else None
        benefit_camps = [c for c in (camp_list or []) if self._is_benefit_campaign(c)]
        claimable_camps = [c for c in benefit_camps if self._campaign_claimable(c)]
        claimed_camps = [c for c in benefit_camps if self._campaign_claimed(c)]

        # 领到的签到奖励到期提醒（仅当账上还有加量包余额时显示）
        try:
            addon_left = float(((usage or {}).get("qoderUsage") or {}).get("addOnQuota", {}).get("remaining") or 0)
        except Exception:
            addon_left = 0.0
        if addon_left > 0.005:
            st.expiry_text = self._rewards_expiry_text()

        today = st.cycle_day
        today_claimed = [c for c in claimed_camps
                         if (not self._campaign_day(c)) or self._campaign_day(c) == today]
        old_claimed = [c for c in claimed_camps
                       if self._campaign_day(c) and self._campaign_day(c) != today]
        if claimable_camps:
            amt = sum(self._campaign_amount(c) for c in claimable_camps) or 100
            titles = [self._campaign_title(c) for c in claimable_camps if self._campaign_title(c)]
            label = titles[0] if titles else "今日签到奖励"
            st.status, st.status_text = READY, "待签到"
            st.note = "%s：可领 %s Credits（每日 10:00 刷新，领取后 30 天有效）" % (label, _fmt_num(amt))
        elif today_claimed:
            daily = [c for c in today_claimed if self._is_daily_campaign(c)] or today_claimed
            amt = sum(self._campaign_amount(c) for c in daily) or 100
            st.status, st.status_text = DONE, "已签到"
            st.note = "今日已领取 %s Credits（每日 10:00 刷新新一轮）" % _fmt_num(amt)
        elif old_claimed:
            # 每日 10:00 才刷新：早上 10 点前接口仍是上一轮已领状态，不能当今日已签到。
            src = [c for c in old_claimed if self._is_daily_campaign(c)] or old_claimed
            amt = sum(self._campaign_amount(c) for c in src) or 100
            days = sorted({self._campaign_day(c) for c in src if self._campaign_day(c)})
            day_txt = days[-1][5:] if days else "上一轮"
            st.status, st.status_text = WAIT, "待刷新"
            st.note = "每日 10:00 刷新新一轮；上一轮 %s 已领取 %s Credits，到点后会自动再签" % (
                day_txt, _fmt_num(amt))
        else:
            st.status, st.status_text = NONE, "无签到活动"
            user_type = str((user or {}).get("userType") or "").lower() if isinstance(user, dict) else ""
            eligible_acct = any(k in user_type for k in ("trial", "professional", "premium", "ultimate", "personal_paid"))
            if eligible_acct:
                st.note = "本轮签到入口暂未开放（每日 10:00 刷新，稍后会自动出现）"
            else:
                st.note = "当前账号不在每日 100 Credits 活动范围内（仅试用期、个人付费订阅及会员卡用户可领）"
        return st

    @staticmethod
    def _pick_id(item: dict) -> str:
        for k in ("activityId", "activity_id", "id", "campaignId", "campaign_id"):
            v = item.get(k)
            if isinstance(v, (str, int)) and str(v).strip():
                return str(v)
        return ""

    def claim(self) -> tuple[PlatformState, str]:
        before = self.refresh()
        if before.status == DONE:
            return before, "Qoder CN 今日已签到过"
        if before.status == WAIT:
            return before, "新一轮每日 10:00 才开始（%s）" % (before.note or "到点后会自动再签")
        if before.status != READY:
            return before, "Qoder CN 当前无可领取的签到奖励" + ("（%s）" % before.note if before.note else "")
        try:
            token = self._load_token()
        except NotLoggedIn as exc:
            return before, str(exc)
        hdr = self._headers(token)
        campaigns = self._get_campaigns(token)
        targets = [
            c for c in (campaigns.get("campaigns") or [])
            if self._is_benefit_campaign(c) and self._campaign_claimable(c)
        ]
        # 每日签到排在最前
        targets.sort(key=lambda c: 0 if self._is_daily_campaign(c) else 1)
        messages = []
        ok_any = False
        for c in targets:
            cid = self._pick_id(c)
            if not cid:
                continue
            url = self.OPENAPI + "/sash/api/v1/me/campaigns/%s/claim" % urllib.parse.quote(cid)
            s, obj, raw = _request(url, "POST", None, hdr, 15)
            ok = (
                s == 200
                and isinstance(obj, dict)
                and (str(obj.get("status") or "").upper() == "CLAIMED" or obj.get("code") == 0)
            )
            if ok:
                ok_any = True
                self._record_reward(obj, c)
                amt = self._campaign_amount(c) or 100
                title = self._campaign_title(c) or "签到奖励"
                exp_txt = ""
                exp_ts = self._to_ts(obj.get("expiresAt"))
                if exp_ts:
                    exp_txt = "，%s 到期" % datetime.fromtimestamp(exp_ts).strftime("%Y-%m-%d")
                messages.append("%s 已领取（+%s Credits%s）" % (title, _fmt_num(amt), exp_txt))
            else:
                msg = (obj.get("msg") or obj.get("message")) if isinstance(obj, dict) else raw[:80]
                messages.append("领取失败：%s" % (msg or ("HTTP %s" % s)))

        after = self.refresh()
        # 部分时候加量包入账有几秒延迟；若领完余额未变，稍等重查一次再判断
        if ok_any and before.balance is not None and after.balance is not None and after.balance <= before.balance:
            time.sleep(2.5)
            after = self.refresh()
        if ok_any:
            gained = ""
            if before.balance is not None and after.balance is not None:
                if after.balance > before.balance:
                    gained = "，积分 %s → %s" % (_fmt_num(before.balance), _fmt_num(after.balance))
                else:
                    gained = "（当前积分 %s，若加量包未即时入账可稍后再查余额）" % _fmt_num(after.balance)
            return after, "Qoder CN 签到成功：%s%s" % ("；".join(messages), gained)
        if not messages:
            return after, "Qoder CN 暂无可领取的签到奖励"
        return after, "Qoder CN 领取失败：" + "；".join(messages)


# --------------------------------------------------------------------------- #
# WorkBuddy（腾讯）
#   原理（参考 88lin/workbuddy-auto-signin）：
#   登录凭证 $wbEncrypted 用客户端运行时里的 atRestSecretKey 做 AES-256-GCM 加密，
#   以 ELECTRON_RUN_AS_NODE=1 启动 WorkBuddy-app.exe 运行一小段 JS 即可借客户端
#   自己的 storage 模块拿到密钥并解开 accessToken，随后直接调用官方签到接口。
# --------------------------------------------------------------------------- #
_WB_DECRYPT_JS = r"""
'use strict';
const fs = require('fs');
const crypto = require('crypto');
const value = JSON.parse(fs.readFileSync(0, 'utf8'));
const b = s => { if (typeof s !== 'string') throw new Error('bad'); const x = Buffer.from(s, 'base64'); if (x.toString('base64') !== s) throw new Error('badb64'); return x; };
const envelope = JSON.parse(b(value.envelope).toString('utf8'));
const storage = process._linkedBinding('electron_browser_workbuddy_storage');
const payload = JSON.parse(storage.loggerGet());
const key = crypto.createHash('sha256').update(payload.atRestSecretKey, 'utf8').digest();
const kid = crypto.createHash('sha256').update(key).digest('hex').slice(0, 16);
if (kid !== envelope.keyId) throw new Error('KEY_MISMATCH');
const lp = s => { const bytes = Buffer.from(s, 'utf8'); const length = Buffer.alloc(4); length.writeUInt32BE(bytes.length); return Buffer.concat([length, bytes]); };
const aad = Buffer.concat([Buffer.from('WB-AAD\0', 'ascii'), Buffer.from([1]), lp('WBEV1'), lp('sym-v1'), Buffer.from([0, 0, 0, 1]), lp(envelope.keyId), Buffer.from([2, 0, 0])]);
const cipher = crypto.createDecipheriv('aes-256-gcm', key, b(envelope.nonce), {authTagLength: 16});
cipher.setAAD(aad); cipher.setAuthTag(b(envelope.authTag));
const pt = Buffer.concat([cipher.update(b(envelope.ciphertext)), cipher.final()]).toString('utf8');
process.stdout.write(pt);
"""


class WorkBuddyProvider:
    key = "workbuddy"
    name = "WorkBuddy"
    vendor = "腾讯 · AI 办公助手"
    color = "#0EA5A0"
    icon = "W"

    INFO = r"%USERPROFILE%\.workbuddy\auth\workbuddy-desktop.info"
    INSTALL_ROOT = r"%LOCALAPPDATA%\Programs\WorkBuddy"

    def __init__(self):
        self._token_cache: dict[str, str] = {}

    def _state(self) -> PlatformState:
        return PlatformState(self.key, self.name, self.vendor, self.color, self.icon)

    # ---- 定位客户端运行时 -------------------------------------------------- #
    def _find_runtime_exe(self) -> str:
        """WorkBuddy.exe 只是版本启动器，真正带 storage 模块的是 versions/<ver>/WorkBuddy-app.exe。"""
        root = os.path.expandvars(self.INSTALL_ROOT)
        versions_dir = os.path.join(root, "versions")
        cands: list[str] = []
        if os.path.isdir(versions_dir):
            for name in os.listdir(versions_dir):
                exe = os.path.join(versions_dir, name, "WorkBuddy-app.exe")
                if os.path.isfile(exe):
                    cands.append(exe)
        if not cands:
            return ""
        # activation.record 记录当前激活版本，优先使用
        active = ""
        rec = os.path.join(root, "activation.record")
        if os.path.isfile(rec):
            try:
                with open(rec, "r", encoding="utf-8", errors="ignore") as f:
                    txt = f.read()
                for exe in cands:
                    ver = os.path.basename(os.path.dirname(exe))
                    if ver and ver in txt:
                        active = exe
                        break
            except OSError:
                pass
        if active:
            return active
        cands.sort(key=lambda p: os.path.getmtime(p), reverse=True)
        return cands[0]

    def _decrypt_token(self, exe: str, enc: dict) -> str:
        env = {k: v for k, v in os.environ.items()
               if not k.upper().startswith(("NODE_", "ELECTRON_", "WORKBUDDY_"))}
        env["ELECTRON_RUN_AS_NODE"] = "1"
        flags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
        try:
            proc = subprocess.run(
                [exe, "-e", _WB_DECRYPT_JS],
                input=json.dumps(enc).encode("utf-8"),
                capture_output=True, timeout=30, env=env,
                cwd=os.path.dirname(exe), creationflags=flags,
            )
        except Exception as exc:
            raise RuntimeError("调用 WorkBuddy 运行时解密失败：%s" % exc)
        token = proc.stdout.decode("utf-8", "replace").strip()
        if proc.returncode != 0 or not token:
            err = proc.stderr.decode("utf-8", "replace").strip().splitlines()
            raise RuntimeError("WorkBuddy 凭证解密失败：%s" % (err[-1] if err else "退出码 %s" % proc.returncode))
        return token

    def _get_token(self, info: dict, exe: str, force: bool = False) -> str:
        auth = info.get("auth") or {}
        enc = auth.get("accessToken")
        if not isinstance(enc, dict) or not enc.get("envelope"):
            raise NotLoggedIn("WorkBuddy 登录凭证为空，请在客户端重新登录")
        cache_key = hashlib.sha256(json.dumps(enc, sort_keys=True).encode("utf-8")).hexdigest()
        if not force and cache_key in self._token_cache:
            return self._token_cache[cache_key]
        token = self._decrypt_token(exe, enc)
        self._token_cache[cache_key] = token
        return token

    @staticmethod
    def _headers(token: str, info: dict) -> dict:
        auth = info.get("auth") or {}
        acc = info.get("account") or {}
        h = {
            "Accept": "application/json",
            "Authorization": "Bearer " + token,
            "X-User-Id": str(acc.get("uid") or ""),
            "User-Agent": "WorkBuddy",
        }
        domain = str(auth.get("domain") or "").strip()
        if domain:
            h["X-Domain"] = domain
        ent = acc.get("enterpriseId")
        if ent:
            h["X-Enterprise-Id"] = str(ent)
            h["X-Tenant-Id"] = str(ent)
        return h

    @staticmethod
    def _base(info: dict) -> str:
        domain = str((info.get("auth") or {}).get("domain") or "www.workbuddy.cn").strip()
        if not domain.startswith("http"):
            domain = "https://" + domain
        return domain.rstrip("/")

    @staticmethod
    def _payload(obj) -> dict:
        if isinstance(obj, dict):
            data = obj.get("data")
            if isinstance(data, dict):
                return data
            return obj
        return {}

    @staticmethod
    def _parse_time(v):
        if v in (None, ""):
            return None
        try:
            if isinstance(v, (int, float)) or (isinstance(v, str) and v.strip().isdigit()):
                n = float(v)
                if n > 1e12:
                    n /= 1000.0
                return datetime.fromtimestamp(n)
        except Exception:
            pass
        if isinstance(v, str):
            txt = v.strip().replace("T", " ")
            for cand, fmt in ((txt[:19], "%Y-%m-%d %H:%M:%S"), (txt[:16], "%Y-%m-%d %H:%M"), (txt[:10], "%Y-%m-%d")):
                try:
                    return datetime.strptime(cand, fmt)
                except Exception:
                    continue
        return None

    def _credit_overview(self, base: str, token: str, info: dict, st: PlatformState):
        """读取真正的当前可用积分（get-user-resource-summary）和各笔积分到期时间。"""
        hdr = self._headers(token, info)
        s, obj, _ = _request(base + "/billing/meter/get-user-resource-summary", "POST", {}, hdr, 20)
        if s != 200 or not isinstance(obj, dict) or obj.get("code") not in (0, None):
            return
        d = obj.get("data") or {}
        try:
            total = float(d.get("TotalCredits"))
        except Exception:
            return
        st.balance = round(total, 2)
        st.balance_text = _fmt_num(st.balance)
        plan = str(d.get("SubscriptionPackageName") or ("付费版" if d.get("IsPaidUser") else "免费版"))
        st.balance_sub = "%s · 当前可用积分" % plan

        codes = [str(p.get("PackageCode")) for p in (d.get("Packages") or [])
                 if isinstance(p, dict) and p.get("PackageCode")]
        if not codes:
            return
        rows = []
        for path, extra in (("/billing/meter/get-user-resource-free-packages", {}),
                            ("/billing/meter/get-user-resource-paid-packages", {"NeedRenewInfo": True})):
            seen = 0
            for page in range(1, 6):
                body = {"PageNumber": page, "PageSize": 200, "PackageCodes": codes}
                body.update(extra)
                s2, o2, _ = _request(base + path, "POST", body, hdr, 20)
                if s2 != 200 or not isinstance(o2, dict) or o2.get("code") not in (0, None):
                    break
                dd = o2.get("data") or {}
                got = dd.get("Accounts") or []
                rows.extend(got)
                seen += len(got)
                tc = int(dd.get("TotalCount") or 0)
                if not got or len(got) < 200 or (tc and seen >= tc):
                    break
        buckets: dict[str, float] = {}
        for r in rows:
            if not isinstance(r, dict):
                continue
            try:
                rem = float(r.get("CycleCapacityRemainPrecise") or r.get("CycleCapacityRemain") or 0)
            except Exception:
                rem = 0.0
            if rem <= 0.005:
                continue
            exp = self._parse_time(r.get("DeductionEndTime") or r.get("ExpiredTime") or r.get("CycleEndTime"))
            if not exp:
                continue
            key = exp.strftime("%Y-%m-%d")
            buckets[key] = buckets.get(key, 0.0) + rem
        if not buckets:
            return
        ordered = sorted(buckets.items())
        first_date, first_amt = ordered[0]
        try:
            days = (datetime.strptime(first_date, "%Y-%m-%d").date() - datetime.now().date()).days
        except Exception:
            days = 0
        if days > 0:
            when = "还有 %d 天" % days
        elif days == 0:
            when = "今天到期"
        else:
            when = "已过期"
        text = "积分到期：%s 到期 %s 分（%s）" % (first_date, _fmt_num(round(first_amt, 2)), when)
        if len(ordered) > 1:
            text += "；另有 %d 笔，最晚 %s" % (len(ordered) - 1, ordered[-1][0])
        st.expiry_text = text

    # ---- 对外接口 ------------------------------------------------------ #
    def refresh(self) -> PlatformState:
        st = self._state()
        st.updated_at = time.time()
        path = os.path.expandvars(self.INFO)
        if not os.path.exists(path):
            st.status, st.status_text = NOLOGIN, "未登录"
            st.note = "未找到 WorkBuddy 登录信息（请先安装并登录 WorkBuddy 客户端）"
            return st
        try:
            with open(path, "r", encoding="utf-8") as f:
                info = json.load(f)
        except Exception as exc:
            st.status, st.status_text = ERROR, "读取失败"
            st.note = "读取 WorkBuddy 登录信息失败：%s" % exc
            return st

        acc = info.get("account") or {}
        auth = info.get("auth") or {}
        uid = str(acc.get("uid") or "")
        kind = {"personal": "个人账号", "enterprise": "企业账号"}.get(str(acc.get("type") or ""), "已登录")
        if uid:
            st.account = "%s · UID %s…" % (kind, uid[:8])
        else:
            st.account = kind

        expires = float(auth.get("expiresAt") or 0)
        if expires and expires < time.time() * 1000:
            st.status, st.status_text = NOLOGIN, "登录已过期"
            st.note = "请打开 WorkBuddy 重新登录"
            return st

        exe = self._find_runtime_exe()
        if not exe:
            st.status, st.status_text = ERROR, "未找到客户端"
            st.note = "未找到 WorkBuddy 客户端运行时，请确认已安装 WorkBuddy 桌面端"
            return st

        base = self._base(info)
        for attempt in range(2):
            try:
                token = self._get_token(info, exe, force=(attempt > 0))
            except NotLoggedIn as exc:
                st.status, st.status_text = NOLOGIN, "未登录"
                st.note = str(exc)
                return st
            except Exception as exc:
                st.status, st.status_text = ERROR, "解密失败"
                st.note = str(exc)
                return st
            status, obj, _raw = _request(
                base + "/v2/billing/meter/checkin-activity-status", "POST", {}, self._headers(token, info), 20
            )
            if status in (401, 403) and attempt == 0:
                continue  # 缓存令牌可能失效，重新解密再试一次
            break

        if status in (401, 403):
            st.status, st.status_text = NOLOGIN, "登录失效"
            st.note = "WorkBuddy 登录已失效，请打开客户端重新登录"
            return st
        if status != 200 or not isinstance(obj, dict):
            st.status, st.status_text = ERROR, "查询失败"
            st.note = "WorkBuddy 签到接口返回异常（HTTP %s）" % (status or "无响应")
            return st
        code = obj.get("code")
        if code not in (0, None):
            st.status, st.status_text = ERROR, "查询失败"
            st.note = "WorkBuddy 接口提示：%s" % (obj.get("msg") or obj.get("message") or ("code %s" % code))
            return st

        d = self._payload(obj)
        active = bool(d.get("active"))
        checked = bool(d.get("today_checked_in"))
        daily = d.get("daily_credit") or 0
        streak = d.get("streak_days") or 0
        cumulative = d.get("cumulative_days") or 0
        end_time = str(d.get("end_time") or "")[:10]
        theme = str(d.get("theme_name") or "")

        # 余额与到期：checkin-activity-status 里的 total_credits 是累计签到积分，不能当余额。
        # 真实可用积分在 /billing/meter/get-user-resource-summary 的 TotalCredits；
        # 各笔积分的到期时间来自 free/paid-packages 明细的 DeductionEndTime。
        try:
            self._credit_overview(base, token, info, st)
        except Exception:
            pass

        if not active:
            st.status, st.status_text = NONE, "无签到活动"
            st.note = "WorkBuddy 当前没有进行中的签到活动"
        elif checked:
            st.status, st.status_text = DONE, "已签到"
            parts = []
            if daily:
                parts.append("今日已领 +%s 积分" % _fmt_num(d.get("today_credit") or daily))
            if streak:
                parts.append("已连续签到 %s 天" % streak)
            if end_time:
                parts.append("活动至 %s" % end_time)
            st.note = "，".join(parts) or "今日已签到"
        else:
            st.status, st.status_text = READY, "待签到"
            tip = "今日可领 +%s 积分" % _fmt_num(d.get("today_credit") or daily)
            if streak:
                tip += "，已连续签到 %s 天" % streak
            if end_time:
                tip += "（活动至 %s）" % end_time
            st.note = tip
        return st

    def claim(self) -> tuple[PlatformState, str]:
        before = self.refresh()
        if before.status == DONE:
            return before, "WorkBuddy 今日已签到过"
        if before.status != READY:
            if before.status in (NOLOGIN, ERROR):
                return before, "WorkBuddy 暂无法签到：%s" % before.status_text
            return before, "WorkBuddy 当前无可领取的签到奖励（%s）" % before.status_text

        try:
            with open(os.path.expandvars(self.INFO), "r", encoding="utf-8") as f:
                info = json.load(f)
            exe = self._find_runtime_exe()
            token = self._get_token(info, exe)
        except Exception as exc:
            return before, "WorkBuddy 读取凭证失败：%s" % exc

        status, obj, raw = _request(
            self._base(info) + "/v2/billing/meter/daily-checkin", "POST", {},
            self._headers(token, info), 20,
        )
        ok = status == 200 and isinstance(obj, dict) and (obj.get("code") in (0, None))
        if not ok:
            if status in (401, 403):
                return before, "WorkBuddy 登录已失效，请打开客户端重新登录"
            msg = ""
            if isinstance(obj, dict):
                msg = str(obj.get("msg") or obj.get("message") or "")
            return before, "WorkBuddy 领取失败：%s" % (msg or ("HTTP %s" % (status or "无响应")))

        after = self.refresh()
        gained = ""
        if before.balance is not None and after.balance is not None and after.balance > before.balance:
            gained = "，+%s 积分" % _fmt_num(after.balance - before.balance)
        return after, "WorkBuddy 签到成功%s" % gained


# --------------------------------------------------------------------------- #
# 华为码道 CodeArts（华为云）
#   协议对齐开源实现 dsh-checkin-all 的 codearts.js。全部请求打同一网关
#   https://snap-access.cn-north-4.myhuaweicloud.com：
#     GET  /snap-manager/v1/statistics/plugin    账户信息（是否积分计费账户 + 余量）
#     GET  /v1/ops/delivery?channel=IDE          活动列表，找 type=USER_LOGIN 那条
#     POST /v1/ops/claim   {campaignId, channel} 领取
#     POST /v1/ops/confirm {campaignId}          确认（拿到 id 才做，返回值忽略）
#   每个请求都用华为云 AK/SK 做 SDK-HMAC-SHA256 签名；凭据是华为云 AK/SK：
#     { access_key_id, secret_access_key, security_token? }
#   凭据来源：plugin_data/checkin/codearts.json，或环境变量 CODEARTS_AK / CODEARTS_SK / CODEARTS_ST。
#   「今天」按北京时间算（这里只用于展示，签到幂等由活动 claimable/status 决定）。
# --------------------------------------------------------------------------- #
CODEARTS_BASE = "https://snap-access.cn-north-4.myhuaweicloud.com"
CODEARTS_PACKAGE_INFO_PATH = "/snap-manager/v1/statistics/plugin"
CODEARTS_OPS_DELIVERY_PATH = "/v1/ops/delivery"
CODEARTS_OPS_CLAIM_PATH = "/v1/ops/claim"
CODEARTS_OPS_CONFIRM_PATH = "/v1/ops/confirm"
CODEARTS_OPS_CHANNEL = "IDE"
CODEARTS_DAILY_LOGIN_TYPE = "USER_LOGIN"
CODEARTS_CLAIMED_STATUSES = ("CLAIMED", "CONFIRMED", "CONSUMED")


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sdk_date(now=None) -> str:
    """华为云 x-sdk-date：UTC 的 YYYYMMDDTHHMMSSZ。"""
    d = now or datetime.now(timezone.utc)
    return d.strftime("%Y%m%dT%H%M%SZ")


def _codearts_authorization(ak, sk, security_token, method, url, body, date=None) -> dict:
    """华为云 SDK-HMAC-SHA256 签名，返回可直接发送的请求头。

    两个易错点（与官方客户端一致）：
      1) 参与签名的 URI 必须补尾斜杠（/v1/ops/claim 签成 /v1/ops/claim/），
         但真正发出去的请求不带斜杠——签名和请求用的不是同一个 url 串。
      2) host 参与签名，但不手动塞进请求头（交给运行时），否则会和签名对不上。
    """
    u = urllib.parse.urlparse(url)
    uri = u.path or "/"
    if not uri.endswith("/"):
        uri += "/"
    query = u.query or ""
    date = date or _sdk_date()
    payload = b"" if body is None else (body if isinstance(body, bytes) else str(body).encode("utf-8"))
    payload_hash = _sha256_hex(payload)

    signed = {
        "host": u.netloc,
        "x-sdk-date": date,
        "x-sdk-content-sha256": payload_hash,
    }
    if security_token:
        signed["x-security-token"] = security_token
    if str(method).upper() != "GET":
        signed["content-type"] = "application/json"

    keys = sorted(signed.keys())
    canonical_request = "\n".join([
        method,
        uri,
        query,
        "\n".join("%s:%s" % (k, signed[k]) for k in keys),
        "",
        ";".join(keys),
        payload_hash,
    ])
    string_to_sign = "\n".join([
        "SDK-HMAC-SHA256", date, _sha256_hex(canonical_request.encode("utf-8")),
    ])
    signature = hmac.new(sk.encode("utf-8"), string_to_sign.encode("utf-8"),
                         hashlib.sha256).hexdigest()
    authorization = "SDK-HMAC-SHA256 Access=%s,SignedHeaders=%s,Signature=%s" % (
        ak, ";".join(keys), signature)

    headers = {k: v for k, v in signed.items() if k != "host"}
    headers["Authorization"] = authorization
    headers["Agent-Type"] = "PromptCenter"
    headers["X-Language"] = "zh-cn"
    return headers


def _codearts_request(cred, method, path, payload=None, timeout=20):
    """带华为云签名的请求，返回 (http_status, json_obj_or_None, raw_text)。异常时 status=0。"""
    ak = str((cred or {}).get("access_key_id") or "")
    sk = str((cred or {}).get("secret_access_key") or "")
    st = str((cred or {}).get("security_token") or "")
    if not ak or not sk:
        return 0, None, "缺少 AK/SK"
    url = CODEARTS_BASE + path
    body = None
    if payload is not None:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    headers = _codearts_authorization(ak, sk, st, method, url, body)
    headers.setdefault("Accept", "application/json")
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
            status = resp.status
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        status = exc.code
    except Exception as exc:  # 超时、断网、DNS 失败……
        return 0, None, "网络请求失败：%s" % exc
    try:
        obj = json.loads(raw) if raw.strip() else None
    except Exception:
        obj = None
    return status, obj, raw


def _codearts_unwrap(obj):
    """拆掉 { code, data } 信封，返回 (data, error_msg)。

    同一网关并非所有接口都套信封：/v1/ops/* 数据在 data 里，
    /snap-manager/v1/statistics/plugin 直接返回业务对象（metrics/package 在顶层）。
    """
    if not isinstance(obj, dict):
        return None, "返回不是 JSON 对象"
    code = obj.get("code")
    if code is not None:
        try:
            code_n = float(code)
        except Exception:
            code_n = 0.0
        if code_n != 0:
            return None, str(obj.get("message") or obj.get("msg") or ("业务码 %s" % code))
    return obj.get("data", obj), ""


def _first_num(obj, *keys) -> float:
    if not isinstance(obj, dict):
        return 0.0
    for k in keys:
        v = obj.get(k)
        if v in (None, ""):
            continue
        try:
            return float(v)
        except Exception:
            continue
    return 0.0


class CodeArtsProvider:
    key = "codearts"
    name = "华为码道"
    vendor = "华为云 · AI 编程"
    color = "#C7000B"
    icon = "码"

    # 由插件设置为 plugin_data/checkin/codearts.json；未设置时只认环境变量。
    CRED_FILE = ""

    def _state(self) -> PlatformState:
        return PlatformState(self.key, self.name, self.vendor, self.color, self.icon)

    def _load_credential(self) -> dict:
        raw = {}
        path = str(self.CRED_FILE or "").strip()
        if path:
            p = os.path.expandvars(os.path.expanduser(path))
            if os.path.exists(p):
                try:
                    with open(p, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    if isinstance(data, dict):
                        raw = data
                except Exception as exc:
                    raise NotLoggedIn("读取华为码道凭据失败：%s" % exc) from exc
        ak = os.environ.get("CODEARTS_AK") or raw.get("access_key_id") or raw.get("ak")
        sk = os.environ.get("CODEARTS_SK") or raw.get("secret_access_key") or raw.get("sk")
        st = os.environ.get("CODEARTS_ST") or raw.get("security_token") or raw.get("st") or ""
        if not ak or not sk:
            raise NotLoggedIn(
                "华为码道未配置凭据：请把华为云访问密钥 AK/SK 写入 "
                "plugin_data/checkin/codearts.json（{\"access_key_id\":\"...\","
                "\"secret_access_key\":\"...\",\"security_token\":\"\"}），"
                "或设置环境变量 CODEARTS_AK / CODEARTS_SK")
        return {"access_key_id": str(ak).strip(),
                "secret_access_key": str(sk).strip(),
                "security_token": str(st or "").strip()}

    def _fetch_info(self, cred) -> dict:
        status, obj, raw = _codearts_request(cred, "GET", CODEARTS_PACKAGE_INFO_PATH)
        if status in (401, 403):
            raise NotLoggedIn("华为云 AK/SK 无效或临时凭据已过期，请检查/重新获取")
        if status != 200:
            raise RuntimeError("账户信息接口 HTTP %s：%s" % (status or "无响应", raw[:120]))
        data, err = _codearts_unwrap(obj)
        if err:
            raise RuntimeError("账户信息接口异常：%s" % err)
        pkg = (data or {}).get("package") or {}
        is_credit = pkg.get("is_credit_package") is True or str(pkg.get("is_credit_package")).lower() == "true"
        is_token = pkg.get("is_token_package") is True or str(pkg.get("is_token_package")).lower() == "true"
        metrics = (data or {}).get("metrics") or []
        remaining = 0.0
        for m in metrics:
            if isinstance(m, dict) and m.get("name") == "usageTotalPackageCredit":
                try:
                    remaining = float(m.get("package_credit_remain") or 0)
                except Exception:
                    remaining = 0.0
        if not remaining:
            for m in metrics:
                if isinstance(m, dict):
                    try:
                        remaining += float(m.get("package_credit_remain") or 0)
                    except Exception:
                        pass
        return {"is_credit_package": is_credit, "is_token_package": is_token,
                "remaining": remaining, "package_name": str(pkg.get("package_name_cn") or "")}

    def _fetch_daily_activity(self, cred):
        status, obj, raw = _codearts_request(
            cred, "GET", CODEARTS_OPS_DELIVERY_PATH + "?channel=" + CODEARTS_OPS_CHANNEL)
        if status in (401, 403):
            raise NotLoggedIn("华为云临时凭据已过期，请重新获取 AK/SK")
        if status != 200:
            raise RuntimeError("活动接口 HTTP %s：%s" % (status or "无响应", raw[:120]))
        data, err = _codearts_unwrap(obj)
        if err:
            raise RuntimeError("活动接口异常：%s" % err)
        items = (data or {}).get("items") if isinstance(data, dict) else None
        for it in (items or []):
            if isinstance(it, dict) and str(it.get("type") or "") == CODEARTS_DAILY_LOGIN_TYPE:
                return it
        return None

    def refresh(self) -> PlatformState:
        st = self._state()
        st.updated_at = time.time()
        try:
            cred = self._load_credential()
        except NotLoggedIn as exc:
            st.status, st.status_text, st.note = NOLOGIN, "未配置凭据", str(exc)
            return st
        try:
            info = self._fetch_info(cred)
        except NotLoggedIn as exc:
            st.status, st.status_text, st.note = NOLOGIN, "鉴权失败", str(exc)
            return st
        except Exception as exc:
            st.status, st.status_text, st.note = ERROR, "查询失败", str(exc)
            return st

        if info["remaining"]:
            st.balance = round(info["remaining"], 2)
            st.balance_text = _fmt_num(st.balance)
            st.balance_sub = info["package_name"] or "华为码道积分余额"
        st.account = "华为云 AK/SK 已配置"

        if not info["is_credit_package"]:
            st.status, st.status_text = NONE, "无签到资格"
            st.note = ("Token 计费账户，不在积分签到活动范围" if info["is_token_package"]
                       else "非积分计费账户，没有每日签到")
            return st

        try:
            act = self._fetch_daily_activity(cred)
        except NotLoggedIn as exc:
            st.status, st.status_text, st.note = NOLOGIN, "鉴权失败", str(exc)
            return st
        except Exception as exc:
            st.status, st.status_text, st.note = ERROR, "查询失败", str(exc)
            return st
        if act is None:
            st.status, st.status_text = NONE, "无签到活动"
            st.note = "未找到每日登录签到活动"
            return st

        claimable = act.get("claimable") is True
        act_status = str(act.get("status") or "")
        amount = _first_num(act, "benefitAmount", "amount", "creditAmount")
        if claimable:
            st.status, st.status_text = READY, "待签到"
            tip = "今日可领 %s 积分" % _fmt_num(amount) if amount else "今日可签到领积分"
            if st.balance:
                tip += "（账户余 %s）" % _fmt_num(st.balance)
            st.note = tip
        elif act_status in CODEARTS_CLAIMED_STATUSES:
            st.status, st.status_text = DONE, "已签到"
            st.note = "今日已签到领积分"
        else:
            st.status, st.status_text = NONE, "当前不可领"
            st.note = "当前不可领取（status=%s）" % (act_status or "空")
        return st

    def claim(self) -> tuple[PlatformState, str]:
        before = self.refresh()
        if before.status == DONE:
            return before, "华为码道今日已签到过"
        if before.status != READY:
            if before.status in (NOLOGIN, ERROR):
                return before, "华为码道暂无法签到：%s" % before.status_text
            return before, "华为码道当前无可领取的签到（%s）" % before.status_text
        try:
            cred = self._load_credential()
            act = self._fetch_daily_activity(cred)
        except NotLoggedIn as exc:
            return before, str(exc)
        except Exception as exc:
            return before, "华为码道读取活动失败：%s" % exc
        if act is None:
            return before, "华为码道未找到每日签到活动"
        campaign_id = "" if act.get("campaignId") in (None, "") else str(act.get("campaignId"))
        if not campaign_id:
            return before, "华为码道签到活动缺少 campaignId，无法领取"

        # 领取
        status, obj, raw = _codearts_request(
            cred, "POST", CODEARTS_OPS_CLAIM_PATH,
            {"campaignId": campaign_id, "channel": CODEARTS_OPS_CHANNEL})
        if status in (401, 403):
            return before, "华为码道登录已失效，请重新获取 AK/SK"
        if status != 200:
            return before, "华为码道领取失败：HTTP %s %s" % (status or "无响应", raw[:100])
        claim_data, err = _codearts_unwrap(obj)
        if err:
            return before, "华为码道领取失败：%s" % err

        # 确认：拿到 id 才做，返回值忽略，失败不影响领取结果
        if isinstance(claim_data, dict) and claim_data.get("id") not in (None, ""):
            try:
                _codearts_request(cred, "POST", CODEARTS_OPS_CONFIRM_PATH,
                                  {"campaignId": campaign_id})
            except Exception:
                pass

        after = self.refresh()
        credit = _first_num(claim_data, "benefitAmount", "credit", "credits", "creditAmount", "amount")
        if not credit:
            credit = _first_num(act, "benefitAmount", "amount", "creditAmount")
        gained = ("，+%s 积分" % _fmt_num(credit)) if credit else ""
        return after, "华为码道签到成功%s" % gained


# --------------------------------------------------------------------------- #
# 豆包（字节跳动）
#   原理：用独立数据目录 .doubao-profile 启动一个「签到专用」豆包实例并开 CDP 调试端口，
#   不动用户在用的主豆包。通过 CDP 点开左下角「更多」读取「可用额度」，
#   并扫描页面里的签到/领取按钮用真实鼠标事件点击。
# --------------------------------------------------------------------------- #
_DB_ACCOUNT_BTN_JS = r"""
(() => {
  for (const e of document.querySelectorAll("*")) {
    let s = "";
    for (const n of e.childNodes) if (n.nodeType === 3) s += n.textContent;
    if (s.trim() !== "免费体验") continue;
    const b = e.closest("button");
    const r = (b || e).getBoundingClientRect();
    if (r.width >= 40 && r.height >= 18 && r.top >= 0 && r.bottom <= window.innerHeight + 1 && r.left >= 0)
      return JSON.stringify({ x: r.left + r.width / 2, y: r.top + r.height / 2 });
  }
  let best = null;
  for (const e of document.querySelectorAll("button, [role=button]")) {
    const r = e.getBoundingClientRect();
    if (r.width < 100 || r.height < 28) continue;
    if (r.left < 0 || r.top < window.innerHeight - 110 || r.bottom > window.innerHeight) continue;
    const st = getComputedStyle(e);
    if (st.display === "none" || st.visibility === "hidden" || parseFloat(st.opacity) === 0) continue;
    const area = r.width * r.height;
    if (!best || area < best.area) best = { x: r.left + r.width / 2, y: r.top + r.height / 2, area: area };
  }
  return best ? JSON.stringify(best) : "";
})()
"""

_DB_QUOTA_RE = re.compile(r"可用额度\s*[\r\n\s]+([\d,]+)")

_DB_SCAN_JS = r"""
(() => {
  const ACTIONS = ["立即签到", "今日签到", "去签到", "签到", "立即领取", "领取积分", "领取", "去领取", "领积分", "签到有礼", "领取奖励", "免费领取"];
  const DONE = ["已签到", "今日已签到", "签到成功", "领取成功", "明日再来", "明天再来", "已领取", "今日已领取", "已领完", "今日已领"];
  const txtOf = e => {
    let s = "";
    for (const n of e.childNodes) { if (n.nodeType === 3) s += n.textContent; }
    s = s.replace(/\s+/g, " ").trim();
    if (s) return s;
    return (e.getAttribute && (e.getAttribute("aria-label") || e.getAttribute("title"))) || "";
  };
  const out = { actions: [], done: [] };
  for (const e of document.querySelectorAll("*")) {
    const t = txtOf(e);
    if (!t || t.length > 24) continue;
    const r = e.getBoundingClientRect();
    if (r.width < 8 || r.height < 6) continue;
    if (r.bottom < 0 || r.right < 0 || r.top > window.innerHeight || r.left > window.innerWidth) continue;
    const st = getComputedStyle(e);
    if (st.visibility === "hidden" || st.display === "none" || parseFloat(st.opacity) === 0) continue;
    if (DONE.indexOf(t) >= 0) { out.done.push({ text: t, area: r.width * r.height }); continue; }
    const idx = ACTIONS.indexOf(t);
    if (idx >= 0) out.actions.push({ text: t, prio: idx, area: r.width * r.height, x: r.left + r.width / 2, y: r.top + r.height / 2, tag: e.tagName });
  }
  out.actions.sort((a, b) => a.prio - b.prio || a.area - b.area);
  out.done.sort((a, b) => a.area - b.area);
  return JSON.stringify(out);
})()
"""


class DoubaoProvider:
    key = "doubao"
    name = "豆包"
    vendor = "字节跳动 · AI 助手"
    color = "#3D6BFF"
    icon = "豆"

    APP_EXE = r"%LOCALAPPDATA%\Doubao\Application\Doubao\app\Doubao.exe"
    USER_DATA = r"%LOCALAPPDATA%\Doubao\User Data"
    PROFILE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".doubao-profile")
    PORT = 9414

    def _state(self) -> PlatformState:
        return PlatformState(self.key, self.name, self.vendor, self.color, self.icon)

    # ---- 与签到专用实例通信 ------------------------------------------------ #
    @classmethod
    def _http_json(cls, path: str, timeout: float = 2.5):
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # 绕过系统代理直连本机
        with opener.open("http://127.0.0.1:%d%s" % (cls.PORT, path), timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", "replace"))

    def _ensure_running(self) -> tuple[bool, str]:
        try:
            self._http_json("/json/version")
            return True, ""
        except Exception:
            pass
        exe = os.path.expandvars(self.APP_EXE)
        if not os.path.isfile(exe):
            return False, "未安装"
        try:
            os.makedirs(self.PROFILE_DIR, exist_ok=True)
        except Exception:
            pass
        args = [
            exe,
            "--user-data-dir=" + self.PROFILE_DIR,
            "--remote-debugging-port=%d" % self.PORT,
            "--remote-allow-origins=*",
        ]
        flags = (0x00000008 | 0x00000200) if os.name == "nt" else 0  # DETACHED | NEW_PROCESS_GROUP
        try:
            subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, creationflags=flags, close_fds=True)
        except Exception as exc:
            return False, "启动签到专用豆包窗口失败：%s" % exc
        deadline = time.time() + 25
        while time.time() < deadline:
            time.sleep(0.8)
            try:
                self._http_json("/json/version", timeout=1.2)
                return True, ""
            except Exception:
                continue
        return False, "启动签到专用豆包窗口超时"

    def _targets(self) -> list[dict]:
        lst = self._http_json("/json/list", timeout=3)
        if not isinstance(lst, list):
            return []
        return [t for t in lst if isinstance(t, dict) and t.get("type") == "page" and t.get("webSocketDebuggerUrl")]

    @staticmethod
    def _main_target(targets: list[dict]) -> Optional[dict]:
        for prefix in ("doubao://doubao-chat", "doubao://doubao-launcher"):
            for t in targets:
                if str(t.get("url") or "").startswith(prefix):
                    return t
        return None

    def _cdp_call(self, target: dict, method: str, params: Optional[dict] = None, timeout: float = 8):
        try:
            import websocket  # websocket-client
        except Exception as exc:
            raise RuntimeError("缺少 websocket-client，请先执行：pip install websocket-client") from exc
        url = target["webSocketDebuggerUrl"]
        kw = dict(timeout=timeout, origin="http://127.0.0.1:%d" % self.PORT)
        try:
            ws = websocket.create_connection(url, http_no_proxy=["127.0.0.1", "localhost"], **kw)
        except TypeError:
            ws = websocket.create_connection(url, **kw)
        try:
            ws.send(json.dumps({"id": 1, "method": method, "params": params or {}}))
            deadline = time.time() + timeout
            while time.time() < deadline:
                msg = json.loads(ws.recv())
                if msg.get("id") == 1:
                    if "error" in msg:
                        raise RuntimeError(str(msg["error"]))
                    return msg.get("result") or {}
            raise TimeoutError("CDP 响应超时")
        finally:
            try:
                ws.close()
            except Exception:
                pass

    def _eval(self, target: dict, expr: str, await_promise: bool = False, timeout: float = 10):
        res = self._cdp_call(
            target, "Runtime.evaluate",
            {"expression": expr, "returnByValue": True, "awaitPromise": await_promise, "userGesture": True},
            timeout=timeout,
        )
        if res.get("exceptionDetails"):
            desc = ((res.get("exceptionDetails") or {}).get("exception") or {}).get("description") or "页面脚本异常"
            raise RuntimeError(desc)
        return (res.get("result") or {}).get("value")

    def _scan(self, target: dict) -> dict:
        raw = self._eval(target, _DB_SCAN_JS, timeout=8)
        if isinstance(raw, str) and raw.strip():
            return json.loads(raw)
        return raw if isinstance(raw, dict) else {}

    def _js_click_at(self, target: dict, x, y):
        """在页面坐标 (x, y) 处用合成鼠标事件点击（窗口隐藏/最小化时 CDP 输入事件会超时）。"""
        fx, fy = float(x), float(y)
        js = """(() => {
          const el = document.elementFromPoint(%s, %s);
          if (!el) return '';
          for (const t of ['pointerover','pointerenter','mouseover','mouseenter','pointerdown','mousedown','pointerup','mouseup']) {
            el.dispatchEvent(new MouseEvent(t, {bubbles: true, cancelable: true, view: window, clientX: %s, clientY: %s, button: 0}));
          }
          el.click();
          return el.tagName + '.' + (el.className || '').toString().slice(0, 80);
        })()""" % (fx, fy, fx, fy)
        return self._eval(target, js, timeout=6)

    def _click(self, target: dict, x, y):
        base = {"x": float(x), "y": float(y), "button": "left", "clickCount": 1}
        try:
            self._cdp_call(target, "Input.dispatchMouseEvent", dict(base, type="mouseMoved", buttons=0), timeout=1.5)
            self._cdp_call(target, "Input.dispatchMouseEvent", dict(base, type="mousePressed", buttons=1), timeout=1.5)
            self._cdp_call(target, "Input.dispatchMouseEvent", dict(base, type="mouseReleased", buttons=0), timeout=1.5)
        except Exception:
            self._js_click_at(target, x, y)

    def _read_text(self, target: dict) -> str:
        val = self._eval(target, "document.body ? document.body.innerText : ''", timeout=8)
        return val if isinstance(val, str) else ""

    def _quota_target(self) -> Optional[dict]:
        try:
            lst = self._http_json("/json/list", timeout=3)
        except Exception:
            return None
        for t in lst or []:
            if isinstance(t, dict) and "quota-management" in str(t.get("url") or "") and t.get("webSocketDebuggerUrl"):
                return t
        return None

    @staticmethod
    def _parse_quota_panel(text: str) -> dict:
        """解析「订阅与额度管理」页文本：可用额度、套餐/赠送构成、各额度包到期时间。"""
        lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
        res = {"quota": "", "sub": "", "expiry_text": "", "entries": []}
        m = _DB_QUOTA_RE.search("\n".join(lines))
        if m:
            res["quota"] = m.group(1).replace(",", "")
        pkg = gift = ""
        for l in lines:
            mk = re.match(r"^套餐\s*([\d,]+)$", l)
            if mk:
                pkg = mk.group(1)
            mg = re.match(r"^赠送\s*([\d,]+)$", l)
            if mg:
                gift = mg.group(1)
        if not (pkg and gift):
            for l in lines:
                mm = re.search(r"套餐\s*([\d,]+)\s*[|｜·]?\s*赠送\s*([\d,]+)", l)
                if mm:
                    pkg, gift = mm.group(1), mm.group(2)
                    break
        if pkg and gift:
            res["sub"] = "套餐 %s · 赠送 %s" % (pkg, gift)
        elif pkg:
            res["sub"] = "套餐 %s" % pkg
        now = datetime.now()
        for i, l in enumerate(lines):
            mt = re.match(r"^(?:(\d{4})年)?(\d{1,2})月(\d{1,2})日\s*(\d{1,2}):(\d{2})\s*到期$", l)
            if not mt:
                continue
            year = int(mt.group(1)) if mt.group(1) else now.year
            try:
                exp = datetime(year, int(mt.group(2)), int(mt.group(3)), int(mt.group(4)), int(mt.group(5)))
            except ValueError:
                continue
            if mt.group(1) is None and exp < now - timedelta(days=1):
                try:
                    exp = exp.replace(year=year + 1)
                except ValueError:
                    continue
            title = lines[i - 1] if i > 0 else ""
            if (not title) or ("到期" in title) or ("生效中" in title):
                title = ""
            total = used = None
            if i + 1 < len(lines):
                mu = re.match(r"^已用\s*([\d,.]+)\s*/\s*([\d,.]+)$", lines[i + 1])
                if mu:
                    try:
                        used = float(mu.group(1).replace(",", ""))
                        total = float(mu.group(2).replace(",", ""))
                    except ValueError:
                        used = total = None
            remain = max(0.0, total - used) if (total is not None and used is not None) else None
            res["entries"].append({"name": title, "exp": exp, "total": total, "used": used, "remain": remain})
        buckets: dict[str, float] = {}
        for e in res["entries"]:
            if e["remain"] is not None and e["remain"] > 0.005:
                key = e["exp"].strftime("%Y-%m-%d")
                buckets[key] = buckets.get(key, 0.0) + e["remain"]
        if buckets:
            ordered = sorted(buckets.items())
            first_date, first_amt = ordered[0]
            try:
                days = (datetime.strptime(first_date, "%Y-%m-%d").date() - now.date()).days
            except Exception:
                days = 0
            when = ("还有 %d 天" % days) if days > 0 else ("今天到期" if days == 0 else "已过期")
            text_out = "积分到期：%s 到期 %s 分（%s）" % (first_date, _fmt_amt(first_amt), when)
            if len(ordered) > 1:
                text_out += "；另有 %d 笔，最晚 %s" % (len(ordered) - 1, ordered[-1][0])
            res["expiry_text"] = text_out
        return res

    def _close_quota_panel(self, target: dict):
        try:
            self._eval(
                target,
                "(() => { const b = [...document.querySelectorAll('button')].find(x => x.getAttribute('aria-label') === '返回'); if (b) b.click(); return !!b; })()",
                timeout=5,
            )
        except Exception:
            pass
        deadline = time.time() + 2.0
        while time.time() < deadline:
            time.sleep(0.25)
            if self._quota_target() is None:
                break

    def _read_quota_panel(self, target: dict) -> dict:
        """在账号菜单已打开时点「可用额度」进入「订阅与额度管理」，读取到期信息后关闭返回。"""
        panel = self._quota_target()
        if panel is None:
            js = r"""
(() => {
  for (const e of document.querySelectorAll("span")) {
    let t = ""; for (const n of e.childNodes) if (n.nodeType === 3) t += n.textContent;
    if (t.trim() !== "可用额度") continue;
    const row = e.closest("div.flex.min-h-30") || e.parentElement;
    const r = row.getBoundingClientRect();
    const init = {bubbles: true, cancelable: true, view: window, clientX: r.left + 10, clientY: r.top + 10};
    for (const type of ["pointerover","pointerenter","mouseover","mouseenter","pointerdown","mousedown","pointerup","mouseup"]) {
      try { row.dispatchEvent(new (type.startsWith("pointer") ? PointerEvent : MouseEvent)(type, init)); } catch (err) {}
    }
    row.click();
    return "ok";
  }
  return "";
})()
"""
            try:
                self._eval(target, js, timeout=6)
            except Exception:
                return {}
            deadline = time.time() + 5.0
            while time.time() < deadline:
                time.sleep(0.3)
                panel = self._quota_target()
                if panel is not None:
                    break
        if panel is None:
            return {}
        parsed = {}
        try:
            text = ""
            deadline = time.time() + 4.0
            while time.time() < deadline:
                try:
                    v = self._eval(panel, "document.body ? document.body.innerText : ''", timeout=6)
                except Exception:
                    v = ""
                text = v if isinstance(v, str) else ""
                if "可用额度" in text and "到期" in text:
                    break
                time.sleep(0.3)
            parsed = self._parse_quota_panel(text)
        finally:
            self._close_quota_panel(panel)
        return parsed

    def _read_account_menu(self, target: dict) -> dict:
        """点开左下角账号按钮，读取「可用额度」数字，再点标题栏空白处收起菜单。"""
        txt = self._read_text(target)
        quota = ""
        m = _DB_QUOTA_RE.search(txt)
        if m:
            quota = m.group(1).replace(",", "")
        menu_open = bool(quota) or ("退出登录" in txt) or ("可用额度" in txt)
        opened_pos = None
        if not menu_open:
            raw = self._eval(target, _DB_ACCOUNT_BTN_JS, timeout=6)
            pos = None
            if isinstance(raw, str) and raw.strip():
                try:
                    pos = json.loads(raw)
                except Exception:
                    pos = None
            if pos:
                self._click(target, pos.get("x"), pos.get("y"))
                opened_pos = pos
                for _ in range(10):
                    time.sleep(0.25)
                    txt = self._read_text(target)
                    m = _DB_QUOTA_RE.search(txt)
                    if m:
                        quota = m.group(1).replace(",", "")
                        break
                    if "退出登录" in txt:
                        break
                menu_open = bool(quota) or ("退出登录" in txt)
        panel = {}
        if menu_open:
            try:
                panel = self._read_quota_panel(target) or {}
            except Exception:
                panel = {}
        if not quota and panel.get("quota"):
            quota = str(panel.get("quota") or "")
        res = {
            "quota": quota,
            "hasLogout": "退出登录" in txt,
            "uiLoggedIn": ("免费体验" in txt) or ("新工作任务" in txt),
            "quota_panel": panel,
        }
        if menu_open:
            try:
                time.sleep(0.2)
                # 点一下顶部空白标题栏，触发 click-outside 收起账号菜单（消失有 ~0.8s 过渡动画）
                raw_dim = self._eval(target, "JSON.stringify({x: Math.round(Math.min(600, (window.innerWidth || 800) - 60)), y: 40})", timeout=5)
                pt = json.loads(raw_dim) if isinstance(raw_dim, str) and raw_dim.strip() else None
                if pt:
                    self._click(target, pt.get("x"), pt.get("y"))
                deadline = time.time() + 1.6
                while time.time() < deadline:
                    time.sleep(0.25)
                    if "可用额度" not in self._read_text(target):
                        break
            except Exception:
                pass
        return res

    # ---- 对外接口 ------------------------------------------------------ #
    def refresh(self) -> PlatformState:
        st = self._state()
        st.updated_at = time.time()
        exe = os.path.expandvars(self.APP_EXE)
        if not os.path.isfile(exe):
            st.status, st.status_text, st.note = NOLOGIN, "未安装", "未检测到豆包客户端（%s）" % exe
            return st

        ok, err = self._ensure_running()
        if not ok:
            if err == "未安装":
                st.status, st.status_text, st.note = NOLOGIN, "未安装", "未检测到豆包客户端"
            else:
                st.status, st.status_text, st.note = ERROR, "启动失败", err
            return st

        try:
            targets = self._targets()
        except Exception as exc:
            st.status, st.status_text, st.note = ERROR, "连接失败", "无法连接签到专用豆包窗口：%s" % exc
            return st

        # v241：CDP 端口刚起来时页面 target 可能还没创建；等最多 10 秒再判“未登录”，
        # 否则首次拉起签到专用窗口会被误报成“尚未登录”。
        main = self._main_target(targets)
        if main is None:
            deadline = time.time() + 10.0
            while time.time() < deadline:
                time.sleep(0.4)
                try:
                    targets = self._targets()
                except Exception:
                    continue
                main = self._main_target(targets)
                if main is not None:
                    break
        login_target = any("doubao-login" in str(t.get("url") or "") for t in targets)
        if main is None:
            st.status, st.status_text = NOLOGIN, "登录专用窗口未就绪" if login_target else "未登录"
            st.note = "签到专用豆包窗口尚未登录，请在弹出的窗口里用手机豆包扫码（只需登录一次）"
            return st

        # v241：新拉起的豆包窗口先有页面 target，再等页面内容/账号按钮渲染完，
        # 否则会把刚启动的空白加载态误判成“未登录”。
        login_markers = ("扫码登录", "手机号登录", "验证码登录", "登录/注册", "微信登录")
        deadline = time.time() + 25.0
        last_txt = ""
        ready = False
        while time.time() < deadline:
            try:
                last_txt = self._read_text(main) or ""
            except Exception:
                last_txt = ""
            if len(last_txt.strip()) >= 16 or any(k in last_txt for k in login_markers):
                ready = True
                break
            time.sleep(0.5)
        menu = {}
        if ready:
            for _attempt in range(5):
                try:
                    menu = self._read_account_menu(main) or {}
                except Exception as exc:
                    if time.time() >= deadline:
                        st.status, st.status_text, st.note = ERROR, "读取失败", "读取豆包页面失败：%s" % exc
                        return st
                    menu = {}
                # 有额度数字或“退出登录”才算账号菜单读全；只看到 uiLoggedIn 就再等等
                if menu.get("quota") or menu.get("hasLogout"):
                    break
                if any(k in last_txt for k in login_markers) or time.time() >= deadline:
                    break
                time.sleep(1.0)
                try:
                    last_txt = self._read_text(main) or last_txt
                except Exception:
                    pass
        panel = menu.get("quota_panel") or {}
        quota = str(menu.get("quota") or panel.get("quota") or "").strip()
        if quota:
            try:
                v = float(quota)
                st.balance = v
                st.balance_text = "{:,.0f}".format(v) if abs(v - round(v)) < 1e-9 else _fmt_num(v)
            except Exception:
                pass
        if not quota and not menu.get("hasLogout") and not menu.get("uiLoggedIn"):
            st.status, st.status_text = NOLOGIN, "未登录"
            st.note = "签到专用豆包窗口尚未登录，请在弹出的窗口里用手机豆包扫码（只需登录一次）"
            return st
        st.account = "已登录 · 签到专用实例"
        if st.balance is not None:
            st.balance_sub = str(panel.get("sub") or "豆包工作可用额度")
        if panel.get("expiry_text"):
            st.expiry_text = str(panel["expiry_text"])

        try:
            scan = self._scan(main)
        except Exception:
            scan = {}
        actions = scan.get("actions") or []
        done = scan.get("done") or []
        if actions:
            st.status, st.status_text = READY, "发现签到入口"
            st.note = "发现「%s」按钮，点「一键签到」自动领取" % actions[0].get("text")
        elif done:
            st.status, st.status_text = DONE, "已签到"
            st.note = "页面显示「%s」" % done[0].get("text")
        else:
            st.status, st.status_text = NONE, "无签到入口"
            st.note = "今日已领或签到弹窗未出现（每日首次登录才弹出）"
        return st

    def claim(self) -> tuple[PlatformState, str]:
        before = self.refresh()
        if before.status == DONE:
            return before, "豆包今日已签到过"
        if before.status in (NOLOGIN, ERROR):
            return before, "豆包暂无法签到：%s" % before.status_text
        try:
            main = self._main_target(self._targets())
        except Exception as exc:
            return before, "豆包暂无法签到：%s" % exc
        if main is None:
            return before, "豆包暂无法签到：签到专用窗口未就绪"

        clicked: list[str] = []
        for _ in range(4):
            try:
                scan = self._scan(main)
            except Exception as exc:
                return before, "豆包扫描页面失败：%s" % exc
            actions = scan.get("actions") or []
            if not actions:
                break
            act = actions[0]
            label = str(act.get("text") or "")
            if clicked.count(label) >= 2:
                break
            try:
                self._click(main, act.get("x"), act.get("y"))
            except Exception as exc:
                return before, "豆包点击「%s」失败：%s" % (label, exc)
            clicked.append(label)
            time.sleep(2.0)

        if not clicked:
            return before, "豆包未发现签到入口（今天可能已经领过，入口只在每日首次登录时弹出）"

        after = self.refresh()
        gained = ""
        if before.balance is not None and after.balance is not None and after.balance > before.balance:
            gained = "，+%s 积分" % _fmt_num(after.balance - before.balance)
        if after.status != READY:
            return after, "豆包签到成功（点击了「%s」）%s" % (clicked[-1], gained)
        after.note = "已点击「%s」但页面上仍显示签到入口，请在签到专用豆包窗口查看" % clicked[-1]
        return after, "豆包已点击「%s」，但未能确认领取成功，请查看签到专用豆包窗口" % clicked[-1]


# --------------------------------------------------------------------------- #
def _fmt_amt(v) -> str:
    """金额美化：整数加千分位（2652 → 2,652），小数去尾 0（71.84 → 71.84）。"""
    try:
        f = float(v)
    except Exception:
        return str(v)
    if abs(f - round(f)) < 1e-9:
        return "{:,.0f}".format(round(f))
    return ("{:,.2f}".format(f)).rstrip("0").rstrip(".")


def _fmt_num(v) -> str:
    """数字美化：去掉多余的 0（338.69 → 338.69；300.0 → 300）。"""
    try:
        f = float(v)
    except Exception:
        return str(v)
    if abs(f - round(f)) < 1e-9:
        return str(int(round(f)))
    return ("%.2f" % f).rstrip("0").rstrip(".")


def all_providers():
    return [TraeProvider(), QoderProvider(), WorkBuddyProvider(), CodeArtsProvider(), DoubaoProvider()]