# -*- coding: utf-8 -*-
"""v206 S1 样式清场安全网：在隔离实例里抓 #tabs/.tab/#badge/:root 的计算样式与几何。

用法：
  python check_v206_css_snapshot.py before.json   # 启动源码 main.py，采集后退出
  python check_v206_css_snapshot.py after.json
  python check_v206_css_snapshot.py --diff a.json b.json

只覆盖紧凑主面板（S1 点名范围）；body.chatonly / #panel.subview 等状态规则不在删除范围。
"""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = r"C:\Users\29469\.workbuddy\binaries\python\versions\3.13.12\python.exe"

PROPS = [
    "display", "flex-direction", "flex", "flex-grow", "flex-shrink", "flex-basis",
    "gap", "padding", "margin", "background-color", "background-image",
    "border-top-width", "border-top-style", "border-top-color",
    "border-radius", "box-shadow", "color", "font-family", "font-size",
    "font-weight", "line-height", "width", "height", "min-width", "white-space",
    "cursor", "transform", "opacity", "position", "text-align",
]


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def wait_pages(port, deadline=70):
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


def var_names():
    css = (ROOT / "style.css").read_text(encoding="utf-8")
    return sorted(set(re.findall(r"(--[a-zA-Z0-9\-]+)\s*:", css)))


def take_snapshot(out_path):
    import websocket

    names = var_names()
    port = free_port()
    iso = Path(tempfile.mkdtemp(prefix="whale_v206_css_"))
    env = dict(os.environ)
    env.update({
        "APPDATA": str(iso / "roaming"),
        "LOCALAPPDATA": str(iso / "local"),
        "WHALEPET_WV2_PROFILE": str(iso / "wv2"),
        "WHALEPET_MUTEX": "Global\\WhalePet_Single_v206css_" + str(port),
        "WHALEPET_OFFSCREEN": "1",
        "WHALEPET_NO_TRAY": "1",
        "WHALEPET_NO_CT": "1",
        "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS": f"--remote-debugging-port={port}",
    })
    for d in ("roaming", "local"):
        (iso / d).mkdir(parents=True)

    p = subprocess.Popen([PY, "main.py"], cwd=str(ROOT), env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    w = None
    try:
        pages = wait_pages(port)
        if not pages:
            print("FAIL: CDP 未就绪")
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
                raise RuntimeError(json.dumps(x["exceptionDetails"], ensure_ascii=False)[:600])
            return (x.get("result", {}) or {}).get("value")

        for _ in range(120):
            if ev("!!(window.pywebview && window.WP_PURE && document.querySelector('#tabs .tab'))"):
                break
            time.sleep(0.3)
        time.sleep(3.0)

        ev("(()=>{const b=document.querySelector('#badge');if(b){b.hidden=false;b.textContent='3';}return 1;})()")

        props_js = json.dumps(PROPS)
        names_js = json.dumps(names)
        js = r"""
        (async () => {
          const PROPS = %PROPS%;
          const NAMES = %NAMES%;
          const cs0 = getComputedStyle(document.documentElement);
          const vars = {};
          NAMES.forEach(n => vars[n] = cs0.getPropertyValue(n).trim());
          function snap(el) {
            if (!el) return null;
            const c = getComputedStyle(el), r = el.getBoundingClientRect();
            const o = {};
            PROPS.forEach(p => o[p] = c.getPropertyValue(p));
            o.rect = {x: Math.round(r.x), y: Math.round(r.y),
                      w: Math.round(r.width), h: Math.round(r.height)};
            return o;
          }
          const order = ['cal','ck','focus','todo','more','chat'];
          const states = {};
          for (const name of order) {
            const b = document.querySelector('.tab[data-tab="'+name+'"]');
            b.click();
            await new Promise(r => setTimeout(r, 260));
            const tabs = [...document.querySelectorAll('#tabs .tab')];
            states[name] = {
              tabs: snap(document.querySelector('#tabs')),
              items: Object.fromEntries(tabs.map(t => [t.dataset.tab, {
                cls: t.className,
                self: snap(t),
                icon: snap(t.querySelector('.tab-ic')),
                tx: snap(t.querySelector('.tab-tx')),
                badge: t.querySelector('#badge') ? snap(t.querySelector('#badge')) : null
              }]))
            };
          }
          document.querySelector('.tab[data-tab="cal"]').click();
          await new Promise(r => setTimeout(r, 200));
          const ck = document.querySelector('.tab[data-tab="ck"]');
          const r = ck.getBoundingClientRect();
          return JSON.stringify({vars, states,
            hoverXY: {x: Math.round(r.x + r.width/2), y: Math.round(r.y + r.height/2)}});
        })()
        """.replace("%PROPS%", props_js).replace("%NAMES%", names_js)

        data = json.loads(ev(js))

        xy = data.pop("hoverXY")
        cmd("Input.dispatchMouseEvent", {
            "type": "mouseMoved", "x": xy["x"], "y": xy["y"]})
        time.sleep(0.35)
        hover = ev(r"""
        (() => {
          const el = document.querySelector('.tab[data-tab="ck"]');
          const c = getComputedStyle(el);
          return JSON.stringify({backgroundColor:c.backgroundColor, color:c.color,
            borderTopColor:c.borderTopColor, boxShadow:c.boxShadow});
        })()
        """)
        data["hover_ck"] = json.loads(hover)

        Path(out_path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print("snapshot ->", out_path, "vars=", len(data["vars"]), "states=", len(data["states"]))

        try:
            ev("window.pywebview.api.quit();1")
        except Exception:
            pass
        for _ in range(50):
            if p.poll() is not None:
                break
            time.sleep(0.2)
        return 0
    finally:
        if w is not None:
            try:
                w.close()
            except Exception:
                pass
        if p.poll() is None:
            subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
        shutil.rmtree(iso, ignore_errors=True)


def diff(a_path, b_path):
    a = json.loads(Path(a_path).read_text(encoding="utf-8"))
    b = json.loads(Path(b_path).read_text(encoding="utf-8"))
    changes = []

    def walk(x, y, path):
        if isinstance(x, dict) and isinstance(y, dict):
            for k in sorted(set(x) | set(y)):
                if k not in x:
                    changes.append(f"{path}.{k}: <missing before> -> {y[k]!r}")
                elif k not in y:
                    changes.append(f"{path}.{k}: {x[k]!r} -> <missing after>")
                else:
                    walk(x[k], y[k], f"{path}.{k}")
        elif x != y:
            changes.append(f"{path}: {x!r} -> {y!r}")

    walk(a, b, "")
    if changes:
        print(f"DIFF {len(changes)} chu:")
        for c in changes[:200]:
            print(" ", c)
        return 1
    print("DIFF=0")
    return 0


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--diff":
        sys.exit(diff(sys.argv[2], sys.argv[3]))
    if len(sys.argv) == 2:
        sys.exit(take_snapshot(sys.argv[1]))
    print(__doc__)
    sys.exit(2)
