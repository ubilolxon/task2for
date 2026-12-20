"""T1–T3: parsing helpers. Rules: TASKS.md and DATASET.md."""
from __future__ import annotations

import datetime as dt
import re
from decimal import Decimal, InvalidOperation

TASHKENT = dt.timezone(dt.timedelta(hours=5))

EMPTY_TOKENS = {"", "-", "n/a", "na", "null", "none"}
TWO_PLACES = Decimal("0.01")

# Whitespace (\s also matches U+00A0, U+202F and U+2009), "$" and the currency tokens.
# "so'm" is listed before "som" so the longer token is removed whole.
_MONEY_NOISE = re.compile(r"\s|\$|so'm|som|uzs|usd|kzt", re.IGNORECASE)


def _is_empty(value) -> bool:
    return value is None or (isinstance(value, str) and value.strip().lower() in EMPTY_TOKENS)


def _check_grouping(int_part: str, sep: str) -> None:
    """Integer part written with a thousands separator: 1-3 digits, then groups of exactly 3."""
    if not re.fullmatch(rf"[0-9]{{1,3}}(?:{re.escape(sep)}[0-9]{{3}})+", int_part):
        raise ValueError(f"bad thousands grouping: {int_part!r}")


def _to_money(text: str) -> Decimal:
    try:
        d = Decimal(text)
    except InvalidOperation:
        raise ValueError(f"not a number: {text!r}") from None
    if not d.is_finite() or d.as_tuple().exponent < -2:
        raise ValueError(f"more than 2 decimals: {text!r}")
    return d.quantize(TWO_PLACES)


def parse_amount(value) -> Decimal | None:
    """T1. A money string (or int/Decimal) -> Decimal with exactly 2 decimals, None if empty, ValueError if invalid."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("bool is not an amount")
    if isinstance(value, int):
        return Decimal(value).quantize(TWO_PLACES)
    if isinstance(value, Decimal):
        return _to_money(str(value))
    if not isinstance(value, str):
        raise ValueError(f"unsupported type: {type(value).__name__}")
    if _is_empty(value):
        return None

    s = _MONEY_NOISE.sub("", value)
    negative = s.startswith("-")
    if negative:
        s = s[1:]
    if not s or not re.fullmatch(r"[0-9.,]+", s) or not s[0].isdigit():
        raise ValueError(f"invalid amount: {value!r}")

    has_dot, has_comma = "." in s, "," in s
    if has_dot and has_comma:
        dec = "." if s.rfind(".") > s.rfind(",") else ","
        thou = "," if dec == "." else "."
        int_part, _, frac = s.rpartition(dec)
        if dec in int_part or not re.fullmatch(r"[0-9]{1,2}", frac):
            raise ValueError(f"invalid amount: {value!r}")
        _check_grouping(int_part, thou)
        number = int_part.replace(thou, "") + "." + frac
    elif has_dot or has_comma:
        sep = "." if has_dot else ","
        parts = s.split(sep)
        if len(parts) == 2 and re.fullmatch(r"[0-9]{1,2}", parts[1]):
            number = parts[0] + "." + parts[1]  # decimal separator
        elif len(parts) > 2 or len(parts[1]) == 3:
            _check_grouping(s, sep)  # thousands separator
            number = s.replace(sep, "")
        else:
            raise ValueError(f"invalid amount: {value!r}")
    else:
        number = s

    result = _to_money(number)
    return -result if negative else result


_DT_ISO = re.compile(
    r"([0-9]{4})-([0-9]{2})-([0-9]{2})[ T]([0-9]{2}):([0-9]{2})(?::([0-9]{2}))?(Z|[+-][0-9]{2}:?[0-9]{2})?", re.IGNORECASE)
_DT_DMY = re.compile(r"([0-9]{2})\.([0-9]{2})\.([0-9]{4}) ([0-9]{2}):([0-9]{2})(?::([0-9]{2}))?")
_DT_MDY = re.compile(r"([0-9]{2})/([0-9]{2})/([0-9]{4}) ([0-9]{2}):([0-9]{2})(?::([0-9]{2}))?")


def _to_tashkent(aware: dt.datetime) -> dt.datetime:
    return aware.astimezone(TASHKENT).replace(tzinfo=None)


def _parse_offset(text: str) -> dt.timezone:
    if text.upper() == "Z":
        return dt.timezone.utc
    sign = -1 if text[0] == "-" else 1
    digits = text[1:].replace(":", "")
    hours, minutes = int(digits[:2]), int(digits[2:])
    if minutes >= 60:
        raise ValueError(f"bad offset: {text!r}")
    return dt.timezone(sign * dt.timedelta(hours=hours, minutes=minutes))


def parse_datetime(value) -> dt.datetime | None:
    """T2. Any supported timestamp -> NAIVE datetime in Tashkent local time (UTC+5). None if empty."""
    if value is None:
        return None
    if isinstance(value, dt.datetime):
        return _to_tashkent(value) if value.tzinfo else value
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ValueError(f"unsupported type: {type(value).__name__}")
    s = str(value).strip()
    if not s:
        return None

    if re.fullmatch(r"[0-9]{9,11}", s):
        return _to_tashkent(dt.datetime.fromtimestamp(int(s), tz=dt.timezone.utc))

    if m := _DT_ISO.fullmatch(s):
        y, mo, d, h, mi, sec, tz = m.groups()
        naive = dt.datetime(int(y), int(mo), int(d), int(h), int(mi), int(sec or 0))
        return _to_tashkent(naive.replace(tzinfo=_parse_offset(tz))) if tz else naive
    if m := _DT_DMY.fullmatch(s):
        d, mo, y, h, mi, sec = m.groups()
        return dt.datetime(int(y), int(mo), int(d), int(h), int(mi), int(sec or 0))
    if m := _DT_MDY.fullmatch(s):
        mo, d, y, h, mi, sec = m.groups()
        return dt.datetime(int(y), int(mo), int(d), int(h), int(mi), int(sec or 0))
    raise ValueError(f"invalid datetime: {value!r}")


def parse_date(value) -> dt.date | None:
    """T2. YYYY-MM-DD, DD.MM.YYYY or MM/DD/YYYY -> date. None if empty."""
    if value is None:
        return None
    if isinstance(value, dt.datetime):
        raise ValueError("a datetime is not a date")
    if isinstance(value, dt.date):
        return value
    if not isinstance(value, str):
        raise ValueError(f"unsupported type: {type(value).__name__}")
    s = value.strip()
    if not s:
        return None
    if m := re.fullmatch(r"([0-9]{4})-([0-9]{2})-([0-9]{2})", s):
        y, mo, d = m.groups()
    elif m := re.fullmatch(r"([0-9]{2})\.([0-9]{2})\.([0-9]{4})", s):
        d, mo, y = m.groups()
    elif m := re.fullmatch(r"([0-9]{2})/([0-9]{2})/([0-9]{4})", s):
        mo, d, y = m.groups()
    else:
        raise ValueError(f"invalid date: {value!r}")
    return dt.date(int(y), int(mo), int(d))  # raises ValueError for impossible dates


_WEIGHT = re.compile(r"(-?[0-9]+(?:[.,][0-9]+)?)\s*(kg|g)?", re.IGNORECASE)


def parse_weight(value) -> float | None:
    """T3. '1.5', '1,5', '2.25 kg', '1500g' -> kilograms rounded to 3 decimals. None if empty."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("bool is not a weight")
    if isinstance(value, (int, float)):
        return round(float(value), 3)
    if not isinstance(value, str):
        raise ValueError(f"unsupported type: {type(value).__name__}")
    s = value.strip()
    if not s:
        return None
    m = _WEIGHT.fullmatch(s)
    if not m:
        raise ValueError(f"invalid weight: {value!r}")
    number = float(m.group(1).replace(",", "."))
    if (m.group(2) or "kg").lower() == "g":
        number /= 1000
    return round(number, 3)


def normalize_phone(value) -> str | None:
    """T3. Any Uzbek phone spelling -> '+998XXXXXXXXX', or None if it isn't a valid Uzbek number."""
    if value is None:
        return None
    digits = re.sub(r"\D", "", str(value))
    if len(digits) == 12 and digits.startswith("998"):
        return "+" + digits
    if len(digits) == 9:
        return "+998" + digits
    if len(digits) == 10 and digits.startswith("8"):
        return "+998" + digits[1:]
    return None
