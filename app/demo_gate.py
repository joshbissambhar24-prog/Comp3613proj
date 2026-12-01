"""Protect the public course-demo environment with HTTP Basic authentication.

This is an additional outer access gate, NOT a replacement for application-level
JWT/role authorization. Do not use the current X-User-Id API in production with
real users or data.
"""
from __future__ import annotations

import base64
import binascii
import os
import secrets

from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response


def _is_authorized(authorization: str | None, username: str, password: str) -> bool:
    if not authorization or not authorization.startswith("Basic "):
        return False
    try:
        decoded = base64.b64decode(authorization[6:].strip(), validate=True).decode("utf-8")
        supplied_user, supplied_password = decoded.split(":", 1)
    except (binascii.Error, UnicodeError, ValueError):
        return False
    return secrets.compare_digest(supplied_user, username) and secrets.compare_digest(
        supplied_password, password
    )


async def demo_gate(request: Request, call_next):
    """Require explicit demo credentials on production web routes.

    /health remains publicly accessible for Render readiness checks; no other
    route is exposed without credentials when ENV is production.
    """
    if os.environ.get("ENV", "development").lower() not in {"prod", "production"}:
        return await call_next(request)
            path = request.url.path

    protected = (
        path == "/api"
        or path.startswith("/api/")
        or path == "/config"
        or path.startswith("/config/")
        or path in {"/docs", "/redoc", "/openapi.json"}
    )

    if not protected:
        return await call_next(request)
    username = os.environ.get("DEMO_BASIC_USER", "")
    password = os.environ.get("DEMO_BASIC_PASSWORD", "")
    if not username or len(password) < 16:
        return PlainTextResponse("Demo access configuration missing", status_code=503)
    if request.url.path == "/health":
        return await call_next(request)

    if not _is_authorized(request.headers.get("authorization"), username, password):
        return Response(
            status_code=401,
            headers={"WWW-Authenticate": 'Basic realm="UWI Connect course demo"'},
        )
    return await call_next(request)
