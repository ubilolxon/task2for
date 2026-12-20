"""T8: carrier_report."""
import datetime as dt
from decimal import Decimal

import pandas as pd

from shipfast.report import REPORT_COLUMNS, carrier_report

CARRIERS = [{"code": "ORZ", "name": "Orzu"}, {"code": "SWF", "name": "Swift"}, {"code": "AAA", "name": "Empty"}]


def test_carrier_report():
    clean = pd.DataFrame({
        "shipment_id": ["1", "2", "3", "4", "5"],
        "carrier_code": ["SWF", "SWF", "SWF", "SWF", "ORZ"],
        "created_at": [dt.datetime(2026, 11, 3, 10), dt.datetime(2026, 11, 4, 10), dt.datetime(2026, 11, 3, 23),
                       dt.datetime(2026, 11, 3, 10), dt.datetime(2026, 11, 3, 10)],
        "cost": [Decimal("12000.00"), Decimal("10.00"), Decimal("500.00"), Decimal("999.00"), Decimal("1.00")],
        "currency": ["UZS", "USD", "KZT", "USD", "USD"],
        "status": ["delivered", "in_transit", "lost", "cancelled", "created"],
    })
    metrics = pd.DataFrame({
        "shipment_id": ["1", "2", "3", "4", "5"],
        "delivered_at": [dt.datetime(2026, 11, 4), dt.datetime(2026, 11, 5), None, dt.datetime(2026, 11, 4), None],
        "transit_hours": [14.0, 25.0, None, 1.0, None],
        "on_time": [True, False, None, True, None],
    }).astype(object)
    rates = {(dt.date(2026, 11, 3), "UZS"): 12000.0, (dt.date(2026, 11, 3), "KZT"): 500.0}
    calls = []

    def get_rate(day, cur):
        calls.append((day, cur))
        return 1.0 if cur == "USD" else rates[(day, cur)]

    rep = carrier_report(clean, metrics, CARRIERS, get_rate)
    assert list(rep.columns) == REPORT_COLUMNS
    assert rep.carrier_code.tolist() == ["AAA", "ORZ", "SWF"]
    empty, orz, swf = (rep.iloc[i] for i in range(3))
    assert (empty.shipments, empty.delivered, empty.on_time_rate, empty.avg_transit_hours, empty.revenue_usd) \
        == (0, 0, None, None, 0.0)
    assert (orz.shipments, orz.delivered, orz.on_time_rate, orz.revenue_usd) == (1, 0, None, 1.0)
    assert (swf.carrier_name, swf.shipments, swf.delivered) == ("Swift", 3, 2)
    assert swf.on_time_rate == 0.5
    assert swf.avg_transit_hours == 19.5
    assert swf.revenue_usd == 12.0  # 12000/12000 + 10 + 500/500; the cancelled 999 USD is excluded
