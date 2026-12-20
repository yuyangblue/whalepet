# -*- coding: utf-8 -*-
"""v232 识图离线冒烟检查（不联网、不读真实 APPDATA）。

用法（需要 Python 3.12+ 和项目依赖）：
    python tools/check_v232_vision.py

覆盖：
- APP_VERSION=v232、前端附件 images 标记；
- _expand_vision_messages 多模态展开、只带最近两轮、最多 4 张；
- Api.vision 走 OpenAI/DeepSeek image_url 格式，密钥只留在后端；
- 插件 ctx.vision 桥接、shot 插件 manifest 权限与 px_shot_see 工具。
"""
from __future__ import annotations

import ctypes
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
fail = []


def check(name, cond, detail=""):
    print(("PASS" if cond else "FAIL"), name, detail)
    if not cond:
        fail.append(name)


class FakeShotCtx:
    def __init__(self):
        self.tools = {}
        self.calls = []
        self.cfg = {}

    def get_cfg(self):
        return dict(self.cfg)

    def register_tool(self, name, description, parameters, fn):
        if not name.startswith("px_"):
            name = "px_" + name
        self.tools[name] = {"description": description, "parameters": parameters, "fn": fn}

    def vision(self, images, prompt="", max_tokens=900):
        self.calls.append((images, prompt, max_tokens))
        return {"ok": True, "text": "截图里是一个设置页，标题写着 模型设置。",
                "model": "deepseek-flash"}


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="whale_v232_vision_check_") as tmp:
        os.environ["APPDATA"] = tmp
        os.environ["WHALEPET_NO_WINOP"] = "1"
        os.environ["WHALEPET_NO_TRAY"] = "1"
        os.environ["WHALEPET_OFFSCREEN"] = "1"
        import main as app_main
        from plugins import KNOWN_PERMS, PluginCtx, PluginHost, validate_manifest

        check("版本号 v232", app_main.APP_VERSION == "v232", app_main.APP_VERSION)

        appjs = (ROOT / "app.js").read_text(encoding="utf-8")
        check("前端标记图片路径", "function imagePathsOf" in appjs and "row.images = imgs" in appjs)
        check("附件提示提及直接看图", "图片已直接随本条消息附上" in appjs)

        orig_url = app_main._vision_image_data_url
        orig_usage = app_main._usage_record
        try:
            app_main._vision_image_data_url = lambda p, max_side=1600: (
                "data:image/png;base64,IMG" + Path(str(p)).stem, "")
            app_main._usage_record = lambda usage, model="": None

            p = [str(Path(tmp) / ("img%d.png" % i)) for i in range(5)]
            msgs = [
                {"role": "user", "content": "旧图", "images": [p[0]]},
                {"role": "assistant", "content": "嗯"},
                {"role": "user", "content": "上一轮", "images": [p[1]]},
                {"role": "assistant", "content": "嗯"},
                {"role": "user", "content": "这一轮", "images": [p[2], p[3], p[4]]},
            ]
            out = app_main._expand_vision_messages(msgs, max_images=4, max_turns=2)
            new_content = out[4]["content"]
            old_content = out[0]["content"]
            imgs_new = sum(1 for b in new_content if b.get("type") == "image_url")
            imgs_prev = sum(1 for b in out[2]["content"] if b.get("type") == "image_url")
            check("最近一轮 3 张图展开", isinstance(new_content, list) and imgs_new == 3)
            check("上一轮每轮最多补齐到 4 张", imgs_prev == 1)
            check("旧轮图片不重复上传", old_content == "旧图" and "images" not in out[0])

            capped = app_main._expand_vision_messages(
                [{"role": "user", "content": "图多", "images": p[:3]}], max_images=2)
            blocks = [b for b in capped[0]["content"] if b.get("type") == "image_url"]
            check("单轮最多 2 张并提示略过", len(blocks) == 2 and "最多只上传 2 张" in
                  capped[0]["content"][0]["text"])

            seen = {}
            api = app_main.Api.__new__(app_main.Api)
            api._saved_chat_cfg = lambda: {"base": "http://example.test/v1",
                                           "model": "deepseek-flash"}
            api._secret_key = lambda: "sk-test"

            def fake_post(url, key, payload, timeout=90):
                seen.update(url=url, key=key, payload=payload)
                return {"choices": [{"message": {"content": "图上写着：模型设置"}}],
                        "usage": {"prompt_tokens": 10, "completion_tokens": 4,
                                  "total_tokens": 14}}

            api._post_chat = fake_post
            r = api.vision([p[0]], "读一下标题", max_tokens=200)
            check("Api.vision 返回识别文字", bool(r.get("ok")) and "模型设置" in r.get("text", ""))
            body = (seen.get("payload") or {}).get("messages", [{}])[0].get("content") or []
            check("请求使用 image_url data URL 格式",
                  seen.get("url") == "http://example.test/v1/chat/completions"
                  and len(body) == 2 and body[1].get("type") == "image_url"
                  and body[1]["image_url"]["url"].startswith("data:image/png;base64,"))
            check("max_tokens 透传", (seen.get("payload") or {}).get("max_tokens") == 200)
        finally:
            app_main._vision_image_data_url = orig_url
            app_main._usage_record = orig_usage

        pdir = ROOT / "plugins" / "shot"
        raw = json.loads((pdir / "plugin.json").read_text(encoding="utf-8"))
        clean, errors = validate_manifest(raw, pdir)
        check("shot manifest 通过校验", not errors, str(errors))
        check("shot 声明 vision 权限",
              "vision" in clean.get("permissions", []) and "vision" in KNOWN_PERMS)
        check("shot 版本 1.1", clean.get("version") == "1.1")

        calls = {}
        host = PluginHost([Path(tmp) / "plugins"], Path(tmp) / "plugins.json",
                          vision=lambda images, prompt="", max_tokens=900: calls.update(
                              images=images, prompt=prompt, max_tokens=max_tokens
                          ) or {"ok": True, "text": "桥接结果"})
        ctx = PluginCtx(host, {"id": "demo"}, Path(tmp))
        bridge = ctx.vision(["x.png"], "看看", max_tokens=300)
        check("插件 ctx.vision 桥接主程序", bridge.get("ok") and calls.get("images") == ["x.png"])

        if hasattr(ctypes, "windll"):
            spec = importlib.util.spec_from_file_location(
                "shot_plugin_v232_check", pdir / "plugin.py")
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            fctx = FakeShotCtx()
            mod.setup(fctx)
            check("shot 工具齐全", {"px_shot", "px_shot_see", "px_shot_ocr"} <= set(fctx.tools))
            img = Path(tmp) / "shot-test.png"
            img.write_bytes(b"fake-png")
            out = fctx.tools["px_shot_see"]["fn"](
                {"path": str(img), "prompt": "读标题", "max": 2000})
            check("px_shot_see 走视觉模型",
                  out.get("ok") and "DeepSeek 识图" in out.get("summary", "")
                  and fctx.calls == [([str(img)], "读标题", 900)])
        else:
            check("非 Windows 跳过 shot 插件工具测试", True)

    if fail:
        print("FAILED:", ", ".join(fail))
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
