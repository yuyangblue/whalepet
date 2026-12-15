# -*- coding: utf-8 -*-
"""v175 错题小测/本周总结验收：题干不带答案，答案单独取用，按科目出 Markdown。"""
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
    root = Path(tempfile.mkdtemp(prefix="whale_v175_quiz_"))
    app = root / "appdata" / "WhalePet"
    app.mkdir(parents=True)
    today = time.strftime("%Y-%m-%d")
    data = {
        "mistakes": [
            {"id": "mk1", "subject": "离散数学", "text": "同余关系方向搞反", "why": "R∘S 先走 R 再走 S", "stage": 0, "next": "2026-12-12", "hits": 1},
            {"id": "mk2", "subject": "离散数学", "text": "图邻接表漏边", "why": "无向边要写两次", "stage": 1, "next": "2026-12-14", "hits": 0},
            {"id": "mk3", "subject": "线代", "text": "特征值算错", "why": "行列式展开符号", "stage": 0, "next": "2026-12-20", "hits": 2},
        ],
    }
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
        assert ps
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
        route = json.loads(ev("window.pywebview.api.tool_route('mistake_check').then(JSON.stringify)"))
        print("route", route)
        assert route.get("scope") == "learn_ui" and route.get("approval") == "none", route
        quiz = json.loads(ev("JSON.stringify(window.__toolExec({name:'mistake_quiz',args:{subject:'离散数学',count:2}}))"))
        print("quiz", quiz)
        assert quiz.get("ok") and len(quiz.get("data", {}).get("items", [])) == 2
        assert all("why" not in x for x in quiz["data"]["items"]), quiz
        assert "R∘S" not in quiz.get("summary", "")
        item = quiz["data"]["items"][0]
        check = json.loads(ev("JSON.stringify(window.__toolExec({name:'mistake_check',args:{id:%s}}))" % json.dumps(item["id"])))
        print("check", check)
        assert check.get("ok") and check.get("data", {}).get("why")
        week = json.loads(ev("JSON.stringify(window.__toolExec({name:'mistake_week',args:{}}))"))
        print("week", week)
        assert week.get("ok"), week
        assert "离散数学" in week.get("data", {}).get("markdown", "")
        assert "同余关系方向搞反" in week["data"]["markdown"]
        assert "特征值算错" not in week["data"]["markdown"], "下周错题不应进本周单页"
        ev("window.pywebview.api.quit();1")
        for _ in range(60):
            if p.poll() is not None:
                break
            time.sleep(0.2)
        assert p.poll() is not None
        print("PASS v175 quiz stem-only + check why + week markdown")
    finally:
        p.terminate()
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    main()
