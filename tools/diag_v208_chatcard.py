# -*- coding: utf-8 -*-
"""诊断聊天首页迷你导入卡与 chips/composer 的几何关系（隔离启动，只读）。"""
import json, os, shutil, socket, subprocess, sys, tempfile, time, urllib.request, base64
from pathlib import Path
import websocket

PET = Path(__file__).resolve().parents[1]
PY = r"C:\Users\29469\.workbuddy\binaries\python\versions\3.13.12\python.exe"

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

def pages(port):
    return [t for t in json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=2).read())
            if t.get("type") == "page" and t.get("webSocketDebuggerUrl")]

root = Path(tempfile.mkdtemp(prefix="whale_v208_diag_"))
port = free_port()
env = dict(os.environ)
env.update({"APPDATA": str(root/"roaming"), "LOCALAPPDATA": str(root/"local"),
            "WHALEPET_WV2_PROFILE": str(root/"wv2"),
            "WHALEPET_MUTEX": "Global\\WhalePet_Single_v208diag",
            "WHALEPET_OFFSCREEN": "1", "WHALEPET_NO_TRAY": "1", "WHALEPET_NO_CT": "1",
            "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS": f"--remote-debugging-port={port}"})
(root/"roaming").mkdir(parents=True); (root/"local").mkdir(parents=True)
p = subprocess.Popen([PY, "main.py"], cwd=str(PET), env=env)
try:
    ps = []
    end = time.time()+60
    while time.time() < end and not ps:
        try: ps = pages(port)
        except Exception: time.sleep(.3)
    w = websocket.create_connection(ps[0]["webSocketDebuggerUrl"], timeout=30)
    sid = [0]
    def cmd(m, pa=None):
        sid[0]+=1; w.send(json.dumps({"id":sid[0],"method":m,"params":pa or {}}))
        while True:
            x=json.loads(w.recv())
            if x.get("id")==sid[0]: return x.get("result",{})
    def ev(js):
        r=cmd("Runtime.evaluate",{"expression":js,"returnByValue":True,"awaitPromise":True})
        if "exceptionDetails" in r: return {"__err__": json.dumps(r["exceptionDetails"],ensure_ascii=False)[:800]}
        return (r.get("result",{}) or {}).get("value")
    for _ in range(100):
        if ev("!!(window.pywebview&&window.pywebview.api&&document.querySelector('#tabs'))"): break
        time.sleep(.3)
    time.sleep(2)
    ev("document.querySelector('#tabs .tab[data-tab=chat]')?.click()")
    time.sleep(4.5)  # 等 Vue 与异步状态稳定

    diag = ev(r"""
    (() => {
      const out = {vw: innerWidth, vh: innerHeight, bodyClass: document.body.className};
      const info = (el) => {
        if (!el) return null;
        const c = getComputedStyle(el), r = el.getBoundingClientRect();
        return {tag: el.tagName.toLowerCase(), cls: el.className && el.className.toString().slice(0,90),
          rect: [Math.round(r.x),Math.round(r.y),Math.round(r.width),Math.round(r.height)],
          h: c.height, minH: c.minHeight, maxH: c.maxHeight, ov: c.overflow, ovY: c.overflowY,
          disp: c.display, pos: c.position, m: c.margin, pad: c.padding, flex: c.flex};
      };
      // 找“课表还空着”文本所在元素
      let hit = null;
      const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      let n;
      while ((n = walker.nextNode())) { if (n.nodeValue && n.nodeValue.includes('课表还空着')) { hit = n.parentElement; break; } }
      out.titleEl = info(hit);
      out.chain = [];
      let cur = hit;
      for (let i=0;i<6 && cur;i++){ out.chain.push(info(cur)); cur = cur.parentElement; }
      // 描述句
      let desc=null;
      const w2 = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      while ((n=w2.nextNode())){ if(n.nodeValue && n.nodeValue.includes('打开登录窗口')){ desc=n.parentElement; break; } }
      out.descEl = info(desc);
      // chips 与输入区
      const chip = [...document.querySelectorAll('button')].find(b=>b.textContent.trim()==='查今天');
      out.chip = info(chip);
      const send = [...document.querySelectorAll('button')].find(b=>b.textContent.trim()==='发送');
      out.send = info(send);
      // 滚动容器
      const sc = document.querySelector('#chatLog,.chat-log,.msgs,.ce-scroll,[class*=scroll]');
      out.scroller = info(sc);
      // 重叠判定：desc 底 vs chip 顶
      if (desc && chip){
        const a=desc.getBoundingClientRect(), b=chip.getBoundingClientRect();
        out.overlap = {descBottom: Math.round(a.bottom), chipTop: Math.round(b.top), gap: Math.round(b.top-a.bottom)};
      }
      return out;
    })()
    """)
    print(json.dumps(diag, ensure_ascii=False, indent=2))
    shot = cmd("Page.captureScreenshot", {"format":"png"})
    (PET/"tools"/"v208_chat_stable.png").write_bytes(base64.b64decode(shot["data"]))
    print("saved v208_chat_stable.png")
    try: ev("window.pywebview.api.quit && window.pywebview.api.quit()")
    except Exception: pass
    time.sleep(.8)
finally:
    subprocess.run(["taskkill","/PID",str(p.pid),"/T","/F"],capture_output=True)
    time.sleep(.4); shutil.rmtree(root, ignore_errors=True)
