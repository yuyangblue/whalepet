# -*- coding: utf-8 -*-
"""v268 架构守卫：前端 ES Modules 拆分、后端查询/Mixin 边界、接口单一事实来源。"""
from pathlib import Path
import ast
import re
from domain import study_hub

BASE = Path(__file__).resolve().parent.parent


def test_study_hub_transport_only_and_query_layer():
    hub = (BASE / 'domain' / 'study_hub.py').read_text(encoding='utf-8')
    query = (BASE / 'domain' / 'study_query.py').read_text(encoding='utf-8')
    assert 'class StudyQuery' in query and 'def today_overview' in query and 'def mistake_detail' in query and 'def todo_detail' in query
    assert 'StudyQuery(self)' in hub
    assert len(hub.splitlines()) < 650
    for name in ('full_state', 'today_overview', 'mistake_detail', 'todo_detail'):
        # hub 只保留一行的委托实现
        pat = r'def %s\([^)]*\):\n\s+return self\.query\.' % name
        assert re.search(pat, hub), name
    # 不允许查询业务实现又回流到 hub
    for implementation in ('# ---------- 学习平台完整状态', 'def _filter_mistakes(self, items, args):\n        out =',
                           'kind_map = {'):
        assert implementation not in hub


def test_domain_service_split_into_mixins():
    from domain import domain_service

    text = (BASE / 'domain' / 'domain_service.py').read_text(encoding='utf-8')
    tree = ast.parse(text)
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'DomainService')
    methods = {n.name for n in cls.body if isinstance(n, ast.FunctionDef)}
    assert not [m for m in methods if m.startswith('_op_')], '仍有 _op_* 留在 DomainService 主体'
    assert 'apply' in methods and 'snapshot' in methods and '_save_domain' in methods
    base_names = [ast.unparse(b) for b in cls.bases]
    for needed in ('TodoOpsMixin', 'FocusOpsMixin', 'CheckinOpsMixin', 'MistakeOpsMixin',
                   'ReviewOpsMixin', 'CourseOpsMixin'):
        assert needed in base_names, needed
    for mod in ('todo_ops', 'focus_ops', 'checkin_ops', 'mistake_ops', 'review_ops', 'course_ops'):
        p = BASE / 'domain' / (mod + '.py')
        assert p.exists(), mod
        src = p.read_text(encoding='utf-8')
        assert 'class ' in src and 'def _op_' in src and 'from domain.domain_common import *' in src
    assert (BASE / 'domain' / 'domain_common.py').exists()
    # 旧辅助函数从 domain_service 原名重导出
    for helper in ('today_key', 'parse_day', 'mistake_kind', 'new_id', 'ymd'):
        assert hasattr(domain_service, helper), helper


def test_single_operation_registry_is_source_of_truth():
    from domain import study_registry as reg

    assert reg.validate_registry() is True
    assert len(reg.APPLY_OPS) >= 40
    assert reg.MCP_TOOLS == study_hub.MCP_TOOLS
    assert reg.REST_OPS == study_hub.REST_OPS
    assert reg.REST_CATALOG == study_hub.REST_CATALOG
    # 每个 REST 写操作都有一条 MCP 工具，反之亦然
    rest_kinds = {s['kind'] for s in reg.APPLY_OPS}
    mcp_kinds = {s['kind'] for s in reg.APPLY_OPS if s.get('mcp')}
    assert rest_kinds == mcp_kinds
    # capabilities 用的清单直接来自注册表
    hub_src = (BASE / 'domain' / 'study_hub.py').read_text(encoding='utf-8')
    assert 'from domain.study_registry import' in hub_src
    assert '"rest": REST_CATALOG' in hub_src and 'for t in MCP_TOOLS' in hub_src
    assert 'kind_map = {' not in hub_src
    # study_skill.md 的接口目录与注册表同步
    skill = (BASE / 'study_skill.md').read_text(encoding='utf-8')
    assert reg.validate_skill_catalog(skill) is True
    for s in reg.APPLY_OPS:
        assert s['rest'] in skill and s['mcp'] in skill, s['kind']
    # study_skill.md 是给外部 AI 的接口说明，不写桌宠内置模型的默认行为/人设
    for builtin_only in ('模型默认只做', '只做提醒与陪伴', '桌宠模型只做', '提醒/陪伴优先',
                         '不必硬找任务', '简单播报/提醒即可'):
        assert builtin_only not in skill, builtin_only
    assert '按用户请求操作' in skill and '按用户当前请求操作' in skill
