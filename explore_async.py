import asyncio
import time

from app.schemas.market import MarketSymbol
from app.services.market_data import get_watchlist_summary


async def main():
    start = time.perf_counter()
    symbols = [
        MarketSymbol(ticker="AMD"),
        MarketSymbol(ticker="MSFT"),
        MarketSymbol(ticker="NVDA"),
        MarketSymbol(ticker="INVALID123"),
        MarketSymbol(ticker="VOO"),
        MarketSymbol(ticker="BESI", provider_symbol="BESI.AS"),
        MarketSymbol(ticker="RHM", provider_symbol="RHM.DE"),
    ]
    summary = await get_watchlist_summary(symbols)
    successful = summary.successful
    failed = summary.failed

    end = time.perf_counter()

    print("========== MARKET SUMMARY ==========")

    print(f"{'Ticker':<12}{'Price':>12}{'Change':>12}")
    for result in successful:
        print(
            f"{result.ticker:<12}"
            f"{result.latest_close:>12.2f}"
            f"{result.daily_change_percent:>+11.2f}%"
        )

    print("========== FAILED REQUESTS =========")
    for failure in failed:
        print(f"{failure.ticker}: {failure.error}")
    print("====================================")

    print("Successful:", len(successful))
    print("Failed:", len(failed))
    print(f"Execution time: {end - start:.2f} seconds")


if __name__ == "__main__":
    asyncio.run(main())