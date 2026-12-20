"""T1–T3: every example from DATASET.md §5, plus edge cases."""
import datetime as dt
from decimal import Decimal

import pytest

from shipfast.parsing import normalize_phone, parse_amount, parse_date, parse_datetime, parse_weight


@pytest.mark.parametrize("raw, expected", [
    ("125 000", Decimal("125000.00")),
    ("1,250.50", Decimal("1250.50")),
    ("1.250,50", Decimal("1250.50")),
    ("$12.50", Decimal("12.50")),
    ("98 000 so'm", Decimal("98000.00")),
    ("98 000 som", Decimal("98000.00")),
    ("150 UZS", Decimal("150.00")),
    ("12,50", Decimal("12.50")),
    ("12,5", Decimal("12.50")),
    ("125,000", Decimal("125000.00")),
    ("1.250.000", Decimal("1250000.00")),
    ("1\u00a0250\u202f000\u2009", Decimal("1250000.00")),
    ("-12.50", Decimal("-12.50")),
    ("-$1,000", Decimal("-1000.00")),
    ("1250", Decimal("1250.00")),
    ("12.505", Decimal("12505.00")),
    (1250, Decimal("1250.00")),
    (Decimal("12.5"), Decimal("12.50")),
])
def test_amount_ok(raw, expected):
    result = parse_amount(raw)
    assert result == expected
    assert result.as_tuple().exponent == -2


@pytest.mark.parametrize("raw", [None, "", "  ", "-", "n/a", "N/A", "na", "NULL", "None"])
def test_amount_empty(raw):
    assert parse_amount(raw) is None


@pytest.mark.parametrize("raw", [
    "abc", "1,2345", "12,50,5", "1,25,000", "1.250,5.0", "12.", "$", "1-2",
    "1234,567", "12,345.678", Decimal("1.234"), "1.2.3",
])
def test_amount_invalid(raw):
    with pytest.raises(ValueError):
        parse_amount(raw)


@pytest.mark.parametrize("raw, expected", [
    ("2026-11-03 14:22:05", dt.datetime(2026, 11, 3, 14, 22, 5)),
    ("2026-11-03 14:22", dt.datetime(2026, 11, 3, 14, 22)),
    ("2026-11-03T14:22:05", dt.datetime(2026, 11, 3, 14, 22, 5)),
    ("03.11.2026 14:22", dt.datetime(2026, 11, 3, 14, 22)),
    ("03.11.2026 14:22:09", dt.datetime(2026, 11, 3, 14, 22, 9)),
    ("11/03/2026 14:22", dt.datetime(2026, 11, 3, 14, 22)),
    ("2026-11-03T09:22:05Z", dt.datetime(2026, 11, 3, 14, 22, 5)),
    ("2026-11-03T12:22:05+03:00", dt.datetime(2026, 11, 3, 14, 22, 5)),
    ("2026-11-03T14:22:05+05:00", dt.datetime(2026, 11, 3, 14, 22, 5)),
    ("2026-11-03T22:00:00-02:00", dt.datetime(2026, 11, 4, 5, 0)),
    ("  1795879181 ", dt.datetime(2026, 11, 28, 20, 19, 41)),
    ("2026-01-01 00:00", dt.datetime(2026, 1, 1)),
])
def test_datetime_ok(raw, expected):
    result = parse_datetime(raw)
    assert result == expected
    assert result.tzinfo is None


@pytest.mark.parametrize("raw", [None, "", "   "])
def test_datetime_empty(raw):
    assert parse_datetime(raw) is None


@pytest.mark.parametrize("raw", [
    "31.11.2026 14:22", "2026-11-03", "03.11.2026", "yesterday", "12345678", "123456789012",
    "2026-13-01 10:00", "2026-11-03 25:00", "13/31/2026 10:00",
])
def test_datetime_invalid(raw):
    with pytest.raises(ValueError):
        parse_datetime(raw)


@pytest.mark.parametrize("raw, expected", [
    ("2026-11-05", dt.date(2026, 11, 5)),
    ("05.11.2026", dt.date(2026, 11, 5)),
    ("11/05/2026", dt.date(2026, 11, 5)),
    (" 2026-11-05 ", dt.date(2026, 11, 5)),
    ("", None),
    (None, None),
])
def test_date(raw, expected):
    assert parse_date(raw) == expected


@pytest.mark.parametrize("raw", ["31.11.2026", "soon", "2026-11-05 10:00", "5.11.2026"])
def test_date_invalid(raw):
    with pytest.raises(ValueError):
        parse_date(raw)


@pytest.mark.parametrize("raw, expected", [
    ("1.5", 1.5), ("1,5", 1.5), ("2.25 kg", 2.25), ("1500g", 1.5), ("0.7KG", 0.7),
    ("1500 G", 1.5), ("287.647", 287.647), ("1.23456", 1.235), ("1234g", 1.234), ("7", 7.0),
    ("", None), (None, None),
])
def test_weight(raw, expected):
    assert parse_weight(raw) == expected


@pytest.mark.parametrize("raw", ["heavy", "1.5 lb", "kg", "1.2.3", "1 500g"])
def test_weight_invalid(raw):
    with pytest.raises(ValueError):
        parse_weight(raw)


@pytest.mark.parametrize("raw, expected", [
    ("+998 90 123 45 67", "+998901234567"),
    ("90-123-45-67", "+998901234567"),
    ("8 90 123-45-67", "+998901234567"),
    ("(93) 883 1834", "+998938831834"),
    ("998904086339", "+998904086339"),
    ("n/a", None),
    ("", None),
    (None, None),
    ("+7 701 123 45 67", None),
    ("12345", None),
])
def test_phone(raw, expected):
    assert normalize_phone(raw) == expected


@pytest.mark.parametrize("raw", ["٣٤", "１２.５０"])
def test_amount_rejects_non_ascii_digits(raw):
    with pytest.raises(ValueError):
        parse_amount(raw)
