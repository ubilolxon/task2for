"""T4: clean_shipments on small hand-made inputs."""
import datetime as dt
from decimal import Decimal

import pandas as pd

from shipfast.cleaning import CLEAN_COLUMNS, clean_shipments

CARRIERS = [{"code": "SWF", "name": "Swift"}, {"code": "ORZ", "name": "Orzu"}]
CITIES = {"Tashkent": ["toshkent", "ташкент"], "Bukhara": ["buxoro"]}
COLS = ["shipment_id", "customer_phone", "carrier_code", "origin_city", "dest_city", "created_at",
        "promised_date", "weight_kg", "cost", "currency", "status", "updated_at"]


def row(**kw):
    base = dict(shipment_id="SF-1", customer_phone="90 123 45 67", carrier_code=" swf ",
                origin_city=" ТАШКЕНТ ", dest_city="Buxoro", created_at="2026-11-03 10:00",
                promised_date="05.11.2026", weight_kg="1500g", cost="125 000", currency=" uzs ",
                status=" In Transit ", updated_at="2026-11-03 10:00:00")
    base.update(kw)
    return base


def run(*rows):
    return clean_shipments(pd.DataFrame(list(rows), columns=COLS), CARRIERS, CITIES)


def test_happy_path():
    clean, rejects = run(row())
    assert list(clean.columns) == CLEAN_COLUMNS
    assert rejects.empty and list(rejects.columns) == ["row", "shipment_id", "reason"]
    r = clean.iloc[0]
    assert r.customer_phone == "+998901234567"
    assert (r.carrier_code, r.origin_city, r.dest_city) == ("SWF", "Tashkent", "Bukhara")
    assert r.created_at == dt.datetime(2026, 11, 3, 10, 0)
    assert r.promised_date == dt.date(2026, 11, 5)
    assert r.weight_kg == 1.5 and r.cost == Decimal("125000.00")
    assert (r.currency, r.status) == ("UZS", "in_transit")


def test_missing_id_and_latest_version():
    clean, rejects = run(
        row(shipment_id="  "),
        row(shipment_id="SF-2", status="created", updated_at="2026-11-03 11:00:00"),
        row(shipment_id=" SF-2 ", status="delivered", updated_at="2026-11-03 12:00:00"),
        row(shipment_id="SF-2", status="lost", updated_at="2026-11-03 09:00:00"),
        row(shipment_id="SF-3", status="created", updated_at="2026-11-03 12:00:00"),
        row(shipment_id="SF-3", status="Canceled", updated_at="2026-11-03 12:00:00"),
    )
    assert rejects.to_dict("records") == [{"row": 1, "shipment_id": "", "reason": "MISSING_ID"}]
    assert clean.shipment_id.tolist() == ["SF-2", "SF-3"]
    assert clean.status.tolist() == ["delivered", "cancelled"]


def test_latest_invalid_rejects_shipment():
    clean, rejects = run(row(updated_at="2026-11-03 10:00:00"),
                         row(cost="free", updated_at="2026-11-04 10:00:00"))
    assert clean.empty
    assert rejects.to_dict("records") == [{"row": 2, "shipment_id": "SF-1", "reason": "BAD_COST"}]


def test_reason_order():
    clean, rejects = run(
        row(shipment_id="A", created_at="", weight_kg="x"),
        row(shipment_id="B", promised_date="31.11.2026"),
        row(shipment_id="C", weight_kg="0", cost="-5"),
        row(shipment_id="D", cost="0", carrier_code="XXX"),
        row(shipment_id="E", carrier_code="XXX", dest_city="Paris"),
        row(shipment_id="F", origin_city="Paris", status="unknown"),
        row(shipment_id="G", status="deliverd"),
        row(shipment_id="H", promised_date="", customer_phone="n/a"),
    )
    assert rejects.reason.tolist() == ["BAD_DATE", "BAD_DATE", "BAD_WEIGHT", "BAD_COST",
                                       "UNKNOWN_CARRIER", "UNKNOWN_CITY", "BAD_STATUS"]
    assert clean.shipment_id.tolist() == ["H"]
    assert clean.iloc[0].promised_date is None and clean.iloc[0].customer_phone is None
