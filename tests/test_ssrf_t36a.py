"""Regression tests for the SSRF guard fix (media-documents plan T36a, audit F10).

Pins the D-20 precedence the gateway already follows: IPv4-mapped IPv6 is
normalised first; the always-blocked classes apply before the allowlist;
production refuses every address that is not globally routable (CGNAT
included); every resolved answer is checked; allowlisted names are scoped to
one port; userinfo is refused. ``tests/test_ssrf.py`` is left unchanged.
"""

import ipaddress
import logging

import pytest

from media_service.core.ssrf import (
    WebhookPolicy,
    WebhookTargetError,
    build_url_guard,
    check_webhook_url,
)

LOCAL = WebhookPolicy(production=False, allowed_internal_hosts=frozenset())
PROD = WebhookPolicy(production=True, allowed_internal_hosts=frozenset())


def _resolver(*ips: str):
    return lambda _host: list(ips)


def _allow(*entries: str, production: bool = True) -> WebhookPolicy:
    return WebhookPolicy(
        production=production, allowed_internal_hosts=frozenset(entries)
    )


# ── CGNAT and other non-global ranges (production) ───────────────────────────


def test_cgnat_is_not_private_in_python_but_not_global():
    """Why ``is_private`` was not enough: CGNAT is neither private nor global."""
    ip = ipaddress.ip_address("100.64.0.1")
    assert not ip.is_private
    assert not ip.is_global


@pytest.mark.parametrize("ip", ["100.64.0.1", "100.127.255.254"])
def test_cgnat_literal_rejected_in_production(ip):
    with pytest.raises(WebhookTargetError, match="private address"):
        check_webhook_url(f"https://{ip}/h", policy=PROD)


def test_cgnat_answer_rejected_in_production_at_send_time():
    with pytest.raises(WebhookTargetError, match="private address"):
        check_webhook_url(
            "https://hook.example.com/h", policy=PROD, resolver=_resolver("100.64.0.1")
        )


@pytest.mark.parametrize("ip", ["198.18.0.1", "192.0.0.8", "fd00::1"])
def test_other_non_global_ranges_rejected_in_production(ip):
    with pytest.raises(WebhookTargetError, match="private address"):
        check_webhook_url(
            "https://hook.example.com/h", policy=PROD, resolver=_resolver(ip)
        )


def test_cgnat_still_reachable_in_local():
    check_webhook_url(
        "http://hook.example.com/h", policy=LOCAL, resolver=_resolver("100.64.0.1")
    )  # no raise


# ── IPv4-mapped IPv6 is normalised first ─────────────────────────────────────


@pytest.mark.parametrize(
    ("mapped", "policy", "match"),
    [
        ("::ffff:127.0.0.1", LOCAL, "blocked address"),
        ("::ffff:169.254.169.254", LOCAL, "blocked address"),
        ("::ffff:10.0.0.1", PROD, "private address"),
        ("::ffff:100.64.0.1", PROD, "private address"),
    ],
)
def test_mapped_ipv6_answer_classified_as_its_ipv4(mapped, policy, match):
    with pytest.raises(WebhookTargetError, match=match):
        check_webhook_url(
            "https://hook.example.com/h", policy=policy, resolver=_resolver(mapped)
        )


@pytest.mark.parametrize(
    "url", ["http://[::ffff:127.0.0.1]/h", "http://[::ffff:7f00:1]/h"]
)
def test_mapped_ipv6_literal_loopback_rejected(url):
    with pytest.raises(WebhookTargetError, match=r"blocked address \(127\.0\.0\.1\)"):
        check_webhook_url(url, policy=LOCAL)


def test_mapped_ipv6_public_answer_accepted_in_production():
    check_webhook_url(
        "https://hook.example.com/h",
        policy=PROD,
        resolver=_resolver("::ffff:93.184.216.34"),
    )  # no raise


# ── every resolved answer is checked ─────────────────────────────────────────


@pytest.mark.parametrize(
    ("answers", "policy"),
    [
        (("93.184.216.34", "127.0.0.1"), LOCAL),
        (("127.0.0.1", "93.184.216.34"), LOCAL),
        (("2606:2800:220:1::1", "::ffff:100.64.0.9"), PROD),
        (("93.184.216.34", "fe80::1%eth0"), PROD),
    ],
)
def test_mixed_answers_one_bad_rejects(answers, policy):
    with pytest.raises(WebhookTargetError):
        check_webhook_url(
            "https://hook.example.com/h", policy=policy, resolver=_resolver(*answers)
        )


def test_malformed_answer_is_rejected():
    with pytest.raises(WebhookTargetError, match="non-address"):
        check_webhook_url(
            "https://hook.example.com/h", policy=PROD, resolver=_resolver("not-an-ip")
        )


# ── always-blocked classes apply before the allowlist ────────────────────────


@pytest.mark.parametrize(
    "answer", ["127.0.0.1", "::1", "169.254.169.254", "::ffff:127.0.0.1"]
)
def test_loopback_via_allowlisted_name_rejected(answer):
    policy = _allow("media_worker:8000")
    with pytest.raises(WebhookTargetError, match="blocked address"):
        check_webhook_url(
            "http://media_worker:8000/h", policy=policy, resolver=_resolver(answer)
        )


@pytest.mark.parametrize("production", [True, False])
def test_allowlisted_literal_loopback_still_blocked(production):
    policy = _allow("127.0.0.1", "127.0.0.1:80", production=production)
    with pytest.raises(WebhookTargetError, match="blocked address"):
        check_webhook_url("http://127.0.0.1/h", policy=policy)


def test_allowlisted_name_exempt_from_private_rule_at_send_time():
    check_webhook_url(
        "http://media_worker:8000/h",
        policy=_allow("media_worker:8000"),
        resolver=_resolver("172.18.0.4", "100.64.0.3"),
    )  # no raise


# ── allowlisted names are scoped to a port ───────────────────────────────────


def test_allowlisted_name_on_other_port_rejected():
    policy = _allow("media_worker:8000")
    with pytest.raises(WebhookTargetError, match="https"):
        check_webhook_url("http://media_worker:6379/h", policy=policy)
    with pytest.raises(WebhookTargetError, match="private address"):
        check_webhook_url(
            "https://media_worker:6379/h",
            policy=policy,
            resolver=_resolver("172.18.0.4"),
        )


def test_bare_allowlist_entry_covers_only_the_default_port():
    policy = _allow("media_worker")
    check_webhook_url(
        "http://media_worker/h", policy=policy, resolver=_resolver("172.18.0.4")
    )  # port 80: no raise
    check_webhook_url(
        "https://media_worker/h", policy=policy, resolver=_resolver("172.18.0.4")
    )  # port 443: no raise
    with pytest.raises(WebhookTargetError, match="https"):
        check_webhook_url("http://media_worker:8000/h", policy=policy)


def test_allowlisted_ipv6_literal_entry_with_port():
    policy = _allow("[fd00::5]:8443")
    check_webhook_url("https://[fd00::5]:8443/h", policy=policy)  # no raise
    with pytest.raises(WebhookTargetError, match="private address"):
        check_webhook_url("https://[fd00::5]:9443/h", policy=policy)


def test_allowlist_from_settings_keeps_port_entries():
    class _S:
        ENVIRONMENT = "production"
        STRICT_PRODUCTION_MODE = False
        MEDIA_WEBHOOK_ALLOWED_INTERNAL_HOSTS = [" Media_Worker:8000 "]

    policy = WebhookPolicy.from_settings(_S())
    assert policy.allows("media_worker", 8000, "http")
    assert not policy.allows("media_worker", 8001, "http")


def test_trailing_dot_host_matches_allowlist():
    check_webhook_url("http://media_worker.:8000/h", policy=_allow("media_worker:8000"))


def test_invalid_port_rejected():
    with pytest.raises(WebhookTargetError, match="port"):
        check_webhook_url("https://hook.example.com:99999/h", policy=PROD)


# ── userinfo is refused (create time and send time) ──────────────────────────


@pytest.mark.parametrize(
    "url",
    [
        "https://user:pass@hook.example.com/h",
        "https://token@hook.example.com/h",
        "https://:pass@hook.example.com/h",
        "https://@hook.example.com/h",
    ],
)
def test_userinfo_rejected_static_and_resolved(url):
    with pytest.raises(WebhookTargetError, match="userinfo"):
        check_webhook_url(url, policy=LOCAL)
    with pytest.raises(WebhookTargetError, match="userinfo"):
        check_webhook_url(url, policy=LOCAL, resolver=_resolver("93.184.216.34"))


def test_userinfo_rejected_even_for_allowlisted_host():
    with pytest.raises(WebhookTargetError, match="userinfo"):
        check_webhook_url("http://u:p@media_worker/h", policy=_allow("media_worker"))


def test_guard_log_never_carries_the_url(caplog):
    url = "https://u:s3cr3t@hook.example.com/h?token=abc"
    guard = build_url_guard(PROD, resolver=_resolver("93.184.216.34"))
    with caplog.at_level(logging.DEBUG):
        assert guard(url) is False
    assert "s3cr3t" not in caplog.text
    assert "token=abc" not in caplog.text
    assert "://" not in caplog.text
