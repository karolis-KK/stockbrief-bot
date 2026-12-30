from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest

from app.schemas.analyst import AnalystSummary, RatingChanges, Recommendations, RecommendationTrend
from app.schemas.market import StockSummary
from app.schemas.report import WeeklyItem
from app.services.report import ReportThresholds, build_weekly_report

NOW = datetime(2026, 12, 30, 12, tzinfo=UTC)


def item(ticker, change, **options):
    return WeeklyItem(ticker=ticker, quote=StockSummary(
        ticker=ticker, latest_close=101, previous_close=100,
        weekly_change_percent=change, latest_valid_price_date=NOW.date(), **options,
    ))


def report(items, **settings):
    return build_weekly_report(
        items, as_of=NOW, generated_at=NOW, thresholds=ReportThresholds(**settings),
    )


def test_rankings_ignore_stale_and_missing_but_keep_zero():
    items = [
        item("Z", 5), item("A", 5), item("B", 0), item("C", -1),
        item("D", 30, is_stale=True, rsi_14=80), item("E", None),
        WeeklyItem(ticker="F", failures={"quote": "timeout"}),
    ]
    before = [x.model_dump() for x in items]
    result = report(items)
    assert result.status == "partial"
    assert result.overview.model_dump() == dict(total_assets=7, gainers=2, losers=1, unchanged=1, unranked=3)
    assert [r.ticker for r in result.performance.rankings] == ["A", "Z", "B", "C"]
    assert result.performance.best_performer.ticker == "A"
    assert result.performance.worst_performer.ticker == "C"
    assert result.data_quality.stale_quotes == ["D"]
    assert result.data_quality.failed_sections == {"F": {"quote": "timeout"}}
    assert not result.highlights.high_rsi
    assert [x.model_dump() for x in items] == before
    assert report(items) == result


def test_ranking_only_compares_current_week():
    old = item("OLD", 90)
    old.quote.latest_valid_price_date = NOW.date() - timedelta(days=5)
    result = report([old, item("A", -3), item("B", -1)])
    assert result.data_quality.unranked == {"OLD": "outside_period"}
    assert result.performance.best_performer.ticker == "B"
    assert result.performance.worst_performer.ticker == "A"


@pytest.mark.parametrize("items,status", [
    ([], "empty"),
    ([WeeklyItem(ticker="X", failures={"quote": "timeout", "news": "timeout", "analysts": "timeout"})], "unavailable"),
    ([item("AMD", 1)], "complete"),
    ([item("AMD", 1), item("MSFT", 1)], "complete"),
])
def test_no_distinct_extremes(items, status):
    result = report(items)
    assert result.status == status
    assert result.performance.best_performer is result.performance.worst_performer is None


def test_highlight_thresholds_and_partial_analysts():
    a = item("A", 1, relative_volume=2, rsi_14=70)
    b = item("B", 1, rsi_14=30)
    counts = dict(strong_buy=0, buy=0, hold=0, sell=0, strong_sell=0)
    a.analysts = AnalystSummary(
        ticker="A", status="partial", failed_sections=["targets"],
        recommendation_trend=RecommendationTrend(
            previous_month=Recommendations(**counts), change=RatingChanges(**counts),
            current_bullish_percent=50, previous_bullish_percent=55,
            bullish_change_percentage_points=-5,
        ),
    )
    result = report([a, b])
    assert result.highlights.model_dump() == dict(
        high_rsi={"A": 70}, low_rsi={"B": 30}, unusual_volume={"A": 2}, sentiment_change_pp={"A": -5},
    )
    assert result.data_quality.failed_sections == {"A": {"analysts.targets": "unavailable"}}
    assert not report([a], sentiment_pp=6).highlights.sentiment_change_pp
    assert a.failures == {}


def test_empty_endpoint_and_invalid_thresholds(client):
    response = client.get("/reports/weekly")
    assert response.status_code == 200
    assert response.json()["status"] == "empty"
    assert client.get("/reports/weekly?low_rsi=80&high_rsi=70").status_code == 422


def test_preview_shares_cutoff_and_supports_custom_threshold(client):
    client.post("/stocks", json={"ticker": "AMD"})
    with patch("app.routers.reports.collect_weekly_data") as collect:
        async def fake(symbols, news, analysts, *, as_of):
            assert symbols[0].ticker == "AMD"
            data = item("AMD", 2, relative_volume=1.5)
            data.quote.latest_valid_price_date = as_of.date()
            return [data]
        collect.side_effect = fake
        response = client.get("/reports/weekly?relative_volume=1.5")
    assert response.status_code == 200
    body = response.json()
    assert body["highlights"]["unusual_volume"] == {"AMD": 1.5}
    until = datetime.fromisoformat(body["news_until"])
    assert until == collect.call_args.kwargs["as_of"]
    assert until - datetime.fromisoformat(body["news_since"]) == timedelta(days=7)
