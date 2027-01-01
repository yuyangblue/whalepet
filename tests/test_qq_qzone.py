# -*- coding: utf-8 -*-
"""QQ 空间指定他人/自己 QQ 号的读取回归。"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

PLUGIN = Path(__file__).resolve().parents[1] / "plugins" / "qq" / "plugin.py"
spec = importlib.util.spec_from_file_location("qq_plugin_qzone_test", PLUGIN)
qq = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qq)


class FakeResp:
    status = 200

    def __init__(self, payload):
        raw = ("_preloadCallback(%s);" % json.dumps(payload, ensure_ascii=False)).encode("utf-8")
        self._raw = raw

    def read(self, *args, **kwargs):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FakeCtx:
    def __init__(self, my_id="10001"):
        self.my_id = str(my_id)
        self.tools = {}
        self.calls = []

    def get_cfg(self):
        return {"api": "http://127.0.0.1:3000", "port": 8720, "readOnly": True}

    def set_cfg(self, patch):
        pass

    def register_tool(self, name, desc, schema, fn):
        self.tools[name] = {"desc": desc, "schema": schema, "fn": fn}

    def on_reply(self, fn):
        pass

    def run_http(self, port, handler, host="127.0.0.1"):
        return int(port)

    def http_post(self, url, params, headers=None, timeout=10):
        action = str(url).rstrip("/").rsplit("/", 1)[-1]
        self.calls.append(action)
        if action == "get_login_info":
            data = {"user_id": self.my_id, "nickname": "测试号"}
        elif action == "get_cookies":
            data = {"cookies": "p_skey=pskey; skey=skey; p_uin=o%s" % self.my_id,
                    "bkn": "999999"}
        elif action == "get_friend_list":
            data = [
                {"user_id": 20002, "nickname": "张三", "remark": "老张"},
                {"user_id": 40004, "nickname": "张三丰", "remark": ""},
            ]
        else:
            data = {}
        return {"status": "ok", "retcode": 0, "data": data}


def setup_qzone(monkeypatch, responses):
    captured = []

    def fake_urlopen(req, timeout=12):
        q = parse_qs(urlparse(req.full_url).query)
        uin = (q.get("uin") or [""])[0]
        g_tk = (q.get("g_tk") or [""])[0]
        captured.append({"uin": uin, "g_tk": g_tk, "url": req.full_url,
                         "cookie": req.headers.get("Cookie", "")})
        payload = responses.get(uin, {"code": 0})
        return FakeResp(payload)

    monkeypatch.setattr(qq.urllib.request, "urlopen", fake_urlopen)
    ctx = FakeCtx()
    qq.setup(ctx)
    tool = ctx.tools["qq_qzone"]
    return ctx, tool, captured


def test_qzone_tool_exposes_uin_and_reads_self(monkeypatch):
    responses = {
        "10001": {"code": 0, "msglist": [{
            "content": "自己的说说", "createTime": "2026-12-20", "name": "我",
            "pic": ["a.jpg", "b.jpg"], "commentlist": [],
        }]},
    }
    ctx, tool, captured = setup_qzone(monkeypatch, responses)
    props = tool["schema"]["properties"]
    assert "uin" in props and "QQ" in props["uin"]["description"]
    out = tool["fn"]({})
    assert out["ok"] is True
    assert "自己的空间动态 1 条" in out["summary"] and "自己的说说 [图×2]" in out["summary"]
    assert captured[0]["uin"] == "10001"
    # 仍然优先用 p_skey 现算 g_tk，不用协议端 bkn
    assert captured[0]["g_tk"] == str(qq.gtk("pskey")) != "999999"


def test_qzone_image_urls_from_pic_objects():
    pic = [
        {"url1": "https://a.example/1.jpg?x=1&amp;y=2", "url3": "//big.example/1.jpg"},
        "https://b.example/2.jpg",
        {"url": "https://a.example/1.jpg?x=1&y=2"},
        {"file": "not-a-url"},
    ]
    urls = qq.qzone_image_urls(pic)
    assert len(urls) == 3
    assert urls[0] == "https://big.example/1.jpg"
    assert "https://b.example/2.jpg" in urls
    assert "https://a.example/1.jpg?x=1&y=2" in urls
    assert qq.qzone_image_urls({"url1": "https://x.example/only.jpg"}) == ["https://x.example/only.jpg"]


def test_qzone_tool_returns_image_links_for_seeing(monkeypatch):
    responses = {"10001": {"code": 0, "msglist": [{
        "content": "带图的说说", "createTime": "2026-12-20", "name": "我",
        "pic": [{"url1": "https://img.example/a.jpg"}, {"url2": "https://img.example/b.jpg"}],
        "commentlist": [],
    }]}}
    _, tool, _ = setup_qzone(monkeypatch, responses)
    out = tool["fn"]({})
    assert out["ok"] is True
    assert out["data"]["images"] == ["https://img.example/a.jpg", "https://img.example/b.jpg"]
    assert out["data"]["feeds"][0]["images"] == out["data"]["images"]
    assert "图片链接" in out["summary"]
    assert "px_shot_see" in tool["desc"]


def test_qzone_tool_reads_other_uin(monkeypatch):
    responses = {
        "20002": {"code": 0, "msglist": [{
            "content": "朋友的说说", "createTime": "2026-12-19", "name": "朋友",
            "commentlist": [{"content": "赞"}],
        }]},
    }
    _, tool, captured = setup_qzone(monkeypatch, responses)
    out = tool["fn"]({"uin": "20002", "count": 5})
    assert out["ok"] is True
    assert captured[0]["uin"] == "20002"
    assert "QQ 20002 的空间动态 1 条" in out["summary"]
    assert "朋友的说说 [评1]" in out["summary"]


def test_qzone_tool_private_space_is_readable_error(monkeypatch):
    responses = {
        "30003": {"code": -110, "message": "对不起,主人设置保密,您没有权限查看"},
    }
    _, tool, captured = setup_qzone(monkeypatch, responses)
    out = tool["fn"]({"uin": "30003"})
    assert out["ok"] is False
    assert captured[0]["uin"] == "30003"
    assert "访问权限" in out["summary"] and "看不到" in out["summary"]


def test_qzone_tool_rejects_unknown_and_empty_feed(monkeypatch):
    responses = {"20002": {"code": 0}}
    _, tool, captured = setup_qzone(monkeypatch, responses)
    bad = tool["fn"]({"uin": "查无此人"})
    assert bad["ok"] is False and "没在好友里找到" in bad["summary"]
    assert captured == []
    empty = tool["fn"]({"uin": "20002"})
    assert empty["ok"] is True
    assert "QQ 20002 的空间最近没有可见动态" in empty["summary"]


def test_qzone_tool_resolves_friend_remark_or_nickname(monkeypatch):
    responses = {
        "20002": {"code": 0, "msglist": [{"content": "朋友的说说", "name": "张三"}]},
    }
    _, tool, captured = setup_qzone(monkeypatch, responses)
    out = tool["fn"]({"uin": "张三"})
    assert out["ok"] is True and "QQ 20002 的空间动态 1 条" in out["summary"]
    assert captured[0]["uin"] == "20002"
    out2 = tool["fn"]({"uin": "老张"})
    assert out2["ok"] is True and captured[1]["uin"] == "20002"


def test_qzone_tool_expired_login_hint(monkeypatch):
    responses = {"20002": {"code": -3000, "message": "请先登录"}}
    _, tool, _ = setup_qzone(monkeypatch, responses)
    out = tool["fn"]({"uin": "20002"})
    assert out["ok"] is False and "登录态无效" in out["summary"]


def test_qzone_cookies_direct_client_not_logged_in_hint(monkeypatch):
    # v240：协议端离线时不能再把 get_cookies 失败说成“缺空间 Cookie 要手贴”
    ctx, tool, _ = setup_qzone(monkeypatch, {})
    def fake_post(url, params, headers=None, timeout=10):
        if str(url).endswith("/get_cookies"):
            return {"status": "failed", "retcode": 1,
                    "message": "Direct client not logged in", "data": None}
        return FakeCtx().http_post(url, params, headers, timeout)
    monkeypatch.setattr(ctx, "http_post", fake_post)
    out = tool["fn"]({"uin": "10001"})
    assert out["ok"] is False
    assert "协议端当前未登录或连接已断开" in out["summary"]
    assert "不用手动粘贴 Cookie" in out["summary"]
    assert "Direct client not logged in" in out["summary"]


def test_status_does_not_call_offline_client_missing_cookie(monkeypatch):
    ctx, _tool, _ = setup_qzone(monkeypatch, {})
    def fake_post(url, params, headers=None, timeout=10):
        if str(url).endswith("/get_cookies"):
            return {"status": "failed", "retcode": 1,
                    "message": "Direct client not logged in", "data": None}
        return FakeCtx().http_post(url, params, headers, timeout)
    monkeypatch.setattr(ctx, "http_post", fake_post)
    out = ctx.tools["qq_status"]["fn"]({})
    assert out["ok"] is True
    assert "协议端未登录/连接已断开" in out["summary"]
    assert "不是缺空间 Cookie" in out["summary"]
    # 不应再把“再去配置 qzoneCookie”当首要建议
    assert "可在 qzoneCookie 配置浏览器 Cookie" not in out["summary"]
