"""FastAPI application entry point for the UK Migration, Housing & Local Impact Atlas."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.db import DatabaseUnavailableError
from app.routers import admin, compare, councils, export, health, map as map_router, overview, sources

settings = get_settings()

app = FastAPI(
    title="UK Migration, Housing & Local Impact Atlas API",
    description=(
        "Non-partisan civic data API serving official UK government statistics on "
        "small boat arrivals, asylum support, GDPR-redacted HMO registers, UK Police "
        "recorded crime, local baselines, and public fiscal expenditure — with strict "
        "source citations and transparent reporting of unpublished records."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Source-Title", "X-Source-Url", "X-Publication-Date", "Content-Disposition"],
)


@app.exception_handler(DatabaseUnavailableError)
def handle_database_unavailable(_request: Request, exc: DatabaseUnavailableError) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={"detail": str(exc), "status": "database_unavailable"},
    )


@app.get("/", tags=["Root"])
def root() -> dict[str, str]:
    return {
        "service": "UK Migration, Housing & Local Impact Atlas API",
        "docs": "/docs",
        "health": "/api/v1/health",
    }


app.include_router(health.router)
app.include_router(sources.router)
app.include_router(overview.router)
app.include_router(councils.router)
app.include_router(map_router.router)
app.include_router(compare.router)
app.include_router(export.router)
app.include_router(admin.router)
