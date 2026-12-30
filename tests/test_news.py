from datetime import UTC, datetime, timedelta
from unittest.mock import Mock, patch

import pytest

from app.dependencies import get_news_provider
from app.main import app
from app.providers.base import NewsProviderError
from app.providers.yahoo import YahooNewsProvider
from app.schemas.market import MarketSymbol
from app.schemas.news import NewsArticle
from app.services.news import get_weekly_news


NOW = datetime(2026, 12, 29, 12, tzinfo=UTC)


def story(title, path, hours):
    return NewsArticle(
        title=title, source="Example", url=f"https://example.org/{path}",
        published_at=NOW - timedelta(hours=hours),
    )


def test_weekly_selection():
    provider = Mock()
    provider.get_news.return_value = [
        story("Future", "future", -1), story("Old", "old", 168),
        story("Third", "3", 5), story("New title", "1#section", 1),
        story("FIRST   story", "2", 2), story("Fourth", "4", 6),
        story("First story", "1", 0), story("Second", "second", 3),
    ]
    symbol = MarketSymbol(ticker="BESI", provider_symbol="BESI.AS")
    result = get_weekly_news(symbol, provider, as_of=NOW)
    provider.get_news.assert_called_once_with("BESI.AS")
    assert result.ticker == "BESI"
    assert [a.title for a in result.articles] == ["First story", "Second", "Third"]
    provider.get_news.return_value = [story("Old", "old", 168), story("Future", "future", -1)]
    assert get_weekly_news(symbol, provider, as_of=NOW).articles == []


@pytest.fixture
def yahoo():
    with patch("app.providers.yahoo.yahoo_ticker") as ticker:
        yield ticker.return_value.get_news


@pytest.mark.parametrize("link", ["canonicalUrl", "clickThroughUrl"])
def test_adapter(yahoo, link):
    yahoo.return_value = [None, {}, {"content": {
        "title": " Example story ", "provider": {"displayName": "Example"},
        link: {"url": "https://example.org/story"}, "pubDate": "2026-12-29T13:00:00+01:00",
    }}]
    articles = YahooNewsProvider().get_news("AMD")
    assert articles == [story("Example story", "story", 0)]


@pytest.mark.parametrize("rows", [None, {}, [{"content": None}], [{}]])
def test_broken_feed(yahoo, rows):
    yahoo.return_value = rows
    with pytest.raises(NewsProviderError):
        YahooNewsProvider().get_news("AMD")


def test_empty_feed_and_outage(client, yahoo):
    assert client.post("/stocks", json={"ticker": "AMD"}).status_code == 201
    yahoo.return_value = []
    response = client.get("/stocks/amd/news")
    assert response.status_code == 200
    assert response.json() == {"ticker": "AMD", "articles": []}
    yahoo.side_effect = TimeoutError("internal detail")
    response = client.get("/stocks/AMD/news")
    assert response.status_code == 503
    assert "internal detail" not in response.text


def test_injected_provider(client):
    fake = Mock()
    item = story("Example", "item", 1).model_copy(
        update={"published_at": datetime.now(UTC) - timedelta(hours=1)}
    )
    fake.get_news.return_value = [item]
    app.dependency_overrides[get_news_provider] = lambda: fake
    try:
        assert client.get("/stocks/BESI/news").status_code == 404
        fake.get_news.assert_not_called()
        payload = {"ticker": "BESI", "provider_symbol": "BESI.AS"}
        assert client.post("/stocks", json=payload).status_code == 201
        response = client.get("/stocks/besi/news")
        assert response.status_code == 200
        assert response.json() == {"ticker": "BESI", "articles": [item.model_dump(mode="json")]}
        fake.get_news.assert_called_once_with("BESI.AS")
    finally:
        app.dependency_overrides.pop(get_news_provider, None)
