from datetime import UTC, datetime
from unittest.mock import patch

import pytest

from app.schemas.analyst import AnalystSummary, PriceTargets, Recommendations
from app.schemas.market import StockSummary
from app.schemas.news import NewsArticle, StockNews
from app.schemas.report import WeeklyItem
from app.services.render import range_position, render_html, render_text, weekly_widths
from app.services.report import build_weekly_report

NOW = datetime(2026, 12, 30, 12, tzinfo=UTC)


def report(*items):
    return build_weekly_report(list(items), as_of=NOW, generated_at=NOW)


def sample():
    return WeeklyItem(
        ticker="BESI",
        quote=StockSummary(
            ticker="BESI", company_name="A & B", currency="EUR",
            latest_close=123.456, previous_close=125, latest_valid_price_date=NOW.date(),
            weekly_change_percent=0, monthly_change_percent=-1.234, rsi_14=0,
        ),
        analysts=AnalystSummary(
            ticker="BESI", status="available",
            targets=PriceTargets(current_price=120, mean=132, currency="EUR"),
            target_mean_difference_percent=10,
            recommendations=Recommendations(strong_buy=0, buy=2, hold=3, sell=0, strong_sell=0),
        ),
        news=StockNews(ticker="BESI", articles=[NewsArticle(
            title="<script>alert(1)</script>", source="A & B", published_at=NOW,
            url="https://example.org/a?x=1&y=2",
        )]),
    )


def test_escape_html_only():
    data = report(sample())
    html = render_html(data)
    assert "<script>" not in html
    assert "&lt;script&gt;" in html and "A &amp; B" in html
    assert 'href="https://example.org/a?x=1&amp;y=2"' in html
    assert "A & B" in render_text(data)
    assert "https://example.org/a?x=1&y=2" in render_text(data)


@pytest.mark.parametrize("render", [render_html, render_text])
def test_content_and_missing_data(render):
    asset = sample()
    result = render(report(asset))
    for value in ["€123.46", "0.00%", "-1.23%", "Low RSI 0.00", "€132.00", "+10.00%", "2 buy"]:
        assert value in result
    assert asset.quote.latest_close == 123.456
    assert "None" not in result
    asset.news.articles.clear()
    asset.quote.is_stale = True
    asset.analysts = AnalystSummary(ticker="BESI", status="not_applicable")
    result = render(report(asset))
    assert "Stale price" in result and "No articles" in result
    assert "Low RSI" not in result and "Analyst outlook" not in result
    asset.news = None
    asset.failures["news"] = "timeout"
    result = render(report(asset))
    assert "News timed out" in result and "No articles" not in result
    assert "watchlist is empty" in render(report())
    assert "data is unavailable" in render(report(WeeklyItem(ticker="AMD")))


def test_weekly_chart_shares_a_scale_and_excludes_stale_quotes():
    assets = []
    for ticker, change in [("UP", 2), ("DOWN", -4), ("FLAT", 0), ("OLD", 40)]:
        asset = sample()
        asset.ticker = asset.quote.ticker = ticker
        asset.quote.weekly_change_percent = change
        asset.quote.is_stale = ticker == "OLD"
        assets.append(asset)

    data = report(*assets)
    assert weekly_widths(data.performance.rankings) == {"UP": 50, "DOWN": 100, "FLAT": 0}
    html = render_html(data)
    assert html.count('class="bar"') == 2
    assert "+2.00%" in html and "-4.00%" in html and "0.00%" in html
    assert "+40.00%" not in html and "Stale price" in html


def test_related_news_starts_closed_and_skips_empty_lists():
    asset = sample()
    html = render_html(report(asset))
    assert "<details>" in html
    news = html.split("<details>", 1)[1].split("</details>", 1)[0]
    assert "<summary" in news and "Related news" in news and "(1)" in news
    assert 'href="https://example.org/' in news
    asset.news.articles.clear()
    html = render_html(report(asset))
    assert "<details" not in html and "No articles" in html


def test_flat_week_needs_no_bars():
    data = report(sample())
    assert weekly_widths(data.performance.rankings) == {"BESI": 0}
    html = render_html(data)
    assert 'class="bar"' not in html and "0.00%" in html


@pytest.mark.parametrize("low, close, high, expected", [
    (100, 100, 200, 0),
    (100, 125, 200, 25),
    (100, 200, 200, 100),
    (100, 100, 100, None),
    (None, 125, 200, None),
    (100, 125, None, None),
    (100, 210, 200, None),
])
def test_range_marker(low, close, high, expected):
    asset = sample()
    asset.quote.low_52_week = low
    asset.quote.latest_close = close
    asset.quote.high_52_week = high
    assert range_position(asset.quote) == expected
    html = render_html(report(asset))
    assert ('class="price-marker"' in html) == (expected is not None)
    assert "None" not in html


@pytest.mark.parametrize("path,mime", [("", "text/html"), ("/text", "text/plain")])
def test_preview_endpoint(client, path, mime):
    with patch("app.routers.reports.collect_weekly_data", return_value=[sample()]):
        url = "/reports/weekly/preview" + path
        response = client.get(url + "?low_rsi=25")
        assert response.status_code == 200
        assert response.headers["content-type"].startswith(mime)
        assert response.headers["cache-control"] == "no-store"
        assert "BESI" in response.text
        assert client.get(url + "?low_rsi=80&high_rsi=70").status_code == 422
