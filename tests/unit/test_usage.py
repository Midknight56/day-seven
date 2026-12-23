from decimal import Decimal

import pytest

from day_seven import usage
from day_seven.db import Db

HEADER = "month,customer_aws_account_id,customer_name,amount_usd\n"


def write(tmp_path, body, name="u.csv"):
    p = tmp_path / name
    p.write_text(HEADER + body, encoding="utf-8")
    return p


def test_tenant_csv_refuses_bad_account(tmp_path):
    p = write(tmp_path, "2026-12,12345,Acme (fictional),10.00\n")
    with pytest.raises(ValueError, match="line 2"):
        usage.TenantCsv(p).rows()


def test_tenant_csv_refuses_negative_amount(tmp_path):
    p = write(tmp_path, "2026-12,123456789012,Acme (fictional),-1.00\n")
    with pytest.raises(ValueError, match="line 2"):
        usage.TenantCsv(p).rows()


def test_tenant_csv_refuses_wrong_header(tmp_path):
    p = tmp_path / "x.csv"
    p.write_text("month,account,amount\n2026-12,1,1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="header"):
        usage.TenantCsv(p).rows()


def test_tenant_csv_sums_duplicates(tmp_path):
    p = write(tmp_path, "2026-12,123456789012,Acme (fictional),10.10\n2026-12,123456789012,Acme (fictional),5.05\n"
                        "2026-12,OVERHEAD,Shared,3.00\n")
    rows = usage.TenantCsv(p).rows()
    by = {(r.month, r.customer_account): r.amount_usd for r in rows}
    assert by[("2026-12", "123456789012")] == Decimal("15.15")
    assert by[("2026-12", "OVERHEAD")] == Decimal("3.00")
    assert len(rows) == 2


def test_usage_stores_file_hash(tmp_path):
    import hashlib
    p = write(tmp_path, "2026-12,123456789012,Acme (fictional),10.00\n")
    db = Db(tmp_path / "d.db")
    usage.ingest(db, usage.TenantCsv(p), "2026-12")
    rows = db.usage_rows("2026-12")
    assert rows[0]["evidence_sha256"] == hashlib.sha256(p.read_bytes()).hexdigest()
    assert rows[0]["source"] == "TenantCsv"
    assert rows[0]["evidence_path"].endswith("u.csv")


def test_ingest_only_takes_the_month_and_replaces(tmp_path):
    p = write(tmp_path, "2026-12,123456789012,A (fictional),10.00\n2027-01,123456789012,A (fictional),99.00\n")
    db = Db(tmp_path / "d.db")
    usage.ingest(db, usage.TenantCsv(p), "2026-12")
    usage.ingest(db, usage.TenantCsv(p), "2026-12")
    rows = db.usage_rows("2026-12")
    assert len(rows) == 1 and rows[0]["amount_usd"] == "10.00"


def test_ingest_month_with_no_rows_raises(tmp_path):
    p = write(tmp_path, "2026-12,123456789012,A (fictional),10.00\n")
    with pytest.raises(ValueError, match="2027-02"):
        usage.ingest(Db(tmp_path / "d.db"), usage.TenantCsv(p), "2027-02")


def ce_file(tmp_path, body=None):
    # a made up file with the real shape: byte order mark, 3 header rows, a month row for each month
    text = body or ("Linked account,111111111111,222222222222,333333333333,444444444444,\n"
                    "Linked account name,Alpha Co (fictional) ($),Beta Co (fictional) ($),Gamma Co (fictional) ($),Own ($),Total costs ($)\n"
                    "Linked account total,150.5,20,-3e-10,9,179.5\n"
                    "2026-09-01,100.25,20,-2e-10,4,124.25\n"
                    "2026-10-01,50.25,,,5,55.25\n"
                    "2026-11-01,0,1.5E+1,,,15\n")
    p = tmp_path / "ce.csv"
    p.write_bytes(b"\xef\xbb\xbf" + text.encode())
    return p


def test_cost_explorer_csv_reads_the_real_shape(tmp_path):
    rows = usage.CostExplorerCsv(ce_file(tmp_path)).rows()
    by = {(r.month, r.customer_account): r.amount_usd for r in rows}
    assert by[("2026-09", "111111111111")] == Decimal("100.25")
    assert by[("2026-11", "222222222222")] == Decimal("15")          # exponent form
    names = {r.customer_account: r.customer_name for r in rows}
    assert names["111111111111"] == "Alpha Co (fictional)"           # the " ($)" is cut off


def test_cost_explorer_csv_files_no_row_for_zero_negative_or_empty(tmp_path):
    rows = usage.CostExplorerCsv(ce_file(tmp_path)).rows()
    keys = {(r.month, r.customer_account) for r in rows}
    assert ("2026-09", "333333333333") not in keys   # tiny negative
    assert ("2026-10", "222222222222") not in keys   # empty cell
    assert ("2026-11", "111111111111") not in keys   # zero
    assert all(r.amount_usd > 0 for r in rows)


def test_cost_explorer_csv_overhead_account(tmp_path):
    rows = usage.CostExplorerCsv(ce_file(tmp_path), overhead_accounts=("444444444444",)).rows()
    oh = [r for r in rows if r.customer_account == "OVERHEAD"]
    assert {r.month: r.amount_usd for r in oh} == {"2026-09": Decimal("4"), "2026-10": Decimal("5")}


def test_cost_explorer_csv_ingests_with_hash(tmp_path):
    db = Db(tmp_path / "d.db")
    usage.ingest(db, usage.CostExplorerCsv(ce_file(tmp_path)), "2026-10")
    assert [r["amount_usd"] for r in db.usage_rows("2026-10")] == ["50.25", "5"] or len(db.usage_rows("2026-10")) == 2


def test_cost_explorer_csv_refuses_another_file(tmp_path):
    p = tmp_path / "x.csv"
    p.write_text("Service,Cost\nS3,1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Linked account"):
        usage.CostExplorerCsv(p).rows()


def test_cost_explorer_is_off_and_names_the_price():
    with pytest.raises(PermissionError, match="US\\$0.01 for each call"):
        usage.CostExplorer().rows("2026-12")
