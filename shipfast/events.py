"""T5–T6: tracking events and delivery metrics."""
from __future__ import annotations

import json
import pathlib

import pandas as pd

from .parsing import parse_datetime

EVENT_FIELDS = ["event_id", "shipment_id", "type", "ts"]
METRIC_COLUMNS = ["shipment_id", "delivered_at", "transit_hours", "on_time"]


def _is_blank(value) -> bool:
    """Missing, not a string, or only whitespace."""
    return not isinstance(value, str) or value.strip() == ""


def _parse_line(line: str) -> dict | None:
    """A valid event dict with `ts` as naive Tashkent datetime, or None for a bad line."""
    try:
        obj = json.loads(line)
    except ValueError:
        return None
    if not isinstance(obj, dict) or any(_is_blank(obj.get(f)) for f in EVENT_FIELDS):
        return None
    try:
        ts = parse_datetime(obj["ts"])
    except ValueError:
        return None
    if ts is None:
        return None
    return {"event_id": obj["event_id"], "shipment_id": obj["shipment_id"], "type": obj["type"], "ts": ts}


def read_events(folder) -> tuple[pd.DataFrame, dict]:
    """T5. Read every *.jsonl file in folder -> (events DataFrame, stats dict)."""
    files = sorted((p for p in pathlib.Path(folder).glob("*.jsonl") if p.is_file()), key=lambda p: p.name)
    stats = {"files": len(files), "lines": 0, "bad_lines": 0, "duplicates": 0, "events": 0}
    seen: set = set()
    events = []

    for path in files:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if not line.strip():
                    continue  # blank lines are skipped and not counted
                stats["lines"] += 1
                event = _parse_line(line)
                if event is None:
                    stats["bad_lines"] += 1
                elif event["event_id"] in seen:
                    stats["duplicates"] += 1
                else:
                    seen.add(event["event_id"])
                    events.append(event)

    df = pd.DataFrame(events, columns=EVENT_FIELDS)
    df["ts"] = pd.to_datetime(df["ts"])
    df = df.sort_values(["ts", "event_id"], kind="stable").reset_index(drop=True)
    stats["events"] = len(df)
    return df, stats


def delivery_metrics(clean: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    """T6. One row per clean shipment: shipment_id, delivered_at, transit_hours, on_time."""
    ships = clean[["shipment_id", "created_at", "promised_date", "status"]].copy()
    ships["created_at"] = pd.to_datetime(ships["created_at"])

    delivered = events.loc[events["type"] == "delivered", ["shipment_id", "ts"]].copy()
    delivered["ts"] = pd.to_datetime(delivered["ts"])
    delivered = delivered.merge(ships[["shipment_id", "created_at"]], on="shipment_id")
    delivered = delivered[delivered["ts"] >= delivered["created_at"]]  # earlier = broken device clock
    first = delivered.groupby("shipment_id")["ts"].min()

    rows = []
    for rec in ships.sort_values("shipment_id", kind="stable").to_dict("records"):
        delivered_at = first.get(rec["shipment_id"])
        if rec["status"] == "cancelled" or pd.isna(delivered_at):
            delivered_at = None

        transit_hours = on_time = None
        if delivered_at is not None:
            transit_hours = round((delivered_at - rec["created_at"]).total_seconds() / 3600, 2)
            promised = rec["promised_date"]
            if not pd.isna(promised):
                on_time = bool(delivered_at.date() <= pd.Timestamp(promised).date())
        rows.append({"shipment_id": rec["shipment_id"], "delivered_at": delivered_at,
                     "transit_hours": transit_hours, "on_time": on_time})

    # object dtype keeps missing values as None (not NaT/NaN).
    return pd.DataFrame({col: pd.Series([r[col] for r in rows], dtype=object) for col in METRIC_COLUMNS},
                        columns=METRIC_COLUMNS)
