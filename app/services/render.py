"""Format the same WeeklyReport for browser preview and email delivery."""
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from app.schemas.market import StockSummary
from app.schemas.report import PerformanceRow, WeeklyReport


def number(value, suffix="", signed=False):
    if value is None:
        return "—"
    sign = "+" if signed and value > 0 else ""
    return f"{sign}{value:,.2f}{suffix}"


def price(value, currency):
    if value is None:
        return "—"
    prefix = {"USD": "$", "EUR": "€"}.get(currency, f"{currency} " if currency else "")
    return prefix + number(value)


def tone(value):
    if not value:
        return "#5b606b"
    return "#067344" if value > 0 else "#bd2657"


def weekly_widths(rankings: list[PerformanceRow]) -> dict[str, float]:
    """Scale both sides of the zero line by the same largest absolute move."""
    peak = max((abs(row.weekly_change_percent) for row in rankings), default=0)
    return {
        row.ticker: round(abs(row.weekly_change_percent) / peak * 100, 2) if peak else 0
        for row in rankings
    }


def range_position(quote: StockSummary) -> float | None:
    """Place the close between the 52-week low (0%) and high (100%)."""
    low, high = quote.low_52_week, quote.high_52_week
    if low is None or high is None or low == high or not low <= quote.latest_close <= high:
        return None
    return round((quote.latest_close - low) / (high - low) * 100, 2)


env = Environment(
    loader=FileSystemLoader(Path(__file__).resolve().parents[1] / "templates"),
    autoescape=select_autoescape(["html"]),
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
)
env.filters.update(number=number, price=price, tone=tone, range_position=range_position)


def _notes(item, report):
    """Keep warnings identical across the two formats."""
    quality = report.data_quality
    reason = quality.unranked.get(item.ticker)
    if reason:
        yield {
            "missing_quote": "Quote unavailable",
            "stale_quote": "Stale price · excluded from rankings",
            "outside_period": "Price outside this week · excluded from rankings",
            "missing_weekly_change": "Weekly change unavailable",
        }.get(reason, "Unranked")
    for section, failure in quality.failed_sections.get(item.ticker, {}).items():
        if section == "quote" and reason == "missing_quote":
            continue
        label = section.replace("analysts.", "analyst ").capitalize()
        message = "timed out" if failure == "timeout" else "unavailable"
        yield f"{label} {message}"


def _context(report):
    highlights = report.highlights
    signals = []
    for label, values, unit in [
        ("Relative volume", highlights.unusual_volume, "×"),
        ("High RSI", highlights.high_rsi, ""),
        ("Low RSI", highlights.low_rsi, ""),
        ("Monthly bullish shift", highlights.sentiment_change_pp, " pp"),
    ]:
        for ticker, value in values.items():
            signals.append(f"{ticker} · {label} {number(value, unit, unit == ' pp')}")
    return dict(
        report=report, overview=report.overview, signals=signals,
        quotes={i.ticker: i.quote for i in report.items},
        notes={i.ticker: list(_notes(i, report)) for i in report.items},
    )


def render_html(report: WeeklyReport) -> str:
    return env.get_template("weekly.html").render(
        **_context(report), bar_widths=weekly_widths(report.performance.rankings),
    )


def render_text(report: WeeklyReport) -> str:
    return env.get_template("weekly.txt").render(**_context(report))
