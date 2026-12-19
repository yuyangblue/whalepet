# -*- coding: utf-8 -*-
"""v207 空态插画真机截图（源码 main.py + 隔离 APPDATA + CDP）。

产出 tools/shot_v207_todo.png（真实待办空态）与 shot_v207_arts.png（三变体）。
测后杀进程树并清理临时目录。仅用于本机视觉自检，不进安装包。
"""
import json, os, socket, subprocess, sys, tempfile, time, urllib.request, shutil
from pathlib import Path

try:
    import websocket
except ImportError:
    print("需要 websocket-client"); sys.exit(2)

PET = Path(__file__).resolve().parents[1]
PY = r"C:\Users\29469\.workbuddy\binaries\python\versions\3.13.12\python.exe"
OUT = PET / "tools"


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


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
    root = Path(tempfile.mkdtemp(prefix="whale_v207_shot_"))
    port = free_port()
    env = dict(os.environ)
    env.update({
        "APPDATA": str(root / "roaming"),
        "LOCALAPPDATA": str(root / "local"),
        "WHALEPET_WV2_PROFILE": str(root / "wv2"),
        "WHALEPET_MUTEX": "Global\\WhalePet_Single_v207shot",
        "WHALEPET_OFFSCREEN": "1",
        "WHALEPET_NO_TRAY": "1",
        "WHALEPET_NO_CT": "1",
        "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS": f"--remote-debugging-port={port}",
    })
    (root / "roaming").mkdir(parents=True)
    (root / "local").mkdir(parents=True)
    p = subprocess.Popen([PY, "main.py"], cwd=str(PET), env=env)
    w = None
    try:
        pages = wait_pages(port)
        if not pages:
            print("NO_PAGE"); return 1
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
            x = cmd("Runtime.evaluate", {"expression": js, "returnByValue": True, "awaitPromise": True})
            if "exceptionDetails" in x:
                return {"__error__": json.dumps(x["exceptionDetails"], ensure_ascii=False)[:600]}
            return (x.get("result", {}) or {}).get("value")

        ready = False
        for _ in range(100):
            if ev("!!(window.pywebview && window.pywebview.api && window.__wpEmptyArt)"):
                ready = True; break
            time.sleep(0.3)
        print("ready:", ready)
        if not ready:
            print(ev("document.body ? document.body.innerText.slice(0,300) : 'no body'"))
            return 1
        time.sleep(2.5)
        font_info = ev(r"""
        (async () => {
          try {
            await document.fonts.load('500 22px "WP LXGW Subset"', '2026年12月周三');
            await document.fonts.ready;
            return {
              check: document.fonts.check('500 22px "WP LXGW Subset"', '2026年12月周三'),
              faces: [...document.fonts].map(f => f.family + ':' + f.status),
              titleFont: getComputedStyle(document.querySelector('#calTitle')).fontFamily
            };
          } catch (e) { return { err: String(e) }; }
        })()
        """)
        print("font:", json.dumps(font_info, ensure_ascii=False))
        cmd("Emulation.setDefaultBackgroundColorOverride", {"color": {"r": 251, "g": 248, "b": 242, "a": 1}})

        def shot(name):
            r = cmd("Page.captureScreenshot", {"format": "png"})
            data = r.get("data")
            if not data:
                print("shot fail", name, r); return
            import base64
            fp = OUT / name
            fp.write_bytes(base64.b64decode(data))
            print("saved", fp, fp.stat().st_size)

        # 1) 真实待办空态（全新隔离数据 => 无待办）
        ev("document.querySelector('#tabs .tab[data-tab=todo]')?.click()")
        time.sleep(1.0)
        has = ev("!!document.querySelector('#todoList .wp-empty-art')")
        print("todo art in DOM:", has)
        shot("shot_v207_todo.png")

        # 2) 三变体陈列
        ev(r"""
        (() => {
          const old = document.getElementById('__shotgrid');
          if (old) old.remove();
          const wrap = document.createElement('div');
          wrap.id = '__shotgrid';
          wrap.style.cssText = 'position:fixed;inset:0;z-index:99999;background:#FBF8F2;'
            + 'display:flex;flex-direction:column;gap:18px;align-items:center;justify-content:center;padding:24px';
          const items = [['todo','暂无待办'],['course','还没有课表'],['ck','还没有打卡任务']];
          wrap.innerHTML = items.map(([k,t]) =>
            '<div style="display:flex;flex-direction:column;align-items:center;gap:8px;background:#fff;'
            + 'border:1px solid rgba(34,51,92,.09);border-radius:16px;padding:16px 26px;width:210px">'
            + window.__wpEmptyArt(k)
            + '<span style="font:12px/1.5 Microsoft YaHei UI;color:#64748F">' + t + '</span></div>'
          ).join('');
          document.body.appendChild(wrap);
        })();
        """)
        time.sleep(0.8)
        shot("shot_v207_arts.png")
        try:
            ev("window.pywebview.api.quit && window.pywebview.api.quit()")
        except Exception:
            pass
        time.sleep(1.0)
        return 0
    finally:
        try:
            if w: w.close()
        except Exception:
            pass
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"],
                       capture_output=True)
        time.sleep(0.5)
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
