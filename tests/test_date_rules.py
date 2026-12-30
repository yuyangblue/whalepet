# -*- coding: utf-8 -*-
from datetime import date

from domain.domain_service import parse_day, valid_todo_date, week_bounds, week_of_only_date

def test_parse_and_validate_day():
    assert parse_day("2026-12-18") == date(2026, 12, 18)
    assert parse_day("2026-12-18T09:00") == date(2026, 12, 18)
    assert parse_day("2026-13-18") is None
    assert valid_todo_date("2026-02-29") is False
    assert valid_todo_date("2024-02-29") is True


def test_week_bounds_cross_month_and_year():
    mon, sun = week_bounds(date(2026, 12, 31))
    assert mon == date(2026, 12, 28)
    assert sun == date(2027, 1, 3)

    mon2, sun2 = week_bounds(date(2027, 1, 1))
    assert mon2 == date(2026, 12, 28)
    assert sun2 == date(2027, 1, 3)


def test_week_of_only_date_uses_monday_start():
    # 2026-12-14 是第 1 周周一；2026-12-18 是第 1 周周五。
    assert week_of_only_date("2026-12-18", "2026-12-14") == 1
    assert week_of_only_date("2026-12-21", "2026-12-14") == 2
