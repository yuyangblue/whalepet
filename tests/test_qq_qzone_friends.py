# -*- coding: utf-8 -*-
"""v245：QQ 空间好友动态（feeds3_html_more）解析/工具与 QQ 群免打扰工具回归。"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import agent_tool_router

PLUGIN = Path(__file__).resolve().parents[1] / "plugins" / "qq" / "plugin.py"
spec = importlib.util.spec_from_file_location("qq_plugin_friends_test", PLUGIN)
qq = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qq)


class RawResp:
    status = 200

    def __init__(self, body):
        self._raw = body.encode("utf-8") if isinstance(body, str) else body

    def read(self, *args, **kwargs):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


SAMPLE_JS = r"""_Callback({
"code":0,"subcode":0,"message":"",
"data":{main:{hasMoreFeeds:true,icGroupData:[],hidedNameList:[]},data:[
{ver:'1',appid:'311',typeid:'0',uin:'3273627671',nickname:'\u73de\u73c8\u5c71\uff08\u6b66\u5927\uff09\u4e07\u80fd\u5899',remark:'',abstime:'1797823534',feedstime:'12-21 11:24',html:'\x3Cdiv class="f-single"\x3E\x3Cdiv class="img-box"\x3E\x3Ca class="img-item"\x3E\x3Cimg src="https:\/\/a1.qpic.cn\/psc?x=1&amp;y=2"\x3E\x3C\/a\x3E\x3C\/div\x3E\x3Cdiv class="f-info"\x3E\u6295\u7a3f\u6765\u5566\u6765\u5566\x3C\/div\x3E\x3Cdiv class="comments"\x3E\u8fd9\u6761\u8bc4\u8bba\u4e0d\u8fdb\u6b63\u6587\x3C\/div\x3E\x3C\/div\x3E'},
{ver:'1',appid:'311',uin:'1043824578',nickname:'大肥鱼爱吃饭',abstime:'1797815760',html:'\x3Cdiv class="f-single"\x3E\x3Cdiv class="txt-box"\x3E\u4eca\u5929\u5403\u4e86\u4ec0\u4e48\x3Cbr\x3E\u597d\u5403\x3C\/div\x3E\x3C\/div\x3E'},
{ver:'1',appid:'6600',uin:'0',nickname:'',html:'\x3Cdiv\x3E\u5e7f\u544a\x3C\/div\x3E'}
]}});"""


def test_parse_qzone_friends_js_literal_extracts_text_images_and_skips_ads():
    feeds, err = qq.parse_qzone_friends(SAMPLE_JS)
    assert err == ""
    assert len(feeds) == 2
    a = feeds[0]
    assert a["uin"] == "3273627671"
    assert "珞珈山" in a["name"]
    assert a["text"] == "投稿来啦来啦"
    assert "评论不进正文" not in a["text"]
    assert a["images"] == ["https://a1.qpic.cn/psc?x=1&y=2"]
    assert a["time"].startswith("12-21")
    b = feeds[1]
    assert b["name"] == "大肥鱼爱吃饭"
    assert b["text"] == "今天吃了什么 好吃"
    assert b["images"] == []


def test_parse_qzone_friends_accepts_jsonp_json_too():
    payload = {
        "code": 0,
        "data": {"main": {}, "data": [
            {"uin": "20002", "nickname": "张三", "abstime": "1797815760",
             "html": '<div class="txt-box">JSON 格式也说一句</div>'},
        ]},
    }
    feeds, err = qq.parse_qzone_friends("_Callback(%s);" % json.dumps(payload, ensure_ascii=False))
    assert err == ""
    assert len(feeds) == 1
    assert feeds[0]["name"] == "张三"
    assert feeds[0]["text"] == "JSON 格式也说一句"


class FakeCtx:
    def __init__(self, cfg=None, groups=None):
        self.cfg = {
            "api": "http://127.0.0.1:3000", "port": 8720, "readOnly": True,
            "muteGroups": "", "muteAllGroups": False, "muteAtAllBypass": False,
        }
        if cfg:
            self.cfg.update(cfg)
        self.groups = groups or []
        self.tools = {}
        self.http_calls = []

    def get_cfg(self):
        return dict(self.cfg)

    def set_cfg(self, patch):
        self.cfg.update(patch)

    def register_tool(self, name, desc, schema, fn):
        self.tools[name] = {"desc": desc, "schema": schema, "fn": fn}

    def on_reply(self, fn):
        pass

    def run_http(self, port, handler, host="127.0.0.1"):
        return int(port)

    def http_post(self, url, params, headers=None, timeout=10):
        action = str(url).rstrip("/").rsplit("/", 1)[-1]
        self.http_calls.append(action)
        if action == "get_login_info":
            data = {"user_id": 10001, "nickname": "测试号"}
        elif action == "get_cookies":
            data = {"cookies": "p_skey=pskey; skey=skey; p_uin=o10001", "bkn": "999999"}
        elif action == "get_group_list":
            data = self.groups
        else:
            data = {}
        return {"status": "ok", "retcode": 0, "data": data}


def test_qzone_friends_tool_reads_friend_feed(monkeypatch):
    seen = []

    def fake_urlopen(req, timeout=15):
        seen.append({"url": req.full_url, "cookie": req.headers.get("Cookie", "")})
        return RawResp(SAMPLE_JS)

    monkeypatch.setattr(qq.urllib.request, "urlopen", fake_urlopen)
    ctx = FakeCtx()
    qq.setup(ctx)
    tool = ctx.tools["qq_qzone_friends"]
    assert "好友动态" in tool["desc"] and "qq_qzone" in tool["desc"]
    out = tool["fn"]({"count": 10})
    assert out["ok"] is True
    q = parse_qs(urlparse(seen[0]["url"]).query)
    assert "feeds3_html_more" in seen[0]["url"]
    assert q["uin"] == ["10001"]
    assert q["g_tk"] == [str(qq.gtk("pskey"))] != ["999999"]
    assert "skey=pskey" in seen[0]["cookie"]
    assert "QQ 空间好友最近动态 2 条" in out["summary"]
    assert "珞珈山" in out["summary"] and "大肥鱼爱吃饭" in out["summary"]
    assert out["data"]["images"] == ["https://a1.qpic.cn/psc?x=1&y=2"]
    assert len(out["data"]["feeds"]) == 2


def test_qzone_friends_tool_reports_empty_and_parse_error(monkeypatch):
    ctx = FakeCtx()
    qq.setup(ctx)
    tool = ctx.tools["qq_qzone_friends"]
    monkeypatch.setattr(qq.urllib.request, "urlopen",
                        lambda req, timeout=15: RawResp("_Callback({\"code\":0,\"data\":{\"main\":{},\"data\":[]}});"))
    out = tool["fn"]({})
    assert out["ok"] is True and "没有可见" in out["summary"]
    monkeypatch.setattr(qq.urllib.request, "urlopen",
                        lambda req, timeout=15: RawResp("_Callback({code:-3000,message:'请先登录'});"))
    out = tool["fn"]({})
    assert out["ok"] is False and "code=-3000" in out["summary"]


def test_qq_mute_adds_removes_and_handles_all_groups_by_name():
    ctx = FakeCtx(cfg={"muteGroups": "555555"}, groups=[
        {"group_id": 1007681145, "group_name": "测试群"},
        {"group_id": 222222, "group_name": "测试群二号"},
    ])
    qq.setup(ctx)
    tool = ctx.tools["qq_mute"]
    assert "need_approve" not in tool["desc"]  # 描述常驻，确认卡由路由保证
    assert "qq_mute" in agent_tool_router.PLUGIN_CONFIRM
    assert "px_qq_mute" in agent_tool_router.PLUGIN_CONFIRM

    out = tool["fn"]({"group": "1007681145"})
    assert out["ok"] is True and "已把群 1007681145 加入免打扰" in out["summary"]
    assert ctx.cfg["muteGroups"] == "555555,1007681145"

    # 重复加入不重复写；按群名匹配
    out = tool["fn"]({"group": "测试群", "enable": True})
    assert out["ok"] is True and ctx.cfg["muteGroups"] == "555555,1007681145"

    out = tool["fn"]({"group": "1007681145", "enable": False})
    assert out["ok"] is True and "移出免打扰" in out["summary"]
    assert ctx.cfg["muteGroups"] == "555555"

    out = tool["fn"]({"all": True, "enable": True, "bypass_at_all": True})
    assert out["ok"] is True and ctx.cfg["muteAllGroups"] is True
    assert ctx.cfg["muteAtAllBypass"] is True
    assert "所有群的免打扰" in out["summary"]

    bad = tool["fn"]({"group": "不存在的群"})
    assert bad["ok"] is False and "没在 QQ 群列表里找到" in bad["summary"]
    before = dict(ctx.cfg)
    assert tool["fn"]({})["ok"] is False and ctx.cfg == before

    ctx2 = FakeCtx(groups=[
        {"group_id": 123456, "group_name": "同名群"},
        {"group_id": 654321, "group_name": "同名群"},
    ])
    qq.setup(ctx2)
    amb = ctx2.tools["qq_mute"]["fn"]({"group": "同名群"})
    assert amb["ok"] is False and "匹配到多个群" in amb["summary"]
    assert ctx2.cfg["muteGroups"] == ""
