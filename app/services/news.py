from datetime import datetime, timedelta

from app.providers.base import NewsProvider
from app.schemas.market import MarketSymbol
from app.schemas.news import StockNews

# Filtering pipiline:
# 1. Sort newest first
# 2. Exclude articles older than 7 days
# 3. Exclude future dated articles
# 4. Remove duplicate URLs and titles
# 5. Select up to 3 articles
# 6. Return StockNews
def get_weekly_news(
    symbol: MarketSymbol, provider: NewsProvider, *, as_of: datetime
) -> StockNews:
    """Select up to three distinct stories in the seven days ending at as_of"""
    articles = provider.get_news(symbol.resolved_symbol)
    start = as_of - timedelta(days=7)
    selected = []
    seen_urls = set()
    seen_titles = set()

    # Sorting first keeps the newest version of each story.
    for article in sorted(articles, key=lambda item: item.published_at, reverse=True):
        if not start < article.published_at <= as_of:
            continue
        title = " ".join(article.title.casefold().split())
        url = str(article.url).split("#", 1)[0]
        if url in seen_urls or title in seen_titles:
            continue
        seen_urls.add(url)
        seen_titles.add(title)
        selected.append(article)
        if len(selected) == 3:
            break

    return StockNews(ticker=symbol.ticker, articles=selected)
