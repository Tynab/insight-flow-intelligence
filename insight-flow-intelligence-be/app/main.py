import asyncio
import logging
import math
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import __version__
from .config import get_settings
from .copilot import CopilotError, CopilotUnavailableError, run_copilot
from .dashboard import get_overview_dashboard
from .database import close_pool, fetch_value
from .rate_limit import RateLimiter
from .schemas import (
    CopilotRequest,
    CopilotResponse,
    DashboardResponse,
    MetaResponse,
)
from .seed import seed_database

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        await asyncio.to_thread(seed_database)
    except Exception:
        # Keep the API up so /health can explain what is wrong instead of the
        # container restarting in a loop.
        logger.exception("Could not prepare the database")
    yield
    close_pool()


app = FastAPI(
    title=settings.app_name,
    version=__version__,
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.frontend_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)


copilot_limiter = RateLimiter(settings.copilot_rate_limit_per_minute)


@app.get("/health")
def health():
    try:
        database_ok = fetch_value("SELECT 1 AS value") == 1
        shows = fetch_value("SELECT COUNT(*) AS value FROM shows") if database_ok else 0
    except Exception:
        logger.warning("Health check could not reach the database", exc_info=True)
        return JSONResponse(
            status_code=503,
            content={"status": "error", "database": "error", "dataset": "unknown"},
        )
    dataset = "loaded" if shows else "empty"
    return {"status": "ok", "database": "ok", "dataset": dataset}


@app.get("/api/meta", response_model=MetaResponse)
def meta() -> MetaResponse:
    return MetaResponse(
        app_name=settings.app_name,
        model=settings.openai_model,
        copilot_mode=settings.copilot_mode,
        dataset="TMDB TV Shows",
    )


@app.get("/api/dashboard/overview", response_model=DashboardResponse)
def overview() -> DashboardResponse:
    try:
        return get_overview_dashboard()
    except Exception as exc:
        logger.exception("Overview dashboard failed")
        raise HTTPException(
            status_code=503,
            detail=(
                "The dashboard data is not available. Check that the database is running and the dataset is loaded."
            ),
        ) from exc


@app.post("/api/copilot/query", response_model=CopilotResponse)
async def copilot_query(request: CopilotRequest, http_request: Request) -> CopilotResponse:
    client = http_request.client.host if http_request.client else "unknown"
    wait_seconds = copilot_limiter.retry_after(client)
    if wait_seconds:
        raise HTTPException(
            status_code=429,
            detail="Too many Copilot requests. Please wait a moment and try again.",
            headers={"Retry-After": str(math.ceil(wait_seconds))},
        )
    try:
        return await run_in_threadpool(run_copilot, request.prompt)
    except CopilotError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except CopilotUnavailableError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Copilot request failed")
        raise HTTPException(status_code=500, detail="Copilot request failed unexpectedly.") from exc
