# -*- coding: utf-8 -*-
"""v205 打包产物真机级验收（CDP）。

在隔离 APPDATA / 独立互斥量 / offscreen 下启动打包后的 鲸鱼娘.exe，
通过 WebView2 远程调试端口在真实包内验证：
  1. S3b 六个页签 + SVG 图标 + data-tab 完整，选中态有浮起底色；
  2. pure.js termMatch 在包内可用且判定正确；
  3. Python PYZ 内 aff_sync 已注册：learn_apply 落 persona 域、同 op_id 幂等；
  4. QQ 水位状态口存在。
不读取、不修改用户真实 APPDATA。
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
    import websocket  # websocket-client
except ImportError:
    print("SKIP: 需要 websocket-client（workbuddy python 应自带）")
    sys.exit(2)

PKG = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "dist_accept_v205" / "鲸鱼娘"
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
    if not EXE.exists():
        return 1

    root = Path(tempfile.mkdtemp(prefix="whale_v205_accept_"))
    port = free_port()
    env = dict(os.environ)
    env.update({
        "APPDATA": str(root / "roaming"),
        "LOCALAPPDATA": str(root / "local"),
        "WHALEPET_WV2_PROFILE": str(root / "wv2"),
        "WHALEPET_MUTEX": "Global\\WhalePet_Single_v205accept",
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
            if ev("!!(window.pywebview && window.pywebview.api && window.WP_PURE)"):
                ready = True
                break
            time.sleep(0.3)
        check("pywebview api 与 PURE 就绪", ready)
        time.sleep(2.5)  # 等前端 DB/域初始化

        js = r"""
        (async () => {
          const out = {};
          const tabs = [...document.querySelectorAll('#tabs .tab')];
          out.tabCount = tabs.length;
          out.tabIds = tabs.map(b => b.dataset.tab);
          out.svgCount = document.querySelectorAll('#tabs .tab svg use').length;
          out.labelCount = document.querySelectorAll('#tabs .tab .tab-tx').length;
          const badge = document.querySelector('#badge');
          out.badgeInsideTodo = !!(badge && badge.closest('[data-tab="todo"]'));
          const tb = getComputedStyle(document.querySelector('#tabs'));
          out.tabsBg = tb.backgroundColor;
          out.tabsRadius = tb.borderRadius;
          const on = document.querySelector('#tabs .tab.on');
          out.onBg = on ? getComputedStyle(on).backgroundColor : '';
          out.onColor = on ? getComputedStyle(on).color : '';
          out.tabHeight = on ? Math.round(on.getBoundingClientRect().height) : 0;
          try {
            const now = new Date(2026, 11, 16).getTime();
            out.termCurrent = window.WP_PURE.termMatch({year:2026, half:1}, now);
            out.termCurrentLabel = window.WP_PURE.termMatch('2026-2027学年第一学期', now);
            out.termOld = window.WP_PURE.termMatch({year:2024, half:2}, now);
            out.termSummerNull = window.WP_PURE.termMatch({year:2025, half:2}, new Date(2026, 7, 20).getTime());
          } catch (e) { out.termErr = String(e); }
          try {
            const op = {kind:'aff_sync', op_id:'acc:aff1',
              aff:{v:42,gain:5,day:'2026-12-16',lastDay:'2026-12-15'}};
            const r1 = await window.pywebview.api.learn_apply(op);
            out.aff1 = r1;
            const r2 = await window.pywebview.api.learn_apply(op);
            out.affDedup = !!(r2 && r2.dedup);
          } catch (e) { out.affErr = String(e); }
          try {
            const st = window.__notifyState ? window.__notifyState() : null;
            out.notifyKeys = st ? Object.keys(st) : null;
          } catch (e) { out.notifyErr = String(e); }
          return JSON.stringify(out);
        })()
        """
        raw = ev(js)
        check("验收脚本有返回", isinstance(raw, str), str(raw)[:300])
        if not isinstance(raw, str):
            return 1
        d = json.loads(raw)
        print(json.dumps(d, ensure_ascii=False, indent=2)[:2000])

        check("六个页签", d.get("tabCount") == 6, d.get("tabIds"))
        expect = ["cal", "ck", "focus", "todo", "more", "chat"]
        check("data-tab 顺序与原值", d.get("tabIds") == expect, d.get("tabIds"))
        check("6 枚 SVG 图标", d.get("svgCount") == 6, d.get("svgCount"))
        check("6 个文案层", d.get("labelCount") == 6, d.get("labelCount"))
        check("徽章仍在待办内", d.get("badgeInsideTodo") is True)
        check("页签未增高(<=32)", 0 < d.get("tabHeight", 99) <= 32, d.get("tabHeight"))
        check("选中态为实底白片", d.get("onBg", "").startswith("rgb(255"), d.get("onBg"))

        check("termMatch 当前学期=True", d.get("termCurrent") is True, d.get("termCurrent"))
        check("termMatch 中文字符串标签=True", d.get("termCurrentLabel") is True, d.get("termCurrentLabel"))
        check("termMatch 旧学期=False", d.get("termOld") is False, d.get("termOld"))
        check("暑假无法判定=None", d.get("termSummerNull") is None, d.get("termSummerNull"))

        a1 = d.get("aff1") or {}
        # IPC 层把 service 的 sync 拍平：落库值在 data.v（rev 存在即已 bump 版本）
        affv = (a1.get("data") or {}).get("v")
        check("aff_sync 落库返回 v=42", a1.get("ok") and affv == 42 and a1.get("rev"),
              json.dumps(a1, ensure_ascii=False)[:300])
        check("相同 op_id 幂等", d.get("affDedup") is True)
        check("QQ 水位状态口含 qqScanAt",
              isinstance(d.get("notifyKeys"), list) and "qqScanAt" in d["notifyKeys"],
              d.get("notifyKeys"))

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
            subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"],
                           capture_output=True)
        shutil.rmtree(root, ignore_errors=True)

    print("\n%s" % ("全部通过" if not fail else "失败项：%s" % fail))
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
