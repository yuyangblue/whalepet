# -*- coding: utf-8 -*-
"""v175 DPI 回归：420 宽聊天窗在 5 档缩放下的横向溢出检查。"""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import websocket

PKG = Path(sys.argv[1])


def main():
    root = Path(os.environ["TEMP"]) / ("whale_v175_dpi_%d" % int(time.time()))
    (root / "appdata" / "WhalePet").mkdir(parents=True)
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    env = dict(os.environ)
    env.update({
        "APPDATA": str(root / "appdata"),
        "WHALEPET_WV2_PROFILE": str(root / "profile"),
        "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS": "--remote-debugging-port=%d" % port,
        "WHALEPET_NO_CT": "1", "WHALEPET_NO_TRAY": "1", "WHALEPET_OFFSCREEN": "1",
    })
    p = subprocess.Popen([str(PKG / "鲸鱼娘.exe")], env=env, cwd=str(PKG))
    try:
        def pages():
            try:
                return [t for t in json.loads(urllib.request.urlopen(
                    "http://127.0.0.1:%d/json" % port, timeout=2).read())
                    if t.get("type") == "page"]
            except Exception:
                return []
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
            r = cmd("Runtime.evaluate", {"expression": js, "returnByValue": True,
                                         "awaitPromise": True})
            return (r.get("result", {}) or {}).get("value")

        for _ in range(80):
            if ev("!!window.pywebview && !!window.pywebview.api"):
                break
            time.sleep(0.2)
        time.sleep(3)
        ev("window.pywebview.api.open_chat();1")
        time.sleep(2.5)
        chat = [t for t in pages() if "mode=chat" in (t.get("url") or "")]
        assert chat, "no chat page"
        w.close()
        w = websocket.create_connection(chat[0]["webSocketDebuggerUrl"], timeout=30)
        seq = [0]

        def cmd2(method, params=None):
            seq[0] += 1
            w.send(json.dumps({"id": seq[0], "method": method, "params": params or {}}))
            while True:
                msg = json.loads(w.recv())
                if msg.get("id") == seq[0]:
                    return msg.get("result", {})

        def ev2(js):
            r = cmd2("Runtime.evaluate", {"expression": js, "returnByValue": True,
                                          "awaitPromise": True})
            return (r.get("result", {}) or {}).get("value")

        for _ in range(120):
            if ev2("!!window.__cw"):
                break
            time.sleep(0.2)
        time.sleep(1.0)
        cmd = cmd2
        ev = ev2
        results = []
        for dpr in (1, 1.25, 1.5, 1.75, 2):
            cmd("Emulation.setDeviceMetricsOverride",
                {"width": 420, "height": 520, "deviceScaleFactor": dpr, "mobile": False})
            time.sleep(0.15)
            r = ev("JSON.stringify({dpr:window.devicePixelRatio,"
                   "scroll:document.documentElement.scrollWidth,"
                   "client:document.documentElement.clientWidth,"
                   "overflow:document.documentElement.scrollWidth>document.documentElement.clientWidth,"
                   "log:!!document.querySelector('#chatLog'),nav:!!document.querySelector('#cwNav')})")
            r = json.loads(r)
            results.append(r)
            print("dpr", dpr, r)
            assert not r["overflow"], r
            assert r["log"] and r["nav"], r
        print("PASS dpi", [r["dpr"] for r in results])
        ev("window.pywebview.api.quit();1")
        for _ in range(60):
            if p.poll() is not None:
                break
            time.sleep(0.2)
        print("exit", p.poll())
        assert p.poll() is not None
    finally:
        try:
            p.terminate()
        except Exception:
            pass


if __name__ == "__main__":
    main()
