# -*- coding: utf-8 -*-
"""v210 打包产物真机级冒烟（CDP，隔离 APPDATA）。

验证：
  1. 打包 exe 能启动、pywebview api 与前端就绪（证明 proc_manager 进 PYZ、Api 初始化成功）；
  2. 六个页签仍在（app.js?b=291 未白屏）；
  3. 新增 js_api proc_list / proc_log / proc_stop 可调用且返回约定结构；
  4. version.json 标记 v210。
不读不写用户真实 APPDATA，结束按 PID 树杀进程并清理临时目录。
"""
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

try:
    import websocket
except ImportError:
    print("SKIP: 需要 websocket-client")
    sys.exit(2)

PKG = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "dist_accept_v210" / "鲸鱼娘"
EXE = PKG / "鲸鱼娘.exe"
fail = []


def check(name, cond, detail=""):
    print(("PASS" if cond else "FAIL"), name, detail)
    if not cond:
        fail.append(name)


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def wait_pages(port, deadline=60):
    end = time.time() + deadline
    while time.time() < end:
        try:
            ts = json.loads(urllib.request.urlopen(
                f"http://127.0.0.1:{port}/json", timeout=2).read())
            ps = [t for t in ts if t.get("type") == "page" and t.get("webSocketDebuggerUrl")]
            if ps:
                return ps
        except Exception:
            pass
        time.sleep(0.3)
    return []


def main():
    check("exe 存在", EXE.exists(), str(EXE))
    vj = PKG / "version.json"
    if vj.exists():
        try:
            meta = json.loads(vj.read_text(encoding="utf-8"))
            check("version.json=v210", meta.get("version") == "v210", meta.get("version"))
        except Exception as e:  # noqa: BLE001
            check("version.json 可解析", False, str(e))
    else:
        check("version.json 存在", False)
    if not EXE.exists():
        return 1

    root = Path(tempfile.mkdtemp(prefix="whale_v210_accept_"))
    port = free_port()
    env = dict(os.environ)
    env.update({
        "APPDATA": str(root / "roaming"),
        "LOCALAPPDATA": str(root / "local"),
        "WHALEPET_WV2_PROFILE": str(root / "wv2"),
        "WHALEPET_MUTEX": "Global\\WhalePet_Single_v210accept",
        "WHALEPET_OFFSCREEN": "1",
        "WHALEPET_NO_TRAY": "1",
        "WHALEPET_NO_CT": "1",
        "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS": f"--remote-debugging-port={port}",
    })
    (root / "roaming").mkdir(parents=True)
    (root / "local").mkdir(parents=True)

    p = subprocess.Popen([str(EXE)], cwd=str(PKG), env=env)
    w = None
    try:
        pages = wait_pages(port)
        check("CDP 调试页出现", bool(pages))
        if not pages:
            return 1
        w = websocket.create_connection(pages[0]["webSocketDebuggerUrl"], timeout=30)
        seq = [0]

        def cmd(method, params=None):
            seq[0] += 1
            w.send(json.dumps({"id": seq[0], "method": method, "params": params or {}}))
            while True:
                msg = json.loads(w.recv())
                if msg.get("id") == seq[0]:
                    return msg.get("result", {})

        def ev(js):
            x = cmd("Runtime.evaluate", {
                "expression": js, "returnByValue": True, "awaitPromise": True})
            if "exceptionDetails" in x:
                return {"__error__": json.dumps(x["exceptionDetails"], ensure_ascii=False)[:500]}
            return (x.get("result", {}) or {}).get("value")

        ready = False
        for _ in range(100):
            if ev("!!(window.pywebview && window.pywebview.api)"):
                ready = True
                break
            time.sleep(0.3)
        check("pywebview api 就绪（proc_manager 已随包初始化）", ready)
        time.sleep(2.0)

        raw = ev(r"""
        (async () => {
          const out = {};
          out.tabs = document.querySelectorAll('#tabs .tab').length;
          const api = window.pywebview.api;
          out.hasList = typeof api.proc_list === 'function';
          out.hasLog = typeof api.proc_log === 'function';
          out.hasStop = typeof api.proc_stop === 'function';
          try {
            const l = await api.proc_list();
            out.listOk = !!(l && l.ok);
            out.running = l ? l.running : null;
            out.itemsIsArr = Array.isArray(l && l.items);
            out.summary = l ? l.summary : null;
          } catch (e) { out.listErr = String(e); }
          try {
            const g = await api.proc_log('no-such-task');
            out.logMissingHandled = !!(g && g.ok === false && g.summary);
          } catch (e) { out.logErr = String(e); }
          try {
            const s = await api.proc_stop('no-such-task');
            out.stopMissingHandled = !!(s && s.ok === false && s.summary);
          } catch (e) { out.stopErr = String(e); }
          return JSON.stringify(out);
        })()
        """)
        check("冒烟脚本有返回", isinstance(raw, str), str(raw)[:300])
        if isinstance(raw, str):
            d = json.loads(raw)
            print(json.dumps(d, ensure_ascii=False, indent=2)[:1600])
            check("六个页签仍在（前端未白屏）", d.get("tabs") == 6, d.get("tabs"))
            check("proc_list/log/stop 三个 js_api 已暴露",
                  d.get("hasList") and d.get("hasLog") and d.get("hasStop"))
            check("proc_list 返回 ok+items 数组",
                  d.get("listOk") and d.get("itemsIsArr"), d.get("summary"))
            check("proc_log 未知任务被优雅兜底", d.get("logMissingHandled") is True, d.get("logErr"))
            check("proc_stop 未知任务被优雅兜底", d.get("stopMissingHandled") is True, d.get("stopErr"))

        try:
            ev("window.pywebview.api.quit();1")
        except Exception:
            pass
        for _ in range(50):
            if p.poll() is not None:
                break
            time.sleep(0.2)
    finally:
        if w is not None:
            try:
                w.close()
            except Exception:
                pass
        if p.poll() is None:
            subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
        shutil.rmtree(root, ignore_errors=True)

    print("\n%s" % ("V210_PKG_CHECK_OK" if not fail else "失败项：%s" % fail))
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
