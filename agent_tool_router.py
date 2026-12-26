# -*- coding: utf-8 -*-
"""Python Agent 的统一工具入口。

Agent 只认识一个出口：`AgentToolRouter.call()`。具体落到哪一层由路由决定：

- `backend`：搜索、读文件、写文件、列目录，直接在 Python 里执行；
- `plugin`：插件宿主注册的工具；
- `learn_confirm`：需要主人点头的学习写入，交给 ActionCenter 出确认卡；
- `learn_ui`：学习类 UI 动作，独立聊天窗里重定向到主窗；
- `ui`：页面里的 `window.__toolExec`。

路由只负责分发，不改变原有审批、窗口和返回格式。保留这些边界是有意的：
后端工具仍由 `_tool_backend` 执行，文件写入由 ActionCenter 生成动作卡
（`autoApprove` 时仍直接写），学习写入仍由 `learn_propose` 生成 action_id，
插件/UI 的有副作用动作会先包装成 `plugin_tool` / `ui_tool` 动作卡，
只读工具直接执行；UI 工具仍有 25 秒看门狗。
"""
from __future__ import annotations

import json
import threading


BACKEND = "backend"
PLUGIN = "plugin"
LEARN_CONFIRM = "learn_confirm"
LEARN_UI = "learn_ui"
UI = "ui"

# 有副作用的插件/UI 工具：路由先交给 ActionCenter 出卡，确认后再执行。
# 只读工具不在这里，避免把查状态也变成审批。
PLUGIN_CONFIRM = {
    "app_open", "clip_set", "code_run", "fs_write", "fs_trash",
    "qq_send", "wx_send",
    # v234：QQ 表情包发送/存表情包也要过确认卡
    "qq_sticker_send", "qq_sticker_add",
    # v245：QQ 群免打扰会改本机插件配置，也走确认卡
    "qq_mute", "px_qq_mute",
    # 插件宿主对外暴露的是带 px_ 前缀的名字；两套都收，避免不同入口漏审批。
    "px_app_open", "px_clip_set", "px_code_run", "px_fs_write", "px_fs_trash",
    "px_qq_send", "px_wx_send",
    "px_qq_sticker_send", "px_qq_sticker_add",
}
UI_CONFIRM = {
    "persona_set", "todo_delete", "week_save", "mistake_add", "mistake_delete",
    "due_update", "due_delete", "course_add", "course_update", "course_delete",
    "due_add", "checkin_mark", "checkin_add", "schedule_add", "schedule_update",
    "schedule_delete", "memory_add", "memory_delete", "memory_update", "goal_add", "goal_update",
    # v214：inbox_ack 只是本地已读收尾，不再弹确认卡；且值守已改为前端自动收尾。
}

SCOPE_LABELS = {
    BACKEND: "Python 后端",
    PLUGIN: "插件",
    LEARN_CONFIRM: "学习写入（确认卡）",
    LEARN_UI: "学习 UI（主窗）",
    UI: "页面 UI",
}


class ToolRoute:
    """一次工具调用的静态路由信息。"""

    __slots__ = ("name", "scope", "approval", "known")

    def __init__(self, name, scope, approval="none", known=True):
        self.name = str(name or "")
        self.scope = scope
        self.approval = approval
        self.known = bool(known)

    def as_dict(self):
        return {
            "name": self.name,
            "scope": self.scope,
            "label": SCOPE_LABELS.get(self.scope, self.scope),
            "approval": self.approval,
            "known": self.known,
        }


class AgentToolRouter:
    """把 Agent 工具分发给 Python、插件、ActionCenter 或页面。"""

    def __init__(self, api, backend_tools, learn_tools, learn_confirm,
                 plugin_host=None, plugin_confirm=(), ui_confirm=(),
                 declared_tools=(), timeout=25, permission_decider=None):
        self.api = api
        self.backend_tools = set(backend_tools or ())
        self.learn_tools = set(learn_tools or ())
        self.learn_confirm = set(learn_confirm or ())
        self.plugin_confirm = set(plugin_confirm or ())
        self.ui_confirm = set(ui_confirm or ())
        self._plugin_host = plugin_host or (lambda: None)
        self.declared_tools = set(declared_tools or ())
        self.timeout = max(1, int(timeout or 25))
        self.permission_decider = permission_decider

    # ---------- 路由 ----------
    def _host(self):
        try:
            host = self._plugin_host() if callable(self._plugin_host) else self._plugin_host
            return host
        except Exception:
            return None

    def resolve(self, name):
        name = str(name or "").strip()
        if name in self.backend_tools:
            approval = "owner" if name in ("file_write", "note_append") else "none"
            return ToolRoute(name, BACKEND, approval)
        host = self._host()
        if host is not None and host.has_tool(name):
            approval = "confirm" if name in self.plugin_confirm else "none"
            return ToolRoute(name, PLUGIN, approval)
        if name in self.learn_confirm:
            return ToolRoute(name, LEARN_CONFIRM, "confirm")
        if name in self.learn_tools:
            approval = "confirm" if name in self.ui_confirm else "none"
            return ToolRoute(name, LEARN_UI, approval)
        approval = "confirm" if name in self.ui_confirm else "none"
        return ToolRoute(name, UI, approval, known=(name in self.declared_tools))

    def describe(self, name):
        return self.resolve(name).as_dict()

    def catalog(self, plugin_specs=None):
        """返回声明工具的路由表；插件工具按当前实际注册情况动态追加。"""

        names = set(self.declared_tools)
        names.update(self.backend_tools)
        names.update(self.learn_tools)
        names.update(self.learn_confirm)
        if plugin_specs is None:
            host = self._host()
            try:
                plugin_specs = host.tool_specs() if host is not None else []
            except Exception:
                plugin_specs = []
        for spec in plugin_specs or []:
            try:
                fn = spec.get("function") or {}
                if fn.get("name"):
                    names.add(str(fn["name"]))
            except Exception:
                continue
        items = []
        for name in sorted(names):
            route = self.resolve(name)
            item = route.as_dict()
            item["available"] = bool(route.known or route.scope == PLUGIN)
            items.append(item)
        return items

    def _permission(self, scope, name, args):
        decider = self.permission_decider
        if not callable(decider):
            decider = getattr(self.api, "approval_decision", None)
        if not callable(decider):
            return {}
        try:
            info = decider(scope, name, args)
            return info if isinstance(info, dict) else {}
        except Exception:
            return {}

    def _auto_approved(self, scope, name, args):
        """命中用户显式授权的低风险动作时直接落库；高风险键不会被策略放行。"""
        runner = getattr(self.api, "approval_auto_apply", None)
        if not callable(runner):
            return None
        if scope == LEARN_CONFIRM:
            return runner(name, args)
        if scope in (PLUGIN, LEARN_UI, UI):
            kind = "plugin_tool" if scope == PLUGIN else "ui_tool"
            return runner(kind, {"name": name, "args": args})
        return None

    # ---------- 执行 ----------
    def call(self, name, args=None, win=None, approved=False):
        name = str(name or "").strip()
        args = args if isinstance(args, dict) else {}
        route = self.resolve(name)
        perm = self._permission(route.scope, name, args)
        auto = bool(perm.get("auto")) and route.approval == "confirm" and not approved

        if auto:
            result = self._auto_approved(route.scope, name, args)
            if result is not None:
                return result

        # 插件/UI 的有副作用动作：先交给 ActionCenter 出确认卡。
        # 学习写入有自己的 learn_propose 和任务 guard，不能包成通用 UI 动作。
        if (route.approval == "confirm" and not approved
                and route.scope in (PLUGIN, LEARN_UI, UI)):
            return self._propose_tool_action(route, name, args, win)

        if route.scope == BACKEND:
            return self.api._tool_backend(name, args, win)

        if route.scope == PLUGIN:
            return self.execute_plugin(name, args)

        if route.scope == LEARN_CONFIRM:
            win = win or getattr(self.api, "_window", None)
            if win is None:
                return {"ok": False, "summary": "页面还没就绪"}
            pr = self.api.learn_propose(name, args, win)
            if pr.get("ok"):
                if pr.get("status") and pr.get("status") != "pending":
                    return pr
                aid = str(pr.get("action_id") or pr.get("token") or "")
                waited = self._wait_confirmation(aid, pr.get("desc") or pr.get("summary") or name)
                if waited is not None:
                    return waited
                return {
                    "ok": False,
                    "need_approve": True,
                    "token": pr.get("token") or aid,
                    "summary": "已在聊天里摆好确认卡：%s。主人点「允许」才算做成，先别说已经办好了。" % pr.get("desc"),
                }
            return pr

        if route.scope == LEARN_UI and not approved:
            win = win or getattr(self.api, "_window", None)
            if win is None:
                return {"ok": False, "summary": "页面还没就绪"}
            main = getattr(self.api, "_window", None)
            if win is not main and main is not None:
                log = getattr(self.api, "_dbg", None)
                if callable(log):
                    log("[learn] redirect tool %s -> main window" % name)
                win = main
            if win is None:
                return {"ok": False, "summary": "主窗还没就绪"}

        # UI 工具：页面执行 + 看门狗。已确认的 UI 动作也走这里。
        return self.execute_ui(name, args, win)

    def _wait_confirmation(self, aid, desc=""):
        """有统一等待器就同步等用户点确认卡，把真实执行结果交回模型；旧测试桩保持原样。"""
        wait = getattr(self.api, "_wait_action_result", None)
        if not callable(wait) or not aid:
            return None
        try:
            res = wait(aid, desc=desc)
        except Exception:
            return None
        return res if isinstance(res, dict) else None

    def _propose_tool_action(self, route, name, args, win):
        kind = "plugin_tool" if route.scope == PLUGIN else "ui_tool"
        payload = {"kind": kind, "args": {"name": name, "args": args}}
        desc_fn = getattr(self.api, "_tool_action_desc", None)
        if callable(desc_fn):
            payload["desc"] = desc_fn(kind, payload["args"])
        rec = self.api.action_propose(payload, win=win)
        if not rec.get("ok"):
            return rec
        if rec.get("status") and rec.get("status") != "pending":
            return rec
        aid = str(rec.get("action_id") or rec.get("token") or "")
        waited = self._wait_confirmation(aid, rec.get("desc") or payload.get("desc") or name)
        if waited is not None:
            return waited
        return {
            "ok": False,
            "need_approve": True,
            "token": aid,
            "action_id": aid,
            "summary": rec.get("summary") or (payload.get("desc") or name) + "，等主人点头",
        }

    def execute_plugin(self, name, args=None):
        host = self._host()
        if host is None:
            return {"ok": False, "summary": "插件宿主没起来"}
        return host.call_tool(str(name or ""), args if isinstance(args, dict) else {})

    def execute_ui(self, name, args=None, win=None):
        name = str(name or "").strip()
        args = args if isinstance(args, dict) else {}
        win = win or getattr(self.api, "_window", None)
        if win is None:
            return {"ok": False, "summary": "页面还没就绪"}
        payload = json.dumps({"name": name, "args": args}, ensure_ascii=False)
        js = "window.__toolExec ? window.__toolExec(%s) : null" % json.dumps(payload)
        box = {}

        def work():
            try:
                box["v"] = win.evaluate_js(js)
            except Exception as ex:  # noqa: BLE001
                box["e"] = ex

        thread = threading.Thread(target=work, daemon=True)
        thread.start()
        thread.join(self.timeout)
        if thread.is_alive():
            return {"ok": False, "summary": "工具「%s」超时没返回" % name}
        if "e" in box:
            log = getattr(self.api, "_dbg", None)
            if callable(log):
                log("[agent] tool %s error %r" % (name, box["e"]))
            return {"ok": False, "summary": "工具执行出错：%s" % str(box["e"])[:100]}
        value = box.get("v")
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except Exception:
                return {"ok": False, "summary": str(value)[:160]}
        if isinstance(value, dict):
            return value
        if value is None:
            return {"ok": False, "summary": "页面没有 __toolExec（版本太旧）"}
        return {"ok": bool(value), "summary": str(value)[:160]}
