import asyncio
import json
from datetime import UTC, datetime, timedelta
from threading import Event
from unittest.mock import Mock, patch

import pytest

from app.providers import transport as http
from app.schemas.market import MarketSymbol
from app.services import market_data, weekly
from app.services.quote_cache import QuoteCache


def test_spacing_and_cooldown():
    now = [0.0]
    def advance(delay):
        now[0] += delay

    gate = http.RequestGate(4, lambda: now[0], advance)
    gate.acquire()
    gate.acquire()
    assert now[0] == 0.25
    gate.pause(10)
    with pytest.raises(http.YahooUnavailable):
        gate.acquire()
    advance(10)
    gate.acquire()


@pytest.fixture
def send(monkeypatch):
    monkeypatch.setattr(http, "gate", Mock())
    monkeypatch.setattr(http.settings, "yahoo_timeout_seconds", 8)
    monkeypatch.setattr(http.settings, "yahoo_max_attempts", 3)
    with patch.object(http.requests.Session, "request") as request:
        yield request


@pytest.mark.parametrize("method,body", [("GET", None), ("POST", {"operationName": "FinanceTickerListNews"})])
def test_retry_reads(send, method, body, caplog):
    send.side_effect = [TimeoutError("secret"), Mock(status_code=502), Mock(status_code=200)]
    with patch.object(http.time, "sleep") as sleep, patch.object(http.random, "uniform", return_value=0):
        response = http._session.request(method, "https://example.org/secret", timeout=30, json=body)
    assert response.status_code == 200
    assert [call.args[0] for call in sleep.call_args_list] == [0.5, 1]
    assert http.gate.acquire.call_count == 3
    assert all(call.kwargs["timeout"] == 8 for call in send.call_args_list)
    assert "secret" not in caplog.text
    assert json.loads(caplog.records[0].message)["event"] == "yahoo_retry"


def test_exhaustion(send):
    send.side_effect = http.exceptions.Timeout("secret")
    with patch.object(http.time, "sleep"), pytest.raises(http.YahooUnavailable):
        http._session.get("https://example.org")
    assert send.call_count == 3


def test_429_starts_shared_cooldown(send):
    send.return_value = Mock(status_code=429, headers={"Retry-After": "15"})
    with pytest.raises(http.YahooUnavailable):
        http._session.get("https://example.org")
    http.gate.pause.assert_called_once_with(15)
    assert send.call_count == 1


def test_no_retry_for_missing_or_write(send):
    send.return_value = Mock(status_code=404)
    assert http._session.get("https://example.org").status_code == 404
    send.side_effect = TimeoutError()
    with pytest.raises(http.YahooUnavailable):
        http._session.post("https://example.org")
    assert send.call_count == 2


@pytest.mark.parametrize("days,stale", [(4, False), (5, True), (-1, True)])
def test_age_on_cache_hits(monkeypatch, days, stale):
    now = datetime(2026, 12, 29, tzinfo=UTC)
    monkeypatch.setattr(market_data.settings, "quote_max_age_days", 4)
    monkeypatch.setattr(market_data, "_quote_cache", QuoteCache(300, 10))
    quote = market_data.StockSummary(
        ticker="AMD", latest_close=2, previous_close=1, latest_valid_price_date=now.date()
    )
    with patch.object(market_data, "_load_quote", return_value=quote) as load, patch.object(market_data, "datetime") as clock:
        symbol = MarketSymbol(ticker="AMD")
        clock.now.return_value = now
        assert not market_data.get_stock_summary(symbol).is_stale
        clock.now.return_value = now + timedelta(days=days)
        assert market_data.get_stock_summary(symbol).is_stale == stale
        assert load.call_count == 1


def test_quote_failure_returns_safe_503(client, monkeypatch):
    monkeypatch.setattr(market_data, "_quote_cache", QuoteCache(300, 10))
    client.post("/stocks", json={"ticker": "AMD"})
    with patch.object(market_data, "yahoo_ticker", side_effect=http.YahooUnavailable("secret")):
        response = client.get("/stocks/AMD/quote")
    assert response.status_code == 503
    assert "secret" not in response.text


def test_report_keeps_other_sections_on_timeout_and_error():
    release = Event()
    def load(symbol):
        if symbol.ticker == "AMD":
            release.wait(5)
        else:
            raise RuntimeError("private detail")

    async def run():
        news, analysts = Mock(), Mock()
        news.get_news.return_value = []
        analysts.get_targets.return_value = analysts.get_recommendations.return_value = None
        try:
            return await weekly.collect_weekly_data(
                [MarketSymbol(ticker=t) for t in ("AMD", "MSFT")], news, analysts, timeout=0.5,
            )
        finally:
            release.set()

    with patch.object(weekly, "get_stock_summary", side_effect=load):
        first, second = asyncio.run(run())
    assert first.failures == {"quote": "timeout"}
    assert second.failures == {"quote": "unavailable"}
    assert first.news.articles == []
    assert second.analysts.status == "no_data"
