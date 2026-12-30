import pytest
from dataclasses import replace
from pydantic import ValidationError

from app import main
from app.core.config import Settings
from app.schemas import UserCreate, UserUpdate


def test_user_create_normalizes_username_and_display_name():
    user = UserCreate(
        username="  Vinh.Admin  ",
        display_name="  Administrator  ",
        email="  Admin@SuViet.local ",
        password="a-strong-admin-password",
    )

    assert user.username == "vinh.admin"
    assert user.display_name == "Administrator"
    assert user.email == "admin@suviet.local"


@pytest.mark.parametrize(
    "values",
    [
        {"username": "   ", "display_name": "Admin", "password": "a-strong-admin-password"},
        {"username": "bad username", "display_name": "Admin", "password": "a-strong-admin-password"},
        {"username": "admin", "display_name": " \t ", "password": "a-strong-admin-password"},
    ],
)
def test_user_create_rejects_whitespace_only_and_embedded_username_spaces(values):
    with pytest.raises(ValidationError):
        UserCreate(**values)


@pytest.mark.parametrize("values", [{}, {"role": None}, {"display_name": None}, {"is_active": None}])
def test_user_update_rejects_empty_or_null_updates(values):
    with pytest.raises(ValidationError):
        UserUpdate(**values)


def test_user_update_trims_display_name():
    assert UserUpdate(display_name="  Admin  ").display_name == "Admin"


def test_user_email_validation_normalizes_and_rejects_malformed_addresses():
    assert UserCreate(
        username="historian",
        display_name="Historian",
        email="editor@example.org",
        password="a-strong-admin-password",
    ).email == "editor@example.org"
    with pytest.raises(ValidationError):
        UserCreate(
            username="historian",
            display_name="Historian",
            email="not-an-email",
            password="a-strong-admin-password",
        )


@pytest.mark.parametrize(
    ("name", "value", "message"),
    [
        ("ACCESS_TOKEN_MINUTES", "0", "between 1 and 1440"),
        ("ACCESS_TOKEN_MINUTES", "1441", "between 1 and 1440"),
        ("ACCESS_TOKEN_MINUTES", "not-a-number", "must be an integer"),
        ("REFRESH_TOKEN_DAYS", "91", "between 1 and 90"),
    ],
)
def test_token_lifetime_settings_reject_invalid_bounds(monkeypatch, name, value, message):
    monkeypatch.setenv(name, value)

    with pytest.raises(ValueError, match=message):
        Settings.from_environment()


def test_token_lifetime_settings_accept_inclusive_bounds(monkeypatch):
    monkeypatch.setenv("ACCESS_TOKEN_MINUTES", "1440")
    monkeypatch.setenv("REFRESH_TOKEN_DAYS", "90")

    configured = Settings.from_environment()

    assert configured.access_token_minutes == 1440
    assert configured.refresh_token_days == 90


def test_startup_rejects_short_jwt_secret(monkeypatch):
    monkeypatch.setattr(main, "settings", replace(Settings.from_environment(), jwt_secret_key="short"))

    with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
        main.validate_startup_security()


def test_cors_wildcard_is_rejected(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "*")

    with pytest.raises(ValueError, match="wildcard"):
        Settings.from_environment()


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("LOGIN_ACCOUNT_MAX_ATTEMPTS", "0"),
        ("LOGIN_IP_MAX_ATTEMPTS", "101"),
        ("LOGIN_WINDOW_SECONDS", "59"),
        ("LOGIN_BLOCK_SECONDS", "86401"),
    ],
)
def test_login_limiter_settings_reject_invalid_bounds(monkeypatch, name, value):
    monkeypatch.setenv(name, value)

    with pytest.raises(ValueError):
        Settings.from_environment()
