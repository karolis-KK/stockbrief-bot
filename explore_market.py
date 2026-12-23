from app.schemas.market import MarketSymbol
from app.services.market_data import get_stock_summary

if __name__ == "__main__":
    symbols = [
        MarketSymbol(ticker="AMD"),
        MarketSymbol(ticker="MSFT"),
        MarketSymbol(ticker="VOO"),
        MarketSymbol(ticker="RHM", provider_symbol="RHM.DE"),
        MarketSymbol(ticker="BESI", provider_symbol="BESI.AS"),
    ]

    for symbol in symbols:
        try:
            summary = get_stock_summary(symbol)
            print(summary)

        except ValueError as error:
            print(f"Invalid data for {symbol.ticker}: {error}")

        except Exception as error:
            print(f"Failed to process {symbol.ticker}: {error}")