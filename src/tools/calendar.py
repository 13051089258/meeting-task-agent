"""工作日计算工具：每项任务占一个工作日，周末休息。"""
from __future__ import annotations

from datetime import date, timedelta


def parse_date(value: str) -> date:
    return date.fromisoformat(value[:10])


def is_workday(day: date) -> bool:
    return day.weekday() < 5


def next_workday(value: str, n: int = 1) -> str:
    """返回 value 之后第 n 个工作日（不含当日）。"""
    day = parse_date(value)
    step = 0
    while step < n:
        day += timedelta(days=1)
        if is_workday(day):
            step += 1
    return day.isoformat()


def weekday_cn(value: str) -> str:
    return "周" + "一二三四五六日"[parse_date(value).weekday()]
