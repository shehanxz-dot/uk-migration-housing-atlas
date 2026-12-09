"""Shared mathematical normalization and time-window analytics helpers."""

from __future__ import annotations

import json
import re
from typing import Any

QUARTER_PATTERN = re.compile(r"^(\d{4})-Q([1-4])$")


def per_1000(value: float | int, population: int | float | None) -> float:
    """Normalize a local authority count per 1,000 residents."""
    if not population or population <= 0:
        return 0.0
    return round((float(value) / float(population)) * 1000.0, 4)


def pct_change(before: float, after: float) -> float | None:
    """Calculate percentage change from before to after, returning None when before == 0."""
    if before == 0:
        return None
    return round(((after - before) / before) * 100.0, 2)


def parse_geojson(raw: str | dict[str, Any] | None) -> dict[str, Any] | None:
    if raw is None:
        return None
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else None
    except (ValueError, TypeError):
        return None


def parse_anchor_quarter(anchor_quarter: str) -> tuple[int, int]:
    """Validate and parse 'YYYY-Qn' into (year, quarter_num). Raises ValueError on bad format."""
    match = QUARTER_PATTERN.match(anchor_quarter.strip())
    if not match:
        raise ValueError("anchor_quarter must match 'YYYY-Qn' (e.g. '2023-Q3').")
    return int(match.group(1)), int(match.group(2))


def quarter_start_month(year: int, quarter_num: int) -> tuple[int, int]:
    """Return (year, month) for the first month of the given quarter."""
    return year, (quarter_num - 1) * 3 + 1


def shift_month(year: int, month: int, delta_months: int) -> tuple[int, int]:
    """Shift (year, month) by delta_months (positive or negative)."""
    total = (year * 12 + (month - 1)) + delta_months
    new_year, zero_month = divmod(total, 12)
    return new_year, zero_month + 1


def format_ym(year: int, month: int) -> str:
    return f"{year:04d}-{month:02d}"


def build_before_after_months(anchor_quarter: str, window_months: int) -> tuple[list[str], list[str]]:
    """
    Build synchronized before and after lists of 'YYYY-MM' strings.
    - before_months: `window_months` calendar months strictly preceding the anchor quarter start.
    - after_months:  `window_months` calendar months starting at the anchor quarter start.
    """
    year, q = parse_anchor_quarter(anchor_quarter)
    anchor_y, anchor_m = quarter_start_month(year, q)

    before = [
        format_ym(*shift_month(anchor_y, anchor_m, -window_months + i))
        for i in range(window_months)
    ]
    after = [
        format_ym(*shift_month(anchor_y, anchor_m, i))
        for i in range(window_months)
    ]
    return before, after


def normalize_postcode(raw: str) -> str:
    return re.sub(r"\s+", "", raw.strip().upper())


def extract_outcode(postcode_norm: str) -> str | None:
    """Extract UK outcode prefix (e.g., SW1A1AA -> SW1A, M11AE -> M1)."""
    if len(postcode_norm) >= 5:
        return postcode_norm[:-3]
    if 2 <= len(postcode_norm) <= 4 and re.match(r"^[A-Z]{1,2}\d[A-Z\d]?$", postcode_norm):
        return postcode_norm
    return None


def looks_like_uk_postcode(postcode_norm: str) -> bool:
    return bool(re.match(r"^[A-Z]{1,2}\d[A-Z\d]?\d[A-Z]{2}$", postcode_norm))


def looks_like_uk_outcode(postcode_norm: str) -> bool:
    return bool(re.match(r"^[A-Z]{1,2}\d[A-Z\d]?$", postcode_norm))
