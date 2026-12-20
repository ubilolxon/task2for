"""T7: client for the ShipFast partner API (mock_api/server.py)."""
from __future__ import annotations

import datetime as dt
import time

import requests

RETRY_STATUSES = {429, 500, 502, 503, 504}
FALLBACK_DAYS = 7


class ApiError(Exception):
    """Raised for API failures. `status` is the HTTP status code, or None for a timeout/connection error."""

    def __init__(self, status, message=""):
        super().__init__(f"API error {status}: {message}")
        self.status = status


def _retry_after(response) -> float | None:
    """Seconds from a Retry-After header, or None if missing/unreadable."""
    value = response.headers.get("Retry-After")
    if value is None:
        return None
    try:
        seconds = float(value)
    except ValueError:
        return None
    return seconds if seconds >= 0 else None


def _as_date(day) -> dt.date:
    if isinstance(day, dt.datetime):
        return day.date()
    if isinstance(day, dt.date):
        return day
    return dt.date.fromisoformat(str(day))


class ApiClient:
    def __init__(self, base_url, api_key, timeout=2.0, max_retries=4, backoff=0.5, sleep=time.sleep):
        """Keep every argument. Always wait with self.sleep (never time.sleep directly): tests replace it."""
        self.base_url = base_url
        self.api_key = api_key
        self.timeout = timeout
        self.max_retries = max_retries
        self.backoff = backoff
        self.sleep = sleep
        self._rates_cache: dict[dt.date, tuple[dt.date, dict]] = {}  # day -> (source day, rates)

    def _url(self, path: str) -> str:
        if not path.startswith("/"):
            path = "/" + path
        return self.base_url.rstrip("/") + path

    def get_json(self, path, params=None):
        """GET base_url + path with retries. Returns the parsed JSON body."""
        url = self._url(path)
        headers = {"X-API-Key": self.api_key}
        status = None
        for attempt in range(self.max_retries + 1):
            wait = None
            try:
                response = requests.get(url, headers=headers, params=params, timeout=self.timeout)
            except (requests.Timeout, requests.ConnectionError):
                status = None
            else:
                status = response.status_code
                if status == 200:
                    return response.json()
                if status not in RETRY_STATUSES:
                    raise ApiError(status, f"GET {path} failed")
                wait = _retry_after(response)

            if attempt == self.max_retries:
                break
            self.sleep(wait if wait is not None else self.backoff * 2 ** attempt)
        raise ApiError(status, f"GET {path} failed after {self.max_retries} retries")

    def get_rates(self, day: dt.date) -> dict:
        """Rates for `day` (or the closest earlier day that has rates, at most 7 days back). Cached."""
        day = _as_date(day)
        oldest = day - dt.timedelta(days=FALLBACK_DAYS)
        cached = self._rates_cache.get(day)
        if cached is not None:
            return cached[1]

        tried = []
        for back in range(FALLBACK_DAYS + 1):
            current = day - dt.timedelta(days=back)
            cached = self._rates_cache.get(current)
            if cached is not None and cached[0] >= oldest:  # (source date, rates)
                source, rates = cached
                break
            if cached is not None:  # its rates are too old for `day`; nothing more to find
                raise ApiError(404, f"no rates for {day} or the {FALLBACK_DAYS} days before")
            try:
                rates = self.get_json("/rates", {"date": current.isoformat()})["rates"]
            except ApiError as err:
                if err.status != 404:
                    raise
                tried.append(current)
                continue
            source = current
            self._rates_cache[current] = (source, rates)
            break
        else:
            raise ApiError(404, f"no rates for {day} or the {FALLBACK_DAYS} days before")

        for d in tried:  # days without rates resolve to the same fallback rates
            self._rates_cache[d] = (source, rates)
        return rates

    def get_rate(self, day: dt.date, currency: str) -> float:
        """Units of `currency` per 1 USD on `day`. USD is always 1.0 (no request)."""
        currency = str(currency).strip().upper()
        if currency == "USD":
            return 1.0
        rates = self.get_rates(day)
        if currency not in rates:
            raise ApiError(None, f"no rate for {currency} on {day}")
        return float(rates[currency])

    def get_all_customers(self) -> list:
        """Every customer, following next_page until it is null."""
        customers = []
        page = 1
        while page is not None:
            data = self.get_json("/customers", {"page": page})
            customers.extend(data["items"])
            page = data.get("next_page")
        return customers
