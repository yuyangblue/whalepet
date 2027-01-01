# -*- coding: utf-8 -*-
"""QQ 独立侧边栏的后端：查 OneBot 登录态、打开/启动 LLBot、返回 WebUI 地址。

不 import 插件代码，直接读 plugins.json.cfg.qq 并用 HTTP 问 OneBot（get_login_info）。
另提供 LLBot 自动检测：从桌面快捷方式/常见安装位置找到 LuckyLillia.exe/LLBot.exe，
解析 LLBot 的 WebUI 端口、OneBot HTTP 端口、事件上报端口和表情包口令文件。
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import time
import urllib.parse
import urllib.request
from functools import lru_cache
from pathlib import Path

from core.local_api import json_response, token_ok

DEFAULT = {
    "port": 8720,
    "api": "http://127.0.0.1:3000",
    "token": "",
    "stickerWebui": "http://127.0.0.1:3080",
    "llbotExe": "",
    "stickerToken": "",
}

_EXE_NAMES = (
    "luckylillia.exe", "llbot.exe", "llbot-manager.exe",
    "napcatwinbootmain.exe", "napcat.exe",
)
_EXE_NAME_HINTS = ("luckylillia", "llbot", "napcat")


def _read_json(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:  # noqa: BLE001
        return None


def _port_of(url, default=0):
    try:
        parsed = urllib.parse.urlparse(str(url or ""))
        return int(parsed.port or 0) or int(default)
    except Exception:  # noqa: BLE001
        return int(default)


def _port_open(port, timeout=0.3):
    try:
        port = int(port or 0)
    except (TypeError, ValueError):
        return False
    if port <= 0:
        return False
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        return sock.connect_ex(("127.0.0.1", port)) == 0
    except Exception:  # noqa: BLE001
        return False
    finally:
        try:
            sock.close()
        except Exception:  # noqa: BLE001
            pass


def _process_running(names=("luckylillia.exe", "llbot.exe", "napcat")):
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        out = subprocess.check_output(
            ["tasklist", "/NH"], stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=5, creationflags=flags,
        ).decode("mbcs", "ignore").lower()
        return any(name in out for name in names)
    except Exception:  # noqa: BLE001
        return False


def _looks_like_llbot(path):
    text = str(path or "").lower().replace("\\", "/")
    low_name = Path(text).name
    return low_name in _EXE_NAMES or any(h in text for h in _EXE_NAME_HINTS)


def _resolve_lnk(lnk):
    """用 PowerShell WScript.Shell 解析 .lnk 快捷方式的 TargetPath（失败返回空字符串）。"""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    env = dict(os.environ)
    env["WHALEPET_LNK"] = str(lnk)
    script = (
        "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"
        "$ErrorActionPreference='SilentlyContinue';"
        "$sh=New-Object -ComObject WScript.Shell;"
        "$s=$sh.CreateShortcut($env:WHALEPET_LNK);"
        "if($s.TargetPath){Write-Output $s.TargetPath}"
    )
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=8,
            text=True, encoding="utf-8", errors="replace", creationflags=flags, env=env,
        )
    except Exception:  # noqa: BLE001
        return ""
    return str(out or "").strip().strip('"')


@lru_cache(maxsize=16)
def _shortcut_target_cached(lnk):
    return _resolve_lnk(lnk)


def _shortcut_target(lnk):
    """解析单个 .lnk 快捷方式的目标路径（不是存在的 .lnk 返回空字符串）。"""
    text = str(lnk or "").strip().strip('"')
    if not text or not text.lower().endswith(".lnk"):
        return ""
    try:
        if not Path(text).is_file():
            return ""
    except Exception:  # noqa: BLE001
        return ""
    return _shortcut_target_cached(text)


def _llbot_target(raw):
    """把配置里的路径（可能是 .lnk 快捷方式）解析成真实可执行文件路径。"""
    text = str(raw or "").strip().strip('"')
    if not text:
        return ""
    expanded = os.path.expandvars(os.path.expanduser(text))
    if expanded.lower().endswith(".lnk"):
        target = _shortcut_target(expanded)
        if target:
            return target
    return expanded


def _existing_exe(raw):
    text = str(raw or "").strip().strip('"')
    if not text:
        return None
    p = Path(os.path.expandvars(os.path.expanduser(text)))
    try:
        if p.is_file():
            if p.suffix.lower() == ".lnk":
                target = _shortcut_target(str(p))
                return p if (target and _looks_like_llbot(target)) else None
            return p
        if p.is_dir():
            for name in ("LuckyLillia.exe", "LLBot.exe", "llbot.exe", "NapCatWinBootMain.exe", "napcat.exe"):
                cand = p / name
                if cand.is_file():
                    return cand
    except Exception:  # noqa: BLE001
        pass
    return None


def _shortcut_entries():
    """一次 PowerShell 调用列出桌面/公共桌面所有 .lnk 及其目标：[(lnk, target)]。"""
    script = (
        "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"
        "$ErrorActionPreference='SilentlyContinue';"
        "$sh=New-Object -ComObject WScript.Shell;"
        "$dirs=@([Environment]::GetFolderPath('Desktop'),"
        "[Environment]::GetFolderPath('CommonDesktopDirectory'));"
        "foreach($d in $dirs){if($d -and (Test-Path $d)){"
        "Get-ChildItem $d -Filter *.lnk | ForEach-Object {"
        "$t=$sh.CreateShortcut($_.FullName).TargetPath;"
        "Write-Output ($_.FullName + '|' + $t)}}}"
    )
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=8,
            text=True, encoding="utf-8", errors="replace", creationflags=flags,
        )
    except Exception:  # noqa: BLE001
        return []
    rows = []
    seen = set()
    for line in str(out or "").splitlines():
        line = line.strip()
        if "|" not in line:
            continue
        lnk, target = line.split("|", 1)
        lnk = lnk.strip().strip('"')
        target = target.strip().strip('"')
        if lnk and lnk not in seen:
            seen.add(lnk)
            rows.append((lnk, target))
    return rows


def _shortcut_paths():
    """桌面/公共桌面上的 .lnk 快捷方式完整路径。"""
    return [lnk for lnk, _ in _shortcut_entries()]


def _shortcut_targets():
    """读取桌面/公共桌面快捷方式目标（PowerShell WScript.Shell，失败返回空）。"""
    rows = []
    for _, target in _shortcut_entries():
        if target and target not in rows:
            rows.append(target)
    return rows


def _find_llbot_exe():
    """在常见位置查找 LLBot/NapCat 可执行文件或桌面快捷方式，返回 (Path, 来源) 或 (None, '')。"""
    env_exe = _existing_exe(os.environ.get("WHALEPET_LLBOT_EXE"))
    if env_exe:
        return env_exe, "env"
    entries = _shortcut_entries()
    for lnk, target in entries:
        if not target or not _looks_like_llbot(target):
            continue
        p = Path(lnk)
        if p.is_file():
            return p, "shortcut"
    for lnk, target in entries:
        if not target and _looks_like_llbot(lnk):
            p = Path(lnk)
            if p.is_file():
                return p, "shortcut"
    home = Path.home()
    patterns = [
        "qq-agent/*/LuckyLillia.exe",
        "qq-agent/*/*/LuckyLillia.exe",
        "*/qq-agent/*/LuckyLillia.exe",
        "*/qq-agent/*/*/LuckyLillia.exe",
        "qq-agent/*/LLBot.exe",
        "qq-agent/*/*/LLBot.exe",
        "*/qq-agent/*/LLBot.exe",
        "LLBot/*/LLBot.exe",
        "LLBot*/*.exe",
        "NapCat*/*.exe",
        "Desktop/**/LuckyLillia.exe",
        "Desktop/**/LLBot.exe",
    ]
    for pattern in patterns:
        try:
            for cand in home.glob(pattern):
                if cand.is_file() and _looks_like_llbot(cand):
                    return cand, "scan"
        except Exception:  # noqa: BLE001
            continue
    for _, target in entries:
        if not _looks_like_llbot(target):
            continue
        exe = _existing_exe(target)
        if exe:
            return exe, "shortcut"
    return None, ""


def _llbot_details(exe):
    """从 LLBot 安装目录解析 WebUI / OneBot HTTP / 事件端口与 webui_token.txt。"""
    info = {
        "stickerWebui": "", "api": "", "port": "", "tokenFound": False, "tokenPath": "",
        "running": False,
    }
    try:
        root = Path(_llbot_target(exe)).resolve().parent
    except Exception:  # noqa: BLE001
        return info
    llbot_dir = None
    for cand in (root / "bin" / "llbot", root / "llbot", root / "bin", root):
        if (cand / "llbot.js").is_file() or (cand / "default_config.json").is_file():
            llbot_dir = cand
            break
    data_candidates = []
    if llbot_dir is not None:
        data_candidates.append(llbot_dir / "data")
    data_candidates.extend([root / "bin" / "llbot" / "data", root / "data"])
    data_dir = next((d for d in data_candidates if d.is_dir()), root)

    for cand in (
        data_dir / "webui_token.txt",
        root / "bin" / "llbot" / "data" / "webui_token.txt",
        root / "data" / "webui_token.txt",
        root / "webui_token.txt",
    ):
        if cand.is_file():
            info["tokenFound"] = True
            info["tokenPath"] = str(cand)
            break

    webui_port = 3080
    manager = _read_json(data_dir / "manager.json") or {}
    gateway = manager.get("gateway") if isinstance(manager.get("gateway"), dict) else {}
    try:
        if gateway.get("port"):
            webui_port = int(gateway["port"])
    except (TypeError, ValueError):
        pass
    if webui_port == 3080 and llbot_dir is not None:
        dc = _read_json(llbot_dir / "default_config.json") or {}
        web = dc.get("webui") if isinstance(dc.get("webui"), dict) else {}
        try:
            if web.get("port"):
                webui_port = int(web["port"])
        except (TypeError, ValueError):
            pass
    info["stickerWebui"] = "http://127.0.0.1:%d" % webui_port

    api_port = 3000
    event_port = 0
    instances_dir = data_dir / "instances"
    inst_files = []
    try:
        if instances_dir.is_dir():
            inst_files = sorted(instances_dir.glob("*/plugins.json"))[:4]
    except Exception:  # noqa: BLE001
        inst_files = []
    for f in inst_files:
        doc = _read_json(f) or {}
        entries = doc.get("entries") if isinstance(doc.get("entries"), list) else []
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            name = str(entry.get("name") or "").lower()
            if "onebot11" not in name:
                continue
            cfg = entry.get("config") if isinstance(entry.get("config"), dict) else {}
            conns = cfg.get("connect") if isinstance(cfg.get("connect"), list) else []
            for conn in conns:
                if not isinstance(conn, dict) or not conn.get("enable"):
                    continue
                typ = str(conn.get("type") or "")
                if typ == "http":
                    try:
                        api_port = int(conn.get("port") or api_port)
                    except (TypeError, ValueError):
                        pass
                elif typ == "http-post":
                    url = str(conn.get("url") or "")
                    try:
                        parsed_port = int(urllib.parse.urlparse(url).port or 0)
                    except ValueError:
                        parsed_port = 0
                    if parsed_port:
                        event_port = parsed_port
    info["api"] = "http://127.0.0.1:%d" % api_port
    if event_port:
        info["port"] = str(event_port)
    info["running"] = _port_open(webui_port) or _port_open(api_port) or _process_running()
    return info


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

    def _save_cfg_patch(self, patch):
        path = self.app_dir / "plugins.json"
        try:
            raw = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        except Exception:  # noqa: BLE001
            raw = {}
        if not isinstance(raw, dict):
            raw = {}
        cfg = raw.get("cfg") if isinstance(raw.get("cfg"), dict) else {}
        qq = cfg.get("qq") if isinstance(cfg.get("qq"), dict) else {}
        changed = {}
        for key, value in (patch or {}).items():
            if value in (None, ""):
                continue
            if str(qq.get(key) if qq.get(key) is not None else "") != str(value):
                qq[key] = value
                changed[key] = value
        raw["cfg"] = cfg
        cfg["qq"] = qq
        if changed:
            try:
                tmp = path.with_suffix(".json.tmp")
                tmp.write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
                os.replace(tmp, path)
            except Exception:  # noqa: BLE001
                pass
        return changed

    def _detect(self, cfg=None):
        cfg = cfg if isinstance(cfg, dict) else self._cfg()
        exe = _existing_exe(cfg.get("llbotExe"))
        source = "config" if exe else ""
        if exe is None:
            exe, source = _find_llbot_exe()
        out = {
            "ok": False, "llbotExe": str(exe) if exe else "",
            "llbotTarget": _llbot_target(exe) if exe else "", "source": source,
            "stickerWebui": str(cfg.get("stickerWebui") or DEFAULT["stickerWebui"]),
            "api": str(cfg.get("api") or DEFAULT["api"]),
            "port": str(cfg.get("port") or DEFAULT["port"]),
            "tokenFound": False, "tokenPath": "", "running": False,
        }
        if exe is not None:
            details = _llbot_details(exe)
            out["stickerWebui"] = details.get("stickerWebui") or out["stickerWebui"]
            out["api"] = details.get("api") or out["api"]
            out["port"] = details.get("port") or out["port"]
            out["tokenFound"] = bool(details.get("tokenFound"))
            out["tokenPath"] = details.get("tokenPath") or ""
            out["running"] = bool(details.get("running"))
        if not out["running"]:
            out["running"] = (
                _port_open(_port_of(out["stickerWebui"], 3080))
                or _port_open(_port_of(out["api"], 3000))
                or _process_running()
            )
        out["ok"] = bool(out["llbotExe"] or out["running"])
        return out

    @staticmethod
    def _qzone_state(cfg):
        """问 LLBot get_cookies(domain=qzone.qq.com)，确认能否自动拿到 QQ 空间登录态。"""
        api = str(cfg.get("api") or DEFAULT["api"]).rstrip("/")
        token = str(cfg.get("token") or "")
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        body = json.dumps({"domain": "qzone.qq.com"}).encode("utf-8")
        try:
            req = urllib.request.Request(
                api + "/get_cookies", data=body, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=6) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "hasCookie": False,
                    "msg": "没拿到 QQ 空间登录态：%s" % str(exc)[:100]}
        payload = data.get("data") if isinstance(data, dict) else None
        cookie = ""
        if isinstance(payload, str):
            cookie = payload
        elif isinstance(payload, dict):
            for key in ("cookies", "cookie", "str"):
                val = payload.get(key)
                if isinstance(val, str) and val:
                    cookie = val
                    break
        ok_ret = not isinstance(data, dict) or data.get("retcode") in (0, None)
        if ok_ret and ("p_skey=" in cookie or "skey=" in cookie):
            return {"ok": True, "hasCookie": True,
                    "msg": "已能从 LLBot 自动获取 QQ 空间登录态，Cookie 留空即可"}
        reason = ""
        if isinstance(data, dict):
            reason = str(data.get("message") or data.get("wording") or data.get("msg") or "")
        return {"ok": False, "hasCookie": False,
                "msg": "没拿到 QQ 空间登录态%s；请在 QQ 设置里粘贴 qzoneCookie" % (
                    ("：" + reason[:80]) if reason else "")}

    def _status(self, api=None, token=None):
        cfg = self._cfg()
        api = str(api or cfg.get("api") or DEFAULT["api"]).rstrip("/")
        token = str(token if token is not None else (cfg.get("token") or ""))
        headers = {"Authorization": "Bearer " + token} if token else {}
        try:
            req = urllib.request.Request(api + "/get_login_info", headers=headers)
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
            body = data.get("data") if isinstance(data.get("data"), dict) else {}
            if data.get("retcode") == 0 and (body.get("user_id") or body.get("nickname")):
                nickname = body.get("nickname") or ""
                uin = body.get("user_id") or ""
                qzone = self._qzone_state(dict(cfg, api=api, token=token))
                return {
                    "ok": True, "loggedIn": True,
                    "msg": ("登录的是 %s(%s)" % (nickname, uin)).strip(),
                    "nickname": nickname, "uin": uin, "api": api,
                    "qzoneOk": bool(qzone.get("ok")),
                    "qzoneMsg": qzone.get("msg") or "",
                }
            reason = str(data.get("message") or data.get("wording") or "未登录")[:80]
            return {"ok": False, "loggedIn": False, "msg": "OneBot 已响应但未登录：" + reason, "api": api}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "loggedIn": False,
                    "msg": "未连接到 OneBot（%s）：%s" % (api, str(exc)[:100]), "api": api}

    @staticmethod
    def _start_llbot(path):
        path = Path(path)
        flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | \
            getattr(subprocess, "DETACHED_PROCESS", 0)
        suffix = path.suffix.lower()
        if suffix == ".lnk":
            try:
                os.startfile(str(path))
                return
            except Exception:  # noqa: BLE001
                subprocess.Popen(["cmd", "/c", "start", "", str(path)], close_fds=True)
                return
        real = Path(_llbot_target(path))
        cwd = str(real.parent)
        if suffix in (".bat", ".cmd"):
            subprocess.Popen(["cmd", "/c", str(real)], cwd=cwd, creationflags=flags, close_fds=True)
        else:
            subprocess.Popen([str(real)], cwd=cwd, creationflags=flags, close_fds=True)

    @staticmethod
    def _wait_ports(ports, timeout=20.0):
        deadline = time.time() + timeout
        wanted = [int(p) for p in ports if p]
        while time.time() < deadline:
            if any(_port_open(p) for p in wanted):
                return True
            time.sleep(0.4)
        return False

    def _open(self):
        cfg = self._cfg()
        det = self._detect(cfg)
        exe = det.get("llbotExe") or ""
        webui = str(det.get("stickerWebui") or DEFAULT["stickerWebui"])
        api = str(det.get("api") or cfg.get("api") or DEFAULT["api"])
        webui_port = _port_of(webui, 3080)
        api_port = _port_of(api, 3000)
        status = self._status(api=api, token=cfg.get("token") or None)
        started = False
        already_running = bool(
            _port_open(webui_port) or _port_open(api_port) or _process_running()
        )
        if exe and not status.get("loggedIn"):
            path = Path(exe)
            if not path.is_file():
                return {"ok": False, "msg": "LLBot 路径不存在：" + str(path),
                        "webui": "", "started": False, "loggedIn": False}
            try:
                self._start_llbot(path)
                started = not already_running
            except Exception as exc:  # noqa: BLE001
                return {"ok": False, "msg": "启动 LLBot 失败：" + str(exc)[:120],
                        "webui": "", "started": False, "loggedIn": False}
            if not already_running:
                self._wait_ports((webui_port, api_port), timeout=22.0)
                status = self._status(api=api, token=cfg.get("token") or None)
        if exe and det.get("source") in ("scan", "shortcut", "env"):
            patch = {
                "llbotExe": exe,
                "stickerWebui": det.get("stickerWebui") or webui,
                "api": det.get("api") or api,
                "port": det.get("port") or cfg.get("port") or DEFAULT["port"],
            }
            self._save_cfg_patch(patch)
        webui_ready = _port_open(webui_port)
        if status.get("loggedIn"):
            message = "QQ 已经登录：%s；已打开 LLBot WebUI" % status.get("msg")
            return {"ok": True, "msg": message, "webui": webui if webui_ready else "",
                    "started": started, "loggedIn": True}
        if started:
            if webui_ready:
                message = "已启动 LLBot 并打开 WebUI（%s）。请在 LLBot 窗口扫码登录，完成后点「检查登录状态」。" % webui
                return {"ok": True, "msg": message, "webui": webui, "started": True, "loggedIn": False}
            message = "已启动 LLBot，但 WebUI 还没就绪（%s）。请直接看 LLBot 窗口扫码登录，稍后点「检查登录状态」。" % webui
            return {"ok": True, "msg": message, "webui": "", "started": True, "loggedIn": False}
        if already_running or webui_ready:
            message = "LLBot 已经在运行，已打开 WebUI（%s）。请扫码登录，完成后点「检查登录状态」。" % webui
            return {"ok": True, "msg": message, "webui": webui, "started": False, "loggedIn": False}
        return {
            "ok": False,
            "msg": "没找到 LLBot，也没检测到它在运行；请在 QQ 设置里填写 LLBot 程序路径（LuckyLillia.exe），"
                   "或点「自动检测 LLBot 配置」，也可以手动启动 LLBot 后再点「检查登录状态」。",
            "webui": "", "started": False, "loggedIn": False,
        }

    # ---------------- 表情包库（LLBot WebUI） ----------------
    def _sticker_conf(self):
        cfg = self._cfg()
        return {
            "stickerWebui": str(cfg.get("stickerWebui") or DEFAULT["stickerWebui"]),
            "stickerToken": str(cfg.get("stickerToken") or ""),
            "llbotExe": _llbot_target(cfg.get("llbotExe") or ""),
        }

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
        except sticker_hub.StickerError as exc:
            return json_response(200, {"ok": False, "err": "读表情包失败：%s" % str(exc)[:120], "items": []})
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
        if path == "/api/qq/autodetect":
            save = False
            if method == "POST":
                try:
                    payload = json.loads(body or b"{}")
                except Exception:  # noqa: BLE001
                    payload = {}
                if isinstance(payload, dict):
                    save = payload.get("save", True) is not False
            det = self._detect()
            saved = {}
            if save and det.get("llbotExe"):
                saved = self._save_cfg_patch({
                    "llbotExe": det.get("llbotExe"),
                    "stickerWebui": det.get("stickerWebui"),
                    "api": det.get("api"),
                    "port": det.get("port"),
                })
            out = dict(det)
            out["saved"] = saved
            if det.get("llbotExe"):
                desc = det.get("llbotExe")
                if det.get("llbotTarget") and str(det.get("llbotTarget")) != str(desc):
                    desc = "%s → %s" % (desc, det.get("llbotTarget"))
                out["msg"] = "已检测到 LLBot：%s（WebUI %s，接口 %s，事件端口 %s）" % (
                    desc, det.get("stickerWebui"), det.get("api"), det.get("port"))
            elif det.get("running"):
                out["msg"] = "检测到 LLBot 正在运行，但没找到程序路径；可继续使用当前 WebUI/接口配置"
            else:
                out["msg"] = "没检测到 LLBot，请手动填写 LuckyLillia.exe / LLBot.exe 或桌面快捷方式(.lnk)的完整路径"
            return json_response(200, out)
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
            exe = str(cfg.get("llbotExe") or "")
            return json_response(200, {"ok": True, "api": cfg.get("api"),
                                       "stickerWebui": cfg.get("stickerWebui"),
                                       "llbotExe": exe,
                                       "llbotTarget": _llbot_target(exe)})
        return json_response(404, {"ok": False, "code": "E_NOTFOUND", "err": "没有这个 QQ 接口"})
