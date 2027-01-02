"""The MEDIA_ environment namespace under auth-sdk-m8 3.6's unknown-key check.

The SDK refuses an environment key that sits in a setting's namespace but names
no setting. The migration suite's server URLs (``MEDIA_TEST_*``) are reserved,
so CI can set them; any other unknown ``MEDIA_`` key still refuses startup.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from media_service.core.config import Settings


def test_no_setting_uses_the_reserved_test_prefix() -> None:
    assert Settings.RESERVED_ENV_PREFIXES == ("MEDIA_TEST_",)
    assert not [f for f in Settings.model_fields if f.startswith("MEDIA_TEST_")]


@pytest.mark.parametrize(
    "key",
    [
        "MEDIA_TEST_POSTGRES_URL",
        "MEDIA_TEST_MYSQL_URL",
        "MEDIA_TEST_MARIADB_URL",
        "MEDIA_TEST_REQUIRE_SERVER",
    ],
)
def test_the_migration_suite_keys_are_accepted(
    monkeypatch: pytest.MonkeyPatch, key: str
) -> None:
    monkeypatch.setenv(key, "postgresql+psycopg2://u:p@h/postgres")
    Settings()


def test_a_mistyped_media_key_is_still_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MEDIA_REDIS_HOTS", "redis")
    with pytest.raises(ValidationError, match="MEDIA_REDIS_HOTS"):
        Settings()
