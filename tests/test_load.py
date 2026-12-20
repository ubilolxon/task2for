"""T9: load_shipments. Needs PostgreSQL: set SHIPFAST_TEST_DSN, otherwise the test is skipped.

    SHIPFAST_TEST_DSN=postgresql://shipfast:shipfast@localhost:5433/shipfast pytest tests/test_load.py
"""
import datetime as dt
import os
from decimal import Decimal

import pandas as pd
import pytest

from shipfast.load import load_shipments

DSN = os.environ.get("SHIPFAST_TEST_DSN")
pytestmark = pytest.mark.skipif(not DSN, reason="set SHIPFAST_TEST_DSN to run the PostgreSQL test")


def frame(*rows):
    base = dict(customer_phone=None, carrier_code="SWF", origin_city="Tashkent", dest_city="Bukhara",
                created_at=dt.datetime(2026, 11, 3, 10), promised_date=None, weight_kg=1.5,
                cost=Decimal("100.00"), currency="UZS", status="created")
    return pd.DataFrame([{**base, **r} for r in rows])


def fetch():
    import psycopg
    with psycopg.connect(DSN) as conn:
        return conn.execute("SELECT shipment_id, status, updated_at FROM shipfast.shipments "
                            "WHERE shipment_id LIKE 'T9-%' ORDER BY shipment_id").fetchall()


def test_upsert_is_idempotent_and_never_goes_back():
    import psycopg
    with psycopg.connect(DSN) as conn:
        conn.execute("CREATE SCHEMA IF NOT EXISTS shipfast")
        conn.execute("DROP TABLE IF EXISTS shipfast.shipments")

    t1, t2 = dt.datetime(2026, 11, 3, 11), dt.datetime(2026, 11, 3, 12)
    first = frame(dict(shipment_id="T9-1", updated_at=t1, promised_date=dt.date(2026, 11, 5)),
                  dict(shipment_id="T9-2", updated_at=t2, customer_phone="+998901234567"))
    load_shipments(first, DSN)
    load_shipments(first, DSN)
    assert fetch() == [("T9-1", "created", t1), ("T9-2", "created", t2)]

    newer_and_older = frame(dict(shipment_id="T9-1", updated_at=t2, status="delivered"),
                            dict(shipment_id="T9-2", updated_at=t1, status="lost"),
                            dict(shipment_id="T9-3", updated_at=t1))
    load_shipments(newer_and_older, DSN)
    assert fetch() == [("T9-1", "delivered", t2), ("T9-2", "created", t2), ("T9-3", "created", t1)]
