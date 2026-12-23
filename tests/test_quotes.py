from unittest.mock import Mock, patch

import pandas as pd
import pytest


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

    with patch("app.services.market_data.yf.Ticker", side_effect=lookup) as mock:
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
