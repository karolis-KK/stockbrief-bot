from unittest.mock import Mock, patch

import pandas as pd
import pytest
from concurrent.futures import Future, ThreadPoolExecutor
from threading import Event

from app.schemas.market import MarketSymbol
from app.services import market_data, quote_cache
from app.services.quote_cache import QuoteCache


@pytest.fixture(autouse=True)
def cache(monkeypatch):
    clock = Mock(return_value=0)
    monkeypatch.setattr(market_data, "_quote_cache", QuoteCache(300, 2, clock))
    return clock


@pytest.fixture
def provider():
    def lookup(symbol):
        history = pd.DataFrame(
            {"Close": [100, 102], "High": [101, 103], "Low": [99, 100], "Volume": [10, 20]},
            index=pd.date_range("2026-01-05", periods=2),
        )
        if symbol == "RHM.DE":
            history = history.iloc[:1]
        quote = Mock(history_metadata={"currency": "EUR" if "." in symbol else "USD"})
        quote.history.return_value = history
        return quote

    with patch("app.services.market_data.yahoo_ticker", side_effect=lookup) as mock:
        yield mock


def test_single_quote(client, provider):
    assert client.post("/stocks", json={"ticker": "BESI", "provider_symbol": "BESI.AS"}).status_code == 201
    response = client.get("/stocks/BESI/quote")
    assert response.status_code == 200
    provider.assert_called_once_with("BESI.AS")
    assert response.json()["ticker"] == "BESI"
    assert response.json()["currency"] == "EUR"


def test_mixed_quotes(client, provider):
    for ticker, symbol in [("AMD", None), ("BESI", "BESI.AS"), ("RHM", "RHM.DE")]:
        payload = {"ticker": ticker, "provider_symbol": symbol}
        assert client.post("/stocks", json=payload).status_code == 201

    response = client.get("/stocks/quotes")
    assert response.status_code == 200
    data = response.json()
    assert sorted(call.args[0] for call in provider.call_args_list) == ["AMD", "BESI.AS", "RHM.DE"]
    assert [s["ticker"] for s in data["successful"]] == ["AMD", "BESI"]
    assert [s["ticker"] for s in data["failed"]] == ["RHM"]
    assert (data["success_count"], data["failure_count"], data["total"]) == (2, 1, 3)


def test_empty_quotes(client, provider):
    response = client.get("/stocks/quotes")
    assert response.status_code == 200
    assert response.json()["total"] == 0
    provider.assert_not_called()


def quote(ticker, provider_symbol=None):
    return market_data.get_stock_summary(
        MarketSymbol(ticker=ticker, provider_symbol=provider_symbol)
    )


def test_single_and_watchlist_share_cache(client, provider):
    assert client.post("/stocks", json={"ticker": "AMD"}).status_code == 201
    single = client.get("/stocks/AMD/quote")
    assert single.status_code == 200
    assert client.get("/stocks/quotes").json()["successful"] == [single.json()]
    provider.assert_called_once_with("AMD")


def test_aliases_share_data_but_keep_their_tickers(provider):
    first = quote("BESI", "BESI.AS")
    first.latest_close = 0
    second = quote("BESI.AS")
    assert first.ticker == "BESI"
    assert second.ticker == "BESI.AS"
    assert second.latest_close == 102
    provider.assert_called_once_with("BESI.AS")


def test_expiration_is_measured_from_load(cache, provider):
    quote("AMD")
    cache.return_value = 299
    quote("AMD")
    assert provider.call_count == 1
    cache.return_value = 300
    quote("AMD")
    assert provider.call_count == 2


def test_evict_least_recently_used(provider):
    for ticker in ["AMD", "MSFT", "AMD", "META", "AMD", "MSFT"]:
        quote(ticker)
    assert [c.args[0] for c in provider.call_args_list] == ["AMD", "MSFT", "META", "MSFT"]


@pytest.mark.parametrize("fails", [False, True])
def test_overlapping_lookups(monkeypatch, provider, fails):
    started, waiting, release = Event(), Event(), Event()
    original = provider.side_effect

    class ObservedFuture(Future):
        def result(self, timeout=None):
            waiting.set()
            return super().result(timeout=5)

    def lookup(key):
        if key == "AMD":
            started.set()
            assert release.wait(5)
            if fails:
                raise TimeoutError("provider timeout")
        return original(key)

    monkeypatch.setattr(quote_cache, "Future", ObservedFuture)
    provider.side_effect = lookup
    with ThreadPoolExecutor(max_workers=3) as pool:
        first = pool.submit(quote, "AMD")
        try:
            assert started.wait(5)
            second = pool.submit(quote, "AMD")
            assert waiting.wait(5)
            other = pool.submit(quote, "MSFT")
            assert other.result(timeout=5).ticker == "MSFT"
        finally:
            release.set()

        for task in (first, second):
            if fails:
                with pytest.raises(market_data.QuoteUnavailable, match="Quote temporarily unavailable"):
                    task.result(timeout=5)
            else:
                assert task.result(timeout=5).ticker == "AMD"

    assert provider.call_count == 2
    if fails:
        provider.side_effect = original
        assert quote("AMD").latest_close == 102
        assert provider.call_count == 3


def test_indicator_response(client, provider):
    history = pd.DataFrame({
        "Close": range(1, 302), "High": 302, "Low": 1, "Volume": 10
    }, index=pd.bdate_range(start="2024-12-09", periods=301))
    history.loc[history.index[-1], "Close"] = float("nan")
    stock = Mock(history_metadata={})
    stock.history.return_value = history.iloc[::-1]
    provider.side_effect = None
    provider.return_value = stock
    assert client.post("/stocks", json={"ticker": "AMD"}).status_code == 201
    response = client.get("/stocks/AMD/quote")
    assert response.status_code == 200
    data = response.json()
    assert data["latest_valid_price_date"] == history.index[-2].date().isoformat()
    assert data["latest_close"] == 300
    assert data["sma_200"] == 200.5
    assert data["sma_50"] == 275.5
    assert data["rsi_14"] == 100
    assert data["relative_volume"] == 1
    assert data["high_52_week"] == 302
    assert data["low_52_week"] == 1
    assert data["weekly_change_percent"] > 0
    assert data["monthly_change_percent"] > 0
    assert client.get("/stocks/quotes").json()["successful"] == [data]
    stock.history.assert_called_once_with(period="2y", interval="1d", auto_adjust=True)
