"""Environment configuration for the web API; never logs secret values."""

from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import load_dotenv
from psycopg.conninfo import make_conninfo

PROJECT_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(PROJECT_ROOT / ".env", override=False)


def _bounded_int(name: str, default: int, minimum: int, maximum: int) -> int:
    value = os.environ.get(name, str(default)).strip()
    try:
        parsed = int(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer.") from exc
    if not minimum <= parsed <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}.")
    return parsed


@dataclass(frozen=True)
class Settings:
    database_url: str | None
    jwt_secret_key: str
    cors_origins: tuple[str, ...]
    access_token_minutes: int
    refresh_token_days: int
    login_account_max_attempts: int
    login_ip_max_attempts: int
    login_window_seconds: int
    login_block_seconds: int

    @classmethod
    def from_environment(cls) -> "Settings":
        database_url = os.environ.get("DB_URL", "").strip() or None
        if database_url is None:
            names = ("PGHOST", "PGPORT", "PGUSER", "PGPASSWORD", "PGDATABASE")
            values = {name: os.environ.get(name, "").strip() for name in names}
            if all(values.values()):
                database_url = make_conninfo(
                    host=values["PGHOST"],
                    port=values["PGPORT"],
                    user=values["PGUSER"],
                    password=values["PGPASSWORD"],
                    dbname=values["PGDATABASE"],
                )

        origins = tuple(
            value.strip()
            for value in os.environ.get("CORS_ORIGINS", "http://localhost:5173").split(",")
            if value.strip()
        )
        if "*" in origins:
            raise ValueError("CORS_ORIGINS must list explicit origins; wildcard is not allowed.")
        return cls(
            database_url=database_url,
            jwt_secret_key=os.environ.get("JWT_SECRET_KEY", ""),
            cors_origins=origins,
            access_token_minutes=_bounded_int("ACCESS_TOKEN_MINUTES", 20, 1, 1440),
            refresh_token_days=_bounded_int("REFRESH_TOKEN_DAYS", 7, 1, 90),
            login_account_max_attempts=_bounded_int("LOGIN_ACCOUNT_MAX_ATTEMPTS", 5, 1, 100),
            login_ip_max_attempts=_bounded_int("LOGIN_IP_MAX_ATTEMPTS", 20, 1, 100),
            login_window_seconds=_bounded_int("LOGIN_WINDOW_SECONDS", 900, 60, 86400),
            login_block_seconds=_bounded_int("LOGIN_BLOCK_SECONDS", 900, 60, 86400),
        )


settings = Settings.from_environment()
