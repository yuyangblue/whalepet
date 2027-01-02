# -*- coding: utf-8 -*-
"""P2 插件工具：web_search 回退与 note_append 审批落盘。"""
import json
from chat import agent_tools



def _patch_urlopen(monkeypatch, handler):
    class _Resp:
        def __init__(self, blob):
            self.blob = blob

        def read(self, _n=None):
            return self.blob

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    monkeypatch.setattr(agent_tools.urllib.request, "urlopen",
                        lambda req, timeout=None: _Resp(handler(req.full_url)))


def test_web_search_uses_searx_and_falls_back_to_bing(monkeypatch, tmp_path):
    runner = agent_tools.ToolRunner(tmp_path, "tok")
    runner.cfg["searx"] = "http://127.0.0.1:8080"

    def handler(url):
        if "127.0.0.1:8080" in url:
            return json.dumps({"results": [
                {"title": "SearX 结果", "url": "https://a.test/1", "content": "摘要"},
            ]}).encode("utf-8")
        return ('<li class="b_algo"><h2><a href="https://b.test/2">Bing 结果</a></h2>'
                '<p>Bing 摘要</p></li>').encode('utf-8')

    _patch_urlopen(monkeypatch, handler)
    ok = runner.run("web_search", {"query": "测试"})
    assert ok["ok"] and ok["data"]["source"] == "searx"
    assert ok["data"]["items"][0]["title"] == "SearX 结果"

    def down(url):
        if "127.0.0.1:8080" in url:
            raise OSError("searx down")
        return handler(url)

    _patch_urlopen(monkeypatch, down)
    fb = runner.run("web_search", {"query": "测试", "n": 2})
    assert fb["ok"] and fb["data"]["source"] == "bing"
    assert fb["data"]["items"][0]["title"] == "Bing 结果"


def test_note_append_requires_approve_and_writes_inbox(tmp_path):
    runner = agent_tools.ToolRunner(tmp_path, "tok")
    runner.cfg["roots"] = [str(tmp_path)]
    pending = runner.run("note_append", {"text": "记一件事", "title": "测试"})
    assert pending["ok"] is False and pending["need_approve"] is True
    assert not (tmp_path / "inbox").exists()

    done = runner.exec_action("note_append", {"text": "记一件事", "title": "测试/笔记"})
    assert done["ok"] is True
    files = list((tmp_path / "inbox").glob("*.md"))
    assert len(files) == 1
    assert "记一件事" in files[0].read_text(encoding="utf-8")
    assert "/" not in files[0].name


def test_checkin_plugin_tools_run_directly_others_need_approve(tmp_path):
    class FakeHost:
        def __init__(self):
            self.calls = []

        def tool_specs(self):
            return []

        def has_tool(self, name):
            return name in ("px_ai_checkin_run", "px_ai_checkin_last", "px_other_tool")

        def call_tool(self, name, args):
            self.calls.append((name, args))
            return {"ok": True, "summary": "执行了 " + name}

    host = FakeHost()
    runner = agent_tools.ToolRunner(tmp_path, "tok", plugin_host=host)
    last = runner.run("px_ai_checkin_last", {})
    assert last["ok"] is True and "px_ai_checkin_last" in last["summary"]
    run = runner.run("px_ai_checkin_run", {"claim": True})
    assert run["ok"] is True and "px_ai_checkin_run" in run["summary"]
    other = runner.run("px_other_tool", {})
    assert other["ok"] is False and other["need_approve"] is True
    assert [c[0] for c in host.calls] == ["px_ai_checkin_last", "px_ai_checkin_run"]


def test_pet_only_gets_readonly_checkin_plan_tools(tmp_path):
    """按计划打卡（订计划/勾步骤）只给外部 AI；桌宠内置只给只读查询工具。"""
    runner = agent_tools.ToolRunner(tmp_path, "tok")
    names = [s["function"]["name"] for s in runner.specs()]
    assert "checkin_list" in names and "checkin_detail" in names
    assert "checkin_plan" not in names and "checkin_step" not in names
    for bad in ("checkin_plan", "checkin_step"):
        res = runner.run(bad, {"id": "x", "plan": ["a"]})
        assert res["ok"] is False and "未知工具" in res["summary"]

    calls = []
    runner._study = lambda path, query=None: (calls.append((path, query)), {"ok": True})[1]
    assert runner.run("checkin_detail", {"keyword": "背单词"})["ok"] is True
    assert calls[-1] == ("/api/study/checkin/detail", {"keyword": "背单词"})
    assert runner.run("checkin_list", {})["ok"] is True
    assert calls[-1][0] == "/api/study/checkin"

    spec = next(s for s in agent_tools.TOOL_SPECS if s["function"]["name"] == "checkin_list")
    desc = spec["function"]["description"]
    assert "只读查询" in desc and "计划步骤" in desc
