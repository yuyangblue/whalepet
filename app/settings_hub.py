# -*- coding: utf-8 -*-
"""学习平台「设置」页的 sidecar 后端：审批权限、定时任务、文件与搜索。

只做设置域的读写，不碰学习记录主流程；所有分支都返回 json_response 三元组。
"""
from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from pathlib import Path

from core import approval_policy
from domain.domain_common import sched_when
from core.file_lock import InterProcessLock
from core.local_api import json_response, token_ok
from core.version import APP_VERSION

SEARCH_LIMIT = 50
SEARCH_VISIT_LIMIT = 40000
DEFAULT_BASE = "https://api.deepseek.com"
DEFAULT_MODEL = "deepseek-chat"


def _first(value):
    if isinstance(value, (list, tuple)):
        return value[0] if value else ""
    return value


class SettingsHub:
    def __init__(self, app_dir, token, service=None, domain_store=None,
                 chat_store=None, version=""):
        self.app_dir = Path(app_dir)
        self.token = str(token or "")
        self.svc = service
        self.domain_store = domain_store
        self.chat_store = chat_store
        self.version = str(version or APP_VERSION)
        self.approval_cfg = self.app_dir / "approvals.json"
        self.files_cfg_path = self.app_dir / "files.json"
        self._lock = threading.Lock()

    # ---------------- 审批权限 ----------------
    def _approval_view(self):
        policy = approval_policy.load_policy(self.approval_cfg)
        allow = policy.get("allow") or []
        catalog = [
            {"key": key, "label": label, "on": key in allow}
            for key, label in approval_policy.REMEMBERABLE.items()
        ]
        return {
            "mode": policy.get("mode") or "safe",
            "allow": allow,
            "catalog": catalog,
            "warning": "全部放行后，命令、文件写入/删除、QQ/微信发送、插件与登录等动作不会再弹确认。",
        }

    def _approval(self, method, body):
        if method == "GET":
            return json_response(200, {"ok": True, **self._approval_view()})
        try:
            payload = json.loads(body or b"{}")
        except Exception:  # noqa: BLE001
            return json_response(400, {"ok": False, "code": "E_BADJSON", "err": "请求体不是合法 JSON"})
        if not isinstance(payload, dict):
            payload = {}
        action = str(payload.get("action") or "").strip()
        if action == "mode":
            res = approval_policy.set_mode(
                self.approval_cfg, payload.get("mode") or "safe", confirm=bool(payload.get("confirm")))
        elif action == "grant":
            res = approval_policy.grant(self.approval_cfg, payload.get("key") or "")
        elif action == "revoke":
            res = approval_policy.revoke(self.approval_cfg, payload.get("key") or "")
        elif action == "preset":
            res = approval_policy.apply_preset(
                self.approval_cfg, payload.get("preset") or "", confirm=bool(payload.get("confirm")))
        else:
            return json_response(400, {"ok": False, "code": "E_VALIDATION", "err": "未知权限操作"})
        if not res.get("ok"):
            return json_response(400, {"ok": False, "err": res.get("err") or "操作失败"})
        return json_response(200, {"ok": True, **self._approval_view()})

    # ---------------- 定时任务 ----------------
    def _schedules(self):
        items = []
        try:
            if self.svc is not None:
                items = self.svc._list("schedules") or []
        except Exception:  # noqa: BLE001
            items = []
        rows = []
        for rule in items:
            if not isinstance(rule, dict):
                continue
            try:
                when = sched_when(rule)
            except Exception:  # noqa: BLE001
                when = ""
            rows.append({
                "id": rule.get("id"),
                "title": rule.get("title") or "",
                "when": when,
                "kind": rule.get("kind") or "",
                "enabled": bool(rule.get("enabled", True)),
                "prompt": rule.get("prompt") or "",
                "lastErr": rule.get("lastErr") or "",
            })
        return rows

    # ---------------- 文件与搜索 ----------------
    def _files_cfg(self):
        cfg = {
            "roots": [], "vault": "", "searx": "http://127.0.0.1:8080",
            "autoApprove": False, "deepseekSearch": True,
        }
        try:
            if self.files_cfg_path.exists():
                raw = json.loads(self.files_cfg_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    for key in list(cfg.keys()):
                        if key in raw:
                            cfg[key] = raw[key]
        except Exception:  # noqa: BLE001
            pass
        if not isinstance(cfg.get("roots"), list) or not cfg["roots"]:
            cfg["roots"] = [str(Path.home() / "Documents" / "WhalePet")]
        cfg["roots"] = [str(x).strip() for x in cfg["roots"] if str(x).strip()]
        cfg["vault"] = str(cfg.get("vault") or "").strip()
        cfg["searx"] = str(cfg.get("searx") or "http://127.0.0.1:8080").strip()
        return cfg

    def _files_save(self, patch):
        cfg = self._files_cfg()
        if isinstance(patch, dict):
            for key in ("roots", "vault", "searx", "autoApprove", "deepseekSearch"):
                if key in patch:
                    cfg[key] = patch[key]
            if isinstance(cfg.get("roots"), list):
                cfg["roots"] = [str(x).strip() for x in cfg["roots"] if str(x).strip()]
            cfg["autoApprove"] = bool(cfg.get("autoApprove"))
            cfg["deepseekSearch"] = bool(cfg.get("deepseekSearch", True))
        try:
            self.files_cfg_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.files_cfg_path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, self.files_cfg_path)
            return {"ok": True, "cfg": cfg}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "err": str(exc)[:150], "cfg": cfg}

    def _files_search(self, keyword):
        q = str(_first(keyword) or "").strip().lower()
        if not q:
            return []
        cfg = self._files_cfg()
        results = []
        visited = 0
        for root in cfg.get("roots") or []:
            if not os.path.isdir(root):
                continue
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = [d for d in dirnames if not d.startswith(".")]
                for name in filenames:
                    visited += 1
                    if visited > SEARCH_VISIT_LIMIT:
                        return results
                    if q in name.lower():
                        full = os.path.join(dirpath, name)
                        try:
                            size = os.path.getsize(full)
                        except OSError:
                            size = 0
                        results.append({"path": full, "name": name, "size": size})
                        if len(results) >= SEARCH_LIMIT:
                            return results
        return results

    # ---------------- 模型与连接 ----------------
    def _json(self, body):
        try:
            value = json.loads(body or b"{}")
        except Exception:  # noqa: BLE001
            value = {}
        return value if isinstance(value, dict) else {}

    def _data_raw(self):
        try:
            return json.loads((self.app_dir / "data.json").read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return {}

    def _read_key(self):
        path = self.app_dir / "chatkey.bin"
        if not path.exists():
            return ""
        try:
            from core import dpapi
            return dpapi.unprotect(path.read_bytes()).decode("utf-8", "replace").strip()
        except Exception:  # noqa: BLE001
            return ""

    def _model_view(self):
        data = self._data_raw()
        cfg = data.get("chatCfg") if isinstance(data.get("chatCfg"), dict) else {}
        return {
            "base": str(cfg.get("base") or DEFAULT_BASE),
            "model": str(cfg.get("model") or DEFAULT_MODEL),
            "keySet": bool(str(cfg.get("key") or "") or self._read_key()),
            "defaultBase": DEFAULT_BASE,
            "defaultModel": DEFAULT_MODEL,
        }

    def _write_data(self, mutate):
        with self._lock, InterProcessLock(self.app_dir / "data.json.lock"):
            data = self._data_raw()
            if not isinstance(data, dict):
                data = {}
            mutate(data)
            target = self.app_dir / "data.json"
            tmp = target.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, target)

    def _model_save(self, payload):
        base = str(payload.get("base") or "").strip().rstrip("/")
        model = str(payload.get("model") or "").strip()
        key = payload.get("key")
        key = str(key).strip() if isinstance(key, str) else None
        try:
            def mutate(data):
                cfg = data.get("chatCfg") if isinstance(data.get("chatCfg"), dict) else {}
                if base:
                    cfg["base"] = base
                if model:
                    cfg["model"] = model
                if key:
                    from core import dpapi
                    (self.app_dir / "chatkey.bin").write_bytes(dpapi.protect(key.encode("utf-8")))
                    cfg["key"] = ""
                data["chatCfg"] = cfg
            self._write_data(mutate)
            return {"ok": True, **self._model_view()}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "err": str(exc)[:150]}

    def _model_clear(self):
        try:
            def mutate(data):
                cfg = data.get("chatCfg") if isinstance(data.get("chatCfg"), dict) else {}
                cfg["key"] = ""
                data["chatCfg"] = cfg
            self._write_data(mutate)
            key_path = self.app_dir / "chatkey.bin"
            if key_path.exists():
                key_path.unlink()
            return {"ok": True, **self._model_view()}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "err": str(exc)[:150]}

    def _model_test(self, payload):
        base = str(payload.get("base") or "").strip().rstrip("/") or DEFAULT_BASE
        key = str(payload.get("key") or "").strip() or self._read_key()
        if not key:
            return {"ok": False, "err": "还没有 API Key"}
        try:
            import urllib.request
            req = urllib.request.Request(base + "/models", headers={"Authorization": "Bearer " + key})
            with urllib.request.urlopen(req, timeout=10) as resp:
                code = resp.status
            return {"ok": 200 <= code < 300, "status": code}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "err": str(exc)[:150]}

    # ---------------- 陪伴节奏 ----------------
    def _companion_view(self):
        data = self._data_raw()
        cfg = data.get("companion") if isinstance(data.get("companion"), dict) else {}
        mode = cfg.get("mode") if cfg.get("mode") in ("active", "normal", "quiet") else "normal"
        return {
            "enabled": cfg.get("enabled", True) is not False,
            "mode": mode,
            "quietStart": str(cfg.get("quietStart") or "23:00"),
            "quietEnd": str(cfg.get("quietEnd") or "07:00"),
            "greetMorning": cfg.get("greetMorning", True) is not False,
            "greetNight": cfg.get("greetNight", True) is not False,
        }

    def _companion_save(self, payload):
        try:
            def mutate(data):
                cfg = data.get("companion") if isinstance(data.get("companion"), dict) else {}
                if payload.get("mode") in ("active", "normal", "quiet"):
                    cfg["mode"] = payload["mode"]
                for key in ("quietStart", "quietEnd"):
                    if payload.get(key) is not None:
                        cfg[key] = str(payload[key])
                for key in ("greetMorning", "greetNight", "enabled"):
                    if key in payload:
                        cfg[key] = bool(payload[key])
                data["companion"] = cfg
            self._write_data(mutate)
            return {"ok": True, **self._companion_view()}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "err": str(exc)[:150]}

    # ---------------- 对话设置 ----------------
    def _chatopts_view(self):
        data = self._data_raw()
        cfg = data.get("chatOpts") if isinstance(data.get("chatOpts"), dict) else {}
        return {"think": bool(cfg.get("think")), "autoCompress": cfg.get("autoCompress", True) is not False}

    def _chatopts_save(self, payload):
        try:
            def mutate(data):
                cfg = data.get("chatOpts") if isinstance(data.get("chatOpts"), dict) else {}
                if "think" in payload:
                    cfg["think"] = bool(payload["think"])
                if "autoCompress" in payload:
                    cfg["autoCompress"] = bool(payload["autoCompress"])
                data["chatOpts"] = cfg
            self._write_data(mutate)
            return {"ok": True, **self._chatopts_view()}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "err": str(exc)[:150]}

    # ---------------- 休息提醒 ----------------
    def _rest_view(self):
        data = self._data_raw()
        cfg = data.get("rest") if isinstance(data.get("rest"), dict) else {}
        return {
            "sit": cfg.get("sit", True) is not False,
            "night": cfg.get("night", True) is not False,
            "idle": cfg.get("idle", True) is not False,
            "weather": cfg.get("weather", True) is not False,
        }

    def _rest_save(self, payload):
        try:
            def mutate(data):
                cfg = data.get("rest") if isinstance(data.get("rest"), dict) else {}
                for key in ("sit", "night", "idle", "weather"):
                    if key in payload:
                        cfg[key] = bool(payload[key])
                data["rest"] = cfg
            self._write_data(mutate)
            return {"ok": True, **self._rest_view()}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "err": str(exc)[:150]}

    # ---------------- 天气 ----------------
    def _weather(self):
        cache = getattr(self, "_wx_cache", None)
        now = time.time()
        if cache and now - cache[0] < 600:
            return {"ok": True, **cache[1]}
        try:
            import urllib.request
            req = urllib.request.Request(
                "https://wttr.in/?format=j1&lang=zh", headers={"User-Agent": "curl/8.0"})
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
            cur = (data.get("current_condition") or [{}])[0]
            area = ""
            try:
                area = ((data.get("nearest_area") or [{}])[0]
                        .get("areaName") or [{}])[0].get("value", "")
            except Exception:  # noqa: BLE001
                area = ""
            desc = ""
            for key in ("lang_zh", "weatherDesc"):
                try:
                    desc = (cur.get(key) or [{}])[0].get("value", "") or ""
                except Exception:  # noqa: BLE001
                    desc = ""
                if desc:
                    break
            out = {
                "temp": cur.get("temp_C"), "feels": cur.get("FeelsLikeC"),
                "code": int(cur.get("weatherCode") or 0), "desc": desc, "city": area,
            }
            self._wx_cache = (now, out)
            return {"ok": True, **out}
        except Exception:  # noqa: BLE001
            return {"ok": False}

    # ---------------- 全量导出 / 诊断包 / 提示音 ----------------
    def _export(self, kind, payload=None):
        """POST 触发：生成脱敏全量导出包或诊断包；只读 token 不能调（静态层已拦 POST）。"""
        payload = payload if isinstance(payload, dict) else {}
        try:
            if kind == "diagnostics":
                from core import diagnostics
                out = diagnostics.build_diagnostics(
                    self.app_dir, out_dir=self.app_dir / "diagnostics",
                    version=self.version or APP_VERSION)
            elif kind == "export":
                from core import export_all
                out = export_all.build_export(
                    self.app_dir, self.app_dir / "exports",
                    self.version or APP_VERSION,
                    domain_store=self.domain_store, chat_store=self.chat_store)
            else:
                return {"ok": False, "code": "E_VALIDATION", "err": "未知导出类型"}
            return out
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "err": str(exc)[:150]}

    def _export_reveal(self, payload):
        """在资源管理器里定位导出包；只允许定位 exports/ 与 diagnostics/ 下的真实文件。"""
        path = Path(str((payload or {}).get("path") or "")).expanduser()
        try:
            resolved = path.resolve()
            allowed = any(
                resolved.is_relative_to((self.app_dir / name).resolve())
                for name in ("exports", "diagnostics")
            )
        except (OSError, ValueError):
            allowed = False
        if not allowed or not resolved.is_file():
            return {"ok": False, "err": "导出包不在了或路径不合法"}
        try:
            subprocess.Popen(["explorer", "/select,%s" % str(resolved)])
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "err": "定位失败：%s" % str(exc)[:120]}
        return {"ok": True}

    def _sound(self, payload):
        """播一下提示音（异步，不阻塞 UI）；wav 丢失退回系统提示音。"""
        sounds = {
            "focus": "focus_done.wav", "focus_done": "focus_done.wav",
            "break": "break_done.wav", "break_done": "break_done.wav",
            "warn_5min": "warn_5min.wav", "warn_1min": "warn_1min.wav",
            "notice": "notice.wav", "msg": "notice.wav",
        }
        kind = str((payload or {}).get("kind") or "focus")
        name = sounds.get(kind, "focus_done.wav")
        if kind in ("notice", "msg"):
            name = "notice.wav"
        p = Path(__file__).resolve().parent.parent / "assets" / "sound" / name
        try:
            import winsound
            if p.is_file():
                winsound.PlaySound(str(p), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
                return {"ok": True, "file": name}
            winsound.PlaySound("SystemNotification", winsound.SND_ALIAS | winsound.SND_ASYNC)
            return {"ok": True, "file": "SystemNotification"}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "err": str(exc)[:120]}

    def _update_install(self, payload):
        """一键更新：只接受指向真实 whalepet-tauri.exe 所在目录的 target。"""
        from core import tauri_updater
        target = Path(str(payload.get("target") or "")).expanduser()
        try:
            resolved = target.resolve()
            valid = resolved.is_dir() and (resolved / "whalepet-tauri.exe").is_file()
        except (OSError, ValueError):
            valid = False
        if not valid:
            return {"ok": False, "err": "程序目录无效，拒绝更新"}
        pid = payload.get("pid")
        try:
            pid = int(pid)
        except (TypeError, ValueError):
            return {"ok": False, "err": "缺少主进程 PID"}
        return tauri_updater.install(
            str(payload.get("url") or ""), pid=pid, target=str(resolved),
            app_dir=self.app_dir)

    # ---------------- 分发 ----------------
    def handle(self, method, path, body=b"", headers=None, query=None):
        query = query or {}
        path = str(path or "").split("?", 1)[0]
        method = str(method or "GET").upper()
        if not token_ok(headers, query, self.token):
            return json_response(401, {
                "ok": False, "code": "E_AUTH", "err": "需要本机 token（X-Study-Token 或 ?token=）",
            })
        if path == "/api/settings/approval":
            return self._approval(method, body)
        if path == "/api/settings/model":
            if method == "POST":
                return json_response(200, self._model_save(self._json(body)))
            return json_response(200, {"ok": True, **self._model_view()})
        if path == "/api/settings/model/test":
            if method != "POST":
                return json_response(405, {"ok": False, "err": "只支持 POST"})
            return json_response(200, self._model_test(self._json(body)))
        if path == "/api/settings/model/clear":
            if method != "POST":
                return json_response(405, {"ok": False, "err": "只支持 POST"})
            return json_response(200, self._model_clear())
        if path == "/api/settings/companion":
            if method == "POST":
                return json_response(200, self._companion_save(self._json(body)))
            return json_response(200, {"ok": True, **self._companion_view()})
        if path == "/api/settings/chatopts":
            if method == "POST":
                return json_response(200, self._chatopts_save(self._json(body)))
            return json_response(200, {"ok": True, **self._chatopts_view()})
        if path == "/api/settings/rest":
            if method == "POST":
                return json_response(200, self._rest_save(self._json(body)))
            return json_response(200, {"ok": True, **self._rest_view()})
        if path == "/api/settings/schedules":
            return json_response(200, {"ok": True, "items": self._schedules()})
        if path == "/api/settings/weather":
            return json_response(200, self._weather())
        if path == "/api/settings/update":
            from core import tauri_updater
            return json_response(200, {
                "ok": True, "version": self.version or APP_VERSION,
                "manifest": tauri_updater.DEFAULT_MANIFEST,
            })
        if path in ("/api/settings/update/check", "/api/settings/update/install"):
            if method != "POST":
                return json_response(405, {"ok": False, "code": "E_METHOD", "err": "只支持 POST"})
            payload = self._json(body)
            if path == "/api/settings/update/check":
                from core import tauri_updater
                return json_response(200, tauri_updater.check(
                    str(payload.get("url") or ""), self.version or APP_VERSION))
            return json_response(200, self._update_install(payload))
        if path in ("/api/settings/export", "/api/settings/diagnostics",
                    "/api/settings/export/reveal", "/api/settings/sound"):
            if method != "POST":
                return json_response(405, {"ok": False, "code": "E_METHOD", "err": "只支持 POST"})
            payload = self._json(body)
            if path == "/api/settings/export":
                return json_response(200, self._export("export", payload))
            if path == "/api/settings/diagnostics":
                return json_response(200, self._export("diagnostics", payload))
            if path == "/api/settings/export/reveal":
                return json_response(200, self._export_reveal(payload))
            return json_response(200, self._sound(payload))
        if path == "/api/settings/files/search":
            return json_response(200, {"ok": True, "items": self._files_search(query.get("q") or query.get("query"))})
        if path == "/api/settings/files":
            if method == "POST":
                try:
                    payload = json.loads(body or b"{}")
                except Exception:  # noqa: BLE001
                    return json_response(400, {"ok": False, "code": "E_BADJSON", "err": "请求体不是合法 JSON"})
                if not isinstance(payload, dict):
                    payload = {}
                patch = payload.get("patch") if isinstance(payload.get("patch"), dict) else payload
                return json_response(200, self._files_save(patch))
            return json_response(200, {"ok": True, "cfg": self._files_cfg()})
        return json_response(404, {"ok": False, "code": "E_NOTFOUND", "err": "没有这个设置接口"})
