# -*- coding: utf-8 -*-
"""v231 打包产物隔离 APPDATA 冒烟。

验证启动、前端、sprint 只读桥、DeepSeek 设置默认值与 DOM 节点；
不读取真实 %APPDATA%，结束后按进程树清理并报告 debug.log 中的 Traceback。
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

PKG = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "dist" / "鲸鱼娘"
EXE = PKG / "鲸鱼娘.exe"
fail = []


def check(name, cond, detail=""):
    print(("PASS" if cond else "FAIL"), name, detail)
    if not cond:
        fail.append(name)


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def wait_pages(port, deadline=60):
    end = time.time() + deadline
    while time.time() < end:
        try:
            pages = json.loads(urllib.request.urlopen(
                f"http://127.0.0.1:{port}/json", timeout=2).read())
            pages = [p for p in pages if p.get("type") == "page" and p.get("webSocketDebuggerUrl")]
            if pages:
                return pages
        except Exception:
            pass
        time.sleep(0.3)
    return []


def main():
    check("exe 存在", EXE.exists(), str(EXE))
    version = ""
    vj = PKG / "version.json"
    if vj.exists():
        try:
            version = json.loads(vj.read_text(encoding="utf-8")).get("version", "")
        except Exception as e:
            check("version.json 可解析", False, str(e))
    check("version.json=v231", version == "v231", version)
    if not EXE.exists():
        return 1

    root = Path(tempfile.mkdtemp(prefix="whale_v231_accept_"))
    port = free_port()
    env = dict(os.environ)
    env.update({
        "APPDATA": str(root / "roaming"),
        "LOCALAPPDATA": str(root / "local"),
        "WHALEPET_WV2_PROFILE": str(root / "wv2"),
        "WHALEPET_MUTEX": "Global\\WhalePet_Single_v231accept",
        "WHALEPET_OFFSCREEN": "1",
        "WHALEPET_NO_TRAY": "1",
        "WHALEPET_NO_CT": "1",
        "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS": f"--remote-debugging-port={port}",
    })
    (root / "roaming").mkdir(parents=True)
    (root / "local").mkdir(parents=True)
    p = subprocess.Popen([str(EXE)], cwd=str(PKG), env=env)
    ws = None
    raw = None
    try:
        pages = wait_pages(port)
        check("CDP 调试页出现", bool(pages))
        if not pages:
            return 1
        ws = websocket.create_connection(pages[0]["webSocketDebuggerUrl"], timeout=30)
        seq = 0

        def evaluate(js):
            nonlocal seq
            seq += 1
            ws.send(json.dumps({"id": seq, "method": "Runtime.evaluate", "params": {
                "expression": js, "returnByValue": True, "awaitPromise": True}}))
            while True:
                msg = json.loads(ws.recv())
                if msg.get("id") == seq:
                    result = msg.get("result", {})
                    if "exceptionDetails" in result:
                        return {"__error__": json.dumps(result["exceptionDetails"], ensure_ascii=False)[:800]}
                    return (result.get("result", {}) or {}).get("value")

        ready = False
        for _ in range(100):
            if evaluate("!!(window.pywebview && window.pywebview.api)"):
                ready = True
                break
            time.sleep(0.3)
        check("pywebview api 就绪", ready)
        time.sleep(2.5)
        raw = evaluate(r"""
        (async () => {
          const api = window.pywebview.api;
          const out = {
            tabs: document.querySelectorAll('#tabs .tab').length,
            sprintDom: !!document.querySelector('#tpSprints'),
            sprintEditDom: !!document.querySelector('#tpSprintEdit'),
            deepseekDom: !!document.querySelector('#setDeepSeekSearch'),
            hasSprintDetail: typeof api.sprint_detail === 'function',
            hasFilesGet: typeof api.files_get === 'function'
          };
          try {
            out.files = await api.files_get();
          } catch (e) { out.filesErr = String(e); }
          try {
            out.sprint = await api.sprint_detail();
          } catch (e) { out.sprintErr = String(e); }
          try {
            out.weekly = await api.study_weekly();
          } catch (e) { out.weeklyErr = String(e); }
          try {
            const trace = window.__toolTrace();
            out.traceLine = trace.line('sprint_check', '已打卡', true, 'sid=s1');
            out.traceBlock = trace.format([
              {name: 'day_log', args: 'study_min=45', ok: true, summary: '已记录'},
              {name: 'web_search', args: 'query=DeepSeek', ok: false, summary: '回退搜索'}
            ]);
          } catch (e) { out.traceErr = String(e); }
          return JSON.stringify(out);
        })()
        """)
        check("冒烟脚本有返回", isinstance(raw, str), str(raw)[:300])
        if isinstance(raw, str):
            d = json.loads(raw)
            print(json.dumps(d, ensure_ascii=False, indent=2)[:2400])
            check("六个页签仍在", d.get("tabs") == 6, d.get("tabs"))
            check("sprint 紧凑容器存在", d.get("sprintDom") and d.get("sprintEditDom"))
            check("DeepSeek 设置节点存在", d.get("deepseekDom"))
            check("sprint_detail/files_get 已暴露", d.get("hasSprintDetail") and d.get("hasFilesGet"))
            files_cfg = ((d.get("files") or {}).get("cfg") or {})
            check("DeepSeek 默认开启且配置可读取",
                  (d.get("files") or {}).get("ok") is True and files_cfg.get("deepseekSearch") is True,
                  files_cfg.get("deepseekSearch"))
            sprint = d.get("sprint") or {}
            check("空库 sprint_detail 优雅返回",
                  sprint.get("ok") is True and sprint.get("data") is None,
                  sprint.get("summary") or d.get("sprintErr"))
            weekly = d.get("weekly") or {}
            check("周报包含 sprint 分段数组",
                  weekly.get("ok") is True and isinstance(weekly.get("sprints"), list),
                  d.get("weeklyErr"))
            line = d.get("traceLine") or ""
            block = d.get("traceBlock") or ""
            check("工具痕迹带来源前缀和关键参数",
                  "[本地·工具]" in line and "sprint_check" in line and "sid=s1" in line,
                  line or d.get("traceErr"))
            check("最近工具摘要可注入 system",
                  "day_log(study_min=45)" in block and "web_search" in block and "失败" in block,
                  block or d.get("traceErr"))

        try:
            evaluate("window.pywebview.api.quit();1")
        except Exception:
            pass
        for _ in range(50):
            if p.poll() is not None:
                break
            time.sleep(0.2)
    finally:
        if ws is not None:
            try:
                ws.close()
            except Exception:
                pass
        if p.poll() is None:
            subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
        time.sleep(1.0)
        log = root / "roaming" / "WhalePet" / "debug.log"
        tracebacks = []
        if log.exists():
            text = log.read_text(encoding="utf-8", errors="replace")
            tracebacks = [line for line in text.splitlines() if "Traceback (most recent call last)" in line]
            print("debug.log:", log.stat().st_size, "bytes；Traceback 行数:", len(tracebacks))
            if tracebacks:
                tail = text[-4000:]
                print(tail)
        else:
            print("debug.log 未生成")
        shutil.rmtree(root, ignore_errors=True)

    print("\n%s" % ("V231_PKG_CHECK_OK" if not fail else "失败项：%s" % fail))
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
