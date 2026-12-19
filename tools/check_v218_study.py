# -*- coding: utf-8 -*-
"""v218：学习时长相加（上课/自述/专注）、学习记录意图与工具目录接线、今日全量待办、卡片换位。"""
from __future__ import annotations

import importlib
import pathlib
import re
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

ds_mod = importlib.import_module("domain_service")
DomainService = ds_mod.DomainService

MAIN = (ROOT / "main.py").read_text("utf-8")
APPJS = (ROOT / "app.js").read_text("utf-8")
PURE = (ROOT / "pure.js").read_text("utf-8")
INDEX = (ROOT / "index.html").read_text("utf-8")
CSS = (ROOT / "style.css").read_text("utf-8")


def _bare_service(courses_by_day, focus_rows, daylog):
    svc = DomainService.__new__(DomainService)

    def _map(name):
        return daylog if name == "daylog" else {}

    def _list(name):
        return focus_rows if name == "focus" else []

    def _courses(ds):
        return courses_by_day.get(ds, [])

    svc._map = _map
    svc._list = _list
    svc._courses_on_date = _courses
    return svc


def test_class_merge_and_total():
    # 2026-12-17 周四：09:50-11:25 与 09:50-12:15 重叠（调课/多周次），并集到 12:15=145 分；
    # 下午 14:05-15:40=95 分；上课合计 240。
    courses = {"2026-12-17": [
        {"name": "离散", "start": "09:50", "end": "11:25"},
        {"name": "离散", "start": "09:50", "end": "12:15"},
        {"name": "概率", "start": "14:05", "end": "15:40"},
    ]}
    focus = [
        {"d": "2026-12-17", "min": 25, "todo": "离散", "recall": "图论"},
        {"d": "2026-12-17", "min": 45, "todo": "刷题", "recall": ""},
    ]
    daylog = {"2026-12-17": {
        "id": "d1", "day": "2026-12-17", "study_min": 180, "play_min": 60,
        "topics": ["最小生成树", "最短路"], "note": "下午数据结构刷题",
    }}
    svc = _bare_service(courses, focus, daylog)
    rep = svc.day_report(scope="week", start="2026-12-17")
    assert rep["start"] == "2026-12-14" and rep["end"] == "2026-12-20"
    assert rep["class_min"] == 240, rep["class_min"]
    assert rep["focus_min"] == 70
    assert rep["study_min"] == 180 and rep["play_min"] == 60
    # 用户拍板：三类直接相加（课表内部重叠已去重）
    assert rep["total_min"] == 240 + 180 + 70, rep["total_min"]
    assert len(rep["calendar"]) == 7
    thu = next(x for x in rep["calendar"] if x["day"] == "2026-12-17")
    assert thu["class_min"] == 240 and thu["total_min"] == 490
    assert thu["topics"] == ["最小生成树", "最短路"] and "刷题" in thu["note"]
    assert len(rep["focus_rounds"]) == 2
    print("[1] 课表并集去重 + 上课/自述/专注直接相加 + 每日内容 正确")


def test_day_scope_empty_and_sum():
    svc = _bare_service({}, [], {})
    rep = svc.day_report(scope="day", day="2026-12-17")
    assert rep["empty"] is True and rep["total_min"] == 0
    print("[2] 空日安全返回")


def test_pure_intent_node():
    node = shutil.which("node") or r"E:\Nodejs\node.exe"
    if not pathlib.Path(node).exists():
        print("[3] 跳过 Node 实跑（未找到 node）")
        return
    script = (
        "const P=require(process.argv[1]);"
        "const recent='我今天学了多久，给我记一下学习时间';"
        "const cases=["
        "['我今天学了3小时离散','study'],"
        "['玩了一小时游戏','play'],"
        "['上午一个半、下午两个，晚上刷题','ctx'],"
        "['今天天气不错','none']"
        "];"
        "let ok=true;"
        "for(const [t,k] of cases){"
        " const r=P.studyLogIntent(t,{recent:k==='ctx'?recent:''});"
        " if(k==='none'){ if(r){console.error('误判',t,r);ok=false;} }"
        " else if(!r){console.error('未命中',t,k);ok=false;}"
        "}"
        "if(!P.escalateOnReply('我手上没工具，加不进去，只能先存着')){console.error('推脱未升级');ok=false;}"
        "console.log(ok?'NODE_STUDY_INTENT_OK':'NODE_STUDY_INTENT_FAIL');process.exit(ok?0:1);"
    )
    p = subprocess.run([node, "-e", script, str(ROOT / "pure.js")],
                       capture_output=True, text=True, timeout=30)
    assert p.returncode == 0, p.stdout + p.stderr
    assert "NODE_STUDY_INTENT_OK" in p.stdout
    print("[3] 学习/娱乐/上下文意图与推脱升级 Node 实跑通过")


def test_wiring():
    import re as _re_ver218
    _vm = _re_ver218.search(r"APP_VERSION = 'v(\d+)'", MAIN)
    assert _vm and int(_vm.group(1)) >= 218
    assert "def study_weekly" in MAIN and "study_weekly" in MAIN
    assert "_tool_catalog_brief" in MAIN
    # 流式每轮注入精简目录
    worker = MAIN[MAIN.find("def _stream_worker"):MAIN.find("def agent_chat")]
    assert "_tool_catalog_brief()" in worker
    # day_report 描述改为相加口径
    assert "total_min" in MAIN and "直接相加" in MAIN

    assert "studyLogIntent" in PURE and "study_log_ctx" in PURE
    assert "手上没工具" in PURE and "加不进去" in PURE

    assert "studyIntent(raw" in APPJS and "!!sIntent" in APPJS
    assert "enhanceStudyWeek" in APPJS and "study_weekly" in APPJS
    assert "学习分钟(课+自习+专注)" in APPJS
    # 今日不再只截 1/3 条
    assert "const cap = 200" in APPJS
    assert "$('tdText').focus()" not in APPJS  # v217 空保护不回退

    # 主页换位：第三张卡是周报，列表第一行是随手记
    s0 = INDEX.find('class="drz-shelf"')
    s1 = INDEX.find("</div>", s0)  # shelf 内只有 button/span，首个闭合 div 即 shelf 结束
    shelf = INDEX[s0:s1]
    assert 'data-sub="weekly"' in shelf and "学习周报" in shelf
    assert 'data-sub="note"' not in shelf
    list_start = INDEX.find('class="drz-list"')
    first_row = INDEX[list_start:list_start + 400]
    assert 'data-sub="note"' in first_row and "随手记" in first_row

    assert "#tpTodos{max-height" in CSS
    mb = re.search(r"app\.js\?b=(\d+)", INDEX)
    pb = re.search(r"pure\.js\?b=(\d+)", INDEX)
    cb = re.search(r"style\.css\?b=(\d+)", INDEX)
    assert mb and int(mb.group(1)) >= 297
    assert pb and int(pb.group(1)) >= 19
    assert cb and int(cb.group(1)) >= 291
    print("[4] 前后端接线、换位、滚动与缓存号正确")


if __name__ == "__main__":
    test_class_merge_and_total()
    test_day_scope_empty_and_sum()
    test_pure_intent_node()
    test_wiring()
    print("V218_STUDY_CHECK_OK")
