from typing import Protocol

from app.schemas.analyst import PriceTargets, RecommendationHistory
from app.schemas.news import NewsArticle


class NewsProviderError(Exception):
    """The provider failed or returned an unusable response"""


class NewsProvider(Protocol):
    def get_news(self, ticker: str) -> list[NewsArticle]:
        """Return recent items, or raise NewsProviderError on failure"""
        ...


class AnalystProviderError(Exception):
    """The provider failed to supply a usable analyst response"""


class AnalystProvider(Protocol):
    def get_targets(self, ticker: str) -> PriceTargets | None: ...

    def get_recommendations(self, ticker: str) -> RecommendationHistory | None: ...
