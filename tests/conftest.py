"""Shared pytest fixtures for media-service tests."""

import os
import uuid

# ── 1. Set required env vars BEFORE any media_service imports ────────────────
_TEST_ENV = {
    "DOMAIN": "localhost",
    "ENVIRONMENT": "local",
    "PROJECT_NAME": "M8TestApp",
    "STACK_NAME": "m8-test",
    "API_PREFIX": "/media",
    "AUTH_PREFIX": "/user",
    "BACKEND_HOST": "http://localhost:9000",
    "FRONTEND_HOST": "http://localhost:5173",
    "BACKEND_CORS_ORIGINS": "http://localhost",
    "AUTH_SERVICE_ROLE": "consumer",
    "TOKEN_MODE": "stateless",
    # auth-sdk-m8 >= 1.0.0 is secure-by-default; use the documented local opt-outs
    # so unit tests boot without cross-service issuer/audience binding or a shared
    # event-signing key (the event bus is not wired into any service yet).
    "TOKEN_STRICT_VALIDATION": "false",
    "EVENT_SIGNING_ENABLED": "false",
    "ACCESS_SECRET_KEY": "TestSecret!Key4UnitTests_onlyXYZ0987",
    "REFRESH_SECRET_KEY": "TestRefresh!Key4UnitTests_onlyABC1234",
    "ACCESS_TOKEN_ALGORITHM": "HS256",
    "REFRESH_TOKEN_ALGORITHM": "HS256",
    # media-service refuses the upstream default, Mysql (T36).
    "SELECTED_DB": "Postgres",
    "DB_HOST": "127.0.0.1",
    "DB_PORT": "5432",
    "DB_DATABASE": "test_db",
    "DB_USER": "test",
    "DB_PASSWORD": "TestDb!Pass1secure",
    "S3_ACCESS_KEY": "testmediarw",
    "S3_SECRET_KEY": "TestStorage!Secret1",
    "MEDIA_REDIS_PASSWORD": "TestRedis!Pass1secure",
    "MEDIA_INTERNAL_SERVICE_TOKEN": "TestService!Token1secure",
    "MEDIA_SHARE_SIGNING_SECRET": "TestShare!Signing1secureKey0987",
    "METRICS_ENABLED": "false",
}
SERVICE_TOKEN = _TEST_ENV["MEDIA_INTERNAL_SERVICE_TOKEN"]
for _k, _v in _TEST_ENV.items():
    os.environ.setdefault(_k, _v)

# ── 2. Prevent the local .env file (which may contain extra fields) from ──────
#       being loaded — must happen BEFORE the first media_service import.
import auth_sdk_m8.utils.paths as _paths_mod  # noqa: E402

_real_find_dotenv = _paths_mod.find_dotenv
_paths_mod.find_dotenv = lambda *_a, **_kw: ""

# ── 3. Now safe to import media_service ──────────────────────────────────────
import pytest  # noqa: E402
from fastapi import HTTPException, status  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlmodel import Session, SQLModel, create_engine  # noqa: E402
from sqlmodel.pool import StaticPool  # noqa: E402
from unittest.mock import AsyncMock, MagicMock  # noqa: E402

from auth_sdk_m8 import has_minimum_role  # noqa: E402
from auth_sdk_m8.schemas.base import RoleType  # noqa: E402
from auth_sdk_m8.schemas.user import UserModel  # noqa: E402
from fastapi_m8 import has_superuser_privileges  # noqa: E402

# Import all table models so SQLModel.metadata is populated before create_all.
import media_service.db_models.categories  # noqa: F401, E402
import media_service.db_models.export_jobs  # noqa: F401, E402
import media_service.db_models.image_presets  # noqa: F401, E402
import media_service.db_models.media_object_categories  # noqa: F401, E402
import media_service.db_models.media_objects  # noqa: F401, E402
import media_service.db_models.media_variants  # noqa: F401, E402
import media_service.db_models.outbox  # noqa: F401, E402
import media_service.db_models.share_tokens  # noqa: F401, E402
import media_service.db_models.storage_usage  # noqa: F401, E402
import media_service.db_models.upload_sessions  # noqa: F401, E402
import media_service.db_models.variant_jobs  # noqa: F401, E402

from media_service.app.deps import get_storage  # noqa: E402
from media_service.core.arq import get_arq_pool  # noqa: E402
from media_service.core.deps import (  # noqa: E402
    auth,
    get_current_user,
    get_db,
    get_optional_user,
)
from media_service.core.rate_limit import get_redis_client  # noqa: E402
from media_service.main import app  # noqa: E402
from media_service.storage.client import ObjectStorage  # noqa: E402

# Restore find_dotenv after all imports are done (good hygiene).
_paths_mod.find_dotenv = _real_find_dotenv


# ── anyio backend — restrict to asyncio (trio not installed) ──────────────────


@pytest.fixture(params=["asyncio"])
def anyio_backend():
    """Run anyio-marked tests only on asyncio (trio is not installed)."""
    return "asyncio"


# ── Fixtures ──────────────────────────────────────────────────────────────────


@pytest.fixture(name="engine")
def engine_fixture():
    """Fresh in-memory SQLite engine per test (prevents cross-test pollution)."""
    _engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(_engine)
    yield _engine
    SQLModel.metadata.drop_all(_engine)


@pytest.fixture(name="session")
def session_fixture(engine):
    """Database session backed by the per-test in-memory SQLite engine."""
    with Session(engine) as _session:
        yield _session


@pytest.fixture
def mock_storage() -> MagicMock:
    """Mock ObjectStorage with spec so attribute access is validated."""
    return MagicMock(spec=ObjectStorage)


@pytest.fixture
def mock_redis() -> MagicMock:
    """Mock Redis client — returns count=1 (under limit) by default."""
    mock = MagicMock()
    mock.incr.return_value = 1
    return mock


@pytest.fixture
def fake_arq_pool() -> MagicMock:
    """Fake ARQ pool whose ``enqueue_job`` is an awaitable spy."""
    pool = MagicMock()
    pool.enqueue_job = AsyncMock()
    return pool


def _make_user(
    is_superuser: bool = False, user_id: uuid.UUID | None = None
) -> UserModel:
    """Build the fixture principal for the shared clients.

    The non-superuser default is ``writer``, not ``user`` (A16): under the role
    tiers a ``USER`` principal may read public items and nothing else, so it
    cannot own the objects, categories, presets and share links the bulk of this
    suite creates and mutates. ``writer`` is the lowest tier that can actually be
    the owner these tests assume. The deny side of every tier is proved
    end-to-end in ``test_role_tiers.py`` against real tokens, not here.
    """
    uid = user_id or uuid.uuid4()
    return UserModel(
        id=str(uid),
        email="test@example.com",
        is_active=True,
        is_superuser=is_superuser,
        role="superadmin" if is_superuser else "writer",
    )


@pytest.fixture
def current_user() -> UserModel:
    """Regular (non-superuser) authenticated user, writer tier."""
    return _make_user()


@pytest.fixture
def superuser() -> UserModel:
    """Superuser authenticated user."""
    return _make_user(is_superuser=True)


def _make_client(
    session: Session,
    mock_storage: MagicMock,
    user: UserModel,
    mock_redis: MagicMock,
    fake_arq_pool: MagicMock,
) -> TestClient:
    def _override_db():
        yield session

    def _override_user():
        return user

    def _override_active_superuser():
        # fastapi-m8 4.x's get_current_active_superuser resolves off its own
        # fresh, no-positive-cache dependency chain (_get_current_user_fresh),
        # never through get_current_user — overriding get_current_user alone
        # does not reach it (A7a). Re-run the real dual-evidence predicate
        # against the fixture user so admin routes still 403 a non-superuser
        # client and 200 a superuser one, exactly as the live dependency does.
        if not has_superuser_privileges(user.role, user.is_superuser):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="The user doesn't have enough privileges",
            )
        return user

    def _override_role_guard(minimum: RoleType):
        # Same reasoning as _override_active_superuser: fastapi-m8's role guards
        # resolve off _get_current_user_fresh, which overriding get_current_user
        # never reaches. Re-run the real SDK predicate against the fixture user
        # so a tier-gated route still 403s a principal below the threshold.
        def _dependency():
            if not has_minimum_role(user.role, minimum):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="The user doesn't have enough privileges",
                )
            return user

        return _dependency

    def _override_storage():
        return mock_storage

    def _override_redis():
        return mock_redis

    async def _override_arq_pool():
        return fake_arq_pool

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_user] = _override_user
    # The public read surface resolves through get_optional_user, which calls
    # get_current_user directly rather than through Depends — so it does not see
    # the override above. Override it too, or every shared client silently
    # becomes anonymous on those routes.
    app.dependency_overrides[get_optional_user] = _override_user
    app.dependency_overrides[auth.get_current_active_reader] = _override_role_guard(
        RoleType.READER
    )
    app.dependency_overrides[auth.get_current_active_writer] = _override_role_guard(
        RoleType.WRITER
    )
    app.dependency_overrides[auth.get_current_active_admin] = _override_role_guard(
        RoleType.ADMIN
    )
    app.dependency_overrides[auth.get_current_active_superuser] = (
        _override_active_superuser
    )
    app.dependency_overrides[get_storage] = _override_storage
    app.dependency_overrides[get_redis_client] = _override_redis
    app.dependency_overrides[get_arq_pool] = _override_arq_pool
    return TestClient(app)


@pytest.fixture
def client(
    session: Session,
    mock_storage: MagicMock,
    current_user: UserModel,
    mock_redis: MagicMock,
    fake_arq_pool: MagicMock,
):
    """TestClient authenticated as a regular user."""
    tc = _make_client(session, mock_storage, current_user, mock_redis, fake_arq_pool)
    with tc as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def superuser_client(
    session: Session,
    mock_storage: MagicMock,
    superuser: UserModel,
    mock_redis: MagicMock,
    fake_arq_pool: MagicMock,
):
    """TestClient authenticated as a superuser."""
    tc = _make_client(session, mock_storage, superuser, mock_redis, fake_arq_pool)
    with tc as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def service_client(session: Session, mock_storage: MagicMock):
    """TestClient for internal service-token routes (no user auth).

    Sends a valid ``Authorization: Bearer`` service token by default; override
    the header per-request to exercise the 403 path.
    """

    def _override_db():
        yield session

    def _override_storage():
        return mock_storage

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_storage] = _override_storage
    tc = TestClient(app, headers={"Authorization": f"Bearer {SERVICE_TOKEN}"})
    with tc as c:
        yield c
    app.dependency_overrides.clear()
