"""Точка входа HTTP. При старте ждёт базу и наполняет роли, затем отдаёт /health и /api."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.router import api_router
from src.api.routers.health import router as health_router
from src.core.config import settings
from src.core.database import dispose_engine, init_db

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Перед приёмом запросов наполняет базу, при остановке закрывает пул."""
    await init_db()
    yield
    await dispose_engine()


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    summary="1C configuration version control and date-based update scheduling",
    description=(
        "MVP API for clients and 1C configurations, version checks, "
        "notifications, update dates, and department-head reports. "
        "GET /health checks the process and the database. Interactive docs: /docs."
    ),
    lifespan=lifespan,
)

# The SPA is normally same-origin (Vite proxy or the nginx frontend service).
# These origins cover a browser that calls the API on :8000 directly.
_LOCAL_UI_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
    "http://localhost:8080",
    "http://127.0.0.1:8080",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_LOCAL_UI_ORIGINS,
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(api_router)


@app.get("/", include_in_schema=False)
def root() -> dict[str, str]:
    """Короткий указатель на /health и /docs. В схему OpenAPI не входит."""
    return {"app": settings.app_name, "health": "/health", "docs": "/docs"}
