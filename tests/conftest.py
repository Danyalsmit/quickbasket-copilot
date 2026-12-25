"""Shared offline setup for every test.

The autouse fixture points DB_PATH at a temporary file for every test, old and
new, so no test can read or write the real ``db/`` folder.
"""

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def temporary_db_path(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Path:
    """Set DB_PATH to this test's temporary SQLite database file."""
    db_file = tmp_path / "quickbasket.db"
    monkeypatch.setenv("DB_PATH", str(db_file))
    return db_file
