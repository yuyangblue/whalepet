# -*- coding: utf-8 -*-
"""v175 流式回归：用本机 SSE 假网关验证分块、收尾和错误通道。

不是调用真实模型，只验证 Python 的流式读取/转发/收尾链路；
真实模型仍需用户自己的 key 在桌面验收。
"""
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import websocket

PKG = Path(sys.argv[1])


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(n)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        try:
            for part in ("流", "式", "回", "包"):
                body = json.dumps({"choices": [{"delta": {"content": part}}]},
                                  ensure_ascii=False)
                self.wfile.write(("data: " + body + "\n\n").encode("utf-8"))
                self.wfile.flush()
                time.sleep(0.18)
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()
        except Exception:
            pass

    def log_message(self, *args):
        return


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    root = Path(os.environ["TEMP"]) / ("whale_v175_stream_%d" % int(time.time()))
    (root / "appdata" / "WhalePet").mkdir(parents=True)
    s = socket.socket(); s.bind(("127.0.0.1", 0)); dbg = s.getsockname()[1]; s.close()
    env = dict(os.environ)
    env.update({
        "APPDATA": str(root / "appdata"),
        "WHALEPET_WV2_PROFILE": str(root / "profile"),
        "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS": "--remote-debugging-port=%d" % dbg,
        "WHALEPET_NO_CT": "1", "WHALEPET_NO_TRAY": "1", "WHALEPET_OFFSCREEN": "1",
    })
    p = subprocess.Popen([str(PKG / "鲸鱼娘.exe")], env=env, cwd=str(PKG))
    try:
        def pages():
            try:
                return [t for t in json.loads(urllib.request.urlopen(
                    "http://127.0.0.1:%d/json" % dbg, timeout=2).read())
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
        ev("window.__t={chunks:[],done:null,err:null};"
           "window.__chatChunk=function(t){window.__t.chunks.push(t)};"
           "window.__chatDone=function(t,th,s){window.__t.done=t};"
           "window.__chatErr=function(e){window.__t.err=e};1")
        call = ("window.pywebview.api.chat_stream([{role:'user',content:'hello'}],"
                "{base:%s,key:'test',model:'mock',think:false})" % json.dumps("http://127.0.0.1:%d" % port))
        print("start", ev(call))
        for _ in range(80):
            got = ev("JSON.stringify(window.__t)")
            if got and (json.loads(got).get("done") or json.loads(got).get("err")):
                break
            time.sleep(0.1)
        got = json.loads(ev("JSON.stringify(window.__t)") or "{}")
        print("stream", got)
        assert not got.get("err"), got
        assert got.get("done") == "流式回包", got
        assert "".join(got.get("chunks") or []) == "流式回包", got
        print("PASS stream")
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
        server.shutdown()


if __name__ == "__main__":
    main()
