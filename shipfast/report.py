"""T8: carrier report."""
from __future__ import annotations

import pandas as pd

REPORT_COLUMNS = ["carrier_code", "carrier_name", "shipments", "delivered", "on_time_rate",
                  "avg_transit_hours", "revenue_usd"]


def carrier_report(clean: pd.DataFrame, metrics: pd.DataFrame, carriers: list[dict], get_rate) -> pd.DataFrame:
    """T8. One row per carrier in carriers.json, sorted by carrier_code. get_rate(date, currency) -> float."""
    df = clean.merge(metrics[["shipment_id", "delivered_at", "transit_hours", "on_time"]],
                     on="shipment_id", how="left")
    df = df[df["status"] != "cancelled"]

    rate_cache: dict = {}

    def to_usd(rec) -> float:
        key = (pd.Timestamp(rec["created_at"]).date(), str(rec["currency"]).strip().upper())
        if key not in rate_cache:
            rate_cache[key] = float(get_rate(*key))
        return float(rec["cost"]) / rate_cache[key]

    rows = []
    for carrier in sorted(carriers, key=lambda c: c["code"].strip().upper()):
        code = carrier["code"].strip().upper()
        group = df[df["carrier_code"] == code]

        delivered = group["delivered_at"].notna()
        on_time = group["on_time"][group["on_time"].notna()]
        transit = group.loc[delivered, "transit_hours"].dropna().astype(float)

        rows.append({
            "carrier_code": code,
            "carrier_name": carrier["name"],
            "shipments": int(len(group)),
            "delivered": int(delivered.sum()),
            "on_time_rate": round(sum(bool(v) for v in on_time) / len(on_time), 4) if len(on_time) else None,
            "avg_transit_hours": round(float(transit.mean()), 2) if len(transit) else None,
            "revenue_usd": round(sum(to_usd(r) for r in group.to_dict("records")), 2),
        })

    # object dtype keeps missing values as None (not NaN).
    return pd.DataFrame({col: pd.Series([r[col] for r in rows], dtype=object) for col in REPORT_COLUMNS},
                        columns=REPORT_COLUMNS).astype({"shipments": int, "delivered": int, "revenue_usd": float})
