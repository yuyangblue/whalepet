# -*- coding: utf-8 -*-
"""统一 Agent 工具入口的离线冒烟检查。

用法（在项目根目录或任意目录）：
    python tools/check_agent_tools.py

脚本在临时 APPDATA 里创建一个 Api，不启动窗口，只检查：
- 后端、插件、学习确认卡、学习 UI、页面 UI 五类路由；
- 文件写入仍带 owner 审批标记，并实际走 ActionCenter 预览/确认后才落盘；
- `_run_tool` 对页面工具和后端工具都能返回统一的 dict；
- `tool_catalog` 能列出声明工具。

需要真实插件、真实模型或原生窗口的行为仍由 eval 里的回归脚本覆盖。
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class FakeWindow:
    def __init__(self, value):
        self.value = value
        self.calls = []

    def evaluate_js(self, js):
        self.calls.append(js)
        return self.value


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="whale_tool_check_") as tmp:
        os.environ["APPDATA"] = tmp
        import main as app_main

        api = app_main.Api()
        expected = {
            "file_read": ("backend", "none"),
            "file_write": ("backend", "owner"),
            "todo_update": ("learn_confirm", "confirm"),
            "plan_draft": ("ui", "none"),
        }
        for name, (scope, approval) in expected.items():
            route = api.tool_route(name)
            assert route.get("ok"), (name, route)
            assert route.get("scope") == scope, (name, route)
            assert route.get("approval") == approval, (name, route)
        assert api.tool_route("schedule_add").get("approval") == "confirm"
        assert api.tool_route("schedule_list").get("approval") == "none"

        win = FakeWindow({"ok": True, "summary": "ui-ok"})
        api._window = win
        ui = api._run_tool("todo_list", {}, win)
        assert ui.get("ok") and ui.get("summary") == "ui-ok", ui
        assert win.calls, "UI tool did not reach __toolExec"
        before_ui = len(win.calls)

        # v195：schedule_add 已搬到 Python 分域事务（domain_service._op_schedule_add），
        # 确认后直接写 domain.db，不再回调网页 __toolExec；同一动作重复确认必须幂等。
        def sched_count():
            rows = api._domain_store.read_domain("schedules", []) or []
            return len(rows)

        before_sched = sched_count()
        pending_ui = api._run_tool("schedule_add", {"title": "测试", "kind": "daily", "time": "21:00"}, win)
        assert pending_ui.get("need_approve") and pending_ui.get("action_id"), pending_ui
        assert any("approve" in js for js in win.calls[before_ui:]), "approval card not emitted"
        assert sched_count() == before_sched, "schedule wrote before approval"
        assert not any("__toolExec" in js and "schedule_add" in js for js in win.calls[before_ui:]), \
            "UI write ran before approval"
        applied_ui = api.action_apply(pending_ui["action_id"], True)
        assert applied_ui.get("ok"), applied_ui
        assert sched_count() == before_sched + 1, (before_sched, sched_count())
        replay_ui = api.action_apply(pending_ui["action_id"], True)
        assert replay_ui.get("ok"), replay_ui
        assert sched_count() == before_sched + 1, "duplicate apply inserted another schedule"
        assert not any("__toolExec" in js and "schedule_add" in js for js in win.calls), \
            "schedule_add should be handled by Python domain service, not legacy JS executor"
        backend = api._run_tool("file_read", {"path": str(Path(tmp) / "not-allowed.txt")})
        assert isinstance(backend, dict) and not backend.get("ok"), backend

        # 文件写入也必须先出 ActionCenter 动作卡；确认后才落盘。
        write_root = Path(tmp) / "write-root"
        write_root.mkdir()
        app_main.save_files_cfg({"roots": [str(write_root)], "autoApprove": False})
        target = write_root / "check.txt"
        pending = api._run_tool("file_write", {"path": str(target), "text": "ok"}, win)
        assert pending.get("need_approve") and pending.get("action_id"), pending
        assert not target.exists(), "file write happened before approval"
        applied = api.action_apply(pending["action_id"], True)
        assert applied.get("ok") and target.read_text(encoding="utf-8") == "ok", applied

        cat = api.tool_catalog()
        assert cat.get("ok"), cat
        scopes = {x["scope"] for x in cat["items"]}
        assert {"backend", "learn_confirm", "learn_ui", "ui"} <= scopes, scopes
        print("PASS: 统一工具路由和 _run_tool 冒烟检查通过；声明工具 %d 个" % len(cat["items"]))
        return 0


if __name__ == "__main__":
    sys.exit(main())
