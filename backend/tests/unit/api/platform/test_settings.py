"""Unit tests for `AppSettings` (api/settings.py)."""

from api.platform.settings import (
    AnthropicSettings,
    AppSettings,
    AuthSettings,
    EmailSettings,
    InngestSettings,
)


def test_enable_docs_defaults_to_true():
    assert AppSettings().enable_docs is True


def test_enable_docs_reads_from_environment(monkeypatch):
    monkeypatch.setenv("ENABLE_DOCS", "false")

    assert AppSettings().enable_docs is False


def test_anthropic_settings_reads_api_key_from_environment(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-anthropic-key")

    assert AnthropicSettings().anthropic_api_key == "test-anthropic-key"


def test_inngest_settings_defaults_to_none(monkeypatch):
    monkeypatch.delenv("INNGEST_EVENT_KEY", raising=False)
    monkeypatch.delenv("INNGEST_SIGNING_KEY", raising=False)
    monkeypatch.delenv("INNGEST_DEV_SERVER_URL", raising=False)

    settings = InngestSettings()

    assert settings.inngest_event_key is None
    assert settings.inngest_signing_key is None
    assert settings.inngest_dev_server_url is None


def test_inngest_settings_reads_keys_from_environment(monkeypatch):
    monkeypatch.setenv("INNGEST_EVENT_KEY", "test-event-key")
    monkeypatch.setenv("INNGEST_SIGNING_KEY", "test-signing-key")
    monkeypatch.setenv("INNGEST_DEV_SERVER_URL", "http://inngest:8288")

    settings = InngestSettings()

    assert settings.inngest_event_key == "test-event-key"
    assert settings.inngest_signing_key == "test-signing-key"
    assert settings.inngest_dev_server_url == "http://inngest:8288"


def test_inngest_settings_app_id_defaults_to_keryx(monkeypatch):
    monkeypatch.delenv("INNGEST_APP_ID", raising=False)

    assert InngestSettings().inngest_app_id == "keryx"


def test_inngest_settings_app_id_reads_from_environment(monkeypatch):
    monkeypatch.setenv("INNGEST_APP_ID", "keryx-staging")

    assert InngestSettings().inngest_app_id == "keryx-staging"


def test_auth_settings_reads_token_secret_from_environment(monkeypatch):
    monkeypatch.setenv("TOKEN_SECRET", "test-token-secret")

    assert AuthSettings().token_secret == "test-token-secret"


def test_email_settings_reads_resend_api_key_from_environment(monkeypatch):
    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")

    assert EmailSettings().resend_api_key == "re_test_key"


def test_email_settings_from_address_has_a_default(monkeypatch):
    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")
    monkeypatch.delenv("EMAIL_FROM_ADDRESS", raising=False)

    assert EmailSettings().email_from_address == "Keryx <noreply@keryx.app>"


def test_email_settings_frontend_url_defaults_to_localhost(monkeypatch):
    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")
    monkeypatch.delenv("FRONTEND_URL", raising=False)

    assert EmailSettings().frontend_url == "http://localhost"


def test_email_settings_admin_notification_email_is_unset_by_default(monkeypatch):
    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")
    monkeypatch.delenv("ADMIN_NOTIFICATION_EMAIL", raising=False)

    assert EmailSettings().admin_notification_email is None


def test_email_settings_reads_admin_notification_email_from_environment(monkeypatch):
    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")
    monkeypatch.setenv("ADMIN_NOTIFICATION_EMAIL", "admin@keryx.app")

    assert EmailSettings().admin_notification_email == "admin@keryx.app"
