from typing import Protocol

from app.schemas.news import NewsArticle


class NewsProviderError(Exception):
    """The provider failed or returned an unusable response"""


class NewsProvider(Protocol):
    def get_news(self, ticker: str) -> list[NewsArticle]:
        """Return recent items, or raise NewsProviderError on failure"""
        ...
