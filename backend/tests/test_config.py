import os
from unittest.mock import patch

from psycopg.conninfo import conninfo_to_dict

from app.core.config import Settings


def test_pg_environment_values_are_escaped_in_connection_string():
    password = "has spaces and 'quotes'"
    environment = {
        "DB_URL": "",
        "PGHOST": "localhost",
        "PGPORT": "5432",
        "PGUSER": "test-user",
        "PGPASSWORD": password,
        "PGDATABASE": "test-database",
    }

    with patch.dict(os.environ, environment):
        settings = Settings.from_environment()

    assert settings.database_url is not None
    assert conninfo_to_dict(settings.database_url)["password"] == password
