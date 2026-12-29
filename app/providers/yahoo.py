from app.providers.transport import yahoo_ticker
from pydantic import ValidationError

from app.providers.base import AnalystProviderError, NewsProviderError
from app.schemas.analyst import PriceTargets, RecommendationHistory, Recommendations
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
            rows = yahoo_ticker(ticker).get_news(count=30)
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


class YahooAnalystProvider:
    def get_targets(self, ticker: str) -> PriceTargets | None:
        try:
            # Use one listing snapshot for both prices. financialCurrency refers
            # to company reporting and can differ from the listing currency.
            info = yahoo_ticker(ticker).get_info()
            if not info or info.get("symbol", "").upper() != ticker.upper():
                raise ValueError("Missing or mismatched listing")
            prices = {
                name: info.get(f"target{name.title()}Price")
                for name in ("low", "mean", "median", "high")
            }
            if all(value is None for value in prices.values()):
                return None
            return PriceTargets(
                currency=info.get("currency"),
                current_price=info.get("currentPrice") or None,
                **prices,
            )
        except Exception as error:
            raise AnalystProviderError("Yahoo price targets unavailable") from error

    def get_recommendations(self, ticker: str) -> RecommendationHistory | None:
        try:
            frame = yahoo_ticker(ticker).get_recommendations()
            if frame.empty:
                return None
            # Older months may appear before the current snapshot.
            current = frame.loc[frame["period"] == "0m"]
            if current.empty:
                return None
            ratings = _parse_ratings(current.iloc[0])
            previous = frame.loc[frame["period"] == "-1m"]
            try:
                prior = None if previous.empty else _parse_ratings(previous.iloc[0])
            except ValidationError:
                # Missing historical counts must not invalidate current ratings.
                prior = None
            return RecommendationHistory(current=ratings, previous=prior)
        except Exception as error:
            raise AnalystProviderError("Yahoo recommendations unavailable") from error


def _parse_ratings(row) -> Recommendations:
    return Recommendations(
        strong_buy=row["strongBuy"], buy=row["buy"], hold=row["hold"],
        sell=row["sell"], strong_sell=row["strongSell"],
    )
