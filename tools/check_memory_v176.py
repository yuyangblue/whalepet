# -*- coding: utf-8 -*-
"""v176 记忆统一验收：单一写入源、删除墓碑、旧文件不回生、重新添加可恢复。"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import websocket

PKG = Path(sys.argv[1])


def main():
    root = Path(tempfile.mkdtemp(prefix="whale_v176_mem_"))
    app = root / "appdata" / "WhalePet"
    app.mkdir(parents=True)
    data = {"mem": {"core": {}, "items": [
        {"id": "m1", "text": "喜欢 25 分钟一轮", "source": "chat", "weight": 3, "createdAt": "2026-12-01T00:00:00Z"},
        {"id": "m2", "text": "周三下午有组会", "source": "file", "weight": 3, "createdAt": "2026-12-01T00:00:00Z"}]},
        "memFile": "# 鲸鱼娘的记事本\n\n## 记住的事\n\n- 喜欢 25 分钟一轮\n- 周三下午有组会\n"}
    (app / "data.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    port = 0
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    env = dict(os.environ)
    env.update({
        "APPDATA": str(root / "appdata"),
        "WHALEPET_WV2_PROFILE": str(root / "profile"),
        "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS": "--remote-debugging-port=%d" % port,
        "WHALEPET_NO_CT": "1", "WHALEPET_NO_TRAY": "1", "WHALEPET_OFFSCREEN": "1",
    })

    def pages():
        try:
            return [t for t in json.loads(urllib.request.urlopen(
                "http://127.0.0.1:%d/json" % port, timeout=2).read())
                if t.get("type") == "page"]
        except Exception:
            return []

    def start():
        p = subprocess.Popen([str(PKG / "鲸鱼娘.exe")], env=env, cwd=str(PKG))
        for _ in range(200):
            ps = pages()
            if ps:
                break
            time.sleep(0.2)
        assert ps, "no page"
        w = websocket.create_connection(ps[0]["webSocketDebuggerUrl"], timeout=30)
        seq = [0]

        def cmd(method, params=None):
            seq[0] += 1
            w.send(json.dumps({"id": seq[0], "method": method, "params": params or {}}))
            while True:
                msg = json.loads(w.recv())
                if msg.get("id") == seq[0]:
                    return msg.get("result", {})

        def ev(js):
            x = cmd("Runtime.evaluate", {"expression": js, "returnByValue": True,
                                        "awaitPromise": True})
            return (x.get("result", {}) or {}).get("value")
        for _ in range(80):
            if ev("!!window.pywebview && !!window.pywebview.api"):
                break
            time.sleep(0.2)
        time.sleep(3)
        return p, w, ev

    p, w, ev = start()
    try:
        route = json.loads(ev("window.pywebview.api.tool_route('memory_delete').then(JSON.stringify)"))
        print("route", route)
        assert route.get("scope") == "learn_ui" and route.get("approval") == "confirm", route
        state = json.loads(ev("JSON.stringify(window.__mindState())"))
        print("boot", state["memLines"])
        assert "喜欢 25 分钟一轮" in state["memLines"] and "周三下午有组会" in state["memLines"]
        add = json.loads(ev("JSON.stringify(window.__toolExec({name:'memory_add',args:{text:'晚上十点后不想被提醒'}}))"))
        print("add", add)
        assert add.get("ok")
        state = json.loads(ev("JSON.stringify(window.__mindState())"))
        assert "晚上十点后不想被提醒" in state["memLines"]
        delete = json.loads(ev("JSON.stringify(window.__toolExec({name:'memory_delete',args:{keyword:'周三下午'}}))"))
        print("delete", delete)
        assert delete.get("ok")
        state = json.loads(ev("JSON.stringify(window.__mindState())"))
        print("after delete", state["memLines"], state.get("memItems"))
        assert "周三下午有组会" not in state["memLines"]
        time.sleep(1.2)
        b = (app / "memory.md").read_bytes()
        print("file bytes", len(b), b[:180])
        print("file after delete", repr(b.decode("utf-8", "replace")))
        assert "周三下午有组会" not in (app / "memory.md").read_text(encoding="utf-8")
        saved = []
        for _ in range(60):
            saved = json.loads((app / "data.json").read_text(encoding="utf-8")).get("mem", {}).get("items") or []
            if any(x.get("id") == "m2" and x.get("deleted") for x in saved):
                break
            time.sleep(0.25)
        print("saved mem items", saved)
        assert any(x.get("id") == "m2" and x.get("deleted") for x in saved), saved
        # 模拟旧窗口/旧文件把已删除条目写回来
        (app / "memory.md").write_text("# 鲸鱼娘的记事本\n\n## 记住的事\n\n- 喜欢 25 分钟一轮\n- 周三下午有组会\n- 晚上十点后不想被提醒\n", encoding="utf-8")
        ev("window.pywebview.api.quit();1")
        for _ in range(60):
            if p.poll() is not None:
                break
            time.sleep(0.2)
        assert p.poll() is not None
        p2, w2, ev2 = start()
        try:
            state = json.loads(ev2("JSON.stringify(window.__mindState())"))
            print("restart", state["memLines"], (app / "memory.md").read_text(encoding="utf-8"))
            assert "周三下午有组会" not in state["memLines"]
            assert "周三下午有组会" not in (app / "memory.md").read_text(encoding="utf-8")
            # 明确重新添加同一条，允许复活
            again = json.loads(ev2("JSON.stringify(window.__toolExec({name:'memory_add',args:{text:'周三下午有组会'}}))"))
            print("revive", again)
            assert again.get("ok")
            state = json.loads(ev2("JSON.stringify(window.__mindState())"))
            assert "周三下午有组会" in state["memLines"]
            ev2("window.pywebview.api.quit();1")
            for _ in range(60):
                if p2.poll() is not None:
                    break
                time.sleep(0.2)
            assert p2.poll() is not None
        finally:
            p2.terminate()
        print("PASS v176 memory single-source + tombstone + revive")
    finally:
        p.terminate()
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    main()
