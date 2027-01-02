import logging
from secrets import compare_digest
from time import perf_counter

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.config import environment, settings
from app.database import engine
from app.routers import reports, stocks
from app.telemetry import event


def create_app() -> FastAPI:
    token = settings.api_token
    if environment == "supabase" and not token:
        raise RuntimeError("Set API_TOKEN before serving the Supabase API.")
    if token:
        value = token.get_secret_value()
        if not value.isascii() or not value.isprintable() or " " in value:
            raise RuntimeError("API_TOKEN must use visible ASCII without spaces.")
        # Provider diagnostics can contain watchlist symbols.
        logging.getLogger("yfinance").disabled = True

    api = FastAPI(
        title="StockBrief API",
        description="Personal stock and ETF tracking API",
        version="0.1.0",
        openapi_url=None if token else "/openapi.json",
    )

    @api.middleware("http")
    async def monitor(request: Request, call_next):
        start = perf_counter()
        authorization = request.headers.getlist("authorization")
        if token and request.url.path != "/healthz" and (
            len(authorization) != 1 or not compare_digest(
                authorization[0].encode("latin1"), f"Bearer {value}".encode("ascii")
            )
        ):
            response = JSONResponse({"detail": "Unauthorized"}, status_code=401,
                                    headers={"WWW-Authenticate": "Bearer"})
        else:
            try:
                response = await call_next(request)
            except Exception as error:
                if not token:
                    raise
                event("request_failed", error_type=type(error).__name__)
                response = JSONResponse({"detail": "Internal server error"}, status_code=500)
        response.headers["Cache-Control"] = "no-store"
        event("request", route=getattr(request.scope.get("route"), "path", "unknown"),
              status=response.status_code, duration_ms=round((perf_counter() - start) * 1000))
        return response

    @api.get("/healthz", include_in_schema=False)
    def health():
        return {"status": "ok"}

    @api.get("/readyz", include_in_schema=False)
    def ready():
        from sqlalchemy.exc import SQLAlchemyError

        try:
            with engine.connect() as db:
                db.exec_driver_sql("SELECT id FROM stocks LIMIT 0")
        except SQLAlchemyError:
            return JSONResponse({"status": "unavailable"}, status_code=503)
        return {"status": "ready"}

    api.include_router(stocks.router)
    api.include_router(reports.router)
    return api


app = create_app()
