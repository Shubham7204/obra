"""FastAPI application entry point.

Mounts routers, configures templates + static, and runs init_db on startup.
The routers and pages live in app/routers/ — this file should stay thin.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.db import init_db
from app.routers import pages
from app.routers import stories as stories_router
from app.routers import source as source_router
from app.routers import export as export_router
from app.routers import cards as cards_router
from app.settings import get_settings

BASE_DIR = Path(__file__).resolve().parent.parent


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Startup
    init_db()
    # Best-effort seed: only if the DB is empty. Failures are logged, never fatal.
    try:
        from app.services.seeding import seed_if_empty

        seed_if_empty()
    except Exception as exc:  # pragma: no cover
        import logging

        logging.getLogger(__name__).warning("Seed step failed: %s", exc)
    yield
    # Shutdown — nothing to do for v1 (engine is process-local, GC'd).


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Carousel Studio",
        version="0.1.0",
        lifespan=lifespan,
    )

    # Static files — CSS, JS, fonts served from /static
    app.mount(
        "/static",
        StaticFiles(directory=BASE_DIR / "static"),
        name="static",
    )

    # Templates
    app.state.templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
    # Make settings available to every template as `env` (current env name) and
    # `app_title`. Keeps the base template free of request-time lookups.
    settings = get_settings()
    app.state.templates.env.globals["env"] = settings.app_env
    app.state.templates.env.globals["app_title"] = settings.app_env.title()

    # Routers
    app.include_router(pages.router)
    app.include_router(stories_router.router)
    app.include_router(source_router.router)
    app.include_router(export_router.router)
    app.include_router(cards_router.router)

    @app.get("/health", response_class=HTMLResponse, include_in_schema=False)
    def health() -> str:
        return "ok"

    @app.exception_handler(404)
    async def not_found(_request: Request, _exc):  # pragma: no cover
        from fastapi.responses import JSONResponse

        return JSONResponse({"detail": "Not found"}, status_code=404)

    return app


app = create_app()
