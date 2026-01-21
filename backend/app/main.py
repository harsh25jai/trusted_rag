# backend/app/main.py

from fastapi import FastAPI

from app.api import routes_query, routes_ingest, routes_health
from app.core.config import settings
from app.core.logging import setup_logging


def create_app() -> FastAPI:
    setup_logging()

    app = FastAPI(title=settings.app_name)

    app.include_router(routes_health.router, prefix="/api")
    app.include_router(routes_query.router, prefix="/api")
    app.include_router(routes_ingest.router, prefix="/api")

    return app


app = create_app()
