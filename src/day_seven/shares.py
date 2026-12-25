"""The share method. Exact fractions, no float.

For each row: raw = usage * 100 / total. Cut to 2 decimals. Then the hundredths of a percent that the cut lost, taken over all
rows together (sum of raw, cut to 2 decimals, minus the sum of the cut values), go one hundredth at a time to the
rows with the largest leftover. Ties go to the lower deal id. Overhead and unmatched use stay unattributed.
"""
from __future__ import annotations

from decimal import Decimal
from fractions import Fraction

from .models import Key

HUNDREDTH = Fraction(1, 100)


def _floor2(value: Fraction) -> Fraction:
    return Fraction(int(value * 100 // 1), 100)  # value is never negative here


def _text(value: Fraction) -> str:
    hundredths = int(value * 100)
    return f"{hundredths // 100}.{hundredths % 100:02d}"


def compute(rows: list[tuple[Key, Decimal]], total: Decimal) -> dict[Key, str]:
    """Return the share text (two decimals) for each key. An empty dict when the total is 0."""
    for _, usage in rows:
        if usage < 0:
            raise ValueError("Usage cannot be negative.")
    if total < 0:
        raise ValueError("The total cannot be negative.")
    if total == 0 or not rows:
        return {}
    exact_total = Fraction(total)
    raw = {key: Fraction(usage) * 100 / exact_total for key, usage in rows}
    if sum(raw.values()) > 100:
        raise ValueError("The usage rows add up to more than the total.")
    floor = {key: _floor2(value) for key, value in raw.items()}
    rest = {key: raw[key] - floor[key] for key in raw}
    target = _floor2(sum(raw.values(), Fraction(0)))
    spare = int((target - sum(floor.values(), Fraction(0))) * 100)
    order = sorted(raw, key=lambda k: (-rest[k], k[1], k[2], k[0]))
    for key in order[:spare]:
        floor[key] += HUNDREDTH
    return {key: _text(floor[key]) for key in raw}


def unattributed(result: dict[Key, str]) -> Decimal:
    """The part of 100 that no row took: overhead and usage with no deal."""
    return Decimal("100.00") - sum((Decimal(v) for v in result.values()), Decimal("0"))
