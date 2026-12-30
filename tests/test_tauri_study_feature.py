# -*- coding: utf-8 -*-
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FEATURE = ROOT / "tauri" / "src" / "features" / "study"


def test_study_feature_keeps_data_access_out_of_view():
    api = (FEATURE / "api.ts").read_text(encoding="utf-8")
    types = (FEATURE / "types.ts").read_text(encoding="utf-8")
    view = (FEATURE / "StudyView.vue").read_text(encoding="utf-8")

    # 数据访问集中在 api.ts：不得在视图层直接裸 fetch。
    assert "getJson" in api and "/api/study/today" in api
    assert "postJson" in api and "/api/study/todos" in api
    assert "/api/study/apply" in api and "todo_add" in api and "todo_done" in api
    for vue in FEATURE.glob("*.vue"):
        assert "fetch(" not in vue.read_text(encoding="utf-8")

    # StudyView 退化为编排层：组合自包含子块，只保留概览与今日提醒。
    for block in (
        "StudyTodoBlock",
        "StudyFocusBlock",
        "StudyCheckinBlock",
        "StudyReviewBlock",
        "StudyDueBlock",
        "StudyCourseBlock",
        "StudyGoalBlock",
        "StudyMistakeBlock",
    ):
        assert block in view
    assert "fetchStudyOverview" in view and "from './api'" in view
    assert "setInterval(() => void refresh(), 60_000)" in view
    assert "clearInterval(timer)" in view
    assert "今日要处理" in view and "reminders" in view

    # 各面板逻辑下沉到自包含子块，仍通过 api.ts 访问数据。
    todo = (FEATURE / "StudyTodoBlock.vue").read_text(encoding="utf-8")
    focus = (FEATURE / "StudyFocusBlock.vue").read_text(encoding="utf-8")
    assert "addStudyTodo" in todo and "completeStudyTodo" in todo
    assert "moveStudyTodoToDate" in todo and "todo-write-form" in todo
    assert "finishTodo" in todo and "todo-done-box" in todo
    assert "startStudyFocus" in focus and "endStudyFocus" in focus
    assert "fetchStudyFocus" in focus and "focus-write-panel" in focus

    assert "StudyOverview" in types and "StudyReminder" in types
    assert "StudyTodo" in types and "StudyApplyResult" in types
    assert "StudyFocus" in types and "focusRunning" in types
