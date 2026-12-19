# -*- coding: utf-8 -*-
"""DeepSeek Search 首选源与静默回退测试；全程不访问真实网络。"""
import io
import json
import urllib.error

import main


class _FakeResp:
    def __init__(self, payload):
        self._buf = io.BytesIO(json.dumps(payload, ensure_ascii=False).encode("utf-8"))

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self._buf.close()

    def read(self):
        return self._buf.read()


def _api():
    api = object.__new__(main.Api)
    api._secret_key = lambda: "model-secret"
    return api


def test_deepseek_search_maps_results_and_uses_model_key(monkeypatch):
    captured = {}

    def fake_urlopen(req, timeout):
        captured["url"] = req.full_url
        captured["auth"] = req.headers.get("Authorization")
        captured["body"] = json.loads(req.data.decode("utf-8"))
        return _FakeResp({"results": [{
            "title": "DeepSeek 文档",
            "url": "https://example.test/doc",
            "snippet": "短摘要",
            "summary": "长摘要优先",
            "content": "正文内容",
        }]})

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    api = _api()
    items, status = api._deepseek_search(
        "DeepSeek search", 3, 1,
        {"deepseekSearch": True, "searchBase": "https://search.example/"})

    assert status == "ok"
    assert captured["url"] == "https://search.example/v1/tools/search"
    assert captured["auth"] == "Bearer model-secret"
    assert captured["body"] == {
        "query": "DeepSeek search", "count": 3,
        "need_content": True, "ori_question": "DeepSeek search",
    }
    assert items[0]["title"] == "DeepSeek 文档"
    assert items[0]["snippet"] == "长摘要优先"
    assert items[0]["excerpt"] == "正文内容"


def test_deepseek_http_error_returns_category_without_key(monkeypatch):
    def fake_urlopen(req, timeout):
        raise urllib.error.HTTPError(
            req.full_url, 401, "Unauthorized", {}, io.BytesIO(b"{}"))

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    api = _api()
    items, status = api._deepseek_search("q", 5, 0, {"searchKey": "must-not-leak"})
    assert items == []
    assert status == "deepseek_http_401"


def test_web_search_falls_back_to_bing_and_keeps_source(monkeypatch):
    api = _api()
    monkeypatch.setattr(api, "_deepseek_search", lambda *a: ([], "deepseek_http_429"))
    monkeypatch.setattr(main, "_bing_search", lambda q, n: [{
        "title": "Bing 结果", "url": "https://bing.example/a", "snippet": "ok"}])

    result = api._web_search(
        {"query": "测试", "n": 3},
        {"deepseekSearch": False, "searx": ""})

    assert result["ok"] is True
    assert result["data"]["src"] == "bing"
    assert result["data"]["items"][0]["url"] == "https://bing.example/a"
