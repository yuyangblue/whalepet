# -*- coding: utf-8 -*-
"""v175 包内验收：旧 v174 domain.db 启动补齐字段表，并验证 domain_query。"""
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
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from domain_store import DomainStore, TYPED

PKG = Path(sys.argv[1])
SRC = Path(os.environ["APPDATA"]) / "WhalePet" / "data.json"


def main():
    root = Path(tempfile.mkdtemp(prefix="whale_v175_pkg_"))
    appdata = root / "appdata" / "WhalePet"
    appdata.mkdir(parents=True)
    data = json.loads(SRC.read_text("utf-8-sig"))
    (appdata / "data.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    old = DomainStore(appdata / "domain.db", data_path=appdata / "data.json")
    r = old.migrate(data, backup_dir=root / "old_backup")
    assert r["ok"], r
    with old._conn() as conn:
        for table, _cols in TYPED.values():
            conn.execute("DROP TABLE IF EXISTS " + table)
    old.close()
    print("old_db_ready", len(data.get("todos") or []))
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
        status = json.loads(ev("window.pywebview.api.domain_status().then(JSON.stringify)"))
        print("status", status["ok"], len(status.get("domains") or []))
        assert status["ok"] and len(status["domains"]) == 14
        for d in status["domains"]:
            assert d.get("ok"), d
            if d.get("typed_count") is not None:
                assert d.get("typed_count") == d.get("record_count"), d
        assert sum(1 for d in status["domains"] if d.get("typed_count") is not None) == 12
        q1 = json.loads(ev("window.pywebview.api.domain_query('todos',{done:0},50).then(JSON.stringify)"))
        q2 = json.loads(ev("window.pywebview.api.domain_query('courses',{day:1},50).then(JSON.stringify)"))
        q3 = json.loads(ev("window.pywebview.api.domain_query('memory',{source:'chat'},50).then(JSON.stringify)"))
        bad = json.loads(ev("window.pywebview.api.domain_query('todos',{not_a_column:1},50).then(JSON.stringify)"))
        print("queries", q1.get("n"), q2.get("n"), q3.get("n"), bad)
        assert q1.get("ok") and q1.get("n") >= 1
        assert q2.get("ok") and q2.get("n") >= 1
        assert q3.get("ok") and q3.get("n") == 2
        assert not bad.get("ok")
        # 再次启动只核对，不重复导入
        ev("window.pywebview.api.quit();1")
        for _ in range(60):
            if p.poll() is not None:
                break
            time.sleep(0.2)
        assert p.poll() is not None
        p2 = subprocess.Popen([str(PKG / "鲸鱼娘.exe")], env=env, cwd=str(PKG))
        try:
            for _ in range(200):
                ps = pages()
                if ps:
                    break
                time.sleep(0.2)
            assert ps
            w2 = websocket.create_connection(ps[0]["webSocketDebuggerUrl"], timeout=30)
            seq2 = [0]

            def cmd2(method, params=None):
                seq2[0] += 1
                w2.send(json.dumps({"id": seq2[0], "method": method, "params": params or {}}))
                while True:
                    msg = json.loads(w2.recv())
                    if msg.get("id") == seq2[0]:
                        return msg.get("result", {})

            def ev2(js):
                x = cmd2("Runtime.evaluate", {"expression": js, "returnByValue": True,
                                            "awaitPromise": True})
                return (x.get("result", {}) or {}).get("value")
            for _ in range(80):
                if ev2("!!window.pywebview && !!window.pywebview.api"):
                    break
                time.sleep(0.2)
            time.sleep(2.5)
            st2 = json.loads(ev2("window.pywebview.api.domain_status().then(JSON.stringify)"))
            print("restart", st2["ok"], len(st2.get("domains") or []))
            assert st2["ok"]
            assert all(d.get("typed_count") in (None, d.get("record_count")) for d in st2["domains"])
            ev2("window.pywebview.api.quit();1")
            for _ in range(60):
                if p2.poll() is not None:
                    break
                time.sleep(0.2)
            assert p2.poll() is not None
        finally:
            p2.terminate()
        print("PASS v175 package typed+query+restart")
    finally:
        p.terminate()
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    main()
