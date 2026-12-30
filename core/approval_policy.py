# -*- coding: utf-8 -*-
"""Agent 动作的分级免确认策略。

默认安全模式只放行可撤销、影响范围局限在本机学习记录的操作；删除、对外发送、
Shell/文件写入、插件管理、登录抓取等不会进入单项白名单。用户显式开启 all
总模式后，才会临时放行这些高风险确认。
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

POLICY_VERSION = 1

# 精确到“动作名”的可记忆白名单。不要把 delete/send/exec/write 类加进来。
REMEMBERABLE = {
    "todo_add": "新增待办",
    "todo_update": "修改待办安排",
    "todo_done": "完成待办",
    "todo_entry_add": "给长期待办补进展",
    "todo_entry_toggle": "勾选待办子项",
    "checkin_add": "新增打卡任务",
    "checkin_mark": "打卡",
    "sprint_start": "建立有期限小计划",
    "sprint_day": "编辑小计划每日安排",
    "sprint_check": "小计划每日打卡",
    "focus_start": "开始专注",
    "focus_recall": "记录专注回顾",
    "day_log": "记录学习自述",
    "mistake_add": "记录错题",
    "week_mark": "标记周报",
}

# 与 REMEMBERABLE 分开命名：未来若增加“可自动执行但不允许用户长期记忆”的
# 系统内部动作，可以放在这里；当前两者保持一致，避免误放开高风险操作。
AUTO_EXECUTABLE = set(REMEMBERABLE)


def normalize_key(kind, args=None):
    """把 ActionCenter 的包装动作归一到内部业务动作名。"""
    kind = str(kind or "").strip()
    args = args if isinstance(args, dict) else {}
    if kind in ("ui_tool", "plugin_tool"):
        inner = str(args.get("name") or "").strip()
        if kind == "ui_tool":
            return inner
        if inner:
            return "plugin:" + inner
    return kind


def label_for(key, kind=None, args=None):
    key = str(key or "")
    if key in REMEMBERABLE:
        return REMEMBERABLE[key]
    if kind in ("plugin_tool", "plugin"):
        return "插件动作"
    if kind in ("shell_exec", "proc_start"):
        return "本机命令"
    if kind in ("file_write", "note_append"):
        return "文件写入"
    if kind in ("qq_send", "wx_send") or str(key).endswith("_send"):
        return "对外发消息"
    if "delete" in key or key.endswith("_delete"):
        return "删除操作"
    return key or "操作"


def load_policy(path):
    data = {"version": POLICY_VERSION, "mode": "safe", "allow": [],
            "allowAllAt": 0, "updatedAt": 0}
    try:
        p = Path(path)
        if p.exists():
            raw = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                if raw.get("mode") == "all":
                    data["mode"] = "all"
                    data["allowAllAt"] = int(raw.get("allowAllAt") or 0)
                if isinstance(raw.get("allow"), list):
                    seen = set()
                    allow = []
                    for x in raw["allow"]:
                        key = str(x or "").strip()
                        # 读取时也只保留低风险键，手工改坏 allow 不会扩大白名单；
                        # all 模式是独立的显式开关，不依赖 allow 列表。
                        if key in AUTO_EXECUTABLE and key not in seen:
                            seen.add(key)
                            allow.append(key)
                    data["allow"] = allow
                data["updatedAt"] = int(raw.get("updatedAt") or 0)
    except Exception:
        # 损坏配置按“安全模式”处理，不阻断桌宠启动。
        pass
    return data


def save_policy(path, data):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    mode = "all" if data.get("mode") == "all" else "safe"
    clean = {
        "version": POLICY_VERSION,
        "mode": mode,
        "allow": [k for k in (data.get("allow") or []) if k in AUTO_EXECUTABLE],
        "allowAllAt": int(data.get("allowAllAt") or (int(time.time() * 1000) if mode == "all" else 0)),
        "updatedAt": int(time.time() * 1000),
    }
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, p)
    return clean


def grant(path, key):
    key = normalize_key(key)
    if key not in REMEMBERABLE:
        return {"ok": False, "err": "这类操作涉及删除、外发或系统权限，不能设为免确认"}
    data = load_policy(path)
    if key not in data["allow"]:
        data["allow"].append(key)
    saved = save_policy(path, data)
    return {"ok": True, "policy": saved, "key": key, "label": REMEMBERABLE[key]}


def revoke(path, key):
    key = normalize_key(key)
    data = load_policy(path)
    data["allow"] = [x for x in data["allow"] if x != key]
    saved = save_policy(path, data)
    return {"ok": True, "policy": saved, "key": key}


def set_mode(path, mode, confirm=False):
    """切换总模式。开启 all 必须由调用方完成二次确认并显式传 confirm=True。"""
    mode = "all" if str(mode or "") == "all" else "safe"
    if mode == "all" and not confirm:
        return {"ok": False, "err": "开放全部权限需要二次确认"}
    data = load_policy(path)
    data["mode"] = mode
    if mode == "all":
        data["allowAllAt"] = int(time.time() * 1000)
    else:
        data["allowAllAt"] = 0
    saved = save_policy(path, data)
    return {"ok": True, "policy": saved, "mode": mode}


def apply_preset(path, preset, confirm=False):
    """对话快捷入口使用的三档预设：ask / daily / all。"""
    preset = str(preset or "").strip()
    if preset == "all":
        return set_mode(path, "all", confirm=confirm)

    data = load_policy(path)
    data["mode"] = "safe"
    data["allowAllAt"] = 0
    if preset == "ask":
        data["allow"] = []
    elif preset == "daily":
        data["allow"] = list(REMEMBERABLE.keys())
    else:
        return {"ok": False, "err": "未知权限预设：%s" % preset}
    saved = save_policy(path, data)
    return {"ok": True, "policy": saved, "preset": preset}


def info(kind, args=None, allowed=None, allow_all=False):
    """返回一次动作的权限展示与自动执行判断。"""
    key = normalize_key(kind, args)
    allowed_set = set(allowed or [])
    rememberable = key in REMEMBERABLE
    auto = bool(allow_all) or (key in AUTO_EXECUTABLE and key in allowed_set)
    return {
        "key": key,
        "label": label_for(key, kind, args),
        "rememberable": rememberable,
        "auto": auto,
        "all": bool(allow_all),
    }
