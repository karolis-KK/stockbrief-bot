from app.enums import AssetType
from app.providers.base import AnalystProvider, AnalystProviderError
from app.schemas.analyst import (
    AnalystSummary, RatingChanges, RecommendationHistory, Recommendations, RecommendationTrend,
)
from app.schemas.market import MarketSymbol
from app.services.indicators import percent_change


def _bullish_percent(counts: Recommendations) -> float | None:
    total = sum(counts.model_dump().values())
    return 100 * (counts.strong_buy + counts.buy) / total if total else None


def _trend(history: RecommendationHistory) -> RecommendationTrend | None:
    previous = history.previous
    if previous is None:
        return None

    current = history.current
    now = _bullish_percent(current)
    before = _bullish_percent(previous)
    # Compare shares before rounding, since the total rating count can change.
    return RecommendationTrend(
        previous_month=previous,
        change=RatingChanges(**{
            category: count - getattr(previous, category)
            for category, count in current.model_dump().items()
        }),
        current_bullish_percent=now,
        previous_bullish_percent=before,
        bullish_change_percentage_points=(
            now - before if now is not None and before is not None else None
        ),
    )


def get_analyst_summary(symbol: MarketSymbol, provider: AnalystProvider) -> AnalystSummary:
    if symbol.asset_type == AssetType.ETF:
        return AnalystSummary(ticker=symbol.ticker, status="not_applicable")

    key = symbol.resolved_symbol
    failed = []
    # Retrieve each section independently
    try:
        targets = provider.get_targets(key)
    except AnalystProviderError:
        targets = None
        failed.append("targets")

    try:
        ratings = provider.get_recommendations(key)
    except AnalystProviderError:
        ratings = None
        failed.append("recommendations")

    if targets is None and ratings is None:
        if failed:
            raise AnalystProviderError("No usable analyst sections")
        return AnalystSummary(ticker=symbol.ticker, status="no_data")

    difference = None
    if targets and targets.currency and targets.mean and targets.current_price:
        difference = percent_change(targets.mean, targets.current_price)

    return AnalystSummary(
        ticker=symbol.ticker,
        status="available" if targets and ratings else "partial",
        targets=targets,
        recommendations=ratings.current if ratings else None,
        recommendation_trend=_trend(ratings) if ratings else None,
        target_mean_difference_percent=difference,
        failed_sections=failed,
    )
