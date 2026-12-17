import asyncio
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.core.config import get_settings
from app.core.security import (
    apply_security_headers,
    extract_client_ip,
    rate_limiter,
)
from app.domain.catalog import (
    DEFAULT_INSTRUMENTS,
    SUPPORTED_COUNTRIES,
    fetch_country_directory,
    get_instruments_by_country,
    prewarm_catalog_masters,
    search_instruments,
)
from app.domain.models import AssetClass, Instrument
from app.routers import analysis, backtest, market, trading

settings = get_settings()
_is_prod = settings.engine_env.lower() == "production"
_logger = logging.getLogger("pretell.security")

@asynccontextmanager
async def _lifespan(_app: FastAPI):
    # Pre-warm NSE/BSE/US master lists in background so first watchlist load is instant
    asyncio.create_task(prewarm_catalog_masters())
    yield


app = FastAPI(
    title="Pretell Global AI Trading Engine",
    version="0.1.0",
    description="Zero-budget quantitative analysis, market data adapters, risk engine, and paper/approval-gated execution.",
    docs_url=None if _is_prod else "/docs",
    redoc_url=None if _is_prod else "/redoc",
    openapi_url=None if _is_prod else "/openapi.json",
    lifespan=_lifespan,
)

app.add_middleware(GZipMiddleware, minimum_size=800)

app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=settings.trusted_host_list,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=r"^https://pretell(-[a-z0-9-]+)?\.vercel\.app$",
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Pretell-Key", "X-Request-Id"],
)

_MAX_BODY_BYTES = 256 * 1024  # 256 KB strict cap to mitigate payload flooding
_SENSITIVE_RATE_PREFIXES = (
    "/v1/trading/broker",
    "/v1/trading/orders",
    "/v1/trading/approvals",
    "/v1/trading/portfolio/reset",
    "/v1/backtest/run",
    "/v1/analysis/propose",
)


@app.middleware("http")
async def security_and_rate_limit_middleware(request: Request, call_next):
    path = request.url.path
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > _MAX_BODY_BYTES:
                resp = JSONResponse(
                    status_code=413,
                    content={"detail": "Payload too large (max 256 KB allowed)."},
                )
                apply_security_headers(resp, path, _is_prod)
                return resp
        except ValueError:
            resp = JSONResponse(status_code=400, content={"detail": "Invalid Content-Length header."})
            apply_security_headers(resp, path, _is_prod)
            return resp

    if request.method != "OPTIONS" and path != "/health":
        ip = extract_client_ip(request)
        ok, retry_after = rate_limiter.check(f"global:{ip}", settings.rate_limit_rpm, 60.0)
        if ok and any(path.startswith(p) for p in _SENSITIVE_RATE_PREFIXES):
            ok, retry_after = rate_limiter.check(f"sensitive:{ip}:{path}", 45, 60.0)
        if not ok:
            resp = JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Please wait before retrying."},
                headers={"Retry-After": str(retry_after)},
            )
            apply_security_headers(resp, path, _is_prod)
            return resp

    response = await call_next(request)
    apply_security_headers(response, path, _is_prod)
    return response


@app.exception_handler(Exception)
async def sanitized_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    _logger.exception("Unhandled error on %s", request.url.path)
    resp = JSONResponse(
        status_code=500,
        content={"detail": "Internal server error."},
    )
    apply_security_headers(resp, request.url.path, _is_prod)
    return resp

app.include_router(market.router)
app.include_router(analysis.router)
app.include_router(backtest.router)
app.include_router(trading.router)


@app.get("/")
def root() -> dict:
    return {
        "status": "ok",
        "service": "pretell-engine",
        "version": "0.1.0",
        "health": "/health",
    }


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "service": "pretell-engine",
        "version": "0.1.0",
        "default_execution_mode": settings.default_execution_mode,
        "live_trading_enabled": settings.live_trading_enabled,
    }


@app.get("/debug/routes")
def debug_routes():
    routes = []

    for route in app.routes:
        path = getattr(route, "path", None)
        methods = getattr(route, "methods", None)

        if path is not None:
            routes.append({
                "path": path,
                "methods": sorted(methods or [])
            })

    return {"routes": routes}

@app.get("/v1/meta/safety-status")
def safety_status() -> dict:
    return {
        "paper_trading_default": settings.default_execution_mode == "paper",
        "live_trading_enabled": settings.live_trading_enabled,
        "ai_advisory_only": True,
        "risk_engine_mandatory": True,
        "ai_provider": settings.ai_provider,
    }


@app.get("/v1/meta/legal")
def legal_compliance() -> dict:
    return {
        "regulatory_status": "educational_and_research_software_not_registered_adviser",
        "sebi_registered": False,
        "sec_finra_registered": False,
        "no_guaranteed_returns": True,
        "paper_simulation_default": settings.default_execution_mode == "paper",
        "official_public_feeds_only": True,
        "disclosures": [
            "Pretell is an educational quantitative research, charting, and simulated paper-trading software platform.",
            "Pretell is NOT a SEBI-registered Investment Adviser / Research Analyst or SEC/FINRA broker-dealer.",
            "All indicators, AI verdicts, and 10Y ML projections are informational only and NEVER guarantee profits.",
            "Trading and investing involve substantial risk of loss. Users bear sole responsibility for financial and tax decisions.",
        ],
    }


@app.get("/v1/instruments/catalog", response_model=list[Instrument])
def list_instruments(asset_class: AssetClass | None = None) -> list[Instrument]:
    if asset_class is None:
        return DEFAULT_INSTRUMENTS
    return [inst for inst in DEFAULT_INSTRUMENTS if inst.asset_class == asset_class]


@app.get("/v1/instruments/countries")
def list_countries() -> list[dict[str, str]]:
    return SUPPORTED_COUNTRIES


@app.get("/v1/instruments/by-country/{country_code}", response_model=list[Instrument])
def list_by_country(country_code: str) -> list[Instrument]:
    return get_instruments_by_country(country_code)


@app.get("/v1/instruments/directory/{country_code}")
async def get_country_directory(
    country_code: str,
    offset: int = Query(default=0, ge=0, le=50000),
    limit: int = Query(default=250, ge=10, le=500),
    exchange: str | None = Query(default=None),
) -> dict:
    return await fetch_country_directory(country_code, offset=offset, limit=limit, exchange=exchange)


@app.get("/v1/instruments/search", response_model=list[Instrument])
async def search_catalog(
    q: str = Query(..., min_length=1, max_length=60),
    country: str | None = Query(default=None),
    limit: int = Query(default=16, ge=1, le=30),
) -> list[Instrument]:
    return await search_instruments(q, country=country, limit=limit)
