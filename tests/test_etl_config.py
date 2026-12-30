import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from psycopg.conninfo import conninfo_to_dict

from etl.config import ETLConfig, load_environment, validate_db_url_pg_settings


class TestETLConfig(unittest.TestCase):
    def test_pg_credentials_are_encoded_as_conninfo(self) -> None:
        password = "p@ss word'quoted"
        env = {
            "DB_URL": "",
            "PGHOST": "localhost",
            "PGPORT": "5433",
            "PGUSER": "test-user",
            "PGPASSWORD": password,
            "PGDATABASE": "test-database",
        }
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, env):
                config = ETLConfig(project_root=Path(tmp))

        parsed = conninfo_to_dict(config.db_url)
        self.assertEqual(parsed["password"], password)
        self.assertEqual(parsed["dbname"], "test-database")

    def test_missing_connection_settings_fail_explicitly(self) -> None:
        env = {
            "DB_URL": "",
            "PGHOST": "",
            "PGPORT": "",
            "PGUSER": "",
            "PGPASSWORD": "",
            "PGDATABASE": "",
        }
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, env):
                with self.assertRaisesRegex(ValueError, "DB_URL or complete PostgreSQL settings"):
                    ETLConfig(project_root=Path(tmp))

    def test_dotenv_can_be_disabled_for_isolated_runs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".env").write_text("ETL_TEST_SECRET=must-not-load\n", encoding="utf-8")
            with patch.dict(os.environ, {"PYTHON_DOTENV_DISABLED": "1"}, clear=False):
                os.environ.pop("ETL_TEST_SECRET", None)
                load_environment(root)
            self.assertNotIn("ETL_TEST_SECRET", os.environ)

    def test_dbt_settings_must_match_db_url_without_revealing_values(self) -> None:
        env = {
            "PGHOST": "localhost",
            "PGPORT": "5433",
            "PGUSER": "test-user",
            "PGPASSWORD": "different-secret",
            "PGDATABASE": "test-database",
        }
        with self.assertRaisesRegex(ValueError, "mismatched variables: PGPASSWORD"):
            validate_db_url_pg_settings(
                "host=localhost port=5433 user=test-user password=source-secret "
                "dbname=test-database",
                env,
            )


if __name__ == "__main__":
    unittest.main()
