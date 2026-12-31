"""Same-origin FastAPI service for the local mill rehearsal."""

import json
import logging
from threading import Lock
from time import monotonic
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from psycopg import OperationalError
from starlette.exceptions import HTTPException

from .auth import identity, sign_in, sign_out
from .commands import execute
from .db import Mill, connect, origin
from .domain import Conflict
from .manage import ROOT
from .models import (
    Confirmation,
    Disposition,
    Draft,
    Login,
    Movement,
    Payload,
    Receipt,
    Snapshot,
    Transform,
)

app = FastAPI(
    title="Batch Lineage Lab",
    docs_url=None,
    redoc_url=None,
    openapi_url="/api/openapi.json",
)
log = logging.getLogger("uvicorn.error")
MAX_BODY = 16384
metrics = {"requests": 0, "errors": 0, "total_ms": 0}
health_lock = Lock()
last_ready = 0.0


def error(request, status, code, message):
    request.state.category = code
    return JSONResponse(
        {"code": code, "message": message, "request_id": str(request.state.event)},
        status_code=status,
    )


@app.exception_handler(Conflict)
async def business_failure(request, exc):
    return error(request, exc.status, exc.code, str(exc))


@app.exception_handler(RequestValidationError)
async def validation_failure(request, exc):
    return error(
        request,
        422,
        "invalid_input",
        "Check required fields, lot codes, quantities and locations.",
    )


@app.exception_handler(HTTPException)
async def http_failure(request, exc):
    return error(
        request,
        exc.status_code,
        "http_error",
        "Check the requested method, path and JSON.",
    )


async def guard(request, call_next):
    expected = origin()
    if request.headers.get("host", "").lower() != urlsplit(expected).netloc.lower():
        return error(request, 403, "host", "Use the configured local address.")
    if request.method == "POST":
        if request.headers.get("origin") != expected:
            return error(
                request, 403, "origin", "Use the same local origin as the application."
            )
        if (
            request.headers.get("content-type", "").split(";")[0].strip()
            != "application/json"
        ):
            return error(request, 415, "content_type", "Send a JSON request.")
        size = 0
        data = []
        async for chunk in request.stream():
            size += len(chunk)
            if size > MAX_BODY:
                return error(request, 413, "too_large", "Request exceeds 16 KiB.")
            data.append(chunk)
        # Replay the bounded stream for Starlette’s downstream JSON parser.
        request._body = b"".join(data)
    return await call_next(request)


@app.middleware("http")
async def boundary(request: Request, call_next):
    start = monotonic()
    request.state.event = uuid4()
    request.state.category = None
    request.state.scenario = None
    try:
        result = await guard(request, call_next)
    except OperationalError:
        result = error(
            request,
            503,
            "database",
            "The local database is unavailable. Check it and retry.",
        )
    except Exception:  # noqa: BLE001 - redact framework/DB details at trust boundary.
        result = error(
            request,
            500,
            "internal",
            "Request failed. Refresh and check the ledger before retrying.",
        )
    elapsed = round((monotonic() - start) * 1000, 2)
    metrics["requests"] += 1
    metrics["errors"] += int(result.status_code >= 400)
    metrics["total_ms"] += elapsed
    if request.url.path.startswith("/api/"):
        log.info(
            json.dumps(
                {
                    "request_id": str(request.state.event),
                    "scenario_id": request.state.scenario,
                    "action": getattr(request.scope.get("route"), "name", "request"),
                    "status": result.status_code,
                    "duration_ms": elapsed,
                    "category": request.state.category,
                }
            )
        )
    result.headers.update(
        {
            "X-Request-ID": str(request.state.event),
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data:",
        }
    )
    return result


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/ready")
def ready():
    global last_ready
    with health_lock:
        if not last_ready or monotonic() - last_ready > 2:
            with connect() as conn:
                Mill(conn, "mill").versions()
            last_ready = monotonic()
    return {"ok": True}


@app.post("/api/login")
def login(request: Request, response: Response, body: Login):
    with connect() as conn:
        sign_in(conn, request, response, body)
    return {"ok": True}


@app.post("/api/logout")
def logout(request: Request, response: Response, body: Payload):
    with connect() as conn:
        sign_out(conn, request, response)
    return {"ok": True}


@app.get("/api/state", response_model=Snapshot)
def state(request: Request):
    with connect() as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        actor = identity(conn, request, required=False)
        return Mill(conn, actor["tenant"]).snapshot(actor)


def submit(request, action, body, case_id=None):
    with connect() as conn:
        actor = identity(conn, request)
        try:
            key = UUID(request.headers.get("idempotency-key", ""))
        except ValueError:
            return error(request, 422, "request_key", "Provide a UUID Idempotency-Key.")
        execute(
            Mill(conn, actor["tenant"]),
            actor,
            action,
            body.model_dump(),
            key,
            request.state.event,
            case_id,
        )
    return {"ok": True}


@app.post("/api/receipts")
def receive(request: Request, body: Receipt):
    return submit(request, "RECEIVE", body)


@app.post("/api/transformations")
def transform(request: Request, body: Transform):
    return submit(request, "TRANSFORM", body)


@app.post("/api/movements")
def move(request: Request, body: Movement):
    return submit(request, "MOVE", body)


@app.post("/api/recalls")
def draft(request: Request, body: Draft):
    return submit(request, "DRAFT", body)


@app.post("/api/recalls/{case_id}/preview")
def preview(request: Request, case_id: UUID, body: Payload):
    return submit(request, "PREVIEW", body, case_id)


@app.post("/api/recalls/{case_id}/cancel")
def cancel(request: Request, case_id: UUID, body: Payload):
    return submit(request, "CANCEL", body, case_id)


@app.post("/api/recalls/{case_id}/confirm")
def confirm(request: Request, case_id: UUID, body: Confirmation):
    return submit(request, "CONFIRM", body, case_id)


@app.post("/api/recalls/{case_id}/dispositions")
def disposition(request: Request, case_id: UUID, body: Disposition):
    return submit(request, "DISPOSITION", body, case_id)


@app.post("/api/recalls/{case_id}/close")
def close(request: Request, case_id: UUID, body: Payload):
    return submit(request, "CLOSE", body, case_id)


dist = ROOT / "apps/web/dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True), name="client")
