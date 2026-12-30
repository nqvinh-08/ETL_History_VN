"""Request-scoped PostgreSQL access using the same psycopg driver as ETL."""

import logging
from collections.abc import Iterator

import psycopg
from psycopg.rows import dict_row
from fastapi import HTTPException

from app.core.config import settings

logger = logging.getLogger(__name__)


def get_db() -> Iterator[psycopg.Connection]:
    if not settings.database_url:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "database_unconfigured",
                "message": "PostgreSQL chưa được cấu hình.",
            },
        )
    try:
        with psycopg.connect(settings.database_url, row_factory=dict_row) as connection:
            yield connection
    except (psycopg.errors.UndefinedColumn, psycopg.errors.UndefinedTable) as exc:
        logger.error(
            "PostgreSQL schema mismatch (SQLSTATE=%s; %s).",
            exc.sqlstate,
            exc.diag.message_primary,
        )
        raise HTTPException(
            status_code=503,
            detail={
                "code": "database_schema_mismatch",
                "message": "Cơ sở dữ liệu thiếu cột hoặc bảng cần thiết; hãy kiểm tra migration.",
            },
        ) from None
    except psycopg.OperationalError as exc:
        logger.error(
            "PostgreSQL connection failed (SQLSTATE=%s, exception=%s).",
            exc.sqlstate,
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=503,
            detail={
                "code": "database_unavailable",
                "message": "Database hiện không khả dụng.",
            },
        ) from None
    except psycopg.Error as exc:
        logger.error(
            "PostgreSQL query failed (SQLSTATE=%s, exception=%s).",
            exc.sqlstate,
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=500,
            detail={
                "code": "database_query_failed",
                "message": "Backend không thể xử lý truy vấn cơ sở dữ liệu.",
            },
        ) from None
