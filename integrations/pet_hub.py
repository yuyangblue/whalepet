# -*- coding: utf-8 -*-
"""糯米桌宠状态只读接口。

只读 data.json / state.json / 模型 manifest，不启动 pywebview、不读取聊天、
不返回模型密钥或用户画像正文。
"""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime
from pathlib import Path

from core.file_lock import InterProcessLock
from core.local_api import json_response, token_ok
from app.study_platform import read_shared_data
from core.usage_store import UsageStore

PET_API_VERSION = 1
AFF_LEVELS = [
    {"min": 0, "name": "初识", "tip": "还在互相打量"},
    {"min": 20, "name": "眼熟", "tip": "会主动看你了"},
    {"min": 40, "name": "亲近", "tip": "愿意凑过来"},
    {"min": 60, "name": "要好", "tip": "会撒娇了"},
    {"min": 80, "name": "离不开", "tip": "一离开就叫"},
]


def _number(value, default=0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _clamp(value, low, high):
    return max(low, min(high, value))


def _mood_label(mood):
    if mood["joy"] <= -45:
        return "低落"
    if mood["joy"] <= -20:
        return "有点闷"
    if mood["arousal"] <= -40:
        return "犯困"
    if mood["joy"] >= 45:
        return "开心"
    if mood["joy"] >= 20:
        return "还不错"
    if mood["arousal"] >= 35:
        return "有点亢奋"
    return "平静"


def _mood(data):
    raw = data.get("mood") if isinstance(data.get("mood"), dict) else {}
    mood = {
        "joy": round(_clamp(_number(raw.get("joy")), -100, 100)),
        "arousal": round(_clamp(_number(raw.get("arousal")), -100, 100)),
        "intimacy": round(_clamp(_number(raw.get("intimacy")), 0, 100)),
        "trust": round(_clamp(_number(raw.get("trust")), 0, 100)),
    }
    mood["label"] = _mood_label(mood)
    return mood


def _affinity(data):
    raw = data.get("aff") if isinstance(data.get("aff"), dict) else {}
    if "v" not in raw:
        persona = data.get("persona") if isinstance(data.get("persona"), dict) else {}
        raw = persona.get("aff") if isinstance(persona.get("aff"), dict) else {}
    value = round(_clamp(_number(raw.get("v")), 0, 100))
    level = AFF_LEVELS[0]
    for entry in AFF_LEVELS:
        if value >= entry["min"]:
            level = entry
    return {"value": value, "level": level["name"], "tip": level["tip"]}


def _wear(data):
    raw = data.get("wear") if isinstance(data.get("wear"), dict) else {}
    rows = []
    for part in ("eye", "head", "hand", "scene"):
        value = raw.get(part)
        if isinstance(value, list):
            value = "、".join(str(item) for item in value if str(item).strip())
        value = str(value or "").strip()
        if value:
            rows.append({"part": part, "value": value})
    return rows


def _quiet_now(start, end):
    try:
        now = datetime.now().strftime("%H:%M")
        if start <= end:
            return start <= now <= end
        return now >= start or now <= end
    except Exception:  # noqa: BLE001
        return False


def _read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8")), ""
    except FileNotFoundError:
        return {}, ""
    except Exception as exc:  # noqa: BLE001
        return {}, str(exc)[:160]


class PetHub:
    def __init__(self, app_dir, token, asset_root=None):
        self.app_dir = Path(app_dir)
        self.token = str(token or "")
        self.asset_root = Path(asset_root) if asset_root else None
        self._lock = threading.Lock()

    def _manifest(self):
        if not self.asset_root:
            return {}, ""
        raw, error = _read_json(self.asset_root / "manifest.json")
        return (raw if isinstance(raw, dict) else {}), error

    def _status(self):
        data = read_shared_data(self.app_dir)
        window, window_error = _read_json(self.app_dir / "state.json")
        manifest, manifest_error = self._manifest()
        mood = _mood(data)
        affinity = _affinity(data)
        base = affinity["level"]
        if mood["trust"] <= 20 and affinity["value"] >= 60:
            stage = base + "·有点小心"
        elif mood["intimacy"] >= 75 and mood["trust"] >= 55:
            stage = base + "·黏人"
        elif mood["trust"] >= 60 and affinity["value"] >= 40:
            stage = base + "·信你"
        else:
            stage = base
        mood["stage"] = stage

        companion = data.get("companion") if isinstance(data.get("companion"), dict) else {}
        quiet_start = str(companion.get("qStart") or "23:00")
        quiet_end = str(companion.get("qEnd") or "07:00")
        motions = manifest.get("motions") if isinstance(manifest.get("motions"), dict) else {}
        actions = []
        for action_id, meta in motions.items():
            meta = meta if isinstance(meta, dict) else {}
            actions.append({
                "id": str(action_id),
                "name": str(meta.get("label") or action_id),
                "loop": bool(meta.get("loop")),
            })
        expressions = manifest.get("expressions")
        result = {
            "ok": True,
            "readOnly": True,
            "version": PET_API_VERSION,
            "character": {
                "name": "糯米",
                "modelName": str(manifest.get("displayName") or ""),
                "modelId": str(manifest.get("model") or ""),
                "source": str(manifest.get("source") or "")[:200],
            },
            "appearance": {
                "skin": str(data.get("skin") or "default"),
                "theme": str(data.get("theme") or "原色"),
                "uiTheme": str(data.get("uiTheme") or "light"),
                "wear": _wear(data),
            },
            "state": {"mood": mood, "affinity": affinity},
            "settings": {
                "zoom": round(_clamp(_number(data.get("zoom"), 1.0), 0.6, 1.9), 2),
                "companion": {
                    "mode": str(companion.get("mode") or "normal"),
                    "quietStart": quiet_start,
                    "quietEnd": quiet_end,
                    "quietNow": _quiet_now(quiet_start, quiet_end),
                },
            },
            "window": {
                "pin": bool(window.get("pin", True)),
                "collapsed": bool(window.get("collapsed", False)),
                "width": round(_number(window.get("wcss"), 0)),
                "height": round(_number(window.get("hcss"), 0)),
            },
            "actions": actions,
            "expressionCount": len(expressions) if isinstance(expressions, dict) else 0,
        }
        if window_error:
            result["windowError"] = window_error
        if manifest_error:
            result["manifestError"] = manifest_error
        return result

    def _usage(self):
        try:
            store = UsageStore(
                self.app_dir / "usage.json", threading.Lock(), 365, {}, {}, {},
            )
            return {"ok": True, **store.summary()}
        except Exception as exc:  # noqa: BLE001
            return {
                "ok": True,
                "date": datetime.now().date().isoformat(),
                "total": 0,
                "prompt": 0,
                "cached": 0,
                "cost": 0,
                "calls": 0,
                "cacheHitRate": 0,
                "priceKnown": False,
                "week": {},
                "days": [],
                "err": str(exc)[:160],
            }

    def _memory(self):
        data = self._data_raw()
        mem = data.get("mem") if isinstance(data.get("mem"), dict) else {}
        core = mem.get("core") if isinstance(mem.get("core"), dict) else {}
        items = []
        for it in (mem.get("items") or []):
            if not isinstance(it, dict):
                continue
            items.append({
                "id": str(it.get("id") or ""),
                "text": str(it.get("text") or "")[:120],
                "kind": str(it.get("kind") or "fact"),
                "tags": [str(t) for t in (it.get("tags") or [])][:6],
                "createdAt": str(it.get("createdAt") or ""),
            })
        persona = data.get("persona") if isinstance(data.get("persona"), dict) else {}
        return {
            "ok": True,
            "core": core,
            "items": items,
            "persona": {
                "tone": persona.get("tone", ""),
                "cling": persona.get("cling", ""),
                "extra": persona.get("extra", ""),
            },
        }

    def _data_raw(self):
        try:
            return json.loads((self.app_dir / "data.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except Exception:  # noqa: BLE001
            return {}

    WEAR_SLOTS = (
        "eye", "head", "cloth", "claw", "whale", "desk", "rhand", "lhand",
        "eyes", "mood", "mouth", "symbol", "flower", "heartbeat", "heart",
        "cheek", "other", "menu",
    )

    def _clean_wear(self, raw):
        if not isinstance(raw, dict):
            return {}
        out = {}
        for part in self.WEAR_SLOTS:
            if part not in raw:
                continue
            value = raw[part]
            if part == "head":
                items = value if isinstance(value, list) else ([value] if value else [])
                cleaned = [str(item).strip()[:32] for item in items if str(item).strip()]
                out[part] = cleaned[:2]
            else:
                out[part] = str(value).strip()[:32] if not isinstance(value, list) else ""
        # 旧版只有 eye/head/hand/scene 四个槽位：读到旧数据时迁移到新槽位
        hand = raw.get("hand")
        if isinstance(hand, str) and hand.strip():
            legacy = hand.strip()[:32]
            slot = "lhand" if legacy in ("撤回", "画笔", "橡皮", "蛋包饭") else "rhand"
            if not out.get(slot):
                out[slot] = legacy
        scene = raw.get("scene")
        if isinstance(scene, str) and scene.strip():
            legacy = scene.strip()[:32]
            slot = {
                "鲸鱼": "whale", "鲸鱼放桌上": "whale", "深色桌布": "cloth",
                "手机换色": "other", "撤回": "lhand",
            }.get(legacy)
            if slot and not out.get(slot):
                out[slot] = legacy
        return out

    def _wardrobe(self):
        data = self._data_raw()
        wear = self._clean_wear(data.get("wear"))
        for part in self.WEAR_SLOTS:
            wear.setdefault(part, [] if part == "head" else "")
        return {
            "wear": wear,
            "theme": str(data.get("theme") or "").strip()[:16],
            "uiTheme": "dark" if str(data.get("uiTheme") or "") == "dark" else "light",
            "autoDress": bool(data.get("autoDress", True)),
            "autoDressDate": str(data.get("autoDressDate") or "").strip()[:10],
        }

    def _save_wardrobe(self, body):
        try:
            patch = json.loads(body or b"{}")
        except Exception:  # noqa: BLE001
            return json_response(400, {
                "ok": False, "code": "E_BADJSON", "err": "请求体不是合法 JSON",
            })
        if not isinstance(patch, dict):
            return json_response(400, {
                "ok": False, "code": "E_BADJSON", "err": "请求体必须是对象",
            })
        with self._lock, InterProcessLock(self.app_dir / "data.json.lock"):
            data = self._data_raw()
            if "wear" in patch:
                data["wear"] = self._clean_wear(patch["wear"])
            if "theme" in patch:
                data["theme"] = str(patch["theme"] or "").strip()[:16]
            if "uiTheme" in patch:
                data["uiTheme"] = "dark" if str(patch["uiTheme"] or "") == "dark" else "light"
            if "autoDress" in patch:
                data["autoDress"] = bool(patch["autoDress"])
            if "autoDressDate" in patch:
                data["autoDressDate"] = str(patch["autoDressDate"] or "").strip()[:10]
            try:
                self.app_dir.mkdir(parents=True, exist_ok=True)
                path = self.app_dir / "data.json"
                if path.exists():
                    try:
                        path.with_suffix(".json.prev").write_bytes(path.read_bytes())
                    except Exception:  # noqa: BLE001
                        pass
                tmp = path.with_suffix(".json.tmp")
                tmp.write_text(json.dumps(data, ensure_ascii=False, indent=4), encoding="utf-8")
                os.replace(tmp, path)
            except Exception as exc:  # noqa: BLE001
                return json_response(500, {
                    "ok": False, "code": "E_SAVE", "err": str(exc)[:160],
                })
        return json_response(200, {"ok": True, **self._wardrobe()})

    def _save_memory(self, body):
        try:
            req = json.loads(body or b"{}")
        except Exception:  # noqa: BLE001
            return json_response(400, {"ok": False, "code": "E_BADJSON", "err": "请求体不是合法 JSON"})
        if not isinstance(req, dict):
            return json_response(400, {"ok": False, "code": "E_BADJSON", "err": "请求体必须是对象"})
        action = str(req.get("action") or "").strip()
        text = str(req.get("text") or "").strip()
        item_id = str(req.get("id") or "").strip()
        with self._lock, InterProcessLock(self.app_dir / "data.json.lock"):
            data = self._data_raw()
            mem = data.get("mem") if isinstance(data.get("mem"), dict) else {}
            items = mem.get("items") if isinstance(mem.get("items"), list) else []
            if action == "add":
                content = text[:120]
                if len(content) < 2:
                    return json_response(400, {"ok": False, "code": "E_EMPTY", "err": "记忆内容太短"})
                items.append({
                    "id": "m_manual_" + datetime.now().strftime("%Y%m%d%H%M%S%f"),
                    "text": content, "kind": "fact", "tags": [], "weight": 3,
                    "confidence": 0.8, "createdAt": datetime.now().isoformat(timespec="seconds"),
                })
            elif action == "delete":
                if item_id:
                    items = [it for it in items if str((it or {}).get("id")) != item_id]
                elif text:
                    items = [it for it in items if text not in str((it or {}).get("text") or "")]
                else:
                    return json_response(400, {"ok": False, "code": "E_ARG", "err": "缺少 id 或 text"})
            else:
                return json_response(400, {"ok": False, "code": "E_ACTION", "err": "action 只支持 add/delete"})
            mem["items"] = items[-200:]
            data["mem"] = mem
            try:
                self.app_dir.mkdir(parents=True, exist_ok=True)
                path = self.app_dir / "data.json"
                if path.exists():
                    try:
                        path.with_suffix(".json.prev").write_bytes(path.read_bytes())
                    except Exception:  # noqa: BLE001
                        pass
                tmp = path.with_suffix(".json.tmp")
                tmp.write_text(json.dumps(data, ensure_ascii=False, indent=4), encoding="utf-8")
                os.replace(tmp, path)
            except Exception as exc:  # noqa: BLE001
                return json_response(500, {"ok": False, "code": "E_SAVE", "err": str(exc)[:160]})
        return json_response(200, self._memory())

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
        if path == "/api/pet/wardrobe":
            if method == "GET":
                return json_response(200, {"ok": True, **self._wardrobe()})
            if method == "POST":
                return self._save_wardrobe(body)
            return json_response(405, {
                "ok": False, "code": "E_METHOD", "err": "换装接口只支持 GET/POST",
            })
        if path == "/api/pet/memory":
            if method == "POST":
                return self._save_memory(body)
            if method == "GET":
                return json_response(200, self._memory())
            return json_response(405, {
                "ok": False, "code": "E_METHOD", "err": "记忆接口只支持 GET/POST",
            })
        if method != "GET":
            return json_response(405, {
                "ok": False, "code": "E_READONLY", "err": "桌宠状态接口只读",
            })
        if path == "/api/pet/health":
            return json_response(200, {
                "ok": True, "service": "whalepet-pet", "version": PET_API_VERSION,
            })
        if path == "/api/pet/status":
            return json_response(200, self._status())
        if path == "/api/pet/usage":
            return json_response(200, self._usage())
        return json_response(404, {
            "ok": False, "code": "E_NOTFOUND", "err": "没有这个桌宠接口",
        })
