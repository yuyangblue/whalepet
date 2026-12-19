# -*- coding: utf-8 -*-
"""v208 配色迁移前后：隔离启动源码，遍历主 tab 截图并采集关键计算色。

用法: python tools/shot_v208_tabs.py <prefix>
产出 tools/v208_<prefix>_<tab>.png 与 tools/v208_<prefix>_colors.json
测后杀进程树并清理临时 APPDATA。不进安装包。
"""
import base64, json, os, shutil, socket, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

try:
    import websocket
except ImportError:
    print("need websocket-client"); sys.exit(2)

PET = Path(__file__).resolve().parents[1]
PY = r"C:\Users\29469\.workbuddy\binaries\python\versions\3.13.12\python.exe"
OUT = PET / "tools"
PREFIX = sys.argv[1] if len(sys.argv) > 1 else "run"
TABS = sys.argv[2].split(",") if len(sys.argv) > 2 else ["cal", "todo", "ck", "focus", "more"]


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
    root = Path(tempfile.mkdtemp(prefix="whale_v208_shot_"))
    port = free_port()
    env = dict(os.environ)
    env.update({
        "APPDATA": str(root / "roaming"),
        "LOCALAPPDATA": str(root / "local"),
        "WHALEPET_WV2_PROFILE": str(root / "wv2"),
        "WHALEPET_MUTEX": "Global\\WhalePet_Single_v208shot",
        "WHALEPET_OFFSCREEN": "1",
        "WHALEPET_NO_TRAY": "1",
        "WHALEPET_NO_CT": "1",
        "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS": f"--remote-debugging-port={port}",
    })
    (root / "roaming").mkdir(parents=True); (root / "local").mkdir(parents=True)
    p = subprocess.Popen([PY, "main.py"], cwd=str(PET), env=env)
    w = None
    colors = {}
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
                return {"__error__": json.dumps(x["exceptionDetails"], ensure_ascii=False)[:500]}
            return (x.get("result", {}) or {}).get("value")

        ready = False
        for _ in range(100):
            if ev("!!(window.pywebview && window.pywebview.api && document.querySelector('#tabs'))"):
                ready = True; break
            time.sleep(0.3)
        print("ready:", ready)
        if not ready:
            print(ev("document.body ? document.body.innerText.slice(0,300) : 'no body'"))
            return 1
        time.sleep(3.0)
        cmd("Emulation.setDefaultBackgroundColorOverride",
            {"color": {"r": 251, "g": 248, "b": 242, "a": 1}})

        def shot(tab):
            r = cmd("Page.captureScreenshot", {"format": "png"})
            data = r.get("data")
            if not data:
                print("shot fail", tab); return
            fp = OUT / f"v208_{PREFIX}_{tab}.png"
            fp.write_bytes(base64.b64decode(data))
            print("saved", fp.name, fp.stat().st_size)

        probe = r"""
        (() => {
          const cs = getComputedStyle(document.documentElement);
          const vars = ['--blue','--blue-d','--ink','--ink2','--mute','--soft','--line','--pink','--coral',
                        '--c-primary','--c-primary-d','--c-ink','--c-mute','--c-accent','--c-danger'];
          const o = {};
          vars.forEach(v => o[v] = cs.getPropertyValue(v).trim());
          const pick = (sel, props) => {
            const el = document.querySelector(sel);
            if (!el) return null;
            const c = getComputedStyle(el);
            const r = el.getBoundingClientRect();
            const x = {};
            props.forEach(p => x[p] = c[p]);
            x.rect = [Math.round(r.width), Math.round(r.height)];
            return x;
          };
          o.tabOn = pick('#tabs .tab.on', ['color','backgroundColor']);
          o.calTitle = pick('#calTitle', ['color','fontFamily']);
          o.primaryBtn = pick('button.primary, .btn-primary, #calPrev', ['color','backgroundColor','borderColor']);
          return o;
        })()
        """

        for tab in TABS:
            ev(f"document.querySelector('#tabs .tab[data-tab={tab}]')?.click()")
            time.sleep(1.1)
            if tab == "cal":
                colors = ev(probe)
            shot(tab)

        (OUT / f"v208_{PREFIX}_colors.json").write_text(
            json.dumps(colors, ensure_ascii=False, indent=2), encoding="utf-8")
        print("colors:", json.dumps(colors, ensure_ascii=False))
        try:
            ev("window.pywebview.api.quit && window.pywebview.api.quit()")
        except Exception:
            pass
        time.sleep(0.8)
        return 0
    finally:
        try:
            if w: w.close()
        except Exception:
            pass
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
        time.sleep(0.5)
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
