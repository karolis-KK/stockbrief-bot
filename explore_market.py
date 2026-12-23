from app.services.market_data import get_stock_summary

if __name__ == "__main__":
    tickers = ["AMD", "MSFT", "VOO", "RHM.DE", "BESI.AS"]

    for ticker in tickers:
        try:
            summary = get_stock_summary(ticker)
            print(summary)

        except ValueError as error:
            print(f"Invalid data for {ticker}: {error}")

        except Exception as error:
            print(f"Failed to process {ticker}: {error}")