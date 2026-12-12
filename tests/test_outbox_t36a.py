"""Delivery-side regression tests for the SSRF fix (media-documents plan T36a).

The delivery client ignores proxy/TLS environment variables and never follows
redirects; a userinfo URL is refused at send time; no log line carries a
subscriber URL; a subscriber's reply is read only up to a bound.
"""

import logging
import uuid
from collections.abc import Iterator

import httpx
import pytest
from sqlmodel import Session, select

import media_service.maintenance_worker as mw
from media_service.controllers import outbox as outbox_mod
from media_service.controllers.outbox import OutboxDeliveryController
from media_service.core.ssrf import WebhookPolicy, build_url_guard
from media_service.db_models.media_objects import utcnow
from media_service.db_models.outbox import OutboxEvent, OutboxStatus, Subscription

SECRET = "a-strong-subscriber-secret-123456"
#: A path segment standing in for a capability a real webhook URL can carry.
URL_MARKER = "private-path-marker"
SECRET_URL = f"https://hook.example.com/{URL_MARKER}/h"


def _subscription(session: Session, url: str) -> Subscription:
    sub = Subscription(url=url, secret=SECRET, event_types=[], active=True)
    session.add(sub)
    session.commit()
    session.refresh(sub)
    return sub


def _event(session: Session) -> OutboxEvent:
    event = OutboxEvent(
        event_type="object.ready",
        object_id=uuid.uuid4(),
        payload={"k": "v"},
        next_attempt_at=utcnow(),
    )
    session.add(event)
    session.commit()
    session.refresh(event)
    return event


def _deliver(session: Session, client: httpx.Client, url_guard=lambda _u: True):
    return OutboxDeliveryController.deliver_pending(
        session=session,
        client=client,
        now=utcnow(),
        limit=10,
        max_attempts=5,
        backoff_base_seconds=30,
        url_guard=url_guard,
    )


# ── delivery client: no environment, no redirects ────────────────────────────


_PROXY_ENV = ("HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY", "https_proxy", "all_proxy")


def test_delivery_client_ignores_proxy_env(monkeypatch):
    for name in _PROXY_ENV:
        monkeypatch.setenv(name, "http://proxy.invalid:3128")
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)

    # Control: a default client would route through the proxy from the env.
    with httpx.Client() as default_client:
        assert default_client._mounts  # noqa: SLF001 — proves the env is honoured

    with mw._delivery_client() as client:
        assert client.trust_env is False
        assert client.follow_redirects is False
        assert client._mounts == {}  # noqa: SLF001 — no proxy transport mounted


def test_delivery_client_does_not_follow_redirects(session: Session):
    _subscription(session, "https://hook.example.com/h")
    _event(session)
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(307, headers={"Location": "http://169.254.169.254/x"})

    client = httpx.Client(
        transport=httpx.MockTransport(handler), follow_redirects=False
    )
    report = _deliver(session, client)
    assert seen == ["https://hook.example.com/h"]
    assert report.retried == 1


# ── userinfo refused at send ─────────────────────────────────────────────────


def test_userinfo_url_refused_at_send_and_not_posted(session: Session):
    """A pre-existing row with userinfo is never POSTed to (send-time guard)."""
    _subscription(session, "https://user:pw@hook.example.com/h")
    _event(session)
    calls: list[httpx.Request] = []
    client = httpx.Client(
        transport=httpx.MockTransport(lambda r: calls.append(r) or httpx.Response(200))
    )
    guard = build_url_guard(
        WebhookPolicy(production=False, allowed_internal_hosts=frozenset()),
        resolver=lambda _h: ["93.184.216.34"],
    )
    report = _deliver(session, client, url_guard=guard)
    assert calls == []
    assert report.retried == 1


# ── no log line carries a URL ────────────────────────────────────────────────


def _raise_connect(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError(f"cannot reach {request.url}", request=request)


@pytest.mark.parametrize(
    ("handler", "guard_result"),
    [
        (lambda _r: httpx.Response(500), True),  # non-2xx
        (_raise_connect, True),  # transport error whose message holds the URL
        (lambda _r: httpx.Response(200), False),  # blocked by the guard
    ],
)
def test_no_log_line_carries_the_url(session: Session, caplog, handler, guard_result):
    sub = _subscription(session, SECRET_URL)
    _event(session)
    client = httpx.Client(transport=httpx.MockTransport(handler))
    with caplog.at_level(logging.DEBUG, logger="media_service"):
        _deliver(session, client, url_guard=lambda _u: guard_result)
    assert caplog.records, "a warning is expected"
    assert URL_MARKER not in caplog.text
    assert "hook.example.com" not in caplog.text
    assert "://" not in caplog.text
    assert str(sub.id) in caplog.text


# ── reply body read only up to a bound ───────────────────────────────────────


class _CountingStream(httpx.SyncByteStream):
    """An endless reply that counts how many bytes the client pulled."""

    def __init__(self) -> None:
        self.pulled = 0
        self.closed = False

    def __iter__(self) -> Iterator[bytes]:
        chunk = b"x" * 4096
        while True:
            self.pulled += len(chunk)
            yield chunk

    def close(self) -> None:
        self.closed = True


@pytest.mark.parametrize(("status", "outcome"), [(200, "delivered"), (502, "retried")])
def test_oversized_reply_is_cut_and_delivery_recorded(
    session: Session, status: int, outcome: str
):
    _subscription(session, "https://hook.example.com/h")
    _event(session)
    stream = _CountingStream()
    client = httpx.Client(
        transport=httpx.MockTransport(lambda _r: httpx.Response(status, stream=stream))
    )
    report = _deliver(session, client)

    assert getattr(report, outcome) == 1
    assert stream.pulled <= outbox_mod.MAX_RESPONSE_BYTES + 4096
    assert stream.closed
    event = session.exec(select(OutboxEvent)).one()
    expected = OutboxStatus.DELIVERED if status == 200 else OutboxStatus.PENDING
    assert event.status == expected


def test_small_reply_is_read_whole(session: Session):
    _subscription(session, "https://hook.example.com/h")
    _event(session)
    client = httpx.Client(
        transport=httpx.MockTransport(lambda _r: httpx.Response(200, content=b"ok"))
    )
    assert _deliver(session, client).delivered == 1


def test_short_streamed_reply_is_drained_to_its_end(session: Session):
    _subscription(session, "https://hook.example.com/h")
    _event(session)
    stream = _ShortStream()
    client = httpx.Client(
        transport=httpx.MockTransport(lambda _r: httpx.Response(204, stream=stream))
    )
    assert _deliver(session, client).delivered == 1
    assert stream.done


class _ShortStream(httpx.SyncByteStream):
    """A small streamed reply (not preloaded by httpx)."""

    def __init__(self) -> None:
        self.done = False

    def __iter__(self) -> Iterator[bytes]:
        yield b"accepted"
        self.done = True
