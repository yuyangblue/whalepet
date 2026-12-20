# -*- coding: utf-8 -*-
"""v232 识图：图片附件展开、视觉模型调用与截图插件接入回归。"""
from __future__ import annotations

import base64
import ctypes
import importlib.util
import io
import json
from pathlib import Path

import pytest
from PIL import Image

import main


ROOT = Path(__file__).resolve().parents[1]


def make_image(path: Path, size=(64, 48), color=(240, 240, 240)) -> Path:
    Image.new("RGB", size, color).save(path)
    return path


def test_vision_image_data_url_resizes_and_encodes(tmp_path):
    p = make_image(tmp_path / "big.png", size=(3200, 1800))
    url, err = main._vision_image_data_url(p, max_side=1600)
    assert err == ""
    assert url.startswith("data:image/png;base64,")
    raw = base64.b64decode(url.split(",", 1)[1])
    with Image.open(io.BytesIO(raw)) as im:
        assert max(im.size) == 1600
        assert im.format == "PNG"


def test_vision_image_data_url_accepts_chat_data_url(tmp_path):
    p = make_image(tmp_path / "chat.png", size=(24, 18))
    du = "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode("ascii")
    url, err = main._vision_image_data_url(du)
    assert err == ""
    assert url.startswith("data:image/png;base64,")
    raw = base64.b64decode(url.split(",", 1)[1])
    with Image.open(io.BytesIO(raw)) as im:
        assert im.size == (24, 18)


def test_expand_vision_messages_accepts_data_url_image(tmp_path):
    p = make_image(tmp_path / "sticker.png", size=(16, 16))
    du = "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode("ascii")
    out = main._expand_vision_messages([{"role": "user", "content": "看图", "images": [du]}])
    assert isinstance(out[0]["content"], list)
    block = out[0]["content"][1]
    assert block["type"] == "image_url"
    assert block["image_url"]["url"].startswith("data:image/png;base64,")
    raw = base64.b64decode(block["image_url"]["url"].split(",", 1)[1])
    with Image.open(io.BytesIO(raw)) as im:
        assert im.size == (16, 16)


def test_image_see_tool_is_registered():
    names = {t["function"]["name"] for t in main.AGENT_TOOLS}
    assert "image_see" in names
    assert "image_see" in main.TOOL_ALWAYS


def test_vision_image_data_url_rejects_missing_and_non_image(tmp_path):
    url, err = main._vision_image_data_url(tmp_path / "nope.png")
    assert url is None and "不存在" in err
    bad = tmp_path / "note.txt"
    bad.write_text("hi", encoding="utf-8")
    url, err = main._vision_image_data_url(bad)
    assert url is None and "只支持" in err


def test_expand_vision_messages_keeps_recent_turns_and_limit(tmp_path, monkeypatch):
    def fake_data_url(p, max_side=1600):
        return "data:image/png;base64," + Path(str(p)).stem, ""

    monkeypatch.setattr(main, "_vision_image_data_url", fake_data_url)
    p0, p1, p2, p3, p4 = [tmp_path / ("p%d.png" % i) for i in range(5)]
    msgs = [
        {"role": "user", "content": "old1", "images": [str(p0)]},
        {"role": "assistant", "content": "嗯"},
        {"role": "user", "content": "old2", "images": [str(p1)]},
        {"role": "assistant", "content": "嗯"},
        {"role": "user", "content": "new3", "images": [str(p2), str(p3), str(p4)]},
    ]
    out = main._expand_vision_messages(msgs, max_images=4, max_turns=2)
    # 不修改原消息
    assert "images" in msgs[4]
    # 超过 2 轮的旧图不重复上传，且字段被清理
    assert out[0]["content"] == "old1" and "images" not in out[0]
    assert out[0]["role"] == "user"
    # 最近两轮共 4 张图：新一轮 3 张 + 上一轮 1 张
    assert isinstance(out[4]["content"], list)
    assert out[4]["content"][0] == {"type": "text", "text": "new3"}
    assert sum(1 for b in out[4]["content"] if b.get("type") == "image_url") == 3
    assert isinstance(out[2]["content"], list)
    assert sum(1 for b in out[2]["content"] if b.get("type") == "image_url") == 1
    # 纯文本消息保持字符串
    assert out[1]["content"] == "嗯"


def test_expand_vision_messages_caps_images_and_reports_errors(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "_vision_image_data_url",
                        lambda p, max_side=1600: ("data:image/png;base64,IMG", ""))
    ps = [str(tmp_path / ("img%d.png" % i)) for i in range(3)]
    out = main._expand_vision_messages(
        [{"role": "user", "content": "三张", "images": ps}], max_images=2, max_turns=2)
    blocks = [b for b in out[0]["content"] if b.get("type") == "image_url"]
    assert len(blocks) == 2
    assert "最多只上传 2 张图片" in out[0]["content"][0]["text"]

    monkeypatch.setattr(main, "_vision_image_data_url",
                        lambda p, max_side=1600: (None, "图片不存在：x"))
    out2 = main._expand_vision_messages(
        [{"role": "user", "content": "读图", "images": [str(tmp_path / "x.png")]}])
    assert isinstance(out2[0]["content"], str)
    assert "图片没读出来" in out2[0]["content"]


def _stub_api(monkeypatch, reply=None, cfg=None, key="sk-test"):
    api = main.Api.__new__(main.Api)
    monkeypatch.setattr(main.Api, "_saved_chat_cfg",
                        lambda self: dict(cfg or {"base": "http://example.test/v1",
                                                  "model": "deepseek-flash"}))
    monkeypatch.setattr(main.Api, "_secret_key", lambda self: key)
    seen = {}

    def fake_post(self, url, k, payload, timeout=90):
        seen.update(url=url, key=k, payload=payload, timeout=timeout)
        return reply or {
            "choices": [{"message": {"content": "图上写着：你好"}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 4, "total_tokens": 14},
        }

    monkeypatch.setattr(main.Api, "_post_chat", fake_post)
    monkeypatch.setattr(main, "_usage_record", lambda usage, model='': seen.setdefault(
        "usage", (usage, model)))
    return api, seen


def test_api_vision_builds_multimodal_request(tmp_path, monkeypatch):
    p = make_image(tmp_path / "shot.png")
    api, seen = _stub_api(monkeypatch)
    out = api.vision([str(p)], "把文字读出来", max_tokens=123)
    assert out["ok"] is True and out["text"] == "图上写着：你好"
    assert out["model"] == "deepseek-flash" and out["images"] == 1
    assert seen["url"] == "http://example.test/v1/chat/completions"
    assert seen["key"] == "sk-test"
    assert seen["payload"]["stream"] is False
    assert seen["payload"]["max_tokens"] == 123
    content = seen["payload"]["messages"][0]["content"]
    assert content[0] == {"type": "text", "text": "把文字读出来"}
    assert content[1]["type"] == "image_url"
    assert content[1]["image_url"]["url"].startswith("data:image/png;base64,")
    assert seen["usage"][1] == "deepseek-flash"


def test_api_vision_missing_key_or_bad_image(tmp_path, monkeypatch):
    api, seen = _stub_api(monkeypatch, key="")
    out = api.vision([str(make_image(tmp_path / "a.png"))])
    assert out["ok"] is False and "API Key" in out["summary"]
    assert seen == {}

    api, _ = _stub_api(monkeypatch)
    out2 = api.vision([str(tmp_path / "missing.png")])
    assert out2["ok"] is False and "没有可读的图片" in out2["summary"]


def test_saved_chat_cfg_reads_data_json(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "_app_dir", lambda: tmp_path)
    (tmp_path / "data.json").write_text(json.dumps({
        "chatCfg": {"base": "https://api.deepseek.com", "model": "deepseek-flash"},
    }), encoding="utf-8")
    api = main.Api.__new__(main.Api)
    cfg = api._saved_chat_cfg()
    assert cfg["model"] == "deepseek-flash"


def test_plugin_ctx_vision_bridge(tmp_path):
    from plugins import PluginCtx, PluginHost

    seen = {}
    host = PluginHost([tmp_path / "plugins"], tmp_path / "plugins.json",
                      vision=lambda images, prompt="", max_tokens=900: seen.update(
                          images=images, prompt=prompt, max_tokens=max_tokens) or
                      {"ok": True, "text": "识别结果"})
    ctx = PluginCtx(host, {"id": "demo"}, tmp_path)
    out = ctx.vision(["C:/tmp/a.png"], "看看这张图", max_tokens=321)
    assert out == {"ok": True, "text": "识别结果"}
    assert seen == {"images": ["C:/tmp/a.png"], "prompt": "看看这张图", "max_tokens": 321}

    host2 = PluginHost([tmp_path / "plugins"], tmp_path / "plugins.json")
    ctx2 = PluginCtx(host2, {"id": "demo"}, tmp_path)
    assert ctx2.vision(["x.png"])["ok"] is False


def test_shot_manifest_declares_vision_permission():
    from plugins import KNOWN_PERMS, validate_manifest

    pdir = ROOT / "plugins" / "shot"
    raw = json.loads((pdir / "plugin.json").read_text(encoding="utf-8"))
    clean, errors = validate_manifest(raw, pdir)
    assert not errors
    assert clean["version"] == "1.1"
    assert "vision" in clean["permissions"]
    assert "vision" in KNOWN_PERMS


class _ShotCtx:
    def __init__(self, vision_result):
        self.tools = {}
        self.vision_result = vision_result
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
        return self.vision_result


def test_shot_see_calls_vision_model(tmp_path):
    if not hasattr(ctypes, "windll"):
        pytest.skip("Windows 截图插件")
    spec = importlib.util.spec_from_file_location(
        "shot_plugin_vision_test", ROOT / "plugins" / "shot" / "plugin.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    ctx = _ShotCtx({"ok": True, "text": "设置页里写着：模型 deepseek-flash",
                    "model": "deepseek-flash"})
    mod.setup(ctx)
    assert {"px_shot", "px_shot_see", "px_shot_ocr"} <= set(ctx.tools)
    img = tmp_path / "shot-test.png"
    img.write_bytes(b"fake-png")
    out = ctx.tools["px_shot_see"]["fn"]({"path": str(img), "prompt": "读标题", "max": 2000})
    assert out["ok"] is True
    assert "DeepSeek 识图" in out["summary"] and "模型 deepseek-flash" in out["summary"]
    assert ctx.calls == [([str(img)], "读标题", 900)]

    ctx.vision_result = {"ok": False, "summary": "HTTP 400 模型或接口不支持图片输入"}
    out2 = ctx.tools["px_shot_see"]["fn"]({"path": str(img)})
    assert out2["ok"] is False and "DeepSeek 识图失败" in out2["summary"]
    assert "看图" in ctx.tools["px_shot_ocr"]["description"]
