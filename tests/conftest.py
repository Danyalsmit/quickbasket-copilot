"""Shared offline setup for every test.

The autouse fixture points DB_PATH at a temporary file for every test, old and
new, so no test can read or write the real ``db/`` folder.
"""

import os
import tempfile
import uuid
from pathlib import Path

import dotenv
import pytest


def _disabled_load_dotenv(*args: object, **kwargs: object) -> bool:
    """Prevent any test from loading dotenv files."""
    return False


os.environ["PYTHON_DOTENV_DISABLED"] = "1"
dotenv.load_dotenv = _disabled_load_dotenv


def pytest_sessionstart(session: pytest.Session) -> None:
    """Prove dotenv loading stays disabled for both supported import styles."""
    sentinel_name = f"QUICKBASKET_DOTENV_SENTINEL_{uuid.uuid4().hex.upper()}"
    sentinel_value = uuid.uuid4().hex
    with tempfile.TemporaryDirectory() as directory:
        dotenv_file = Path(directory) / ".env"
        dotenv_file.write_text(
            f"{sentinel_name}={sentinel_value}\n",
            encoding="utf-8",
        )
        assert dotenv.load_dotenv(dotenv_path=dotenv_file) is False
        from dotenv import load_dotenv

        assert load_dotenv(dotenv_path=dotenv_file) is False
        assert sentinel_name not in os.environ


@pytest.fixture(autouse=True)
def temporary_db_path(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Path:
    """Set DB_PATH to this test's temporary SQLite database file."""
    db_file = tmp_path / "quickbasket.db"
    monkeypatch.setenv("DB_PATH", str(db_file))
    return db_file
