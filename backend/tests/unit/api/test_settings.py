"""Unit tests for `AppSettings` (api/settings.py)."""

from api.settings import AppSettings


def test_enable_docs_defaults_to_true():
    assert AppSettings().enable_docs is True


def test_enable_docs_reads_from_environment(monkeypatch):
    monkeypatch.setenv("ENABLE_DOCS", "false")

    assert AppSettings().enable_docs is False
