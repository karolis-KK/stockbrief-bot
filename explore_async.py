import asyncio
import time

from app.services.market_data import get_stock_summary

async def fetch_stock(
    ticker: str,
    semaphore: asyncio.Semaphore,
):
    async with semaphore:
        return await asyncio.to_thread(
            get_stock_summary,
            ticker,
        )


async def main():
    start = time.perf_counter()

    tickers = [
        "AMD",
        "MSFT",
        "NVDA",
        "INVALID123",
        "VOO",
        "BESI.AS",
        "RHM.DE",
    ]

    successful = []
    failed = []
    
    semaphore = asyncio.Semaphore(3)

    tasks = [
        fetch_stock(ticker, semaphore)
        for ticker in tickers
    ]

    results = await asyncio.gather(*tasks, return_exceptions=True)

    for result, ticker in zip(results, tickers):
        if isinstance(result, Exception):
            failed.append((ticker, str(result)))
        else:
            successful.append(result)
    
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
    for ticker, error in failed:
        print(f"{ticker}: {error}")
    print("====================================")

    print("Successful:", len(successful))
    print("Failed:", len(failed))
    print(f"Execution time: {end - start:.2f} seconds")


if __name__ == "__main__":
    asyncio.run(main())