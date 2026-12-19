# -*- coding: utf-8 -*-
"""v199 F5 工具子集裁剪离线冒烟检查。

用法：python tools/check_v199_tools.py

在临时 APPDATA 里导入 main，不启动窗口，只验：
- 每个标签子集里的工具名都真实存在于 AGENT_TOOLS；
- 子集规模落在 3–15 个，且该标签的必备读工具在列；
- 空 / mixed / 未知标签退回全量兜底。
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# 每个标签至少要带的必备工具（读/入口工具不能被裁掉）
REQUIRED = {
    'todo': ['todo_list'],
    'focus': ['focus_start'],
    'goal': ['goal_list'],
    'mistake': ['mistake_list'],
    'week': ['week_digest'],
    'checkin': ['checkin_list'],
    'memory': ['memory_list'],
    'file': ['file_read'],
    'web': ['web_search'],
    'schedule': ['schedule_list'],
    'course': ['course_add'],
}


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="whale_tool_subset_") as tmp:
        os.environ["APPDATA"] = tmp
        import main as app_main

        all_names = {(t.get("function") or {}).get("name") for t in app_main.AGENT_TOOLS}
        all_names.discard(None)
        assert len(all_names) >= 50, f"工具目录偏少: {len(all_names)}"

        for tag, names in app_main.TOOL_TAG_SUBSET.items():
            missing = [n for n in names if n not in all_names]
            assert not missing, f"{tag} 子集引用了不存在的工具: {missing}"
            assert 3 <= len(names) <= 15, f"{tag} 子集规模 {len(names)} 越界"
            for req in REQUIRED[tag]:
                assert req in names, f"{tag} 缺必备工具 {req}"

        def names_of(tools):
            return {(t.get("function") or {}).get("name") for t in tools}

        full = app_main.AGENT_TOOLS
        # 空 / mixed / 未知 → 全量
        assert names_of(app_main._filter_tools_by_tag("", full)) == all_names
        assert names_of(app_main._filter_tools_by_tag("mixed", full)) == all_names
        assert names_of(app_main._filter_tools_by_tag("nope", full)) == all_names

        # 具体标签是子集，且小于全量
        sub = app_main._filter_tools_by_tag("todo", full)
        assert names_of(sub) <= all_names and len(sub) < len(full)
        assert "todo_list" in names_of(sub)

        print(f"PASS: v199 工具子集裁剪冒烟通过（全量 {len(all_names)} 个，"
              f"{len(app_main.TOOL_TAG_SUBSET)} 个标签子集）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
