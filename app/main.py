import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request, status
from starlette.middleware import Middleware
from starlette.middleware.sessions import SessionMiddleware
from starlette.responses import RedirectResponse

from app.config import get_settings
from app.demo_gate import demo_gate
from app.routers import api_router, router, static_files, templates

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.seed import seed

    # First boot on Render often races the free Postgres instance.
    seed(reset=False)
    yield


app = FastAPI(
    middleware=[
        Middleware(SessionMiddleware, secret_key=get_settings().secret_key)
    ],
    lifespan=lifespan,
)

app.include_router(router)
app.include_router(api_router)
app.mount("/static", static_files, name="static")


@app.middleware("http")
async def recover_uninitialized_db(request: Request, call_next):
    """If a request hits a missing schema, create tables once and retry."""
    from app.database import recover_if_uninitialized

    try:
        return await call_next(request)
    except Exception as exc:  # noqa: BLE001 — catch then re-raise if not DB init
        if not recover_if_uninitialized(exc):
            raise
        logger.info("Retrying %s after database init", request.url.path)
        try:
            return await call_next(request)
        except Exception:
            # Schema exists now but the prior response may still need a refresh.
            if request.method.upper() == "GET":
                return RedirectResponse(url=str(request.url), status_code=303)
            raise


# Restrict the inherited X-User-Id API when running in production.
# These routes have not been migrated to session/JWT authorization.
@app.middleware("http")
async def block_unsafe_legacy_api_in_production(request: Request, call_next):
    from fastapi.responses import JSONResponse
    path = request.url.path
    restricted = ("/api/boards", "/api/admin", "/api/notifications", "/api/auth/verify-email")
    if get_settings().env.casefold() == "production" and any(
        path == prefix or path.startswith(prefix + "/") for prefix in restricted
    ):
        return JSONResponse(status_code=403, content={"detail": "Legacy API disabled in production; use authenticated website"})
    return await call_next(request)


# Outer access gate for classroom demonstrations; /health remains public.
app.middleware('http')(demo_gate)


@app.get("/health")
async def health():
    return {"ok": True, "status": "ok", "scenario": "uwi-connect", "version": "0.2.0"}


@app.exception_handler(status.HTTP_401_UNAUTHORIZED)
async def unauthorized_redirect_handler(request: Request, exc: Exception):
    return templates.TemplateResponse(
        request=request,
        name="401.html",
        status_code=status.HTTP_401_UNAUTHORIZED,
    )


if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host=get_settings().app_host,
        port=get_settings().app_port,
        reload=get_settings().env.lower() != "production",
    )
