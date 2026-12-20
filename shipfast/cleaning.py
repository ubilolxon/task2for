"""T4: shipment cleaning."""
from __future__ import annotations

import json
import pathlib

import pandas as pd

from .parsing import normalize_phone, parse_amount, parse_date, parse_datetime, parse_weight  # noqa: F401

CLEAN_COLUMNS = ["shipment_id", "customer_phone", "carrier_code", "origin_city", "dest_city", "created_at",
                 "promised_date", "weight_kg", "cost", "currency", "status", "updated_at"]


def load_reference(data_dir) -> tuple[list[dict], dict]:
    """Given: returns (carriers, cities) from carriers.json and cities.json."""
    d = pathlib.Path(data_dir)
    carriers = json.loads((d / "carriers.json").read_text(encoding="utf-8"))["carriers"]
    cities = json.loads((d / "cities.json").read_text(encoding="utf-8"))
    return carriers, cities


def read_shipments(path) -> pd.DataFrame:
    """Given: every column as a string, empty cells as "" (not NaN)."""
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")


REJECT_COLUMNS = ["row", "shipment_id", "reason"]
VALID_STATUSES = {"created", "in_transit", "delivered", "cancelled", "lost"}


def normalize_status(value: str) -> str:
    """Trim, lower-case, '-' and spaces -> '_', 'canceled' -> 'cancelled'."""
    s = value.strip().lower().replace("-", "_").replace(" ", "_")
    return "cancelled" if s == "canceled" else s


def build_city_lookup(cities: dict) -> dict[str, str]:
    """casefolded canonical name or alias -> canonical name."""
    lookup = {}
    for canonical, aliases in cities.items():
        lookup[canonical.strip().casefold()] = canonical
        for alias in aliases:
            lookup[alias.strip().casefold()] = canonical
    return lookup


def _try(parser, value):
    """(parsed, ok): ok is False when the parser raises ValueError."""
    try:
        return parser(value), True
    except ValueError:
        return None, False


def _validate(rec: dict, carrier_codes: set, city_lookup: dict) -> tuple[dict | None, str | None]:
    """Returns (clean record, None) or (None, reject reason). Checks in the order of TASKS.md."""
    created_at, ok_created = _try(parse_datetime, rec["created_at"])
    promised, ok_promised = _try(parse_date, rec["promised_date"])
    if not ok_created or created_at is None or not ok_promised:
        return None, "BAD_DATE"

    weight, ok = _try(parse_weight, rec["weight_kg"])
    if not ok or weight is None or weight <= 0:
        return None, "BAD_WEIGHT"

    cost, ok = _try(parse_amount, rec["cost"])
    if not ok or cost is None or cost <= 0:
        return None, "BAD_COST"

    carrier = rec["carrier_code"].strip().upper()
    if carrier not in carrier_codes:
        return None, "UNKNOWN_CARRIER"

    origin = city_lookup.get(rec["origin_city"].strip().casefold())
    dest = city_lookup.get(rec["dest_city"].strip().casefold())
    if origin is None or dest is None:
        return None, "UNKNOWN_CITY"

    status = normalize_status(rec["status"])
    if status not in VALID_STATUSES:
        return None, "BAD_STATUS"

    return {
        "shipment_id": rec["shipment_id"],
        "customer_phone": normalize_phone(rec["customer_phone"]),
        "carrier_code": carrier,
        "origin_city": origin,
        "dest_city": dest,
        "created_at": created_at,
        "promised_date": promised,
        "weight_kg": weight,
        "cost": cost,
        "currency": rec["currency"].strip().upper(),
        "status": status,
        "updated_at": rec["updated_at_parsed"],
    }, None


def clean_shipments(raw: pd.DataFrame, carriers: list[dict], cities: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """T4. Returns (clean, rejects). See TASKS.md for the exact rules, columns and order."""
    carrier_codes = {c["code"].strip().upper() for c in carriers}
    city_lookup = build_city_lookup(cities)

    df = raw.copy().reset_index(drop=True)
    df["row"] = range(1, len(df) + 1)
    df["shipment_id"] = df["shipment_id"].astype(str).str.strip()

    rejects = []

    # Step 1: missing id.
    missing = df["shipment_id"] == ""
    for row in df.loc[missing, "row"]:
        rejects.append({"row": int(row), "shipment_id": "", "reason": "MISSING_ID"})
    df = df[~missing]

    # Step 2: latest version per id; on equal updated_at the later row in the file wins.
    df = df.assign(updated_at_parsed=df["updated_at"].map(parse_datetime))
    df = df.sort_values(["shipment_id", "updated_at_parsed", "row"], kind="stable")
    latest = df.drop_duplicates("shipment_id", keep="last")

    # Step 3: validate the kept row.
    clean = []
    for rec in latest.to_dict("records"):
        result, reason = _validate(rec, carrier_codes, city_lookup)
        if reason:
            rejects.append({"row": int(rec["row"]), "shipment_id": rec["shipment_id"], "reason": reason})
        else:
            clean.append(result)

    clean_df = pd.DataFrame(clean, columns=CLEAN_COLUMNS)
    clean_df = clean_df.sort_values("shipment_id", kind="stable").reset_index(drop=True)
    # Keep missing phones / promised dates as real None (not NaN/NaT).
    for col in ("customer_phone", "promised_date"):
        clean_df[col] = pd.Series([None if pd.isna(v) else v for v in clean_df[col]], dtype=object)
    rejects_df = pd.DataFrame(rejects, columns=REJECT_COLUMNS)
    rejects_df = rejects_df.sort_values("row", kind="stable").reset_index(drop=True)
    rejects_df["row"] = rejects_df["row"].astype(int)
    return clean_df, rejects_df
