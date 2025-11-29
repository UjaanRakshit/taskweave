"""FastAPI application entry point.

Wires the request_id middleware, the shared error handlers, and the route
modules onto one app. Domain routers get added here as milestones land.
"""

from __future__ import annotations

from common.config import get_settings
from common.errors import install_error_handlers
from common.logging import configure_logging
from common.middleware import RequestIdMiddleware
from fastapi import FastAPI

from api.routes import (
    api_keys,
    auth,
    callbacks,
    debug,
    health,
    metrics,
    ping,
    runs,
    schedules,
    workflows,
    ws,
)
from api.static import mount_frontend


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings)

    # debug stays off at the Starlette level so unhandled errors flow through our
    # exception handler (the error envelope) instead of a raw traceback response
    app = FastAPI(title="TaskWeave", version="0.1.0")

    app.add_middleware(RequestIdMiddleware)
    install_error_handlers(app)

    app.include_router(health.router)
    app.include_router(metrics.router)
    app.include_router(ping.router)
    app.include_router(auth.router)
    app.include_router(api_keys.router)
    app.include_router(workflows.router)
    app.include_router(runs.router)
    app.include_router(schedules.router)
    app.include_router(callbacks.router)
    app.include_router(ws.router)
    if settings.environment != "prod":
        app.include_router(debug.router)

    # mount the built frontend last so its catch-all never shadows the API
    mount_frontend(app)

    return app


app = create_app()
