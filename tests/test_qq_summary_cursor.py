# -*- coding: utf-8 -*-
import importlib.util
import json
import types
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1] / "plugins" / "qq" / "plugin.py"
spec = importlib.util.spec_from_file_location("qq_summary_under_test", PLUGIN)
qq = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qq)


def make_msg(mid, ts, text=None, name="同学"):
    return {
        "message_id": mid,
        "time": ts,
        "sender": {"nickname": name, "user_id": 1000 + int(mid)},
        "message": [{"type": "text", "data": {"text": text or ("消息%s" % mid)}}],
    }


def test_normalize_sorts_dedupes_and_supports_ms_timestamp():
    data = {"messages": [
        make_msg(2, 2000),
        make_msg(1, 1000),
        make_msg(2, 2000, "重复"),
        {"message_id": 3, "timestamp": 3000000000000, "raw_message": "毫秒时间"},
    ]}
    msgs = qq.normalize_qq_messages(data)
    assert [m["id"] for m in msgs] == ["1", "2", "3"]
    assert msgs[2]["time"] == 3000000000


def test_initial_window_uses_recent_limit_without_cursor():
    msgs = [make_msg(i, i * 10) for i in range(1, 61)]
    sel = qq.select_summary_window(msgs, None, 50)
    assert sel["initial"] is True
    assert sel["committable"] is True
    assert len(sel["items"]) == 50
    assert qq.qq_msg_id(sel["items"][0]) == "11"
    assert qq.qq_msg_id(sel["items"][-1]) == "60"


def test_incremental_window_only_returns_messages_after_cursor():
    msgs = [make_msg(i, i * 10) for i in range(1, 8)]
    cursor = {"lastMessageId": "3", "lastTime": 30}
    sel = qq.select_summary_window(msgs, cursor, 50)
    assert sel["gap"] is False
    assert [qq.qq_msg_id(m) for m in sel["items"]] == ["4", "5", "6", "7"]


def test_missing_old_cursor_outside_window_is_gap_and_not_committable():
    old = {"lastMessageId": "1", "lastTime": 10}
    latest = [make_msg(100 + i, 1000 + i * 10) for i in range(50)]
    sel = qq.select_summary_window(latest, old, 50)
    assert sel["gap"] is True
    assert sel["committable"] is False
    assert len(sel["items"]) == 50


def test_time_fallback_when_cursor_id_recalled_but_time_in_window():
    msgs = [make_msg(i, i * 10) for i in range(4, 8)]
    cursor = {"lastMessageId": "recalled", "lastTime": 40}
    sel = qq.select_summary_window(msgs, cursor, 50)
    assert sel["cursorFound"] is False
    assert sel["timeFallback"] is True
    assert [qq.qq_msg_id(m) for m in sel["items"]] == ["4", "5", "6", "7"]


def test_cursor_store_commit_and_gap_acknowledgement(tmp_path):
    store = qq.QQSummaryCursorStore(tmp_path / "cursors.json")
    key = qq.QQSummaryCursorStore.key("group", "g1")
    gap_sel = {"items": [make_msg(200, 2000)], "gap": True}
    token = store.issue(key, gap_sel)

    try:
        store.commit(token)
        assert False, "缺口批次不应在未确认时提交"
    except ValueError:
        pass
    assert store.get(key) is None

    cur = store.commit(token, allow_gap=True)
    assert cur["lastMessageId"] == "200"
    assert json.loads((tmp_path / "cursors.json").read_text("utf-8"))["cursors"][key]


class FakeQQCtx:
    def __init__(self, tmp_path, messages):
        self.cfg = {"readOnly": False, "api": "http://127.0.0.1:3000", "port": 8720}
        self.messages = messages
        self.actions = []
        self.tools = {}
        self.host = types.SimpleNamespace(settings_path=tmp_path / "plugins.json")

    def get_cfg(self):
        return self.cfg

    def set_cfg(self, patch):
        self.cfg.update(patch)

    def register_tool(self, name, desc, schema, fn):
        self.tools[name] = fn

    def on_reply(self, fn):
        self.reply = fn

    def run_http(self, port, handler):
        self.handler = handler
        return port

    def http_post(self, url, body, headers=None, timeout=10):
        action = url.rsplit("/", 1)[-1]
        self.actions.append(action)
        if action in ("get_group_msg_history", "get_friend_msg_history"):
            return {"status": "ok", "retcode": 0, "data": {"messages": self.messages}}
        return {"status": "ok", "retcode": 0, "data": {}}


def setup_ctx(tmp_path, messages):
    ctx = FakeQQCtx(tmp_path, messages)
    qq.setup(ctx)
    return ctx


def test_summary_workflow_commits_only_after_token(tmp_path):
    ctx = setup_ctx(tmp_path, [make_msg(1, 10), make_msg(2, 20)])
    cursor_file = tmp_path / "qq_summary_cursors.json"

    first = ctx.tools["qq_summary_new"]({"kind": "group", "id": "g1"})
    assert first["ok"] is True
    assert first["count"] == 2
    assert first["commitAllowed"] is True
    assert first["commitToken"]
    assert not cursor_file.exists()

    committed = ctx.tools["qq_summary_commit"]({"token": first["commitToken"]})
    assert committed["ok"] is True
    saved = json.loads(cursor_file.read_text("utf-8"))
    assert saved["cursors"]["group:g1"]["lastMessageId"] == "2"

    ctx.messages = [make_msg(1, 10), make_msg(2, 20), make_msg(3, 30)]
    second = ctx.tools["qq_summary_new"]({"kind": "group", "id": "g1"})
    assert second["count"] == 1
    assert "消息3" in second["summary"]
    ctx.tools["qq_summary_commit"]({"token": second["commitToken"]})

    # 群和私聊游标隔离；私聊也在总结成功并提交后才落水位。
    private = ctx.tools["qq_summary_new"]({"kind": "private", "id": "u1"})
    assert private["initial"] is True
    ctx.tools["qq_summary_commit"]({"token": private["commitToken"]})
    cursors = json.loads(cursor_file.read_text("utf-8"))["cursors"]
    assert "group:g1" in cursors and "private:u1" in cursors


def test_plain_history_does_not_commit_summary_cursor(tmp_path):
    ctx = setup_ctx(tmp_path, [make_msg(1, 10)])
    result = ctx.tools["qq_history"]({"kind": "group", "id": "g1"})
    assert result["ok"] is True
    assert not (tmp_path / "qq_summary_cursors.json").exists()


def test_gap_tool_requires_explicit_acknowledgement(tmp_path):
    ctx = setup_ctx(tmp_path, [make_msg(1, 10)])
    first = ctx.tools["qq_summary_new"]({"kind": "group", "id": "g1"})
    ctx.tools["qq_summary_commit"]({"token": first["commitToken"]})

    ctx.messages = [make_msg(100 + i, 1000 + i * 10) for i in range(50)]
    gap = ctx.tools["qq_summary_new"]({"kind": "group", "id": "g1"})
    assert gap["gap"] is True
    assert gap["commitAllowed"] is False

    blocked = ctx.tools["qq_summary_commit"]({"token": gap["commitToken"]})
    assert blocked["ok"] is False
    assert "缺口" in blocked["summary"]

    allowed = ctx.tools["qq_summary_commit"]({
        "token": gap["commitToken"], "acknowledgeGap": True})
    assert allowed["ok"] is True


def test_mark_read_actions_remain_blacklisted():
    for action in qq.BLACKLIST_ACTIONS:
        assert action.startswith(("mark_", "_mark", "api/mark"))
    assert "mark_group_msg_as_read" in qq.BLACKLIST_ACTIONS
