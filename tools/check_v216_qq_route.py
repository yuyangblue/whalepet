# -*- coding: utf-8 -*-
"""v216 QQ 代发意图路由 / 流式拒绝升级 / 空间 g_tk 格式化 离线自检。

- 用 Node 直接 require pure.js，验证 pluginActionIntent 与 escalateOnReply 行为；
- Python 侧验证 QZONE_URL 对字符串 bkn 不再抛 %d 格式错，以及前后端接线/缓存号。
不联网、不启动桌宠。
"""
from __future__ import annotations

import importlib.util
import pathlib
import shutil
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]
PURE = ROOT / "pure.js"
MAIN = ROOT / "main.py"
APPJS = ROOT / "app.js"
INDEX = ROOT / "index.html"
MANIFEST = ROOT / "plugins" / "qq" / "plugin.json"
PLUGIN = ROOT / "plugins" / "qq" / "plugin.py"


def check_pure_with_node():
    node = shutil.which("node") or r"E:\Nodejs\node.exe"
    js = r"""
const P = require(process.argv[1]);
function eq(actual, expected, label) {
  if (actual !== expected) {
    console.error('FAIL', label, 'expected=', JSON.stringify(expected), 'actual=', JSON.stringify(actual));
    process.exit(1);
  }
}
eq(P.pluginActionIntent('帮我在群里发个你好'), 'plugin_send', '群发送');
eq(P.pluginActionIntent('在 QQ 上告诉 blue 一声我到了'), 'plugin_send', 'QQ 私聊发送');
eq(P.pluginActionIntent('看看 QQ 空间最新动态'), 'plugin_read', '空间读取');
eq(P.pluginActionIntent('群里最近有什么消息'), 'plugin_read', '群消息读取');
eq(P.pluginActionIntent('今天好累，陪我聊两句'), '', '闲聊不误伤');
eq(P.pluginActionIntent('帮我回一句', { recent: 'QQ 群 1140632304 里 Jowls 在说话' }),
   'plugin_send_ctx', 'QQ 上下文里的省略发送');
eq(P.pluginActionIntent('帮我回一句', { recent: '今天天气不错' }), '', '非 QQ 上下文不升级');
eq(P.escalateOnReply('发不了啊，我这边只能收、只能看，发不出去。'), true, 'QQ 拒绝句式可升级');
eq(P.escalateOnReply('你复制过去发吧，我帮你把话想好。'), true, '让用户自己复制也升级');
eq(P.escalateOnReply('好的，待办已经记下了。'), false, '正常回复不升级');
console.log('V216_PURE_OK');
"""
    p = subprocess.run([node, "-e", js, str(PURE)], capture_output=True, text=True, timeout=30)
    if p.returncode != 0:
        raise AssertionError("node 断言失败:\nSTDOUT=%s\nSTDERR=%s" % (p.stdout, p.stderr))
    assert "V216_PURE_OK" in p.stdout, p.stdout


def check_qzone_format():
    spec = importlib.util.spec_from_file_location("qq_plugin_v216", PLUGIN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert "%d" not in mod.QZONE_URL, "g_tk/num 不应再用 %d（bkn 是字符串）"
    url = mod.QZONE_URL % ("3447546178", 10, "1262634842")
    assert "uin=3447546178" in url and "num=10" in url and "g_tk=1262634842" in url


def check_wiring():
    app = APPJS.read_text("utf-8")
    assert "pluginActionIntent" in app and "pluginIntent(raw" in app
    assert "wantsTools(raw) || !!tg || !!pIntent" in app  # v218 起允许追加 sIntent
    assert "shouldEscalate" in app and "c.escalate(" in app, "流式轮需要拒绝升级钩子"

    idx = INDEX.read_text("utf-8")
    import re as _re_idx
    _pb = _re_idx.search(r"pure\.js\?b=(\d+)", idx)
    assert _pb and int(_pb.group(1)) >= 18
    _ab = _re_idx.search(r"app\.js\?b=(\d+)", idx)
    assert _ab and int(_ab.group(1)) >= 295

    import json
    mf = json.loads(MANIFEST.read_text("utf-8"))
    _v = tuple(int(x) for x in mf["version"].split(".")[:2])
    assert _v >= (1, 6)

    main_src = MAIN.read_text("utf-8")
    import re as _re_ver
    _vm = _re_ver.search(r"APP_VERSION = 'v(\d+)'", main_src)
    assert _vm and int(_vm.group(1)) >= 216
    # 流式 worker 也要注入插件实时状态（v212 的清单此前只在 agent 循环注入）
    worker = main_src[main_src.find("def _stream_worker"):main_src.find("def agent_chat")]
    assert "_plugin_briefing" in worker, "纯流式轮必须注入插件清单"


if __name__ == "__main__":
    check_pure_with_node()
    check_qzone_format()
    check_wiring()
    print("V216_QQ_ROUTE_CHECK_OK")
