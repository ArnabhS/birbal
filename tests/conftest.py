import pytest

from backend import store


@pytest.fixture(autouse=True)
def fresh_store(tmp_path, monkeypatch):
    """Every test gets its own empty SQLite file; nothing touches /data."""
    path = str(tmp_path / "birbal-test.db")
    monkeypatch.setenv("DB_PATH", path)
    return store.reset_store_for_tests(path)
