from __future__ import annotations

from datetime import datetime
from typing import Iterable, List, Set


def normalize_list(value: str) -> Set[str]:
    if value is None:
        return set()
    if isinstance(value, float):
        return set()
    items = []
    for part in str(value).split(","):
        item = part.strip().lower()
        if item:
            items.append(item)
    return set(items)


def parse_date(value: str) -> datetime | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text == "-":
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def overlaps(start_a: datetime, end_a: datetime, start_b: datetime, end_b: datetime) -> bool:
    return start_a <= end_b and start_b <= end_a


def safe_lower(value: str) -> str:
    return str(value).strip().lower()


def list_contains_all(haystack: Iterable[str], needles: Iterable[str]) -> bool:
    hay = set(safe_lower(x) for x in haystack)
    for needle in needles:
        if safe_lower(needle) not in hay:
            return False
    return True
