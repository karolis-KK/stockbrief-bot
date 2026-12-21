from fastapi import FastAPI
from app.routers import stocks

app = FastAPI(
    title="StockBrief API",
    description="Personal stock and ETF tracking API",
    version="0.1.0",
)

app.include_router(stocks.router)