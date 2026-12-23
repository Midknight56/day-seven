import random
from decimal import Decimal

from day_seven import shares

AWS_PATTERN = __import__("re").compile(r"\d{1,3}(\.\d{1,2})?")


def rows(*usages):
    return [(("OPPORTUNITY", f"O{i + 1:03d}", f"10000000000{i}"), Decimal(u)) for i, u in enumerate(usages)]


def test_shares_three_equal_customers():
    out = shares.compute(rows("100", "100", "100"), Decimal("300"))
    assert [out[k] for k, _ in rows("100", "100", "100")] == ["33.34", "33.33", "33.33"]


def test_shares_sum_never_above_100():
    rnd = random.Random(7)
    for _ in range(500):
        n = rnd.randint(1, 12)
        usages = [Decimal(rnd.randint(0, 10_000)) / Decimal(rnd.choice([1, 3, 7, 100])) for _ in range(n)]
        extra = Decimal(rnd.randint(0, 5000))
        total = sum(usages) + extra
        if total == 0:
            continue
        data = [(("OPPORTUNITY", f"O{i:03d}", f"{i:012d}"), u) for i, u in enumerate(usages)]
        out = shares.compute(data, total)
        values = [Decimal(v) for v in out.values()]
        assert sum(values) <= Decimal("100.00")
        assert all(Decimal("0") <= v <= Decimal("100") for v in values)


def test_shares_overhead_stays_unattributed():
    out = shares.compute(rows("50", "30"), Decimal("100"))  # 20 is overhead
    assert [out[k] for k, _ in rows("50", "30")] == ["50.00", "30.00"]
    assert shares.unattributed(out) == Decimal("20.00")


def test_shares_zero_usage_gives_no_rows():
    assert shares.compute(rows("0", "0"), Decimal("0")) == {}


def test_shares_text_matches_aws_pattern():
    rnd = random.Random(3)
    for _ in range(200):
        usages = [Decimal(rnd.randint(1, 999)) for _ in range(rnd.randint(1, 8))]
        total = sum(usages) + Decimal(rnd.randint(0, 300))
        for text in shares.compute(
                [(("OPPORTUNITY", f"O{i:03d}", f"{i:012d}"), u) for i, u in enumerate(usages)], total).values():
            assert AWS_PATTERN.fullmatch(text), text


def test_shares_same_input_same_output():
    data = rows("13.37", "42", "7.77", "1")
    total = Decimal("80")
    assert shares.compute(data, total) == shares.compute(list(reversed(data)), total)


def test_shares_tie_goes_to_lower_deal_id():
    data = [(("OPPORTUNITY", "O009", "000000000002"), Decimal(1)), (("OPPORTUNITY", "O002", "000000000001"), Decimal(1)),
            (("OPPORTUNITY", "O005", "000000000003"), Decimal(1))]
    out = shares.compute(data, Decimal(3))
    assert out[("OPPORTUNITY", "O002", "000000000001")] == "33.34"


def test_shares_negative_usage_refused():
    import pytest
    with pytest.raises(ValueError):
        shares.compute(rows("-1"), Decimal("10"))
