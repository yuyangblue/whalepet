# -*- coding: utf-8 -*-
"""v210 Agent 接线离线自检（隔离 APPDATA，不弹窗、不启动 webview）。

覆盖：
- 7 个新工具在 schema / BACKEND_TOOLS / 路由表里都落到 backend；
- plugin_list 在无宿主与假宿主下的返回（且不泄露插件 cfg/token）；
- autoApprove 时 shell 直接执行并回传输出；
- 需确认命令：action_apply 批准后执行，wait_for 把结果回给等待方；
- 取消路径不执行；_host_confirm_or_run 端到端；
- proc_start/list/log/stop。
"""
from __future__ import annotations

import os
import pathlib
import sys
import tempfile
import threading
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

_tmp = tempfile.mkdtemp(prefix="whale_v210_agent_")
os.environ["APPDATA"] = _tmp
os.environ["LOCALAPPDATA"] = _tmp

import main as M  # noqa: E402

SEVEN = ["plugin_list", "plugin_set", "shell_run", "proc_start",
         "proc_list", "proc_log", "proc_stop"]


class FakeHost:
    def __init__(self):
        self.meta = {"qq": {"name": "QQ 只读巡检"}}
        self.enabled = {}

    def status(self):
        on = bool(self.enabled.get("qq"))
        return {"ok": True, "loadedCount": 1 if on else 0, "items": [{
            "id": "qq", "name": "QQ 只读巡检", "desc": "d", "version": "1.3",
            "kind": "im", "on": on, "loaded": on, "valid": True, "error": "",
            "tools": ["px_qq_status", "px_qq_qzone"] if on else [],
            "ports": [8720] if on else [],
            "config": [{"key": "token"}], "cfg": {"token": "SECRET-SHOULD-NOT-LEAK"},
        }]}

    def set_enabled(self, pid, on):
        self.enabled[pid] = bool(on)
        return self.status()


def wait_status(api, aid, target, timeout=15):
    end = time.time() + timeout
    while time.time() < end:
        rec = api._actions.record(aid) or {}
        if rec.get("status") == target or rec.get("status") in ("done", "failed", "cancelled", "expired"):
            return rec
        time.sleep(0.1)
    raise AssertionError("等待动作 %s -> %s 超时" % (aid, target))


def main():
    api = M.Api()

    # 1. schema / 路由
    schema_names = {(t.get("function") or {}).get("name") for t in M.AGENT_TOOLS}
    for n in SEVEN:
        assert n in schema_names, "AGENT_TOOLS 缺 %s" % n
        assert n in M.Api.BACKEND_TOOLS, "BACKEND_TOOLS 缺 %s" % n
        route = api._tool_router.resolve(n)
        assert route.scope == "backend", "%s scope=%s" % (n, route.scope)
    print("[1] 7 个工具均在 schema/BACKEND/路由 -> backend")

    # 2. 审批集合与描述
    for k in ("shell_exec", "proc_start", "plugin_admin"):
        assert k in M.Api.HOST_CONFIRM
        assert api._host_action_desc(k, {"command": "echo x", "pid": "qq", "on": True})
    rec2 = api.action_propose({"kind": "shell_exec", "args": {"command": "echo x"}})
    assert rec2.get("ok")
    api.action_cancel(rec2["action_id"])  # 不留 pending，避免后面按类型轮询时误批准
    print("[2] HOST_CONFIRM 白名单/描述/propose 正常")

    # 3. plugin_list：无宿主
    M.PLUGIN_HOST = None
    r = api._tool_backend("plugin_list", {})
    assert r["ok"] is False, r
    print("[3] 无插件宿主时优雅返回：%s" % r.get("summary"))

    # 4. 假宿主：清单裁剪，不泄露 cfg/token
    host = FakeHost()
    M.PLUGIN_HOST = host
    r = api._tool_backend("plugin_list", {})
    assert r["ok"] and any(i["id"] == "qq" for i in r["items"]), r
    blob = repr(r)
    assert "SECRET-SHOULD-NOT-LEAK" not in blob and "cfg" not in blob, "插件配置/token 泄露给模型"
    print("[4] plugin_list 正常且已剥离 config/cfg/token：%s" % r["summary"])

    # 5. autoApprove 直接执行
    M.files_cfg = lambda: {"autoApprove": True, "roots": []}
    r = api._tool_backend("shell_run", {"command": "Write-Output auto-ok", "timeout": 20})
    assert r["ok"] and "auto-ok" in (r.get("output") or ""), r
    print("[5] autoApprove shell 同步回传：%s" % r["summary"])

    # 6. 批准回路：action_apply 执行，wait_for 拿到输出
    M.files_cfg = lambda: {"autoApprove": False, "roots": []}
    rec = api.action_propose({"kind": "shell_exec",
                             "args": {"command": "Write-Output approved-ok", "timeout": 20},
                             "desc": "t"})
    aid = rec["action_id"]

    def _approve():
        time.sleep(0.4)
        api.action_apply(aid, True)

    threading.Thread(target=_approve, daemon=True).start()
    final = api._actions.wait_for(aid, 15)
    assert final and final["status"] == "done", final
    assert "approved-ok" in (final["result"].get("output") or ""), final["result"]
    print("[6] 批准后命令执行并回存输出：%s" % final["result"].get("summary"))

    # 7. 取消回路：plugin_admin 不执行
    rec = api.action_propose({"kind": "plugin_admin", "args": {"pid": "qq", "on": True}, "desc": "t"})
    aid = rec["action_id"]

    def _cancel():
        time.sleep(0.3)
        api.action_apply(aid, False)

    threading.Thread(target=_cancel, daemon=True).start()
    final = api._actions.wait_for(aid, 10)
    assert final["status"] == "cancelled", final
    assert host.enabled.get("qq") is not True, "取消后不应启用插件"
    print("[7] 取消 plugin_admin，未改插件状态")

    # 8. _host_confirm_or_run 端到端：Agent 线程等待，主线程模拟点允许
    result_box = {}

    def _agent_call():
        result_box["r"] = api._host_confirm_or_run(
            "shell_exec", {"command": "Write-Output gate-e2e", "timeout": 20},
            None, {"autoApprove": False}, wait_timeout=15)

    t = threading.Thread(target=_agent_call, daemon=True)
    t.start()
    aid = None
    end = time.time() + 5
    while time.time() < end and aid is None:
        for p in api._actions.pending():
            if p.get("kind") == "shell_exec":
                aid = p["action_id"]
                break
        time.sleep(0.1)
    assert aid, "没等到待确认 shell_exec"
    api.action_apply(aid, True)
    t.join(20)
    r = result_box.get("r") or {}
    assert r.get("ok") and "gate-e2e" in (r.get("output") or ""), r
    print("[8] 确认门端到端把输出回给 Agent：%s" % r.get("summary"))

    # 9. 进程中心：后台启动/列表/日志/停止（autoApprove）
    M.files_cfg = lambda: {"autoApprove": True, "roots": []}
    r = api._tool_backend("proc_start", {"command": "Start-Sleep -Seconds 30"})
    assert r["ok"] and r.get("task_id"), r
    tid = r["task_id"]
    time.sleep(0.5)
    lst = api._tool_backend("proc_list", {})
    assert any(i["id"] == tid and i["status"] == "running" for i in lst["items"]), lst
    lg = api._tool_backend("proc_log", {"task_id": tid})
    assert lg["ok"], lg
    st = api._tool_backend("proc_stop", {"task_id": tid})
    assert st["ok"], st
    print("[9] proc_start/list/log/stop 闭环：%s" % st["summary"])

    print("V210_AGENT_CHECK_OK")


if __name__ == "__main__":
    main()
