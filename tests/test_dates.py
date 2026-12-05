from datetime import date

import pytest

from catalyst_agent.dates import add_months, follow_up_months, parse_registry_date


def test_parse_registry_date():
    assert parse_registry_date("2027-06") == date(2027, 6, 30)
    assert parse_registry_date("2027-02", end_of_month=False) == date(2027, 2, 1)
    assert parse_registry_date("2027-06-15") == date(2027, 6, 15)
    assert parse_registry_date("June 2027") is None and parse_registry_date(None) is None


def test_add_months_clamps_day():
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert add_months(date(2026, 11, 15), 3) == date(2027, 2, 15)
    assert add_months(date(2026, 3, 1), -3) == date(2025, 12, 1)


@pytest.mark.parametrize("tf,months", [
    ("Baseline to Week 52", 52 * 7 / 30.4375),
    ("12 months", 12), ("Up to 2 years", 24), ("Day 28", 28 / 30.4375), ("24-week", 24 * 7 / 30.4375),
    ("Week 6, Week 12 and Month 18", 18), ("At baseline", None), (None, None),
])
def test_follow_up_months(tf, months):
    got = follow_up_months(tf)
    assert got == pytest.approx(months) if months is not None else got is None
