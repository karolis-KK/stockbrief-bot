import yfinance as yf
from pydantic import ValidationError

from app.providers.base import NewsProviderError
from app.schemas.news import NewsArticle

# Normalize the response
def _parse_article(row: dict) -> NewsArticle:
    content = row["content"]
    link = (content.get("canonicalUrl") or {}).get("url")
    if not link:
        link = content["clickThroughUrl"]["url"]
    return NewsArticle(
        title=content["title"],
        source=content["provider"]["displayName"],
        url=link,
        published_at=content["pubDate"],
        summary=content.get("summary") or None,
    )

# Yahoo adapter
class YahooNewsProvider:
    def get_news(self, ticker: str) -> list[NewsArticle]:
        try:
            rows = yf.Ticker(ticker).get_news(count=30)
        except Exception as error:
            raise NewsProviderError("Yahoo news request failed") from error

        if not isinstance(rows, list):
            raise NewsProviderError("Unexpected Yahoo news response")

        articles = []
        for row in rows:
            try:
                articles.append(_parse_article(row))
            except (KeyError, TypeError, AttributeError, ValidationError):
                # One malformed item should not hide the rest of the feed.
                continue

        if rows and not articles:
            raise NewsProviderError("No readable articles in the Yahoo response")
        return articles
