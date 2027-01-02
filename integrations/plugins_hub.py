# -*- coding: utf-8 -*-
"""糯米插件状态只读接口。

只读取 plugin.json 与 plugins.json；不 import、不执行任何插件代码，
也不读取 plugins_secret.bin / plugin_data 下的凭据文件。
"""
from __future__ import annotations

import json
import os
import re
import threading
from pathlib import Path

from core.local_api import json_response, token_ok
from core.file_lock import InterProcessLock

PLUGIN_API_VERSION = 1
SENSITIVE_KEY = re.compile(
    r"api[_-]?key|token|secret|password|passwd|access[_-]?key|auth|cookie|credential",
    re.IGNORECASE,
)
KIND_ORDER = {"system": 0, "tool": 1, "im": 2}


def _short(value, limit):
    text = str(value or "")
    return text if len(text) <= limit else text[:limit] + "…"


def _read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8")), ""
    except FileNotFoundError:
        return None, ""
    except Exception as exc:  # noqa: BLE001
        return None, str(exc)[:160]


class PluginsHub:
    def __init__(self, app_dir, token, plugin_roots=None):
        self.app_dir = Path(app_dir)
        self.token = str(token or "")
        self.plugin_roots = [Path(path) for path in (plugin_roots or [])]
        self._lock = threading.Lock()
        self.host = None  # 可选：注入 PluginHost 后，开关插件即热加载/停机，无需重启 sidecar

    def _scan_roots(self):
        roots = [self.app_dir / "plugins", *self.plugin_roots]
        out, seen = [], set()
        for root in roots:
            key = str(root.resolve()) if root.exists() else str(root)
            if key in seen:
                continue
            seen.add(key)
            out.append(root)
        return out

    def _manifest(self, sub):
        manifest_path = sub / "plugin.json"
        raw, error = _read_json(manifest_path)
        pid = sub.name
        if not isinstance(raw, dict):
            return {
                "id": pid,
                "name": sub.name,
                "desc": "",
                "version": "",
                "kind": "tool",
                "defaultOn": False,
                "permissions": [],
                "config": [],
                "valid": False,
                "error": "清单无法读取：" + (error or "不是 JSON 对象"),
            }
        pid = str(raw.get("id") or pid).strip() or sub.name
        config = raw.get("config") if isinstance(raw.get("config"), list) else []
        permissions = raw.get("permissions") if isinstance(raw.get("permissions"), list) else []
        return {
            "id": pid,
            "name": str(raw.get("name") or pid),
            "desc": _short(raw.get("desc") or raw.get("description") or "", 260),
            "version": str(raw.get("version") or "1.0"),
            "kind": str(raw.get("kind") or "tool"),
            "defaultOn": bool(raw.get("defaultOn")),
            "permissions": [str(item) for item in permissions],
            "config": [dict(item) for item in config if isinstance(item, dict)],
            "valid": True,
            "error": "",
        }

    def _discover(self):
        items = {}
        for root in self._scan_roots():
            if not root.is_dir():
                continue
            for sub in sorted(root.iterdir()):
                if not sub.is_dir() or not (sub / "plugin.json").is_file():
                    continue
                item = self._manifest(sub)
                if item["id"] not in items:
                    items[item["id"]] = item
        return items

    @staticmethod
    def _has_value(value):
        if value is None:
            return False
        if isinstance(value, str):
            return bool(value.strip())
        if isinstance(value, (list, dict)):
            return bool(value)
        return True

    def _config_view(self, pid, manifest_config, cfg):
        rows = []
        for entry in manifest_config:
            key = str(entry.get("key") or "").strip()
            if not key:
                continue
            typ = str(entry.get("type") or "text")
            secret = bool(entry.get("secret")) or typ == "password" or bool(SENSITIVE_KEY.search(key))
            row = {
                "key": key,
                "label": str(entry.get("label") or key),
                "type": "password" if secret else typ,
                "secret": secret,
            }
            if entry.get("hint"):
                row["hint"] = _short(entry.get("hint"), 180)
            if secret:
                row["hasValue"] = self._has_value(cfg.get(key))
            else:
                row["value"] = cfg[key] if key in cfg else entry.get("default")
            rows.append(row)
        if pid == "mail" and not any(r.get("key") == "authcode" for r in rows):
            has = False
            try:
                if self.host is not None:
                    has = bool(self.host.secret_has("mail", "authcode"))
            except Exception:  # noqa: BLE001
                has = False
            rows.append({
                "key": "authcode",
                "label": "邮箱授权码",
                "type": "password",
                "secret": True,
                "hasValue": has,
                "hint": "武大邮箱「客户端授权码」（不是登录密码），DPAPI 加密保存，可在本页设置",
            })
        return rows

    def _list(self):
        items = self._discover()
        settings, settings_error = _read_json(self.app_dir / "plugins.json")
        settings = settings if isinstance(settings, dict) else {}
        on_map = settings.get("on") if isinstance(settings.get("on"), dict) else {}
        cfg_map = settings.get("cfg") if isinstance(settings.get("cfg"), dict) else {}

        host = getattr(self, "host", None)
        state_map = {}
        raw_logs = []
        if host is not None:
            try:
                raw_status = host.status()
                rows_src = raw_status.get("items") if isinstance(raw_status, dict) else raw_status
                for st in rows_src or []:
                    if isinstance(st, dict) and st.get("id"):
                        state_map[st["id"]] = st
            except Exception:  # noqa: BLE001
                state_map = {}
            try:
                raw_logs = list(getattr(host, "log_tail", []) or [])
            except Exception:  # noqa: BLE001
                raw_logs = []

        rows = []
        for pid, item in items.items():
            cfg = cfg_map.get(pid) if isinstance(cfg_map.get(pid), dict) else {}
            config = self._config_view(pid, item["config"], cfg)
            row = {key: value for key, value in item.items() if key != "config"}
            row["on"] = bool(on_map.get(pid, item["defaultOn"]))
            row["config"] = config
            row["secretCount"] = sum(1 for entry in config if entry["secret"])
            row["secretSetCount"] = sum(
                1 for entry in config if entry["secret"] and entry.get("hasValue")
            )
            st = state_map.get(pid) if isinstance(state_map.get(pid), dict) else {}
            row["loaded"] = bool(st.get("loaded"))
            row["tools"] = list(st.get("tools") or [])
            row["ports"] = list(st.get("ports") or [])
            tag = "[%s]" % pid
            recent = [e for e in raw_logs if tag in str(e.get("msg") or "")][-3:]
            row["recentLogs"] = [str(e.get("msg") or "") for e in recent]
            row["lastLogAt"] = int(recent[-1].get("at") or 0) if recent else 0
            rows.append(row)
        rows.sort(key=lambda row: (KIND_ORDER.get(row["kind"], 9), row["name"], row["id"]))
        result = {
            "ok": True,
            "readOnly": True,
            "version": PLUGIN_API_VERSION,
            "total": len(rows),
            "onCount": sum(1 for row in rows if row["on"]),
            "items": rows,
        }
        if settings_error:
            result["settingsError"] = settings_error
        return result

    def _settings(self):
        raw, _error = _read_json(self.app_dir / "plugins.json")
        if not isinstance(raw, dict):
            raw = {}
        if not isinstance(raw.get("on"), dict):
            raw["on"] = {}
        if not isinstance(raw.get("cfg"), dict):
            raw["cfg"] = {}
        return raw

    def _save_settings(self, settings):
        path = self.app_dir / "plugins.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)

    @staticmethod
    def _config_meta(item):
        meta = {}
        for entry in item.get("config") or []:
            key = str(entry.get("key") or "").strip()
            if key:
                meta[key] = entry
        return meta

    @staticmethod
    def _is_secret(entry):
        typ = str(entry.get("type") or "text")
        key = str(entry.get("key") or "")
        return bool(entry.get("secret")) or typ == "password" or bool(SENSITIVE_KEY.search(key))

    @staticmethod
    def _parse_body(body):
        try:
            payload = json.loads(body or b"{}")
        except Exception:  # noqa: BLE001
            return None
        return payload if isinstance(payload, dict) else None

    def _toggle(self, body):
        payload = self._parse_body(body)
        if payload is None:
            return json_response(400, {
                "ok": False, "code": "E_BADJSON", "err": "请求体不是 JSON 对象",
            })
        pid = str(payload.get("pid") or "").strip()
        if not pid:
            return json_response(400, {"ok": False, "code": "E_VALIDATION", "err": "缺少插件 id"})
        items = self._discover()
        if pid not in items:
            return json_response(404, {"ok": False, "code": "E_NOTFOUND", "err": "没有这个插件"})
        on = bool(payload.get("on"))
        with self._lock, InterProcessLock(self.app_dir / "plugins.json.lock"):
            settings = self._settings()
            settings["on"][pid] = on
            try:
                self._save_settings(settings)
            except Exception as exc:  # noqa: BLE001
                return json_response(500, {"ok": False, "code": "E_SAVE", "err": str(exc)[:160]})
        if self.host is not None:
            try:
                if on:
                    self.host.load(pid)
                else:
                    self.host.unload(pid)
            except Exception:  # noqa: BLE001
                pass
        return json_response(200, {"ok": True, **self._list()})

    def _set_secret(self, body):
        payload = self._parse_body(body)
        if payload is None:
            return json_response(400, {
                "ok": False, "code": "E_BADJSON", "err": "请求体不是 JSON 对象",
            })
        pid = str(payload.get("pid") or "").strip()
        key = str(payload.get("key") or "").strip()
        value = str(payload.get("value") or "")
        if not pid or not key:
            return json_response(400, {"ok": False, "code": "E_VALIDATION", "err": "缺少 pid 或 key"})
        items = self._discover()
        item = items.get(pid)
        if item is None:
            return json_response(404, {"ok": False, "code": "E_NOTFOUND", "err": "没有这个插件"})
        meta = self._config_meta(item)
        entry = meta.get(key)
        allow = (entry is not None and self._is_secret(entry)) or (pid == "mail" and key == "authcode")
        if not allow:
            return json_response(400, {"ok": False, "code": "E_NOTSECRET", "err": "该键不是可设置的密钥"})
        if self.host is None:
            return json_response(503, {"ok": False, "code": "E_NO_RUNTIME", "err": "插件运行时未就绪"})
        try:
            self.host.secret_set(pid, key, value.strip())
        except Exception as exc:  # noqa: BLE001
            return json_response(500, {"ok": False, "code": "E_SAVE", "err": str(exc)[:160]})
        return json_response(200, {"ok": True, **self._list()})

    def _set_config(self, body):
        payload = self._parse_body(body)
        if payload is None:
            return json_response(400, {
                "ok": False, "code": "E_BADJSON", "err": "请求体不是 JSON 对象",
            })
        pid = str(payload.get("pid") or "").strip()
        patch = payload.get("patch")
        if not pid:
            return json_response(400, {"ok": False, "code": "E_VALIDATION", "err": "缺少插件 id"})
        if not isinstance(patch, dict):
            return json_response(400, {"ok": False, "code": "E_VALIDATION", "err": "patch 必须是对象"})
        items = self._discover()
        item = items.get(pid)
        if item is None:
            return json_response(404, {"ok": False, "code": "E_NOTFOUND", "err": "没有这个插件"})
        if not item.get("valid"):
            return json_response(400, {"ok": False, "code": "E_INVALID", "err": "插件清单异常，不能配置"})
        meta = self._config_meta(item)
        accepted, rejected = {}, []
        for raw_key, value in patch.items():
            key = str(raw_key).strip()
            entry = meta.get(key)
            if entry is None:
                rejected.append({"key": key, "err": "配置项不在清单中"})
                continue
            if self._is_secret(entry):
                rejected.append({"key": key, "err": "密钥类型请在旧版插件设置中修改"})
                continue
            accepted[key] = value
        with self._lock, InterProcessLock(self.app_dir / "plugins.json.lock"):
            settings = self._settings()
            cfg = settings["cfg"].get(pid)
            if not isinstance(cfg, dict):
                cfg = {}
                settings["cfg"][pid] = cfg
            cfg.update(accepted)
            try:
                self._save_settings(settings)
            except Exception as exc:  # noqa: BLE001
                return json_response(500, {"ok": False, "code": "E_SAVE", "err": str(exc)[:160]})
        return json_response(200, {
            "ok": True,
            "accepted": list(accepted.keys()),
            "rejected": rejected,
            **self._list(),
        })

    def handle(self, method, path, body=b"", headers=None, query=None):
        query = query or {}
        path = str(path or "").split("?", 1)[0]
        method = str(method or "GET").upper()

        if not token_ok(headers, query, self.token):
            return json_response(401, {
                "ok": False,
                "code": "E_AUTH",
                "err": "需要本机 token（X-Study-Token 或 ?token=）",
            })
        if method == "POST":
            if path == "/api/plugins/toggle":
                return self._toggle(body)
            if path == "/api/plugins/config":
                return self._set_config(body)
            if path == "/api/plugins/secret":
                return self._set_secret(body)
            if path in ("/api/plugins/health", "/api/plugins/list"):
                return json_response(405, {
                    "ok": False, "code": "E_METHOD", "err": "该插件接口只支持 GET",
                })
            return json_response(404, {
                "ok": False, "code": "E_NOTFOUND", "err": "没有这个插件接口",
            })
        if method != "GET":
            return json_response(405, {
                "ok": False, "code": "E_METHOD", "err": "插件接口只支持 GET/POST",
            })
        if path == "/api/plugins/health":
            return json_response(200, {
                "ok": True, "service": "whalepet-plugins", "version": PLUGIN_API_VERSION,
            })
        if path == "/api/plugins/list":
            return json_response(200, self._list())
        return json_response(404, {
            "ok": False, "code": "E_NOTFOUND", "err": "没有这个插件接口",
        })
