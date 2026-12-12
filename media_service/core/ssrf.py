"""SSRF guard for outbound webhook delivery.

Webhook subscriber URLs are operator-supplied (the superuser-only admin
subscription API) and POSTed to from the service-owned worker. Without a guard
a subscriber could aim delivery at the cloud-metadata endpoint, a loopback
admin port, or an internal service — turning the transactional outbox into a
server-side request-forgery primitive. The guard parses the URL, then, at send
time, **resolves the host and inspects every resolved address**.

Rules, in this order (honours the M8 home-lab rule — degrade gracefully, fail
closed only in production):

1. **No userinfo.** A URL carrying ``user:password@`` is refused (it is a
   credential in a URL, and it is logged and stored as one).
2. **IPv4-mapped IPv6 is normalised** to its IPv4 form before any check, so
   ``::ffff:127.0.0.1`` is loopback and ``::ffff:100.64.0.1`` is CGNAT on every
   Python version (3.12 classifies the mapped form on its own).
3. **Always blocked, every environment, before any allowlist:** loopback,
   link-local (including the ``169.254.169.254`` cloud-metadata address),
   multicast, reserved, and the unspecified address. An allowlisted name that
   resolves to one of them is still refused.
4. **Under production/strict, every address must be globally routable**
   (``not ip.is_global`` is refused): RFC1918, ULA, CGNAT ``100.64.0.0/10`` and
   every other special-purpose range. In local/dev these stay reachable so a
   Docker-network subscriber (``http://media_worker:8000``) works.
5. **HTTPS** is required under production/strict; ``http://`` stays allowed in
   local/dev.
6. ``MEDIA_WEBHOOK_ALLOWED_INTERNAL_HOSTS`` exempts a trusted internal
   subscriber from rules 4 and 5 only, and only on one port: an entry is
   ``name:port``, or a bare ``name``, which covers the scheme's default port
   (80 for ``http``, 443 for ``https``) and no other.

``check_webhook_url`` is used at two points: a static pass at subscription
create time (no ``resolver`` — userinfo, scheme, the HTTPS rule and literal-IP
hosts are checked while name resolution is deferred) and the resolved pass at
send time (a ``resolver`` is supplied) via :func:`build_url_guard`.

**Residual (stated, not closed).** The send-time check and the HTTP client
resolve the host separately, so a DNS answer that changes between them (DNS
rebinding) is **not** caught here. TLS hostname verification on ``https``
targets mitigates it. Closing it needs connect-time destination enforcement
(an egress proxy allowlist), as the gateway's D-20 records for its providers.
"""

import ipaddress
import logging
import socket
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urlsplit

_logger = logging.getLogger(__name__)

#: Resolve a hostname to the list of IP strings it points at.
Resolver = Callable[[str], list[str]]

#: Predicate used by the delivery worker: True iff ``url`` is a safe target.
WebhookUrlGuard = Callable[[str], bool]

_IpAddress = ipaddress.IPv4Address | ipaddress.IPv6Address

_DEFAULT_PORTS = {"http": 80, "https": 443}


class WebhookTargetError(ValueError):
    """A webhook URL was rejected by the SSRF guard (operator-actionable)."""


@dataclass(frozen=True)
class WebhookPolicy:
    """Resolved SSRF posture for the current environment.

    ``allowed_internal_hosts`` holds lower-cased ``name`` or ``name:port``
    entries (rule 6 of the module docstring).
    """

    production: bool
    allowed_internal_hosts: frozenset[str]

    @classmethod
    def from_settings(cls, settings: object) -> "WebhookPolicy":
        """Derive the policy from a media-service ``Settings`` instance."""
        environment = getattr(settings, "ENVIRONMENT", "local")
        strict = bool(getattr(settings, "STRICT_PRODUCTION_MODE", False))
        hosts = getattr(settings, "MEDIA_WEBHOOK_ALLOWED_INTERNAL_HOSTS", [])
        return cls(
            production=environment == "production" or strict,
            allowed_internal_hosts=frozenset(
                host.strip().lower() for host in hosts if host.strip()
            ),
        )

    def allows(self, host: str, port: int, scheme: str) -> bool:
        """Whether ``host`` on ``port`` is an allowlisted internal subscriber."""
        key = f"[{host}]" if ":" in host else host
        if f"{key}:{port}" in self.allowed_internal_hosts:
            return True
        return port == _DEFAULT_PORTS[scheme] and host in self.allowed_internal_hosts


@dataclass(frozen=True)
class _Target:
    """A parsed webhook URL: lower-cased host, effective port, scheme."""

    host: str
    port: int
    scheme: str


def _default_resolver(host: str) -> list[str]:
    """Resolve ``host`` to every IP it points at (A/AAAA), via the OS resolver."""
    return [str(info[4][0]) for info in socket.getaddrinfo(host, None)]


def _normalise_ip(raw: str) -> _IpAddress:
    """Parse ``raw`` (scope id dropped); an IPv4-mapped IPv6 becomes its IPv4."""
    ip = ipaddress.ip_address(raw.split("%", 1)[0])
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    return ip


def _as_ip(host: str) -> _IpAddress | None:
    """Parse ``host`` as an IP literal, or return None when it is a name."""
    try:
        return _normalise_ip(host)
    except ValueError:
        return None


def _is_always_blocked(ip: _IpAddress) -> bool:
    """Ranges that are never a legitimate webhook target, in any environment."""
    return (
        ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def _reject_if_blocked(
    ip: _IpAddress, host: str, *, production: bool, allowlisted: bool
) -> None:
    """Raise when ``ip`` is a forbidden target for the current posture."""
    if _is_always_blocked(ip):
        raise WebhookTargetError(
            f"webhook host {host!r} resolves to a blocked address ({ip})"
        )
    if production and not allowlisted and not ip.is_global:
        raise WebhookTargetError(
            f"webhook host {host!r} resolves to a private address ({ip}), "
            "not globally routable; add it to MEDIA_WEBHOOK_ALLOWED_INTERNAL_HOSTS "
            "as name:port to allow"
        )


def _split_target(url: str) -> _Target:
    """Parse ``url``; raise on a bad scheme, userinfo, a missing host or port."""
    parts = urlsplit(url)
    scheme = parts.scheme.lower()
    if scheme not in _DEFAULT_PORTS:
        raise WebhookTargetError("webhook URL scheme must be http or https")
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        raise WebhookTargetError("webhook URL must not carry userinfo")
    if not parts.hostname:
        raise WebhookTargetError("webhook URL has no host")
    try:
        port = parts.port or _DEFAULT_PORTS[scheme]
    except ValueError as exc:
        raise WebhookTargetError("webhook URL port is not valid") from exc
    return _Target(host=parts.hostname.rstrip(".").lower(), port=port, scheme=scheme)


def _resolve_ips(host: str, resolver: Resolver) -> list[_IpAddress]:
    """Resolve ``host``; an empty, failing or malformed answer is a rejection."""
    try:
        addrs = resolver(host)
    except OSError as exc:
        raise WebhookTargetError(f"could not resolve webhook host {host!r}") from exc
    if not addrs:
        raise WebhookTargetError(f"could not resolve webhook host {host!r}")
    try:
        return [_normalise_ip(raw) for raw in addrs]
    except ValueError as exc:
        raise WebhookTargetError(
            f"webhook host {host!r} resolved to a non-address"
        ) from exc


def check_webhook_url(
    url: str, *, policy: WebhookPolicy, resolver: Resolver | None = None
) -> None:
    """Validate ``url`` as a webhook target; raise :class:`WebhookTargetError`.

    With ``resolver=None`` (subscription create time) only userinfo, the
    scheme, the production HTTPS rule, and any literal-IP host are checked —
    name resolution is deferred to send time. With a ``resolver`` (send time)
    the host is resolved and **every** returned address is validated; the
    always-blocked classes apply to an allowlisted name as well.
    """
    target = _split_target(url)
    allowlisted = policy.allows(target.host, target.port, target.scheme)
    if policy.production and not allowlisted and target.scheme != "https":
        raise WebhookTargetError("webhook URL must use https under production")
    literal = _as_ip(target.host)
    if literal is not None:
        addresses = [literal]
    elif resolver is None:
        return
    else:
        addresses = _resolve_ips(target.host, resolver)
    for ip in addresses:
        _reject_if_blocked(
            ip, target.host, production=policy.production, allowlisted=allowlisted
        )


def build_url_guard(
    policy: WebhookPolicy, resolver: Resolver | None = None
) -> WebhookUrlGuard:
    """Build the send-time guard predicate the delivery worker threads in.

    The returned callable resolves the host (default: OS resolver) and returns
    False — logging the reason, never the URL — when the target is blocked, so
    a poisoned subscriber is never POSTed to.
    """

    def guard(url: str) -> bool:
        try:
            check_webhook_url(
                url, policy=policy, resolver=resolver or _default_resolver
            )
        except WebhookTargetError as exc:
            _logger.warning("webhook target blocked by SSRF guard: %s", exc)
            return False
        return True

    return guard
