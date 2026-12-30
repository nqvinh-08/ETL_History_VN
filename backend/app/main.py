"""FastAPI application entry point."""

from contextlib import asynccontextmanager
import logging

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.admin import router as admin_router
from app.api.public import router as public_router
from app.core.config import settings
from app.db import get_db
from app.security import validate_signing_key

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


def validate_startup_security() -> None:
    validate_signing_key(settings.jwt_secret_key)


@asynccontextmanager
async def lifespan(_app):
    validate_startup_security()
    yield


app = FastAPI(
    title="Sử Việt API",
    version="1.0.0",
    description="API cho dữ liệu lịch sử đã xác minh và công cụ quản trị.",
    docs_url="/api/docs",
    redoc_url=None,
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault(
        "Permissions-Policy",
        "camera=(), microphone=(), geolocation=()",
    )
    return response


api_router = APIRouter()
api_router.include_router(public_router)
api_router.include_router(admin_router)
app.include_router(api_router, prefix="/api/v1")


def _http_error_code(status_code: int, detail: object) -> str:
    if isinstance(detail, dict) and isinstance(detail.get("code"), str):
        return detail["code"]
    if status_code == 404:
        return "endpoint_not_found" if detail == "Not Found" else "resource_not_found"
    return {
        401: "unauthorized",
        403: "forbidden",
        422: "invalid_request",
        503: "service_unavailable",
    }.get(status_code, "http_error")


@app.exception_handler(StarletteHTTPException)
async def handle_http_error(_request: Request, exc: StarletteHTTPException):
    detail = exc.detail
    message = (
        detail
        if isinstance(detail, str)
        else detail.get("message")
        if isinstance(detail, dict) and isinstance(detail.get("message"), str)
        else "Yêu cầu không thành công."
    )
    return JSONResponse(
        status_code=exc.status_code,
        headers=exc.headers,
        content={
            "error": {
                "code": _http_error_code(exc.status_code, detail),
                "status": exc.status_code,
                "message": message,
            }
        },
    )


@app.exception_handler(RequestValidationError)
async def handle_validation_error(_request: Request, exc: RequestValidationError):
    errors = [
        {"field": ".".join(str(part) for part in error["loc"]), "message": error["msg"]}
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "invalid_request",
                "status": 422,
                "message": "Dữ liệu gửi lên không hợp lệ.",
                "details": errors,
            }
        },
    )


@app.get("/health/live", tags=["health"])
def live():
    return {"status": "ok"}


@app.get("/health/ready", tags=["health"])
def ready(connection=Depends(get_db)):
    migration = connection.execute(
        "select 1 from raw.schema_migrations where migration_name=%s",
        ("010_admin_user_email.sql",),
    ).fetchone()
    if migration is None:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "database_schema_mismatch",
                "message": "Cơ sở dữ liệu chưa có migration web 010.",
            },
        )
    return {"status": "ready"}

