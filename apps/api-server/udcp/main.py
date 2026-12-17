import logging
import re
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from .config import APP_ENV
from .db import engine
from .errors import UdcpError
from .redact import install as install_redaction
from .state_machine import DEFINITIONS
from .audit import router as audit_router
from .connections import router as connections_router
from .members import router as members_router
from .tenants import router as tenants_router

install_redaction()
log = logging.getLogger("udcp")
app = FastAPI(title="UDCP Control Plane", version="0.1.0", openapi_url="/api/v1/openapi.json", docs_url="/api/v1/docs")
TRACEPARENT = re.compile(r"^00-([0-9a-f]{32})-[0-9a-f]{16}-[0-9a-f]{2}$")


@app.middleware("http")
async def trace_id(request: Request, call_next):
    m = TRACEPARENT.match(request.headers.get("traceparent", ""))
    request.state.trace_id = m.group(1) if m else uuid.uuid4().hex
    response = await call_next(request)
    response.headers["X-Trace-Id"] = request.state.trace_id
    return response


def problem(request: Request, err: UdcpError) -> JSONResponse:
    # shortcut: technical detail shown in development only; gate on audit:read once auth (Keycloak) lands.
    body = err.to_problem(request.state.trace_id, show_detail=APP_ENV == "development")
    # X-Trace-Id set here too: the catch-all 500 handler runs outside the http middleware.
    return JSONResponse(body, status_code=body["status"], media_type="application/problem+json",
                        headers={"X-Trace-Id": request.state.trace_id})


@app.exception_handler(UdcpError)
async def on_udcp_error(request: Request, err: UdcpError):
    return problem(request, err)


@app.exception_handler(RequestValidationError)
async def on_validation(request: Request, err: RequestValidationError):
    # loc/type only: pydantic's `input`/`ctx` echo submitted values, which may be secrets (review H3)
    return problem(request, UdcpError("VAL.INVALID_INPUT", str([(e["loc"], e["type"]) for e in err.errors()])[:1000]))


HTTP_CODES = {404: "VAL.NOT_FOUND", 405: "VAL.METHOD_NOT_ALLOWED"}


@app.exception_handler(StarletteHTTPException)
async def on_http_error(request: Request, err: StarletteHTTPException):
    return problem(request, UdcpError(HTTP_CODES.get(err.status_code, "VAL.INVALID_INPUT")))


@app.exception_handler(DBAPIError)
async def on_db_error(request: Request, err: DBAPIError):
    code = DB_CODES.get(getattr(err.orig, "sqlstate", None))
    return problem(request, UdcpError(code)) if code else await on_unexpected(request, err)


DB_CODES = {
    "UT001": "TENANT.CONTEXT_MISSING",  # platform.current_tenant(): no tenant context (fail-closed)
    "UT002": "TENANT.LAST_OWNER",
    "UT003": "VAL.INVITATION_INVALID",
    "23505": "CONFLICT.ALREADY_EXISTS",
    "22023": "VAL.INVALID_INPUT",
    "40001": "CONFLICT.CONCURRENT_UPDATE",
    "40P01": "CONFLICT.CONCURRENT_UPDATE",
}


@app.exception_handler(Exception)
async def on_unexpected(request: Request, err: Exception):
    log.exception("unhandled error trace_id=%s", request.state.trace_id)
    return problem(request, UdcpError("INTERNAL.UNEXPECTED"))  # never echo the raw exception


app.include_router(tenants_router)
app.include_router(members_router)
app.include_router(audit_router)
app.include_router(connections_router)


@app.get("/api/v1/health")
def health():
    try:
        with engine.connect() as c:
            c.execute(text("select 1"))
    except Exception as e:
        raise UdcpError("DB.CONNECTION_FAILED", type(e).__name__)
    return {"status": "HEALTHY", "environment": APP_ENV, "components": {"postgres": "HEALTHY"}}


@app.get("/api/v1/meta/state-machines")
def state_machines():
    return DEFINITIONS
