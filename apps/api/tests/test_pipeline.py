from datetime import date

from kuwenta.models import Account, AccountType
from kuwenta.pipeline.categorize import categorize, normalize_vendor
from kuwenta.pipeline.confidence import score
from kuwenta.pipeline.structuring import parse_date, parse_text
from kuwenta.services.seed import DEFAULT_ACCOUNTS

from .conftest import SAMPLES

ACCOUNTS = [Account(id=c, code=c, name=n, type=AccountType(t.value)) for c, n, t in DEFAULT_ACCOUNTS]


def test_parse_dates():
    assert parse_date("Date: 12/18/2026") == "2026-12-18"
    assert parse_date("2026-12-15") == "2026-12-15"
    assert parse_date("Payment date: Dec 10, 2026") == "2026-12-10"
    assert parse_date("14 Dec 2026") == "2026-12-14"
    assert parse_date("13/45/2026") is None


def test_hardware_receipt():
    p = parse_text((SAMPLES / "01_hardware.txt").read_text())
    assert p["vendor"] == "SAMPLE HARDWARE TRADING"
    assert p["date"] == "2026-12-18"
    assert p["total"] == 1040.00
    assert [i["amount"] for i in p["line_items"]] == [560.0, 385.0, 95.0]
    assert p["line_items"][0]["qty"] == 2
    assert p["payment_method"] == "cash"


def test_sales_notebook_is_a_sale():
    p = parse_text((SAMPLES / "03_sales_notebook.txt").read_text())
    assert p["kind"] == "sale" and p["doc_type"] == "sales_record"
    assert p["total"] == 883
    assert p["vendor"] is None


def test_wholesale_invoice_vat():
    p = parse_text((SAMPLES / "04_wholesale.txt").read_text())
    assert p["total"] == 4155.00
    assert p["vat"] == 445.18
    assert p["payment_method"] == "credit"


def test_fuel_qty_at_price():
    p = parse_text((SAMPLES / "05_fuel.txt").read_text())
    assert p["line_items"][0]["amount"] == 1254.60
    assert p["total"] == 1254.60


def test_categorize_rules_and_memory():
    p = parse_text((SAMPLES / "02_meralco.txt").read_text())
    acct, conf, method = categorize(p, "MERALCO", ACCOUNTS, {})
    assert acct.code == "6100" and method == "keyword_rule"
    acct, conf, method = categorize(p, "MERALCO", ACCOUNTS, {normalize_vendor("MERALCO"): "6990"})
    assert acct.code == "6990" and method == "vendor_memory" and conf > 0.9


def test_keyword_word_boundaries():
    # "drinks" must not trigger the "ink" supplies rule; "current" must not trigger "rent".
    p = {"vendor": "Corner store", "kind": "expense", "line_items": [{"item": "Softdrinks current stock"}]}
    acct, _, method = categorize(p, "", ACCOUNTS, {})
    assert acct.code in {"5000", "6990"}


def test_confidence_flags():
    good = parse_text((SAMPLES / "01_hardware.txt").read_text())
    fc, flags, overall = score(good, 1.0, 0.8, today=date(2026, 12, 19))
    assert flags == [] and overall > 0.8

    bad = dict(good, total=999.0, date="2027-06-01")
    fc, flags, overall = score(bad, 1.0, 0.8, today=date(2026, 12, 19))
    assert "items_do_not_sum_to_total" in flags and "future_date" in flags
    assert overall < 0.7

    _, flags, overall = score(good, 1.0, 0.8, today=date(2026, 12, 19), is_duplicate=True)
    assert "possible_duplicate" in flags and overall <= 0.3
