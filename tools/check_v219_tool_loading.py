# -*- coding: utf-8 -*-
"""v219：工具加载四优化 + PowerShell 清洗 + 课表不重复入账 的静态/纯函数自检。"""
from __future__ import annotations

import ast
import importlib
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
tc = importlib.import_module("tool_catalog")

MAIN = (ROOT / "main.py").read_text("utf-8")
PROC = (ROOT / "proc_manager.py").read_text("utf-8")
APPJS = (ROOT / "app.js").read_text("utf-8")
INDEX = (ROOT / "index.html").read_text("utf-8")


def _agent_tools():
    """从 AST 安全提取 AGENT_TOOLS 的 (name, description, parameters)，不 import main。"""
    tree = ast.parse(MAIN)
    tools = []
    for node in ast.walk(tree):
        val = None
        targets = []
        if isinstance(node, ast.Assign):
            targets, val = node.targets, node.value
        elif isinstance(node, ast.AugAssign):
            targets, val = [node.target], node.value
        else:
            continue
        if not any(isinstance(t, ast.Name) and t.id == "AGENT_TOOLS" for t in targets):
            continue
        try:
            lit = ast.literal_eval(val)
        except Exception:
            continue
        if isinstance(lit, list):
            for spec in lit:
                fn = (spec or {}).get("function") if isinstance(spec, dict) else None
                n = (fn or {}).get("name")
                if n:
                    tools.append({
                        "type": "function",
                        "function": {
                            "name": str(n),
                            "description": str((fn or {}).get("description") or ""),
                            "parameters": (fn or {}).get("parameters") or {},
                        },
                    })
    seen, uniq = set(), []
    for s in tools:
        n = s["function"]["name"]
        if n not in seen:
            seen.add(n)
            uniq.append(s)
    return uniq


SPECS = _agent_tools()
NAMES = tc.names_of(SPECS)


def test_catalog_compact():
    text = tc.compact_catalog(SPECS)
    assert len(NAMES) >= 60, NAMES
    assert len(text) < 1300, len(text)  # 旧版约 2500，压缩一半以上
    for pin in ("day_log", "day_report", "day_brief"):
        assert pin in text
    # 低频工具不应逐个出现在闲聊短目录
    assert "mistake_quiz" not in text
    assert "jwgl_refresh" not in text
    # 分组折叠行存在
    assert "学习" in text and "系统" in text
    assert "不要回答“我没有工具" in text
    print("[1] 闲聊短目录 %d 工具压缩到 %d 字符，高频点名+分组折叠" % (len(NAMES), len(text)))


def test_names_consistency():
    missing = [n for n in tc.CHAT_PINNED if n not in NAMES]
    assert not missing, missing
    missing_core = [n for n in tc.CORE_AGENT if n not in NAMES]
    assert not missing_core, missing_core
    print("[2] PIN/CORE 引用的工具名全部存在于 AGENT_TOOLS")


def test_grouping():
    assert tc.group_of("todo_add") == "待办与计划"
    assert tc.group_of("day_log") == "学习、专注与周报"
    assert tc.group_of("jwgl_open") == "课表与教务"
    assert tc.group_of("qq_send") == "其他"  # 插件工具不在内置前缀，归其他不报错
    counts = tc.group_counts(SPECS)
    assert sum(counts.values()) == len(NAMES)
    print("[3] 分组覆盖全部工具：", dict(counts))


def test_progressive_selection():
    assert len(SPECS) > tc.PROGRESSIVE_THRESHOLD
    # 大集合 + 渐进：首轮只给 CORE∩集合，且含 describe 由 main 追加（这里只测 select）
    first = tc.select_agent_tools(SPECS, set(), progressive=True,
                                  core=tc.CORE_AGENT)
    first_names = set(tc.names_of(first))
    assert "day_log" in first_names and "todo_add" in first_names
    assert "mistake_quiz" not in first_names
    assert "jwgl_refresh" not in first_names
    assert len(first_names) <= len(tc.CORE_AGENT)
    # 激活后扩容
    activated = {"mistake_quiz"}
    second = tc.select_agent_tools(SPECS, activated, progressive=True, core=tc.CORE_AGENT)
    assert "mistake_quiz" in tc.names_of(second)
    # 窄集合 / 后台非渐进：原样全给
    small = SPECS[:5]
    assert len(tc.select_agent_tools(small, set(), progressive=True)) == 5
    assert len(tc.select_agent_tools(SPECS, set(), progressive=False)) == len(SPECS)
    print("[4] 渐进选择：首轮 %d 个，激活后扩容；小集合/后台全量" % len(first))


def test_describe():
    r = tc.describe_result(SPECS, names=["mistake_add"])
    assert r["ok"] and r["activated"] == ["mistake_add"]
    assert r["tools"][0]["parameters"] is not None
    rq = tc.describe_result(SPECS, query="错题")
    assert rq["candidates"], "query 应检索到错题工具"
    assert any(c["name"].startswith("mistake") for c in rq["candidates"])
    rm = tc.describe_result(SPECS, names=["not_exist_tool"])
    assert rm["missing"] == ["not_exist_tool"]
    print("[5] tool_describe 按名返回参数 / 按词检索 / 缺失提示 正确")


def test_clean_clixml():
    sample = (
        "退出码 0；\n"
        "#< CLIXML\n"
        '<Objs Version="1.1.0.1" xmlns="http://schemas.microsoft.com/powershell/2004/04">'
        '<Obj S="progress" RefId="0"><TN RefId="0"><T>System.Management.Automation.PSCustomObject</T></TN>'
        "<MS><I64 N=\"PercentComplete\">100</I64></MS></Obj></Objs>\n"
        '{"courses":[{"name":"离散"}]}\n'
    )
    out = tc.clean_ps_output(sample)
    assert "CLIXML" not in out and "<Objs" not in out and "System.Management" not in out
    assert "退出码 0" in out and "离散" in out
    # 无噪声文本原样保留（仅去尾部空白）
    assert tc.clean_ps_output("hello\n") == "hello"
    print("[6] CLIXML/进度 XML 被剥离且正常 JSON/退出码保留")


def test_wiring():
    assert re.search(r"APP_VERSION = 'v(\d+)'", MAIN)
    assert int(re.search(r"APP_VERSION = 'v(\d+)'", MAIN).group(1)) >= 219
    assert "import tool_catalog as tcatalog" in MAIN
    assert "def _inject_system_prefix" in MAIN
    # 闲聊目录走前置稳定块
    sw = MAIN[MAIN.find("def _stream_worker"):MAIN.find("def agent_chat")]
    assert "_inject_system_prefix(messages, self._tool_catalog_brief())" in sw
    # Agent 循环渐进披露
    aw = MAIN[MAIN.find("def _agent_worker"):MAIN.find("def usage_summary")]
    assert "describe_tool_spec()" in aw and "describe_result(" in aw
    assert "tcatalog.DESCRIBE_TOOL_NAME" in aw and "activated.add" in aw
    assert "STABLE_AGENT_RULES" in aw and "pool_hint(" in aw
    # 课表不重复入账写进工具描述
    assert "切勿把课表时段再填进 study_min" in MAIN
    assert "不要用 shell 翻 data.json/domain.db" in MAIN
    # PowerShell 治本 + 兜底清洗
    assert "$ProgressPreference='SilentlyContinue'" in PROC
    assert "clean_ps_output" in PROC
    # 前端旧推脱文案移除、缓存递增
    assert "手上没有工具，改不了数据" not in APPJS
    mb = re.search(r"app\.js\?b=(\d+)", INDEX)
    assert mb and int(mb.group(1)) >= 298
    print("[7] main/proc/app/index 接线与缓存号正确")


if __name__ == "__main__":
    test_names_consistency()
    test_grouping()
    test_catalog_compact()
    test_progressive_selection()
    test_describe()
    test_clean_clixml()
    test_wiring()
    print("V219_TOOL_LOADING_CHECK_OK")
