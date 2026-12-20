"""T7: ApiClient against a fake requests.get and against the real mock server."""
import datetime as dt
import threading

import pytest
import requests

import shipfast.api as api_mod
from mock_api.server import make_server
from shipfast.api import ApiClient, ApiError


class FakeResponse:
    def __init__(self, status, body=None, headers=None):
        self.status_code, self._body, self.headers = status, body, headers or {}

    def json(self):
        return self._body


def fake_get(monkeypatch, answers):
    """Each call pops the next answer: a FakeResponse or an exception instance to raise."""
    calls = []

    def get(url, headers=None, params=None, timeout=None):
        calls.append((url, dict(params or {}), headers, timeout))
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(api_mod.requests, "get", get)
    return calls


def client(**kw):
    waits = []
    return ApiClient("http://x", "k", sleep=waits.append, **kw), waits


def test_retry_backoff_and_retry_after(monkeypatch):
    calls = fake_get(monkeypatch, [FakeResponse(503), requests.Timeout(), FakeResponse(429, headers={"Retry-After": "3"}),
                                   requests.ConnectionError(), FakeResponse(200, {"ok": 1})])
    c, waits = client()
    assert c.get_json("/a", {"q": 1}) == {"ok": 1}
    assert waits == [0.5, 1.0, 3.0, 4.0]
    assert calls[0] == ("http://x/a", {"q": 1}, {"X-API-Key": "k"}, 2.0)


def test_gives_up_after_max_retries(monkeypatch):
    calls = fake_get(monkeypatch, [FakeResponse(500)] * 2 + [requests.Timeout()])
    c, waits = client(max_retries=2)
    with pytest.raises(ApiError) as err:
        c.get_json("/a")
    assert err.value.status is None and len(calls) == 3 and waits == [0.5, 1.0]


@pytest.mark.parametrize("status", [400, 401, 404])
def test_no_retry_on_client_errors(monkeypatch, status):
    calls = fake_get(monkeypatch, [FakeResponse(status)])
    c, waits = client()
    with pytest.raises(ApiError) as err:
        c.get_json("/a")
    assert err.value.status == status and len(calls) == 1 and waits == []


def test_rates_fallback_cache_and_usd(monkeypatch):
    calls = fake_get(monkeypatch, [FakeResponse(404), FakeResponse(404), FakeResponse(200, {"rates": {"UZS": 12000}})])
    c, _ = client()
    assert c.get_rate(dt.date(2026, 11, 10), "uzs") == 12000.0
    assert [p["date"] for _, p, _, _ in calls] == ["2026-11-10", "2026-11-09", "2026-11-08"]
    assert c.get_rates(dt.date(2026, 11, 10)) == {"UZS": 12000}
    assert c.get_rate(dt.date(2026, 11, 9), "UZS") == 12000.0
    assert c.get_rate(dt.date(2020, 1, 1), "USD") == 1.0
    assert len(calls) == 3


def test_rates_give_up_after_7_days(monkeypatch):
    calls = fake_get(monkeypatch, [FakeResponse(404)] * 8)
    c, _ = client()
    with pytest.raises(ApiError):
        c.get_rates(dt.date(2026, 11, 10))
    assert len(calls) == 8


@pytest.fixture
def server():
    srv = make_server(port=0, slow_seconds=0.5)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", srv
    srv.shutdown()


def test_against_mock_server(server):
    url, srv = server
    waits = []
    c = ApiClient(url, "dev-key", timeout=0.3, sleep=waits.append)
    customers = c.get_all_customers()
    assert len(customers) == 2500
    assert c.get_rates(dt.date(2026, 11, 22))["UZS"] > 0          # a Sunday: falls back to Saturday
    with pytest.raises(ApiError) as err:
        ApiClient(url, "wrong", sleep=waits.append).get_json("/rates", {"date": "2026-11-03"})
    assert err.value.status == 401


def test_cached_fallback_never_goes_more_than_7_days_back(monkeypatch):
    calls = fake_get(monkeypatch, [FakeResponse(404)] * 7 + [FakeResponse(200, {"rates": {"UZS": 1}})]
                     + [FakeResponse(404)])
    c, _ = client()
    assert c.get_rates(dt.date(2026, 11, 15)) == {"UZS": 1}     # 11-15 .. 11-09 empty, 11-08 has rates
    with pytest.raises(ApiError):
        c.get_rates(dt.date(2026, 11, 16))                       # would be 8 days back
    assert c.get_rates(dt.date(2026, 11, 12)) == {"UZS": 1}     # still cached, no request
    assert len(calls) == 9
