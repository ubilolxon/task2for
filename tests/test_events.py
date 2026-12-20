"""T5–T6: read_events and delivery_metrics."""
import datetime as dt

import pandas as pd

from shipfast.events import delivery_metrics, read_events


def ev(eid, sid, typ, ts):
    return f'{{"event_id": "{eid}", "shipment_id": "{sid}", "type": "{typ}", "ts": "{ts}"}}'


def test_read_events(tmp_path):
    (tmp_path / "2026-11-02.jsonl").write_text("\n".join([
        ev("E2", "SF-1", "delivered", "2026-11-02T10:00:00+03:00"),   # Moscow -> 12:00 Tashkent
        ev("E1", "SF-1", "picked_up", "2026-11-01T20:00:00+05:00"),   # duplicate of the first file
        "",
        "   ",
    ]) + "\n")
    (tmp_path / "2026-11-01.jsonl").write_text("\n".join([
        ev("E1", "SF-1", "picked_up", "2026-11-01T05:00:00Z"),        # 10:00 Tashkent
        '{"event_id": "E3", "shipment_id": "SF-1", "type": "deliv',  # truncated
        "[1, 2]",                                                      # not an object
        '{"event_id": "E4", "shipment_id": "", "type": "x", "ts": "2026-11-01T05:00:00Z"}',
        '{"event_id": "E5", "shipment_id": "SF-2", "type": "x"}',
        ev("E6", "SF-2", "x", "not a time"),
    ]))
    (tmp_path / "notes.txt").write_text(ev("E9", "SF-9", "delivered", "2026-11-01T05:00:00Z"))

    events, stats = read_events(tmp_path)
    assert stats == {"files": 2, "lines": 8, "bad_lines": 5, "duplicates": 1, "events": 2}
    assert list(events.columns) == ["event_id", "shipment_id", "type", "ts"]
    assert events.event_id.tolist() == ["E1", "E2"]
    assert events.ts.tolist() == [dt.datetime(2026, 11, 1, 10), dt.datetime(2026, 11, 2, 12)]


def test_delivery_metrics():
    clean = pd.DataFrame({
        "shipment_id": ["SF-3", "SF-1", "SF-2", "SF-4"],
        "created_at": [dt.datetime(2026, 11, 1, 10)] * 4,
        "promised_date": [dt.date(2026, 11, 2), dt.date(2026, 11, 2), None, dt.date(2026, 11, 1)],
        "status": ["cancelled", "in_transit", "delivered", "created"],
    })
    events = pd.DataFrame({
        "event_id": ["a", "b", "c", "d", "e"],
        "shipment_id": ["SF-1", "SF-1", "SF-1", "SF-2", "SF-3"],
        "type": ["delivered", "delivered", "delivered", "picked_up", "delivered"],
        "ts": [dt.datetime(2026, 11, 1, 9), dt.datetime(2026, 11, 3, 0), dt.datetime(2026, 11, 2, 22, 30),
               dt.datetime(2026, 11, 1, 11), dt.datetime(2026, 11, 1, 12)],
    })
    m = delivery_metrics(clean, events)
    assert m.shipment_id.tolist() == ["SF-1", "SF-2", "SF-3", "SF-4"]
    first = m.iloc[0]
    assert first.delivered_at == dt.datetime(2026, 11, 2, 22, 30)   # event before creation ignored
    assert first.transit_hours == 36.5
    assert first.on_time is True
    for i in (1, 2, 3):                                               # no delivery / cancelled
        assert m.iloc[i].delivered_at is None
        assert m.iloc[i].transit_hours is None
        assert m.iloc[i].on_time is None


def test_non_string_fields_are_bad_lines(tmp_path):
    (tmp_path / "a.jsonl").write_text(
        '{"event_id": ["x"], "shipment_id": "S", "type": "delivered", "ts": "2026-11-11T04:16:56Z"}\n'
        '{"event_id": "E1", "shipment_id": 5, "type": "delivered", "ts": "2026-11-11T04:16:56Z"}\n')
    events, stats = read_events(tmp_path)
    assert stats["bad_lines"] == 2 and events.empty
