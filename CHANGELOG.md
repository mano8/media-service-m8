<!-- markdownlint-disable MD024 -->
<!-- A34, 2026-08-15: kept file-wide rather than narrowed to siblings_only via
     .markdownlint.yaml because `## [1.0.0]` has three genuine same-release
     duplicate subheadings (### Changed x2, ### Security x2) predating this
     step; merging them is a content decision, recorded as unstarted follow-on
     work, not done in this pass. See .markdownlint.yaml for the fleet-baseline
     siblings_only rule this file intentionally overrides. -->
# Changelog

All notable changes to `media-service-m8` are documented here.

---

## [Unreleased]

### Changed

- **Dependencies (settings conformance):** the `fastapi-m8` floor is
  `>=4.10.0`, and the shipped lock moves narrowly to `fastapi-m8` 4.10.0
  and `auth-sdk-m8` 3.6.2 (both published). **Operator action required**
  when an env file was edited by hand:
  - a value that *contains* `changethis`, in any field and any case,
    refuses startup in every environment;
  - two secret settings with the same value refuse startup in every
    environment. For example, `HEALTH_DETAIL_CREDENTIAL` or
    `METRICS_SCRAPE_CREDENTIAL` equal to `PRIVATE_API_SECRET` is now
    refused when the settings load, not at app startup;
  - the SDK's secret fields (`ACCESS_SECRET_KEY`, `REFRESH_SECRET_KEY`,
    `PRIVATE_API_SECRET`, `EVENT_SIGNING_KEY` and the health and metrics
    credentials) must be 32 to 4096 characters from `A-Z a-z 0-9 . _ ~ -`,
    with an upper, a lower, a digit and one of `. _ ~ -`;
  - an unknown key in a settings namespace (or within two edits of a
    setting's name) refuses startup. `MEDIA_TEST_*`, the migration suite's
    server URLs, is reserved (`Settings.RESERVED_ENV_PREFIXES`);
  - `ALLOWED_HOSTS` is required under `production`. The hardened production
    template already sets it.

  Each `media.env` template starts under these rules once its
  placeholders are filled, and the production template does so with its
  secret files mounted.
- **Constraints:** `constraints.txt` and `constraints-all.txt` are
  regenerated from PyPI, without the local `--find-links
  ../media-sdk-m8/dist` (`media-sdk-m8` 1.0.2 is published). Every floor in
  `requirements_base.txt` and `requirements_dev.txt` is now met; before,
  `pydantic`, `tenacity`, `google-auth`, `bcrypt` and `typing-extensions`
  were stale.
- **Tests:** the test secrets follow the SDK's secret-key charset. The
  reuse tests expect the construction-time refusal, and the placeholder
  test matches the SDK's message.

- **Compose**: `dev_media_m8` and `hardened_media_m8` pin
  `tepochtli/fa-auth-m8:2.5.2`, and the two stack READMEs follow. It is
  published and read back 2026-12-17. It carries `D-X13-3`
  ([fa-auth-m8#161](https://github.com/mano8/fa-auth-m8/issues/161)): a
  cancelled or failed provider sign-in, such as a cancelled Google consent,
  returns to the client's `#auth_error` instead of stopping on a `422`. No
  migration and no settings key.

---

## [4.0.0] — 2026-12-16 · packaged migrations, SSRF guard, fa-auth-m8 2.5.1

**Major.** It carries media-documents plan `T36` (packaged migrations),
`T36a` (the webhook SSRF guard), `T36c` (debugpy refused in production) and
`T36d` (the release scans the digest it pushes). It also carries `T36g`'s
worker template fix, the `fa-auth-m8` `2.5.1` repin (red-team `R20`) and the
`auth-sdk-m8` `3.4.1` / `fastapi-m8` `4.8.1` move. **Why a major:**
`MEDIA_WEBHOOK_ALLOWED_INTERNAL_HOSTS` entries change meaning (a bare `name`
no longer covers every port), and an unset or `Mysql` `SELECTED_DB` now stops
start-up. `CONTRACT_VERSION` stays `1.1`: no route, request or response
changes. `CONTRACT_RANGE` moves to `>=4.0.0 <5.0.0`, tracking the package
major as the `1.0.0`, `2.0.0` and `3.0.0` cuts did. `SERVICE_VERSION` moves
to `4.0.0`. It pairs with `tepochtli/media-worker-m8` `1.0.7`.

### Upgrade from 3.0.6

In this order:

1. **Back up the media database** and record
   `SELECT version_num FROM alembic_version_media;`. The first boot runs
   `alembic upgrade pkg@head` (below, under **Changed**). Follow
   `docker_compose/hardened_media_m8/DATA_MIGRATION_RUNBOOK.md` §10 before
   the first start. Afterwards, `alembic_version_media` holds the legacy root
   and `0001_pkg_baseline`.
2. **Name the database engine.** Every real `media.env` sets
   `SELECTED_DB=Postgres` or `SELECTED_DB=Mariadb`. An unset value or
   `Mysql` stops start-up.
3. **Write each `MEDIA_WEBHOOK_ALLOWED_INTERNAL_HOSTS` entry as
   `name:port`**, e.g. `["media_worker:8000"]`. A bare `name` now covers only
   ports 80 and 443.
4. **Remove `VSCODE_DEBUG=true`** from any environment that runs with
   `ENVIRONMENT=production` or `STRICT_PRODUCTION_MODE`: the service refuses
   to start with it.
5. **Production overlay:** set `ENVIRONMENT=production` in
   `worker.env.production` and run worker `1.0.7` (under **Fixed**).
6. **Release assets** are per platform now:
   `sbom.linux-{amd64,arm64}.spdx.json` and
   `trivy-results.linux-{amd64,arm64}.json`. Update anything that downloads
   `sbom.spdx.json` or `trivy-results.json`.
7. **Client gate.** `@mano8/astro-media-m8`'s
   `assertMediaServiceM8Compatibility` admits `>=2.0.0 <4.0.0`, so it calls
   a `4.0.0` service incompatible. Its range widens to `<5.0.0` in its next
   release. Until then, a caller of that gate must not be pointed at this
   service.

### Changed

- **Packaged migrations are the only schema mechanism** (media-documents plan
  `T36`, D-09 / R-05). The image no longer runs `alembic revision
  --autogenerate` at first boot. That revision was written once and never
  again, so every table or column added since a stack's first boot was missing
  from its database, while the service still started. Measured on 2026-12-07:
  the 3.0.6 image booted `fa-ui-m8`'s `hardened_ui_m8` on a 4-table schema and
  `dev_ui_m8` on a 10-table one, both against 12-table models.
  - `media_service/alembic/versions/0001_pkg_baseline.py` (branch `pkg`) is
    hand-written and never reads `SQLModel.metadata`. On an empty database it
    creates all twelve tables. On a legacy one it keeps every table, creates
    the missing ones, and applies only the differences measured between the
    four known legacy heads and the models, each guarded by an inspector
    check: the `category` hierarchy columns, indexes and foreign key; the
    per-parent `uq_category_tenant_parent_slug` in place of the legacy
    `UNIQUE (name)` / `UNIQUE (slug)`; `upload_session.category_ids`; and, on
    PostgreSQL, the `G23` `timestamp` → `timestamptz` ALTER of
    `category.created_at` / `updated_at`, read as UTC. That ALTER was a manual
    autogenerate step in the 3.0.2 upgrade note; it is now part of the
    baseline. Any other drift fails closed with `unknown legacy shape`.
    Downgrade is refused.
  - `pre_start.sh` runs `alembic upgrade pkg@head`. `alembic.ini` lists the
    packaged location first and the stack-local
    `/opt/shared_migrations/media/versions` second, only so that a legacy root
    named in `alembic_version_media` still resolves. That root's `upgrade()`
    is never called, which an `upgrade heads` would do on an empty database
    holding a copied `m8_app` file. Alembic still imports the file at every
    start, as it does every `.py` file in its version locations.
    `docker_start.sh` keeps its `m8_app` copy step and
    creates the legacy directory only when it has something to copy.
  - `alembic.ini` paths are relative to the file (`%(here)s`), and it uses
    Alembic's `path_separator` key. `env.py` accepts a caller's connection
    (`config.attributes["connection"]`) and no longer passes
    `version_locations` to `context.configure`. Both files are normalized to
    LF, per `.gitattributes`.
  - Upgrading an existing stack: `hardened_media_m8/DATA_MIGRATION_RUNBOOK.md`
    §10. After the first boot, `alembic_version_media` holds the legacy root
    and `0001_pkg_baseline`.
- **MySQL is refused** (found while testing `T36`; the defect predates it).
  MySQL 8.4 cannot create the media tables: `UNIQUE (storage_bucket,
  object_key)` on `media_object`, `upload_session` and `media_variant` is
  4348 bytes in `utf8mb4`, over InnoDB's 3072-byte key limit. Settings now
  reject `SELECTED_DB=Mysql`, which is the upstream default, so an unset value
  fails at start-up. `alembic/env.py` refuses a MySQL server before any DDL,
  because MySQL and MariaDB share the `mysql+pymysql` driver. Every shipped
  stack already sets `SELECTED_DB=Postgres`. MariaDB, which enforces such keys
  through a hidden hash, is supported.
  - **Operators:** before starting this image, confirm every real
    `media.env` sets `SELECTED_DB=Postgres` or `SELECTED_DB=Mariadb`. The
    README's new "Database engines" section gives the reason and a one-line
    check, and each `SELECTED_DB` line in the env templates now carries a
    comment saying so.
  - Tests fail if any template stops naming a supported engine, if a stack
    ships without a checked template, or if the README section loses its
    explanation.
- **Dependencies** (the `fa-auth-m8` 2.5.0 and 2.5.1 cascades): `fastapi-m8`
  floor `>=4.8.1`; the lock, `constraints.txt` and `constraints-all.txt` move
  narrowly (`pip-compile --upgrade-package`) to `fastapi-m8` 4.8.1 and
  `auth-sdk-m8` 3.4.1, both published and read back 2026-12-15. Through
  `4.8.0` / `3.4.0`, the token's `full_name` and `avatar` are normalized (an
  `avatar: ""` becomes `None`) and provider ids are an open set. Through
  `3.4.1`, `Settings` inherits `hide_input_in_errors=True`, so a settings
  error at start-up never prints a configured value. No code change for this
  move.
- **Compose**: `dev_media_m8` and `hardened_media_m8` pin
  `tepochtli/fa-auth-m8:2.5.1`, published and read back 2026-12-15. It
  carries red-team `R20`: a password over 72 UTF-8 bytes answers `422`, not
  `500`, and no `422` repeats the refused value. `2.5.0`, the OAuth release,
  precedes it. `hardened_media_m8` pins `tepochtli/media-service-m8:4.0.0`.
  The stack READMEs and `docker_compose/README.md` follow.
- `README.md`: the `/meta` row states the `>=4.0.0 <5.0.0` range.
- **Dependencies**: the floors Dependabot raised (#53, #55, #56, #57) land
  with a regenerated `requirements_prod.lock`: `tenacity` 9.1.4 → 9.2.1,
  `bcrypt` 5.0.0 → 5.1.0, `pydantic` 2.13.5 → 2.14.4 (`pydantic-core`
  2.46.5 → 2.50.5, `typing-inspection` 0.4.2 → 0.4.5) and `google-auth`
  2.55.1 → 2.63.5. No code change.

### Security

- **Webhook SSRF guard fixed** (media-documents plan `T36a`, audit F10).
  `core/ssrf.py` now follows the precedence the gateway's D-20 uses:
  - IPv4-mapped IPv6 is normalised to its IPv4 form before any check. On
    Python 3.12, `::ffff:100.64.0.1` reports `is_global`.
  - The always-blocked classes (loopback, link-local and metadata, multicast,
    reserved, unspecified) are checked **before** the allowlist. Before, an
    allowlisted name returned early and was never resolved.
  - Under production/strict every address must be `is_global`. Before, only
    `is_private` was refused, so CGNAT `100.64.0.0/10` passed.
  - Every resolved answer is checked, a malformed one included.
  - A URL with userinfo is refused at subscription and at send time.
- **Breaking (configuration):** `MEDIA_WEBHOOK_ALLOWED_INTERNAL_HOSTS` entries
  are scoped to one port. Write `name:port` (e.g. `["media_worker:8000"]`). A
  bare `name` now covers only the scheme's default port (80/443), where it
  used to cover every port.
- The outbox delivery client sets `trust_env=False`, so `HTTP(S)_PROXY`,
  `ALL_PROXY`, `NO_PROXY` and `SSL_CERT_FILE`/`SSL_CERT_DIR` are ignored, and
  `follow_redirects=False`, both explicitly. A subscriber's reply is streamed
  and read only up to 64 KiB of raw bytes. Delivery log lines name the
  subscription id and the error type, never the URL.
- The docstrings of `core/ssrf.py` and `AdminController.create_subscription`
  and the README no longer claim DNS rebinding is caught. They state the
  residual: the check and the connection resolve separately.
- **debugpy refused in production** (media-documents plan `T36c`). With
  `VSCODE_DEBUG=true`, `docker_start.sh` starts the server under
  `debugpy --listen 0.0.0.0:5678 --wait-for-client` with no authentication,
  so anyone who reaches the port runs code in the service. When
  `ENVIRONMENT=production` or `STRICT_PRODUCTION_MODE` is true, the script now
  exits 78 with `DEBUGPY_REFUSED_IN_PRODUCTION`, before migrations and before
  `uvicorn`. `Settings` gains `VSCODE_DEBUG` (default `false`) and refuses it
  under the same condition, which covers a value from a `.env` file.
- **The release scans and inventories the digest it pushes** (media-documents
  plan `T36d`, audit item 4). `docker-publish.yaml` used to run Trivy and the
  SBOM on a separately built `:scan` image (arm64 Trivy on a second one), then
  push a third, multi-arch build. They shared the build cache, but nothing
  proved that the scanned image was the published one. A release now pushes
  the multi-arch index by digest with no tag, reads each platform's image
  manifest from that index, and runs the blocking Trivy scan, the JSON report
  and the SPDX SBOM on the `linux/amd64` and `linux/arm64` digests, read from
  the registry. It then signs the index and only then adds the release tags,
  checking that each tag names the scanned digest. A failing scan stops the
  job, so the digest stays untagged and unsigned. The release assets are now
  per platform: `sbom.linux-{amd64,arm64}.spdx.json` and
  `trivy-results.linux-{amd64,arm64}.json`, in place of `sbom.spdx.json` and
  `trivy-results.json`. A `workflow_dispatch` run builds both platforms and
  pushes nothing; the never-pushed `dev` tag is gone.
- `aquasecurity/trivy-action` is pinned to `v0.36.0`'s commit
  (`ed142fd…`, with the tag as the comment) in `CI.yaml` and
  `docker-publish.yaml`, in place of the untagged `bfa4b33… # master`. The only
  action change between the two is the default Trivy binary, so every step
  sets `version: v0.71.0`, the scanner the previous pin ran.
- `.github/dependabot.yml` is new: monthly updates for the workflow actions,
  the Python dependencies and the Dockerfile base image, as in the fleet's
  other services. Every action is pinned to a release tag's commit with the
  tag as a comment, which Dependabot can follow.

### Tests

- `tests/test_migrations.py`: an empty database, and one database per legacy
  head seeded from its own file in `tests/fixtures/legacy_migrations/`
  (`2ea2bb3f6e92`, `0d6e7c3ad4a0`, `806a45aab65f`, `876b274766df`, each pinned
  by SHA-256), are upgraded and diffed against the models, with seeded rows
  kept. Further cases: per-parent uniqueness after the upgrade, a copied legacy
  file never run on an empty database, `upgrade heads` a no-op afterwards, the
  `G23` value under a non-UTC session, unknown drift refused, a lost legacy
  file failing closed, no model-driven DDL in `0001` (AST check). SQLite runs
  in every job. The new `migrations` CI matrix runs the same file at the
  fleet's pinned tags: in full on PostgreSQL 18.4 and MariaDB 12.3.2, and on
  MySQL 8.4.10 as proof of the refusal and its measured reason.
  `MEDIA_TEST_REQUIRE_SERVER` fails a leg whose server is missing. `test_compose_migration_overlay.py` gains the stack-side
  checks. `media_service/alembic/*` leaves the coverage gate, because no single
  dialect reaches every branch. Ruff now lints the packaged revisions and skips
  the byte-exact fixtures.
- `tests/test_ssrf_t36a.py` and `tests/test_outbox_t36a.py`: CGNAT, other
  non-global ranges, IPv4-mapped IPv6 (answers and literals), mixed answers,
  loopback through an allowlisted name, port scoping, userinfo at create and
  send time, a set `HTTPS_PROXY` ignored, no redirect followed, no log line
  carrying a URL, and an endless reply cut at the bound with the delivery
  recorded. `tests/test_ssrf.py` is unchanged.
- `tests/test_debugpy_production_guard.py`: the real `docker_start.sh`, run
  against stub `pre_start.sh`, `python` and `uvicorn`, exits non-zero with no
  stub called under production or strict mode (`true`, `1`, `TRUE`, `yes`) with
  `VSCODE_DEBUG=true`, and still starts debugpy in local mode. `Settings`
  refuses the same combinations. A compose policy test: no
  `hardened_media_m8` compose file or env example sets `VSCODE_DEBUG`, and no
  service there publishes or exposes port 5678.
- `tests/test_publish_scans_pushed_digest.py` replaces
  `tests/test_publish_scans_every_platform.py`, and `tests/test_publish_provenance.py`'s
  order and event checks follow the new sequence: every Trivy reference is a
  full-SHA pin with a release-tag comment and the same scanner version; one
  build, pushed by digest with no tag; the per-platform digests read from the
  pushed index; a blocking scan, a JSON report and an SBOM on each pushed
  platform digest; push, then scans, then the signature, then the tags; only
  the tag step names the tags and it checks the scanned digest; no step after
  a scan runs on failure.

### Fixed

- **`hardened_media_m8`'s production worker template sets
  `ENVIRONMENT=production`** (media-documents plan `T36g`).
  `worker.env.production.example` left it commented, so the worker ran as
  `local`. It booted on the default `changethis` service token and with no
  S3 credentials instead of failing closed. The worker also ignored the four
  `*_FILE` secrets the production overlay mounts; `media-worker-m8` `1.0.6`
  reads them. With both, the overlay's worker reads its secrets from
  `/run/secrets/` and refuses to boot when one is missing, empty or
  `changethis`. `tests/test_compose_secrets_policy.py` now asserts the
  worker template's `ENVIRONMENT=production`, as it already did for auth and
  media. **Operator note:** in an existing `worker.env.production`, set
  `ENVIRONMENT=production` by hand. Run it with worker `1.0.7` (below): a
  `1.0.5` worker with `ENVIRONMENT=production` refuses to boot here, because
  it still ignores the `*_FILE` secrets.
- **`tepochtli/media-worker-m8` `1.0.5` → `1.0.7`** in `dev_media_m8` and
  `hardened_media_m8` (compose files and READMEs). `1.0.6` reads the
  production overlay's `*_FILE` secrets (media-documents plan `T36g`).
  `1.0.7` stops settings errors from printing configuration values, so a
  boot refusal no longer shows secrets in the logs. No job payload, task or
  environment key changes since `1.0.5`.

---

## [3.0.6] — 2026-12-07 · fa-auth-m8 2.4.0 cascade

Compose-only patch release. No code, route, schema, dependency or contract
change. Served contract unchanged: `CONTRACT_VERSION` `1.1`, `CONTRACT_RANGE`
`>=3.0.0 <4.0.0`. `SERVICE_VERSION` moves to `3.0.6`.

### Changed

- **Compose**: `dev_media_m8` and `hardened_media_m8` pin
  `tepochtli/fa-auth-m8:2.4.0` (the account-security release, published and
  read back 2026-12-07); `hardened_media_m8` pins
  `tepochtli/media-service-m8:3.0.6`; the stack READMEs and
  `docker_compose/README.md` follow.

### Security

- **Every stack trusts only its own proxy.** Traefik now has the fixed address
  `172.16.0.2` on `app_net`, every other container gets one from
  `172.16.1.0/24` (`ip_range`), and each `auth.env*` template sets
  `TRUSTED_PROXY_IPS=172.16.0.2/32`. The auth service's default,
  `172.16.0.0/12`, trusts every Docker bridge, so a sibling container could
  forge `X-Forwarded-For` for a fresh per-IP login budget. An operator's real
  `auth.env` needs the line too.

### Fixed

- **Env templates** (key names only): each `auth.env*`, `media.env*` and
  `worker.env*` template now carries every setting its service's own
  templates document, the added ones commented at their documented value.
  This includes `LOGIN_IP_RATE_LIMIT_REQUESTS`,
  `API_KEY_INTROSPECTION_ANTIABUSE_PER_MINUTE`, the Redis TLS keys and,
  in the production template, the Google block. The local Google callback
  example uses the auth service's `/user` prefix, which `fa-auth-m8` 2.4.0
  requires (`GOOGLE_OAUTH_REDIRECT_URI` is mandatory with Google, https
  outside `ENVIRONMENT=local`).

## [3.0.5] — 2026-12-06 · auth-sdk-m8 3.3.0 / fastapi-m8 4.7.0 cascade

Dependency patch release. No route, schema or contract change. Served
contract unchanged: `CONTRACT_VERSION` `1.1`, `CONTRACT_RANGE`
`>=3.0.0 <4.0.0`. `SERVICE_VERSION` moves to `3.0.5`.

### Changed

- **`fastapi-m8` floor `>=4.6.2` → `>=4.7.0`** in
  `media_service/requirements_base.txt`. The lock, `constraints.txt` and
  `constraints-all.txt` move narrowly with `pip-compile --upgrade-package`
  to `fastapi-m8` 4.7.0 and `auth-sdk-m8` 3.3.0 (two secret digests per
  service client for a rotation overlap; nothing in this service reads it).
- **Compose**: `dev_media_m8` and `hardened_media_m8` pin
  `tepochtli/fa-auth-m8:2.3.0` (published and read back 2026-12-06);
  `hardened_media_m8` pins `tepochtli/media-service-m8:3.0.5`; stack READMEs
  and `docker_compose/README.md` follow.
- **Compose env templates**: every stack's `auth*.env*` template documents
  the two-secret `PRIVATE_API_CONSUMERS` form beside the key (fa-auth-m8
  2.3.0): an entry's `secret` may list the current and the next secret, so a
  consumer's secret rotates with no `401`/`503` window.

### Fixed

- **`hardened_media_m8/media.env.production.example`** no longer sets
  `TRUSTED_PROXY_COUNT`. No `media_service` setting defines it (it is an
  issuer key), and the production overlay mounts this file as the service's
  `.env`, so `Settings` (`extra="forbid"`) refused to start with
  `extra_forbidden`. An operator's real `media.env.production` made from the
  old template must drop the line too.

---

## [3.0.4] — 2026-12-06 · fastapi-m8 4.6.2 cascade

Dependency patch release. No route, schema or contract change. Served
contract unchanged: `CONTRACT_VERSION` `1.1`, `CONTRACT_RANGE`
`>=3.0.0 <4.0.0`. `SERVICE_VERSION` moves to `3.0.4`.

### Changed

- **`fastapi-m8` floor `>=4.6.1` → `>=4.6.2`** in
  `media_service/requirements_base.txt`. The lock, `constraints.txt` and
  `constraints-all.txt` move narrowly with `pip-compile --upgrade-package`
  to `fastapi-m8` 4.6.2 and `auth-sdk-m8` 3.2.3 (licence metadata and
  release-SBOM fixes only).
- **Compose**: `dev_media_m8` and `hardened_media_m8` pin
  `tepochtli/fa-auth-m8:2.2.5` (published and read back 2026-12-06);
  `hardened_media_m8` pins `tepochtli/media-service-m8:3.0.4`; stack READMEs
  follow.

---

## [3.0.3] — 2026-12-03 · fastapi-m8 4.6.1 cascade and shipped-lock CVE fixes

Dependency and security patch release. No route, schema or contract change.
Served contract unchanged: `CONTRACT_VERSION` `1.1`, `CONTRACT_RANGE`
`>=3.0.0 <4.0.0`. `SERVICE_VERSION` moves to `3.0.3`.

### Security

`pip-audit -r media_service/requirements_prod.lock` reported 26 known
vulnerabilities in five packages. Moved narrowly with
`pip-compile --upgrade-package` (Python 3.14):

- **PyJWT `2.13.0` → `2.15.1`**: CVE-2026-102268 (critical authentication
  bypass) and the PyJWT advisories fixed in `2.14.0`/`2.15.0`.
- **certifi `2026.6.17` → `2026.10.18`**: GHSA-6q48-6c7w-9gw2 (critical).
- **urllib3 `2.7.0` → `2.8.0`**: CVE-2026-97687, CVE-2026-97689.
- **dnspython `2.8.0` → `2.9.2`**: CVE-2026-114605, CVE-2026-128089.
- **pyasn1 `0.6.4` → `0.6.5`**: CVE-2026-119194 … CVE-2026-119197.

### Changed

- **`fastapi-m8` floor `>=4.5.1` → `>=4.6.1`** in
  `media_service/requirements_base.txt`. The lock moves to `fastapi-m8`
  4.6.1 and `auth-sdk-m8` 3.2.2, with the pins `auth-sdk-m8` was released
  against (`python-dotenv` 1.2.4, `psycopg2-binary` 2.9.13, `greenlet` 3.5.6).
- `constraints.txt` and `constraints-all.txt` move the same ten packages with
  their own recorded `pip-compile` commands, so they agree with the new floor.
  `test_fastapi_m8_floor_matches_the_resolved_constraint_pin` holds them to
  it. The Linux resolve drops `colorama`, which `click` requires only on
  Windows: the previous resolve had recorded it unmarked.
- **Compose stacks pin `tepochtli/fa-auth-m8:2.2.4`** (was `2.2.3`):
  `dev_media_m8` and `hardened_media_m8`, with both stack READMEs.
- **`hardened_media_m8` pins `tepochtli/media-service-m8:3.0.3`** (was
  `3.0.2`) for `media_service` and `media_service_worker`, with the stack
  README and the `docker_compose/README.md` index, so the stack ships with the
  image this release publishes.
- **Compose stacks pin `tepochtli/media-worker-m8:1.0.3`** (was `1.0.2`):
  `dev_media_m8` and `hardened_media_m8`, with both stack READMEs. The tag was
  read back from Docker Hub first; the image runs worker `1.0.3` with
  `media-sdk-m8` `1.0.2` and `imgtools_m8` `2.1.4`.
- **Lock and both constraints files move to `media-sdk-m8` `1.0.2`** (was
  `1.0.0`), narrowly with `--upgrade-package media-sdk-m8==1.0.2` under each
  file's recorded command. The SDK release changes no API and no runtime
  dependency, so the `>=1.0.0,<2.0.0` floor stays.

### Documentation

- Every active key in every compose stack env template is documented, and
  each secret is exactly `changethis` with a `# Value:` comment giving its
  length and character rules. The MinIO-era S3 key-length wording is gone,
  and each stack README has a generated **Environment files** section
  (#28).

---

## [3.0.2] — 2026-09-20 · one Debian patch-layer form, no pins

Debian patch-layer convergence — `B23-converge-patch-layer` (Wave 6) of the
workspace's consumer-alignment closure plan, finding `G18`; the form is
recorded once, in the workspace's `.workspace/context/debian-patch-layer.md`,
and the five service images now carry it byte-for-byte. Image-only patch
release: no route, schema, contract or dependency change. Served
contract unchanged: `CONTRACT_VERSION` `1.1`, `CONTRACT_RANGE` `>=3.0.0 <4.0.0`;
`astro-media-m8`'s `>=2.0.0 <4.0.0` gate already admits it.

### Fixed

- **Timestamps are stored exactly on a PostgreSQL server that does not run
  in UTC** (`B30-pre-publish-hardening` leg 1, finding `G23`). The sqlmodel
  `0.0.46` this release ships maps a `datetime` field to `UTCDateTime`,
  which binds an *aware* UTC value, while every existing deployment holds
  `timestamp without time zone` columns generated under the old mapping.
  PostgreSQL casts that value into the column **in the session
  `TimeZone`**, so under `Europe/Madrid` a row written at `12:00Z` was
  stored as `13:00` and read back as `13:00Z`, beside older rows that were
  correct. `core/utc_session.py` now runs `SET TIME ZONE 'UTC'` on every
  connection the service engine (`core/deps.py`) and Alembic's engine
  (`alembic/env.py`) open, which makes that cast a no-op on every server.
  Other dialects are left alone. Read on the built image with its own
  libraries, a naive column and one row written each way:

  | Server `TimeZone` | without the pin: old / new row | this release: old / new row |
  | --- | --- | --- |
  | `UTC` | `12:00Z` / `12:00Z` | `12:00Z` / `12:00Z` |
  | `Europe/Madrid` | `12:00Z` / **`13:00Z`** | `12:00Z` / `12:00Z` |

  **Upgrade note (`timestamptz`).** New deployments already generate
  `timestamp with time zone` columns at first boot. An existing deployment
  keeps its naive columns and stays correct with the pin. To move it to
  `timestamptz`, generate and apply a revision
  (`alembic revision --autogenerate`, then `alembic upgrade head`). Alembic
  now reports the type change, and because its session is pinned too, the
  ALTER reads every existing row as the UTC it is. Measured on `Europe/Madrid`:
  `12:00Z` stays `12:00Z`, where an unpinned ALTER moves it to `11:00Z`.
  Run that revision only with this release's `alembic/env.py`.
- **Dashboard activity bounds are timezone-aware UTC**
  (`B27-dev-set-drift-repair`, finding `G20`).
  `DashboardController.get_range_activity` built both bounds from a naive
  `datetime.now()`, and both are compared against `created_at`/`updated_at`
  columns declared `DateTime(timezone=True)`. SQLAlchemy `2.0.54` rejects a
  naive value at that boundary (*"Datetime values must have timezone
  information"*), so the dashboard routes raised instead of answering. The
  bounds now come from `datetime.now(timezone.utc)` — the same instant this
  repository's `utcnow()` helper returns. Deliberately **not** fixed with a
  `NaiveDatetime` annotation, which would have recorded the bug rather than
  fixed it.
- **`register_variant` builds a complete `MediaVariant` row.** The upsert's
  new-row branch omitted `storage_bucket`, `object_key` and `format` — all
  three `NOT NULL` with no default — and assigned them on the next lines, so
  the row was momentarily invalid by its own schema. sqlmodel `0.0.46` types
  `__init__` with the table's required fields and reports it. They are now
  passed at construction; the assignments remain for the `existing` branch.
- **The upload reject reason is a named type, not a bare `str`.** The five
  stable tokens are declared once as `UploadRejectReason` in
  `schemas/uploads.py` and carried through `inc_upload_rejected`,
  `QuotaExceededError.reason` and `_reject_upload`, all of which previously
  typed it `str` while `UploadRejectDetail.reason` demanded the `Literal`.
  A typo or a new reject branch anywhere on that chain used to reach the
  `422` body and fail only at serialization. No token changed, so the
  response is byte-identical.

Every one of these predates this release and predates `B23`: CI resolves
`requirements_dev.txt`'s `>=` floors fresh on every run, and the library
generation that resolved on 2026-09-22 stopped hiding them. The shipped
`requirements_prod.lock` is unchanged *by that repair* — it moves in this same
release for a different reason (`B29`, under **Changed** below), and that move
is what finally puts the tested generation and the shipped one on one graph.

### Changed

- **The shipped lock moves onto the library generation CI already tests
  against** (`B29-align-shipped-library-generation`, finding `G22`). Every
  service in the fleet was tested on a graph none of them shipped: CI installs
  `requirements_dev.txt`'s `>=` floors, which resolve to the current
  generation, while `media_service/requirements_prod.lock` pinned an older
  one. The three `B27` defects above are what that gap costs — each visible
  only to the *tested* generation, in a release whose *shipped* generation
  still could not see them. Three declared pins move, plus `pydantic-core`,
  `pydantic`'s hard `==` peer. Regenerated with
  `pip-compile --generate-hashes --no-emit-index-url --upgrade-package sqlalchemy==2.0.54 --upgrade-package sqlmodel==0.0.46 --upgrade-package pydantic==2.13.5`,
  never a blanket `--upgrade`. Read out of the images themselves:

  | Package | Published `3.0.1` image | This release |
  | --- | --- | --- |
  | `sqlalchemy` | `2.0.51` | **`2.0.54`** |
  | `sqlmodel` | `0.0.39` | **`0.0.46`** |
  | `pydantic` | `2.13.4` | **`2.13.5`** |
  | `pydantic-core` | `2.46.4` | **`2.46.5`** |
  | `colorama` | `0.4.6` | **not installed** (see below) |

  `sqlalchemy` `2.0.54` is the release whose timezone-aware boundary check
  raised the first `B27` defect, and `sqlmodel` `0.0.46` is what typed
  `MediaVariant.__init__` strictly enough to raise the second — both are now
  the generation this image *ships*, not only the one it is tested on.
- **Every stack pins the fleet's pending releases**
  (`B32-pre-publish-pin-alignment`). `hardened_media_m8` already pinned this
  release's `3.0.2`, but its `README.md` and `docker_compose/README.md` still
  named `3.0.1`, and both media stacks lagged their siblings. Now
  `dev_media_m8` and `hardened_media_m8` (compose and `README.md`) pin
  `tepochtli/fa-auth-m8:2.2.3` (was `2.2.1` / `2.2.2`) and
  `tepochtli/media-worker-m8:1.0.2` (was `1.0.0` / `1.0.1`), and every doc
  names `tepochtli/media-service-m8:3.0.2`. All three are pending publish,
  so the stacks pull once the fleet's publish sweep reads them back, and not
  before.

### Removed

- **`colorama` is no longer installed in the release image.** It is a
  Windows-only ANSI shim, pulled in transitively by `click` (under `uvicorn`),
  and it entered the lock because that lock had been regenerated on a Windows
  host: `pip-compile` resolves for the platform it runs on, and the entry it
  wrote carried **no environment marker**, so every Linux release image
  installed it unconditionally. Confirmed present in the published `3.0.1`
  image and absent from this one. The lock is now resolved inside
  `python:3.14-slim` — the image's own platform — which is the only place this
  repository's release graph is ever installed. Nothing imports it; `click`
  degrades to plain output, which is what a container log wants anyway.

### Security

- **The runtime image's Debian layer is now the fleet's one form:**
  `apt-get update && apt-get upgrade -y`, nothing exact-pinned, nothing
  installed that the base does not already ship. The seven exact `=`
  pins (`openssl`, `libssl3t64`, `openssl-provider-legacy`, `gzip`,
  `libpcre2-8-0`, `libsqlite3-0`, `perl-base`) are gone and `apt-get
  upgrade -y` is back: each of those pins was raised by hand per advisory
  (`3.0.0`'s Security entry is the worked example) and froze the image on
  the pinned version until the next hand-raise, while every *other* Debian
  package moved only when the base digest moved. Now every package is raised
  on every build, and the next advisory needs no commit here.
  Mirrors `media-worker-m8` `1.0.1`.
- **Base image raised to the current `python:3.14-slim` digest
  `caaf356f40667c496d405780745b9ac25771c189a51dfcc42430d531ea09f8a2`**
  (Debian 13.7, Python 3.14.7, created 2026-09-19), from `83ff1d…` (Debian 13.6, which
  "predates the 13.7 point release" — the reason the seven pins existed).
  All five service images now pin this same digest, and from here on base
  digests move together — on advisory or on cadence, never one repository
  alone. Measured inside the new base: every package this fleet had ever
  pinned ships at or above its pinned version (`openssl` `3.5.7-1~deb13u2`,
  `gzip` `1.13-1+deb13u1`, `libpcre2-8-0` `10.46-1~deb13u2`, `libsqlite3-0`
  `3.46.1-7+deb13u2`, `perl-base` `5.40.1-6+deb13u1`), so `upgrade -y` is a
  no-op today and self-heals from the next advisory on.
- **`anyio` `4.14.1` → `4.14.2` in `media_service/requirements_prod.lock`** — CVE-2026-63374
  (CRITICAL, TLS certificate spoofing via IDNA 2003 host-name encoding in
  `TLSStream`) and CVE-2026-63349 (HIGH, `run_process`/`open_process`
  retaining the parent's supplementary groups), both published 2026-09-18,
  after this repository's last green `trivy-image` run on `main`. Transitive
  (under `fastapi-m8`, `httpx` and `starlette`), so the hash-locked release
  set is the only place it
  appears; regenerated with `pip-compile --upgrade-package anyio==4.14.2`,
  so exactly one version line moves. Found by this release's own pre-PR
  Trivy read — the gate's freshness limit, not a property of the diff.
- Verified before the change was proposed: `docker build --no-cache` green
  on the new Dockerfile; Trivy at the `trivy-image` gate's own settings
  (`severity: CRITICAL,HIGH`, `ignore-unfixed: true`) reports **0**
  findings; inside the built container `openssl version` reads
  `OpenSSL 3.5.7`, `dpkg-query -W openssl libssl3t64 gzip libpcre2-8-0 libsqlite3-0
  perl-base` reads the 13.7 versions above, and `curl` is not installed.
- **A lock that only resolves where it was made is now refused**
  (`B30-pre-publish-hardening` leg 2, finding `G24`).
  `scripts/shipped_lock_env.py --check-portable` runs first in
  `test-shipped-lock`. It fails on a `--find-links`/`-f`/`--index-url`/
  `--extra-index-url`/`-e` option, on any filesystem path, and on a short,
  commented deny-list of platform-only distributions (`colorama`, `pywin32`,
  `pywin32-ctypes`, `pywinpty`), so a Windows regeneration can no longer put
  `colorama` back into the Linux image silently. This repository's lock
  already passes. The same check is in all five service repositories.
- **The arm64 image is scanned before it is pushed** (leg 8, finding
  `G31`(a)). The publish workflow scanned an amd64 build and then pushed
  amd64 and arm64, so arm64 reached the registry unscanned. A second
  single-platform build is now Trivy-gated at the same settings before the
  push, and `tests/test_publish_scans_every_platform.py` fails if any pushed
  platform lacks its own blocking scan. Both architectures of this release
  read **0** CRITICAL/HIGH locally.

---

## [3.0.1] — 2026-09-16 · hard purge takes an image's variants with it

**Bug fix.** `POST /media/v1/admin/maintenance/purge-expired` (and the
scheduled `hard_purge_expired` cron behind it) answered **500** for any
soft-deleted object that had ever had a variant generated — in practice,
every purgeable image. `media_variant` and `variant_job` reference
`media_object` without `ON DELETE CASCADE` (share tokens and category links
have it), so deleting the parent row was a foreign-key violation on
PostgreSQL. The unit suite runs on SQLite, which does not enforce foreign
keys unless asked, and the only live purge ever measured (`T23`, 2026-09-13)
purged the quarantined EICAR upload, which has no variants. Found by the
first live run of the workflow suite against the **published** `3.0.0`
image (`T31-operator-closeout`, Wave 8 of the object-storage backend
migration plan), once that suite's archive/purge subject became the clean
PNG. Served contract unchanged: `CONTRACT_VERSION` `1.1`, `CONTRACT_RANGE`
`>=3.0.0 <4.0.0`; `astro-media-m8`'s `>=2.0.0 <4.0.0` gate already admits it.

### Fixed

- `MaintenanceController.hard_purge_expired` now deletes each purged
  object's `MediaVariant` and `VariantJob` rows before the object row,
  flushing the children first. Variant bytes are removed from storage the
  same best-effort way as the original — from `variant.storage_bucket` /
  `variant.object_key` as stored — rather than left behind as orphans that
  `reconcile_orphans` never matches (it keys on `MediaObject` rows only, the
  blind spot `T32` recorded). The `media.hard_purge` log line gains
  `variants` / `variant_jobs` counts.
- `tests/test_maintenance.py::test_hard_purge_takes_variants_and_variant_jobs_with_the_original`
  pins it with SQLite foreign-key enforcement switched on, the same way
  `test_hard_purge_cascades_share_tokens` does — it fails with
  `FOREIGN KEY constraint failed` on the `3.0.0` controller.
- `docker_compose/shared_live_tests/tests/live_storage/test_storage_workflow_live.py`
  steps 8–9 (archive tier, hard purge) now target the clean PUBLIC original
  instead of the quarantined upload: the worker already removed the
  quarantined bytes at scan time, so its archive copy was a documented
  best-effort no-op and the step could never have passed. The quarantined
  object's soft-delete is kept as its own assertion (`204`, nothing lands in
  `archive-media`), and the PUBLIC delete is additionally proved to kill the
  world-readable URL on the spot while the bytes survive in the archive tier.

### Changed

- Compose pins `tepochtli/media-service-m8` `3.0.0` → `3.0.1` at the five
  tracked sites (`docker_compose/hardened_media_m8/docker-compose.yml` ×2,
  its `README.md` ×2, `docker_compose/README.md` stack-index row), with
  `fa-ui-m8`'s three stacks and pin fixture moved in step — the fleet's
  write-then-verify convention: pins first, the image tag is the operator's
  act, `version-sources.md` rows flip once the registry serves it.

---

## [3.0.0] — 2026-09-16 · MinIO → SeaweedFS backend swap, `S3_*` vocabulary only, filename trust boundary (`T34-service-3-0-0-drop-shim`)

**Major.** Renumbered from the unreleased `2.3.0` heading dated 2026-09-13
(`T26-changelog-release`) with everything that had accumulated under
`[Unreleased]` since — the Garage alternate profile (`T27`), the versioning /
Object Lock evaluation and its operator answers (`T28`, `T31`), the S3 gRPC
IAM escalation fix (`T29`), the four closed deferred flags (`T30`) — folded
in, per the workspace's one-bump-per-unpublished-release rule
(`.workspace/context/version-sources.md`): the last published
`media-service-m8` is **`2.1.0`**, and neither `2.1.1`, `2.2.0` nor `2.3.0`
ever left the working tree. The `archive-media` writer (`T32`) landed after
the 2026-09-14 recut and is folded under the same heading on 2026-09-16 by
that rule, since `3.0.0` had still not been published. **Why a major:** the
`MINIO_*` → `S3_*` deprecation shim `2.2.0` introduced is **removed** here
rather than after a minor grace cycle (object-storage backend migration
plan, Wave 7, revising its §9.3). The first published version that speaks
`S3_*` is also the first that refuses `MINIO_*`, and a deployment upgrading
from `2.1.0` must already swap its storage backend and rename two Docker
secrets — an env-var rename on top of that is what a major is for.
`CONTRACT_VERSION` stays `1.1` (the served HTTP surface is untouched by this
whole plan); `CONTRACT_RANGE` moves to `>=3.0.0 <4.0.0`, tracking the
package major exactly as the `1.0.0` and `2.0.0` cuts did. The folded text
below is kept as written at each step; where a `T30` sentence described the
shim as still present it now says so in the past tense.

### Upgrade from 2.1.0

In this order — each step assumes the one before it.

1. **Swap the storage backend: MinIO → SeaweedFS 4.x, as a clean start.**
   Every stack's storage block, bootstrap and Traefik route changed under
   the `2.3.0` heading below; the ratified cutover for this fleet is new,
   empty buckets (migration plan §9.1). The data-migration runbook
   (`docker_compose/hardened_media_m8/DATA_MIGRATION_RUNBOOK.md`) and its
   overlay stay tracked as a documented option for a deployment that must
   carry objects over, and are not run otherwise.
2. **Rename the storage settings in every env file** — `media.env`,
   `worker.env`, `media.env.production`; the old names are refused at boot
   (`extra_forbidden`), there is no warning path any more. `S3_ENDPOINT` is
   a scheme-less `host[:port]` netloc, so the old host/port pair collapses
   into one value.

   | Removed (`2.1.0`)                    | Use instead (`3.0.0`)             |
   |--------------------------------------|-----------------------------------|
   | `MINIO_HOST` + `MINIO_PORT`          | `S3_ENDPOINT` (`host:port`)       |
   | `MINIO_USE_SSL`                      | `S3_USE_SSL`                      |
   | `MINIO_REGION`                       | `S3_REGION`                       |
   | `MINIO_PUBLIC_ENDPOINT`              | `S3_PUBLIC_ENDPOINT`              |
   | `MINIO_ACCESS_KEY` / `_FILE`         | `S3_ACCESS_KEY` / `_FILE`         |
   | `MINIO_SECRET_KEY` / `_FILE`         | `S3_SECRET_KEY` / `_FILE`         |
   | `MINIO_BUCKET_PUBLIC`                | `S3_BUCKET_PUBLIC`                |
   | `MINIO_BUCKET_PRIVATE`               | `S3_BUCKET_PRIVATE`               |
   | `MINIO_BUCKET_SENSITIVE`             | `S3_BUCKET_SENSITIVE`             |
   | `MINIO_BUCKET_TEMP`                  | `S3_BUCKET_TEMP`                  |
   | `MINIO_BUCKET_ARCHIVE`               | `S3_BUCKET_ARCHIVE`               |
   | `MINIO_PRESIGNED_URL_EXPIRE_SECONDS` | `S3_PRESIGNED_URL_EXPIRE_SECONDS` |

   The `media-worker-m8` that pairs with this release (`1.0.0`) takes the
   same rename with no shim of its own.
3. **Rename the two production Docker-secret files** (`T30`, under
   **Changed** below): `./secrets/minio_access_key.txt` →
   `s3_access_key.txt`, `./secrets/minio_secret_key.txt` →
   `s3_secret_key.txt`, same contents, before the next
   `docker compose … up`.
4. **Move the client to `@mano8/astro-media-m8` `2.1.0` or later.** The
   published `2.0.0` client's gate is `>=2.0.0 <3.0.0` and refuses a `3.x`
   service on sight at `GET /media/meta`; `2.1.0` widens it to
   `>=2.0.0 <4.0.0` (the contract is still `media-service-m8@1.1`, so the
   client cut is a minor). Nothing else in the client changes.

### Removed

- **The `MINIO_*` → `S3_*` deprecation shim** (`media_service/core/config.py`,
  `T34-service-3-0-0-drop-shim`, object-storage backend migration plan,
  Wave 7). Gone: the fourteen `Optional` `MINIO_*` fields that existed only
  so an unmigrated `.env` could load under `extra="forbid"`, the
  `_LEGACY_S3_ALIASES` map and its two `_LEGACY_ENDPOINT_*` defaults, the
  `_apply_legacy_minio_aliases` before-validator that translated and
  warned, and the `MINIO_SECRET_KEY` entry in `secret_fields`. A stray
  `MINIO_*` key in a `media.env` now fails at boot with pydantic's own
  `extra_forbidden` error naming the key — the intended major-version
  behaviour, with no softer path. `tests/test_storage_client.py` loses its
  eight legacy-pair rows and `T30`'s default/legacy separation test and
  gains `test_retired_storage_keys_are_refused` (four sampled names) and
  `test_retired_storage_keys_are_not_fields`;
  `tests/test_no_retired_backend_references.py` drops the shim vocabulary
  from its allowed markers, so `config.py` is scanned like every other
  file. `README.md`, `media_service/.example_env`, the data-migration
  runbook's rollback note and the security matrix's S8 row no longer
  describe the shim as present.

### Added

- **`archive-media` has a writer: the archive tier for soft-deleted originals**
  (`T32-archive-media-writer`, migration plan Wave 5, answering `T28` Q2).
  `DELETE /v1/objects/{id}` now cold-moves the original out of its visibility
  bucket into `S3_BUCKET_ARCHIVE` — server-side copy, row repointed, source
  copy dropped once the soft-delete has committed — where it waits out
  `MEDIA_RETENTION_PURGE_DAYS` until the hard purge reclaims it from that
  bucket (`hard_purge_expired` already deleted from the bucket *as stored*,
  never re-derived from visibility, so no purge change was needed). Two
  behaviours change for a caller: a **PUBLIC** object's bytes are no longer
  destroyed on the spot — its known URL still goes dead the moment the source
  copy is removed, but the bytes are now recoverable for the retention window
  like every other visibility's — and the visibility buckets hold only live
  objects. Archival is best-effort: a failed copy leaves the row pointing at
  the bucket the bytes are really in (still consistent, still purgeable), and
  public bytes are then removed from their URL exactly as before. Variants
  are not moved. No new identity, versioning or Object Lock: the bucket stays
  inside the `media-rw` five-bucket grant, and
  `tests/test_storage_versioning_policy.py` still guards it. Guarded by the
  rewritten delete suite in `tests/test_objects.py` (copy → commit → remove
  ordering, both failure fallbacks), `test_reconcile_never_reclaims_an_archived_original`
  (a `repair` sweep of `archive-media` leaves archived rows alone) and
  `test_archive_storage_class_has_a_writer` (pins the named caller of
  `bucket_for_storage_class(StorageClass.ARCHIVE)`); the `T23` live workflow
  suite gains an archive-tier step (real cross-bucket move proved from
  storage, then the purge reclaims it from `archive-media`).
- **Garage 2.x alternate storage profile**
  (`docker_compose/hardened_media_m8/docker-compose.garage.yml`,
  object-storage backend migration plan, Wave 5 /
  `T27-garage-alt-profile`). `docker compose -f docker-compose.yml -f
  docker-compose.garage.yml up -d` swaps the ratified SeaweedFS default for
  the validated Garage fallback (`.workspace/context/object-storage.md`)
  without touching the Traefik storage route or any `S3_*` variable —
  the service name `storage` and port `8333` are unchanged. Bootstrap
  (single-node layout, five buckets, the fixed `media-rw` keypair imported
  rather than generated, per-bucket CORS) runs live via the `garage` CLI and
  a new `storage-cors` one-shot; the RPC/cluster-administration port stays
  loopback-bound (S2 parity with SeaweedFS), reached by the bootstrap
  container sharing `storage`'s network namespace rather than a Docker
  socket or an open admin port. `media-rw` is granted Owner (not just
  Read/Write) because Garage requires it for `PutBucketCors`. Validated live
  against a real `dxflrs/garage:v2.3.0` container while building this
  profile (hardened boot under non-root/cap-drop-ALL/read-only, layout
  apply, bucket create, key import, RWO grant, PutObject/GetBucketCors round
  trip, RPC-unreachable-from-a-sibling). Not a required cutover path — Wave
  5 is explicitly optional; SeaweedFS remains the default.

- **Object versioning / Object Lock evaluation**
  (`docker_compose/hardened_media_m8/VERSIONING_OBJECTLOCK_EVALUATION.md`,
  object-storage backend migration plan, Wave 5 /
  `T28-versioning-objectlock-eval`). A recommendation, not an
  implementation: **do not enable object versioning or Object Lock** on any
  media bucket today, measured against a throwaway `chrislusf/seaweedfs:4.45`
  node (this stack's pin and boot flags) and `dxflrs/garage:v2.3.0`. The
  conflict the step exists to state runs deeper than expected — the SDK's
  `remove_object` deletes by key with no version id, so versioning *alone*,
  with no lock configured, turns every delete this service performs into a
  delete marker and makes the nightly hard purge report `purged=N` while
  reclaiming nothing; the orphan reconciler cannot see the difference either,
  since `ListObjectsV2` lists neither noncurrent versions nor delete-marked
  keys. COMPLIANCE mode is rejected outright for personal data (measured: the
  admin credential cannot delete a retained version even with the governance
  bypass); GOVERNANCE is the only lock mode compatible with erasure (refused
  to the scoped `media-rw` key, granted to the admin identity). Also recorded:
  `media-rw` can enable/suspend versioning and release a legal hold (SeaweedFS
  has no permission verb below `Write`), the `OP-08` `Content-Type` rewrite
  stops being in-place under versioning, a stored `NoncurrentVersionExpiration`
  lifecycle rule expires nothing here (no lifecycle worker runs in this stack),
  Garage 2.3.0 answers `NotImplemented` to all of it (fallback parity would be
  lost), and both evaluated buckets are empty today — `archive-media` has no
  producing code path at all. Ships with
  `tests/test_storage_versioning_policy.py` (6 tests), a static guard that
  fails if any bootstrap or service path starts issuing these operations while
  the recommendation stands.

### Changed

- **`media-sdk-m8` floor `>=0.8.0,<0.9.0` → `>=1.0.0,<2.0.0`**
  (`media_service/requirements_base.txt`; `constraints.txt`,
  `constraints-all.txt` and `media_service/requirements_prod.lock` re-locked
  at `1.0.0`, `T34`). `1.0.0` is the stable cut of the same boto3-based,
  provider-neutral `ObjectStorage` this service has used since `2.2.0`; no
  call site changes. As with `0.8.0` at `T9`, **the floor is pinned ahead
  of the index** — `media-sdk-m8@1.0.0` is not on PyPI until the fleet's
  publish step (`T31`), so `pip install -r requirements_prod.lock` and the
  Docker build resolve only against a local `../media-sdk-m8/dist` until
  then.
- **⚠️ Production overlay: the two storage-credential Docker secrets are
  renamed `minio_access_key` / `minio_secret_key` → `s3_access_key` /
  `s3_secret_key`** (`docker_compose/hardened_media_m8/docker-compose.production.yml`,
  object-storage backend migration plan, Wave 6 / `T30-close-deferred-flags`).
  They hold the scoped `media-rw` identity every application container signs
  S3 with and never had anything to do with the retired backend; the ids now
  match the `S3_ACCESS_KEY_FILE` / `S3_SECRET_KEY_FILE` variables they feed
  and the `s3_root_user` / `s3_root_password` admin pair next to them.
  **Upgrade step for an existing deployment:** rename the two files in
  `./secrets/` — `minio_access_key.txt` → `s3_access_key.txt`,
  `minio_secret_key.txt` → `s3_secret_key.txt` (same contents) — before the
  next `docker compose … up`; nothing else changes. The overlay's operator
  checklist repeats this. `media.env.production.example` /
  `worker.env.production.example` follow. `tests/test_compose_secrets_policy.py`
  now asserts the new ids and the absence of the old ones.
- **`S3_ENDPOINT` defaults to `storage:8333`** instead of the retired
  `minio:9000` (`media_service/core/config.py`). Every compose stack in the
  fleet sets `S3_ENDPOINT` explicitly, so this is dead config in practice —
  which is exactly why it survived three steps that each deferred it. The
  `MINIO_*` deprecation shim's own two legacy constants stayed `minio` /
  `9000` at that point (they reproduced the *old* field defaults for a
  partial legacy config); they leave with the shim in this same release —
  see **Removed** — and `tests/test_storage_client.py` now asserts the old
  names are refused instead of asserting that separation.
- **Garage alternate profile: `s3_api.s3_region` is rendered from `S3_REGION`
  at boot** rather than tracked as a static `eu-west-1`. `garage/garage.toml`
  becomes `garage/garage.toml.template` (`@S3_REGION@` placeholder) and the
  profile's `storage-config` renders `garage/config/garage.toml`
  (gitignored) from it — the same generate-before-boot shape the SeaweedFS
  profile uses for `seaweedfs/config/s3.json` — failing closed on an empty or
  non-`[a-z0-9-]` region. Measured live against `dxflrs/garage:v2.3.0`:
  a request signed with the rendered region is a `200`; the same request
  signed with the previous static value is a `400`
  `AuthorizationHeaderMalformed` ("unexpected scope") — not the `403` the
  plan expected, and one the aws-cli hides by re-signing through its region
  redirector, which a browser on a presigned URL cannot do.
- **Garage alternate profile: `GARAGE_RPC_SECRET` gets Docker-secret
  `_FILE` wiring** via a new `docker-compose.garage.production.yml`
  (`garage_rpc_secret` → `./secrets/garage_rpc_secret.txt`,
  `GARAGE_RPC_SECRET_FILE` on `storage`, `storage-config`, `storage-init`;
  `s3_access_key` / `s3_secret_key` on `storage-init` and `storage-cors`,
  which the shared production overlay does not cover because under SeaweedFS
  `storage-init` is admin-only and `storage-cors` does not exist). A separate
  file, not three more lines in `docker-compose.production.yml`, so a
  SeaweedFS deployment never has to provision a secret for a backend it does
  not run. Garage refuses to start when both `GARAGE_RPC_SECRET` and
  `GARAGE_RPC_SECRET_FILE` are present — an empty `GARAGE_RPC_SECRET=` line
  in `.env` counts (measured) — so the overlay also takes `.env` off the two
  services that run the Garage binary. Validated live through the full
  four-file production merge.
- Doc/vocabulary sweep with a grep as the acceptance test
  (`tests/test_no_retired_backend_references.py`): no tracked file names
  MinIO as the storage backend this fleet runs any more — `docker_compose/README.md`,
  `docker_compose/SECURITY.md`, the top-level `README.md`,
  `REPOSITORY_CONTEXT.md`, the `media.env*` "presign cache" headers, the CI
  workflow comment, the API tests' fake presigned host and conftest
  credentials all follow. Historical references (the migration itself, the
  runbook, the security matrix) are the documented exceptions; the shim's
  legacy vocabulary was one too until this release removed the shim, and
  `config.py` is now scanned like every other file. `get_minio_client` is a
  `media-sdk-m8`-owned name this repository only re-exports.
- **Storage backend swapped from MinIO to `chrislusf/seaweedfs:4.45`**
  across all four `docker_compose` stacks (`T15-storage-service-block`,
  `T16-storage-bootstrap`, `T17-traefik-storage-route`,
  `T18-compose-policy-tests`, `T19-image-pin-allowlist`,
  `T20-dev-stacks-port`, object-storage backend migration plan, Wave 3). The
  storage service is loopback-bound on every admin surface, non-root with
  all capabilities dropped and a read-only root filesystem; bootstrap is
  `storage-config` + `storage-init` (five buckets, non-wildcard per-bucket
  `PutBucketCors`); Traefik forwards `Host(storage.*)` to
  `http://storage:8333` with the two non-S3 paths (`/healthz`, `/status`)
  denied at the proxy. No client-observable behaviour change at the S3
  boundary — the SDK's `ObjectStorage` (boto3, since `2.2.0`'s companion
  `media-sdk-m8@0.8.0`) speaks the same protocol to either backend, proven
  by the `T1` conformance harness (20/20) against both.
- **Acceptance proven live end-to-end** (`T23-live-e2e`): browser-direct POST
  upload, scan gating both ways, variant generation, share links, a
  cross-bucket visibility move, archive export, orphan reconcile and
  hard-purge, 40/40 against the migrated `hardened_media_m8` stack, now a
  durable opt-in pytest module
  (`docker_compose/shared_live_tests/tests/live_storage/test_storage_workflow_live.py`).
- **Security regression matrix signed off S1-S15, 15/15 green, no amber**
  (`T24-security-regression-matrix`), recorded in
  `docker_compose/hardened_media_m8/SECURITY_REGRESSION_MATRIX.md` against
  the live migrated stack, with a 34-test opt-in live module re-running the
  wire-level rows.
- **Data-migration runbook published** (`T25-data-migration-runbook`):
  `docker_compose/hardened_media_m8/DATA_MIGRATION_RUNBOOK.md` plus a
  `docker-compose.migration.yml` overlay and `verify_migration_digests.py`,
  every command exercised for real against a frozen MinIO and the live
  SeaweedFS stack. Running the migration remains the operator's own call
  (§9.1 of the migration plan); nothing in this release runs it
  automatically.

### Security

- **Patched the runtime image past the Debian 13.7 point-release CVEs.** The
  `trivy-image` gate reported 12 findings (9 HIGH, 3 CRITICAL) against the
  pinned `python:3.14-slim` base: `gzip` (CVE-2026-41992), `libpcre2-8-0`
  (CVE-2026-86145, CVE-2026-89161), `libsqlite3-0` (CVE-2026-11822,
  CVE-2026-11824) and `perl-base` (CVE-2026-13221, CRITICAL, plus five more).
  Debian shipped all four fixes in the 13.7 point release (2026-09-12) via
  `trixie` main, but the current upstream `python:3.14-slim` digest
  (`cad9a2c8…`, built 2026-09-01) still carries the vulnerable versions —
  verified by building on it and reading `dpkg-query`, so a base bump alone
  could not collect them and the digest is left as-is. The four packages are
  exact-pinned in `media_service/Dockerfile`'s existing apt patch layer
  alongside the OpenSSL pins: `gzip=1.13-1+deb13u1`,
  `libpcre2-8-0=10.46-1~deb13u2`, `libsqlite3-0=3.46.1-7+deb13u2`,
  `perl-base=5.40.1-6+deb13u1`. Same pins, same reasoning and same commit
  shape as `media-worker-m8` (`a5e0ba4`). No `.trivyignore` entry added;
  the rebuilt image scans clean under the CI settings (CRITICAL/HIGH,
  fixed-only: 0 findings).
- **Closed an unauthenticated privilege escalation at the storage backend's
  gRPC port, and two undeclared HTTP listeners beside it** (all 7 compose
  stacks across `media-service-m8` and `fa-ui-m8`; object-storage backend
  migration plan, follow-up to `T24-security-regression-matrix`).

  `-s3.ip.bind=0.0.0.0` is what makes the S3 gateway (8333) reachable from
  Traefik and the app containers. It also binds the S3 component's **gRPC**
  port (8333 + 10000 = 18333), and SeaweedFS offers no flag to separate the
  two (`-s3.port.grpc=0` falls back to the default). That port serves
  `messaging_pb.SeaweedS3IamCache`, whose `PutIdentity` RPC creates S3
  identities. Measured against the pinned `chrislusf/seaweedfs:4.45`: an
  **unauthenticated** `PutIdentity` issued from an ordinary sibling container
  minted an identity carrying `["Admin","Read","Write","List"]`, and that
  credential then created buckets and read and wrote objects over the
  ordinary S3 API — a complete escape from the scoped `media-rw` grant that
  invariant **S4** exists to enforce, and a breach of **S2**. Every service on
  `app_net` or `data_net` could reach it, `prometheus` and `grafana`
  included. Neither `-s3.iam=false`, nor `-s3.iam.readOnly=true` (already the
  default), nor `jwt.filer_signing.key` refused the call — each was measured.

  Closed by enabling gRPC mTLS on the S3 component only
  (`seaweedfs/security.toml`, `[grpc.s3]`), which is the one lever that
  refuses the dial. A new `storage-tls-init` one-shot mints a throwaway CA,
  signs one server certificate and then **destroys the CA private key**, so no
  client certificate that port would accept can ever be issued; nothing in
  these stacks is a legitimate client of it. The master/volume/filer/webdav
  gRPC ports need no certificate — `-ip.bind=127.0.0.1` already keeps them on
  the container's own loopback.

  The same `-s3.ip.bind=0.0.0.0` also published two servers SeaweedFS 4.x
  starts by default and this fleet does not use: the **Iceberg REST catalog**
  (8181) and the **Lance namespace server** (9101), both reachable from every
  sibling. `/v1/config` on the Iceberg port answered `200` unauthenticated.
  Both are now switched off at the listener with `-s3.port.iceberg=0` and
  `-s3.port.lance=0`.

  The original `T24` walk of S2 missed all three because it probed only the
  ports the MinIO-era topology had (`9333`, `8080`, `8888`, `7333` and their
  `+10000` gRPC siblings); `SECURITY_REGRESSION_MATRIX.md`'s S2 row is
  re-measured and says so. Guarded going forward by
  `TestStorageExtraListenersClosed` in both repos' compose-policy suites (6
  tests × 4 stacks in `media-service-m8`, × 3 in `fa-ui-m8`) and by a new
  opt-in live probe,
  `shared_live_tests/tests/live_storage/test_storage_admin_surface_live.py`,
  which asserts from a sibling container that only 8333 answers and that an
  unauthenticated `PutIdentity` fails — 11 passed against the fixed stack and
  3 failed against a deliberately unfixed node, so it is not vacuous. The
  Garage alternate profile was checked the same way and was already clean
  (only 8333 reachable; RPC loopback-bound, no admin API enabled).
- **Client-supplied filenames are validated at the trust boundary** —
  `media_service/core/validation.py` gains one portable-filename policy,
  `validate_filename` / `sanitize_filename`, and every place a name enters
  the system applies it: `POST /media/v1/uploads/initiate` and
  `PATCH /media/v1/objects/{id}` **refuse with `422`** a name that is empty
  or all dots, longer than 255 characters, carries a path separator (`/`
  `\`), one of `< > : " | ? *`, or any Unicode "Other" code point — C0/DEL
  controls (NUL, CR/LF: header and key injection), format characters
  (zero-width joiners and the bidi overrides such as U+202E that make
  `photo<U+202E>gnp.exe` display as `photo.exe.png`), surrogates, private-use
  and unassigned — and are NFC-normalised and trimmed otherwise; the archive
  import path (`POST /media/v1/transfer/import`, whose manifest names are data
  rather than typed) **normalises** onto the same rules instead of refusing
  the document (path dropped, forbidden characters → `_`, `file` when nothing
  is left). `;`, `%`, `#`, spaces, quotes-as-apostrophes and non-ASCII letters
  stay allowed. The sink encoders are unchanged and stay as defence in depth:
  `_safe_content_disposition` for the header, `_safe_filename` for zip
  entries, and the new key rule below for the URL path. **Behaviour change:**
  a client that previously uploaded `what?.png` or `a:b.pdf` now gets a `422`
  naming the offending characters; rename and retry. Existing rows are not
  rewritten. 1304 unit tests, 100% coverage; proven live on the migrated
  hardened stack (`tests/live_storage/test_storage_invariants_live.py`
  `test_f1_forbidden_filename_is_refused_at_the_boundary`, 5 cases: traversal,
  `?`, U+202E, CR/LF, `<>` → all `422` before any presigned URL is minted).

### Fixed

- **`requirements_prod.lock` carried a pre-publish hash for
  `media-sdk-m8 1.0.0`.** The `T34` lock was compiled against a locally
  built wheel (`--find-links ../../media-sdk-m8/dist`); the wheel that
  actually reached PyPI on 2026-09-15 was rebuilt and hashes differently,
  so every `--require-hashes` image build — the `trivy-image` CI job
  included — failed at `pip install` with a hash mismatch. Recompiled with
  the documented `pip-compile --generate-hashes --no-emit-index-url`
  invocation and no `--find-links`, so the lock now pins the published
  wheel and sdist. The same recompile brings `fastapi-m8` to `4.5.1` and
  `auth-sdk-m8` to `3.2.0`, which `requirements_base.txt` and
  `constraints.txt` had already required since `W3.2` — the lock had been
  left behind. Verified by `pip download --require-hashes` over all 61
  pins and a real `--target builder` image build.
- **`tests/test_compose_garage_profile.py` asserted a `container_name` the
  base stack no longer sets.** `W0.4` dropped `container_name: storage`
  from every stack so two projects on one host cannot collide on the
  literal name (DNS goes through the compose service name), while the
  `T27` Garage test — written on the other branch — still asserted it on
  the base file; the merge of the two branches never re-ran the suite. The
  test now asserts the field is absent from both files, and the three
  places that still said `container_name: storage` stays put (the overlay
  header, the hardened README, the `T27` entry above) say *service name*
  `storage` instead.
- **The Garage alternate profile did not boot through compose as shipped
  in `T27`.** Three defects, each found by actually running
  `docker compose -f docker-compose.yml -f docker-compose.garage.yml up`
  while re-validating item 4 above: (1) `volumes: !reset` followed by a list
  merges to *null* under Compose v2 (`!override` is the tag that replaces),
  so `storage` had no data or config mount at all; (2) `dxflrs/garage` is a
  `FROM scratch` image whose only file is `/garage`, so the shell-scripted
  `storage-init` failed with `exec: "/bin/sh": no such file or directory` —
  a new `storage-tools` one-shot (`busybox:1.37.0-musl`, `command: true`)
  seeds a named volume `garage_tools` with busybox's static applet tree and
  `storage-init` runs its unchanged CLI script through `/tools/bin/sh`; (3)
  `storage-cors` never loaded `.env`, where `S3_CORS_ALLOW_ORIGIN` lives, and
  exited 1 on every boot. Also removed from `storage-init`: a dead,
  `|| true`-guarded loop that tried to run `garage bucket website --allow`
  on all five buckets — that would publish them for anonymous read through
  Garage's web endpoint, which `FORBIDDEN_OPERATIONS` rules out.
  `tests/test_compose_garage_profile.py` grows from 16 to 33 tests covering
  all of the above; the profile was then re-validated end to end (layout,
  key import, five buckets, RWO grants, CORS on all five, S3 `PUT`/`LIST`
  round trip) with and without the production overlays.
- `media_service/Dockerfile`'s post-install import guard still imported
  `minio`, which `T9-consumers-repin` dropped from the requirements — the
  production image build would have failed on that line. It now imports
  `boto3` / `botocore`, the client the SDK actually uses. `.dockerignore`
  also learns the SeaweedFS/Garage runtime directories and `secrets/`.
- **Download and share links were dead for filenames containing `;` `%`
  `#` (or `?`)** — `T24-security-regression-matrix`'s finding **F1**,
  pre-existing and backend-independent: `storage/keys.py` embedded the
  original filename verbatim in the object key, the presigned GET put that
  key in the URL path percent-encoded (`%3B` `%25` `%23` `%3F`), and every
  stack's Traefik `encodedCharacters` hardening (on `main` since
  2026-06-12) answered `400` before storage saw the request, so such an
  object uploaded fine (the key is a POST form field) but could never be
  fetched. `build_object_key` / `build_variant_key` now route the name
  through `_key_segment`, which replaces `;` `%` `?` `#` and any C0/DEL
  control character with `_` — the served filename comes from
  `original_filename`, never from the key, so nothing a client sees changes.
  `tests/test_storage_keys.py` couples the rule to the shipped configs: it
  parses every `docker_compose/*/traefik/traefik.yml` `encodedCharacters`
  block and fails if a key could ever carry a character a stack refuses
  encoded. Proven live: `test_f1_reserved_characters_in_filename_download_
  through_the_route` uploads `t24;v2.png`, `t24 100%.png`, `t24 #1.png` and
  fetches each through the real Traefik route over a raw TLS socket → `200`
  with the original name in `Content-Disposition` (was `400`). Keys already
  stored under such names are not rewritten; the data-migration runbook's
  pre-flight query (`DATA_MIGRATION_RUNBOOK.md`, step 1.4) counts them.

---

## [2.2.0] — 2026-09-06 · S3-neutral storage configuration vocabulary

**Minor, additive-with-deprecation.** The storage settings are renamed after
the protocol they speak instead of after one implementation of it; every old
name still loads for one deprecation cycle, so an existing deployment upgrades
without touching its `.env`. `CONTRACT_VERSION` stays `1.1` and `CONTRACT_RANGE`
stays `>=2.0.0 <3.0.0` — the served HTTP contract is untouched by this release.

### Changed

- **`MINIO_*` storage settings renamed to `S3_*`** (`T10-settings-s3-rename`,
  object-storage backend migration plan, Wave 2). `media_service/core/config.py`
  now declares `S3_ENDPOINT`, `S3_USE_SSL`, `S3_REGION`, `S3_PUBLIC_ENDPOINT`,
  `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_BUCKET_{PUBLIC,PRIVATE,SENSITIVE,TEMP,
  ARCHIVE}` and `S3_PRESIGNED_URL_EXPIRE_SECONDS`; every call site in the
  service (`storage/client.py`, `storage/buckets.py`, `main.py`,
  `maintenance_worker.py`, `app/routes/admin.py` and the object/share/upload/
  transfer controllers) reads the new names. The backend is still MinIO in this
  wave — this is vocabulary only, no behaviour change at the storage boundary.
  - `S3_SECRET_KEY` is in `secret_fields`, so the renamed secret keeps the
    placeholder/strength guards the old name had (the deprecated
    `MINIO_SECRET_KEY` stays listed there until the shim goes).
  - `_validate_minio_public_endpoint` → `_validate_s3_public_endpoint`, with
    its four rules unchanged: empty allowed, bare hostname rejected, non-http(s)
    scheme rejected, and `http://` to a non-loopback host rejected under
    production/strict. The browser-facing presign endpoint is exactly as
    constrained as it was.
  - **`MINIO_HOST` + `MINIO_PORT` collapse into one `S3_ENDPOINT`** — a
    scheme-less `host[:port]` netloc, which is what the SDK's
    `ObjectStorageConfig.endpoint` always wanted. A new field validator keeps
    the port-range guarantee the separate `MINIO_PORT: int` field gave, and
    rejects a value carrying a scheme rather than letting the client build a
    doubled URL at the first request. The default, `minio:9000`, is exactly
    what the two old defaults resolved to.
  - The degraded storage health payload reports `meta={"endpoint": …}` where it
    previously reported `meta={"host": …}` — the same fact, under the name the
    setting now has.
  - The hardened stacks' Docker-secret path is untouched:
    `MINIO_ACCESS_KEY_FILE`/`MINIO_SECRET_KEY_FILE` still resolve — the
    `*_FILE` settings source fills the legacy field and the shim carries it to
    the new one — and `S3_ACCESS_KEY_FILE`/`S3_SECRET_KEY_FILE` already work
    for when `T12` moves the compose files. Both paths have a regression test.
  - `media_service/.example_env` moves to the new names. The seven stack env
    files and their READMEs are `T12-env-docs-sweep`'s scope and still carry
    the old vocabulary, which the shim keeps working.

- **`MINIO_*` → `S3_*` propagated across all four `docker_compose` stacks**
  (`T12-env-docs-sweep`, object-storage backend migration plan, Wave 2).
  `dev_local_media_m8`, `dev_media_m8`, `hardened_media_m8` and
  `worspace_dev_media_m8` each move `media.env.example` (and, for
  `hardened_media_m8`, `media.env.production.example`) plus `worker.env.example`
  (and `worker.env.production.example`) and their stack `README.md` to the
  `S3_*` names; `MINIO_HOST`/`MINIO_PORT` collapse into a single `S3_ENDPOINT`
  netloc exactly as `T10` did in code. Top-level `.env.example`'s
  `MINIO_ROOT_USER`/`MINIO_ROOT_PASSWORD` and every stack's
  `MINIO_API_CORS_ALLOW_ORIGIN` are **left untouched** — these name the MinIO
  container's own bootstrap/CORS vocabulary, not application settings, and stay
  in scope for the Wave 3 backend swap (`T15`–`T17`), not this rename.
  `hardened_media_m8/docker-compose.yml`'s `minio-init` one-shot and all three
  dev stacks' equivalent blocks read the scoped media-rw credentials and bucket
  names from `media.env` at `$$MINIO_ACCESS_KEY`/`$$MINIO_SECRET_KEY`/
  `$$MINIO_BUCKET_*` — those shell-script variable references move to
  `$$S3_ACCESS_KEY`/`$$S3_SECRET_KEY`/`$$S3_BUCKET_*` in the same commit, since
  they are sourced from the very file this step renames and would otherwise
  read empty values. `hardened_media_m8/docker-compose.production.yml`'s
  `MINIO_ACCESS_KEY_FILE`/`MINIO_SECRET_KEY_FILE` env-var keys move to
  `S3_ACCESS_KEY_FILE`/`S3_SECRET_KEY_FILE` (the underlying
  `/run/secrets/minio_access_key` file path and the `minio_access_key` Docker
  secret id are unchanged — arbitrary identifiers, not settings the app reads)
  — `T10`'s note that "`S3_ACCESS_KEY_FILE`/`S3_SECRET_KEY_FILE` already work
  for when `T12` moves the compose files" is exercised here.
  **Kept the suite green rather than deferring to `T13`:** renaming
  `media.env.example`'s `MINIO_PUBLIC_ENDPOINT` broke six assertions in
  `tests/test_compose_minio_policy.py` (`TestMinioPublicEndpointEnvExample`)
  and renaming the two `_FILE` compose keys broke six more in
  `tests/test_compose_secrets_policy.py` (`TestFileMountEnvVars`, plus the
  `_SECRET_FIELDS_ABSENT_IN_{MEDIA,WORKER}` plaintext-absence sets), so their
  env-var lookups were updated to `S3_*` in this commit. `T13-policy-tests-rename`
  still owns the broader pass this wave defers — the file rename to
  `test_compose_storage_policy.py`, the `TestMinioPublicEndpointEnvExample`
  class/docstring rename, and the docker-compose-level `MINIO_API_CORS_ALLOW_ORIGIN`/
  `test_minio_*` naming — only the lookups this step's own rename forced were
  touched here, each flagged with an inline note.
  Full suite 1182 passed (unchanged — this step touches no application source),
  100% coverage; ruff format/check and mypy clean on the two touched test
  files; `pytest tests/test_compose_minio_policy.py` and
  `tests/test_compose_secrets_policy.py` both green; markdownlint clean on all
  four stack READMEs. Grep confirms zero `MINIO_` occurrences remain in any of
  the fourteen swept files (four `media.env.example`, one
  `media.env.production.example`, four `worker.env.example`, one
  `worker.env.production.example`, four `README.md`) outside the excluded
  container-native names; the four top-level `.env.example` files needed no
  change (they only ever declared `MINIO_ROOT_USER`/`MINIO_ROOT_PASSWORD`).

- **Policy-test vocabulary pass** (`T13-policy-tests-rename`, object-storage
  backend migration plan, Wave 2). `tests/test_compose_minio_policy.py` is
  renamed to `tests/test_compose_storage_policy.py` (mirrored in `fa-ui-m8` at
  `docker_compose/compose_policy_tests/`); `TestMinioPublicEndpointEnvExample`
  is renamed to `TestStoragePublicEndpointEnvExample` and the stale
  `MINIO_PUBLIC_ENDPOINT` mentions in both files' docstrings are corrected to
  `S3_PUBLIC_ENDPOINT`, closing out the inline notes `T12` left. Behaviour
  assertions are unchanged this wave, by design: the backend is still MinIO,
  so the literal `minio` service key, `minio-storage` Traefik service name and
  `MINIO_API_CORS_ALLOW_ORIGIN` env var — the container's own bootstrap/CORS
  vocabulary, not application settings — still name what is actually there;
  renaming those is `T15`–`T18`'s job when the backend itself swaps. Both
  repos' policy suites are green: `media-service-m8` 26 passed, `fa-ui-m8`
  37 passed.
- **POST-policy doc drift fixed** (`T14-readme-post-policy-fix`,
  object-storage backend migration plan, Wave 2). This README's Uploads
  section previously said "presigned PUT flow"; the flow has always been an
  S3 **POST policy** (`upload_url` + `upload_fields`, a multipart POST — not
  a bare PUT), and it now says so, plus states that the size cap and
  `Content-Type` are **server-enforced** by the signed policy conditions, not
  just checked client-side at `complete`. `media-sdk-m8`'s
  `set_object_content_type` docstring (`storage/client.py`) is corrected the
  same way — upload is a POST policy, and this method's copy is a distinct,
  narrower post-write correction, not the upload path's own Content-Type
  control (see `media-sdk-m8`'s own `CHANGELOG.md`). Docs-only in this repo:
  full suite 1182 passed, 100% coverage; ruff format/check clean.
- **Storage health check dropped the second MinIO client library**
  (`T7-drop-miniopy-async`, object-storage backend migration plan). The
  readiness check at `/{prefix}/health/` previously built its own
  `miniopy_async.Minio` client and awaited `bucket_exists` directly, making
  `miniopy-async` a second, single-maintainer MinIO client alongside the
  shared `media_sdk_m8.ObjectStorage` used everywhere else in the service.
  It now reuses that same synchronous, boto3-backed `ObjectStorage` (via
  `get_storage_config()`) and runs the blocking call through
  `anyio.to_thread.run_sync`. The check's reported `name` changes from
  `minio` to `object_storage`; DEGRADED-not-FAIL semantics on a storage
  outage are unchanged. `miniopy-async` was not declared in any requirements
  file or lock in this repository, so no dependency removal was needed there.
- **Repointed to `media-sdk-m8` `0.8.0`** (`T9-consumers-repin`, object-storage
  backend migration plan, Wave 1). `media_service/requirements_base.txt`'s
  floor moves `>=0.7.0,<0.8.0` → `>=0.8.0,<0.9.0`; the direct `minio>=7.2.18`
  pin is dropped, since `media-sdk-m8` 0.8.0 no longer depends on it and no
  application code imports it directly (confirmed by grep — the only prior
  consumer was the health check `T7` already replaced). `constraints.txt`,
  `constraints-all.txt` and `media_service/requirements_prod.lock` were
  regenerated with `pip-compile`; the boto3/botocore closure now flows through
  transitively via the SDK and the `minio`/`argon2-cffi`/`pycryptodome`
  closure is gone. No application source changed: `media_service/storage/
  client.py` still imports `ObjectStorage`, `ObjectStorageConfig` and
  `get_minio_client` — all three remain valid deprecated aliases in `0.8.0`
  (`T10-settings-s3-rename` owns the `MINIO_*` → `S3_*` vocabulary rename in
  Wave 2). Full suite 1159 passed, 100% coverage; ruff/mypy/bandit clean.
  Verified against a real, pinned MinIO container
  (`quay.io/minio/minio:RELEASE.2025-09-07T16-13-09Z.hotfix.7aa24e772`, the
  same tag every stack in this fleet pins): `get_storage_config()` →
  `ObjectStorage` round-tripped `HeadBucket`, `PutObject`, `HeadObject`, a
  ranged `GetObject`, the chunked `stream_object` read, a presigned `GetObject`
  with a `response-content-disposition` override, and `DeleteObject` —
  confirming the SDK swap alone changes nothing observable at the consumer's
  storage boundary. **`media-sdk-m8@0.8.0` is not yet published to PyPI** at
  the time of this commit (only `0.7.0` is; `pip index versions media-sdk-m8`
  confirms), so this pins ahead of that publish — the same inversion this
  fleet has recorded twice before for Docker image tags
  (`.workspace/context/version-sources.md`, `media-service-m8` `2.1.0` and
  `2.1.1`). `pip install --require-hashes -r media_service/requirements_prod.lock`
  and a Docker image build from this branch will fail until
  `media-sdk-m8@0.8.0` is published; the regenerated lock and constraints
  files were proven correct in the interim by installing them in an isolated
  venv against a locally built `0.8.0` wheel via `--find-links`. The window
  closes on publish and nothing else here needs to change afterward.

### Deprecated

- **`MINIO_*` settings — removed in `3.0.0`.** A before-model-validator shim
  reads every old name, translates it into its `S3_*` replacement and drops it,
  emitting one `DeprecationWarning` naming each rename it applied. Precedence
  is explicit: an `S3_*` value supplied alongside its legacy twin always wins,
  and the legacy field is cleared on the instance either way, so no value — the
  storage secret least of all — survives on a name the service no longer reads.
  The old names are still *declared* as optional fields only because
  `extra="forbid"` makes the dotenv source reject any key that matches no
  field; without the declaration an unmigrated `.env` would fail to load
  outright instead of warning.
  - **Removal is scheduled for `3.0.0`**, one minor cycle, per the migration
    plan's §9.3 assumption. The plan's step line calls for a breaking bump here;
    this release takes a **minor** one instead, and the difference is recorded
    rather than smoothed over: the shim means nothing breaks for a deployment
    that upgrades without editing its `.env`, and a `3.0.0` service version
    would be refused on sight by the published `astro-media-m8`, whose
    `MEDIA_SERVICE_M8_MAX_SERVICE_VERSION_EXCLUSIVE` is `3.0.0` — Wave 2 routes
    no client repository, so the major bump cannot be coordinated from here. It
    belongs with the shim removal, together with the client's range move.

## [2.1.1] — 2026-09-01 · single-object reads carry their filing

**Bug fix.** `GET /media/v1/objects/{id}` answered `categories: []` for an
object that *was* filed into user categories. The served contract is unchanged
— the field was already declared, already documented, and already populated by
every other surface — so this is a patch, not a minor. `CONTRACT_VERSION` stays
`1.1` and `CONTRACT_RANGE` stays `>=2.0.0 <3.0.0`; `2.1.1` is inside it.

`astro-media-m8` needs no release for this: its gate is `>=2.0.0 <3.0.0` on the
service version, which already admits `2.1.1`, and its client was already
reading `object.categories` correctly.

### Fixed

- **The single-object read projects the object's user categories** (`U4`).
  `ObjectsController.get_object` returned `MediaObjectPublic.model_validate(obj)`
  against the database model. `MediaObject` deliberately names its relationship
  `user_categories`, not `categories`, so that `model_validate` cannot lazy-load
  it once per row — which means the unenriched call could only ever produce the
  schema's `default_factory=list`, an empty filing. The list path
  (`list_objects`) and the write paths (`update_object`, `complete_upload`) each
  already passed the projection through `update=`; the detail path was the one
  surface that did not, so the same object read one way carried its categories
  and read the other way did not.

  It now goes through `category_refs_by_object`, the same helper `list_objects`
  uses, called with a single-element `object_ids`. That is deliberate over
  `assigned_category_refs`: both cost two queries here, but `category_refs_by_object`
  takes `UserModel | None` and so already answers the anonymous `PUBLIC`-object
  reader (`A16`, `D3`) with an empty filing rather than needing a principal — and
  this route's principal is `OptionalPrincipal`. A link naming a category outside
  the caller's current scope is dropped, not surfaced unresolved, exactly as on
  the list.

  Covered by `tests/test_category_assignment.py::test_get_object_includes_existing_category_assignments`,
  which files an object into a nested category and asserts the served `path`
  resolves through its parent.

---

## [2.1.0] — 2026-08-30 · release-notes completeness

**No runtime change.** No source, dependency floor, lock, image pin, contract or
served response moves in this release; `GET /media/meta` answers exactly what
`2.0.0` answered apart from `version`.

This version exists because the `2.0.0` notes understated the tag. Two changes
shipped **inside** `v2.0.0` (`693a577`) with no changelog entry — the OpenSSL
apt pin raise for CVE-2026-14456 and both stacks' `media-worker-m8` `0.4.1`
re-pin. They are recorded under `## [2.0.0]` below, which is where they
factually belong; this section gives the correction itself a released number
rather than editing a published tag's notes and leaving no trace that anything
changed.

`CONTRACT_VERSION` stays `1.1` and `CONTRACT_RANGE` stays `>=2.0.0 <3.0.0` —
the latter is the **service-version** range, and `2.1.0` is inside it, so the
service keeps advertising a range that admits itself. `astro-media-m8` needs no
release: its gate is `>=2.0.0 <3.0.0` on the service version, which already
admits `2.1.0`.

### Changed

- **`CHANGELOG.md` records two changes that shipped inside `v2.0.0`.** See the
  `Security` and `Changed` entries added under `## [2.0.0]`. The gap was found
  by a workspace version-matrix re-measurement, not by a repository gate:
  `tests/test_changelog_version_parity.py` locks that the *current version*
  heads an entry, which it did — it cannot see that an entry is incomplete.

---

## [2.0.0] — 2026-08-26 · role-tier enforcement, user categories, collection transfer

**Major bump.** The reader/writer role tiers (`A16`) change who may call this
service's routes: a token that was merely authenticated no longer suffices, and
`PUBLIC` objects became readable with no token at all. The category CRUD surface
also stops answering in the `{success, ...}` envelope and returns typed schemas
with real status codes. Both are breaking changes to the served contract, so this
releases as `2.0.0` rather than `1.1.0`.

This entry is the whole release. It absorbs what earlier drafts staged under
`[Unreleased]` — the `P1` category line (`U1`, `U3`, `U4`), the `P2` collection
transfer line (`U9`, `U11`, `U12`), and the `fastapi-m8` 4.4.0 / image-hardening
alignment — because all of it ships under this one tag.

### Added

- **A collection can be imported back** (`U9`). `POST /media/v1/import` accepts
  the document `POST /media/v1/export` hands out — the streamed manifest, or the
  assembled zip — as `multipart/form-data` (`format` + `file`), on the writer
  floor and rate-limited to 5/min. It answers `200` with a **per-row report**
  (`created` / `linked` / `skipped` / `failed`, plus a reason) even when some
  rows were refused: one bad object must not cost the caller the rest of the
  collection. A refusal of the whole *document* is still a normal 4xx.
  - **The category tree is recreated first, idempotently.** Every path the
    document names — in `category_tree`, and any a media row is filed into — is
    resolved against the importing scope by *(tenant/owner, parent, slug)* and
    reused when it already exists. A reused category is never renamed, and
    rows are always stamped with the importer's own tenant/owner, so an import
    can only grow the importer's own tree.
  - **Imported verdicts are never trusted.** The inbound entry shape has no
    `status`/`scan_status` fields at all, so there is nothing to believe:
    archived bytes are re-driven through the **normal upload pipeline** — the
    same allowlist and quota checks, the same size / magic-byte / SHA-256 /
    content-type enforcement — and land `UPLOADED` + `PENDING` with a fresh
    scan queued. Only the presigned-URL step is skipped, because the server
    already holds the bytes. Pipeline refusals reach the caller as `U1`'s
    reject tokens (`size_exceeded`, `mime_mismatch`, `sha256_mismatch`,
    `quota_bytes_exceeded`, `quota_objects_exceeded`) rather than a second
    vocabulary.
  - **A manifest restores the tree and the filings, never hollow records.** It
    carries no bytes, so a row with no local counterpart is reported
    `skipped`/`missing_bytes` instead of creating an object whose storage key
    points at nothing; a row this collection already holds is re-filed into the
    recreated categories. Filing is additive — a manifest is a partial view and
    must not unfile what it never saw.
  - **Import converges.** The source id the export carries is reused as the
    imported object's id, so running the same import twice creates no
    categories and no duplicate media; the second pass links what the first
    created. An id held by another owner, or by a deleted or rejected record,
    is refused (`id_conflict`) rather than overwritten.
  - **Bounded by construction.** The upload is streamed to a temporary file
    under a byte ceiling and never read whole; the manifest is JSON-decoded,
    then walked *iteratively* for object count, category count and tree depth,
    before any recursive model validation runs; an archive is bounded by file
    count and by declared uncompressed total, and each entry's read is capped
    at its declared size.
- **`MEDIA_IMPORT_MAX_MANIFEST_BYTES`, `MEDIA_IMPORT_MAX_ARCHIVE_BYTES`,
  `MEDIA_IMPORT_MAX_OBJECTS`, `MEDIA_IMPORT_MAX_TOTAL_BYTES`,
  `MEDIA_IMPORT_MAX_CATEGORIES`, `MEDIA_IMPORT_MAX_CATEGORY_DEPTH`** — new
  settings bounding what a single import may ask for, documented in all five
  compose env examples.

- **Archive export runs off the request path** (`U9`). `POST /media/v1/export`
  with `format: "archive"` no longer answers `501`: it resolves and bounds the
  request, records an `export_job` row and returns `202` with the job, which
  **`media-worker-m8`** assembles into a zip
  (`manifest.json` — byte-identical to what the `manifest` format streams — plus
  one entry per object, under `files/{object_id}/{filename}`). The service owns
  authorization and database selection: it materializes only the approved
  storage references into `media-sdk-m8`'s immutable
  `ExportArchiveJobPayload`. The DB-free worker makes no scope decision and
  reports lifecycle/location through the token-guarded
  `/v1/internal/export-jobs/{job_id}` callback.
  - `GET /media/v1/export/{job_id}` reports progress and, once the archive is
    assembled and still inside its window, mints a **presigned download** per
    read (never stored). A lapsed archive is a `410`, not a `completed` job
    pointing at reclaimed bytes. Reader tier + ownership: a foreign job is a
    `403`, an unknown one a `404`.
  - **The download scan gate is not bypassable by asking for an archive.** Only
    objects that are `READY`, `CLEAN` and not soft-deleted contribute bytes; the
    rest still appear in `manifest.json` with their real `scan_status`, so an
    import can see exactly why the bytes are missing.
  - **Bounded work.** The archive is written to a temporary file and streamed
    into storage — never assembled in memory — and the request is refused up
    front (`422`) above `MEDIA_EXPORT_MAX_OBJECTS` / `MEDIA_EXPORT_MAX_TOTAL_BYTES`,
    with one unfinished export per caller (`409`). A job whose enqueue never
    reaches the broker is failed immediately (`503`) rather than parked as
    `queued` forever.
  - The service resolves the filter through the same scoped query the objects
    list uses before enqueueing. A foreign `category_id` is refused before any
    job exists, and the worker receives no principal or database access it could
    use to widen the result.
  - The orphan reconciler no longer treats a live export archive as reclaimable
    storage: an assembled archive inside its download window is excluded from
    the sweep (a lapsed one is deliberately not).
- **`export_job`** — new table carrying an archive export's status, the filters
  and scope it was authorized under, the assembled archive's location, size and
  expiry, and its failure reason.
- **`MEDIA_EXPORT_MAX_OBJECTS`, `MEDIA_EXPORT_MAX_TOTAL_BYTES`,
  `MEDIA_EXPORT_ARCHIVE_TTL_SECONDS`, `MEDIA_EXPORT_STREAM_CHUNK_SIZE`** — new
  settings bounding archive export size, lifetime and streaming granularity.

- **Media can be filed into several user categories at upload or later**
  (`U4`). `category_ids: list[int]` is accepted on `POST /v1/uploads/initiate`,
  on `POST /v1/uploads/{session_id}/complete` and on
  `PATCH /v1/objects/{object_id}`, capped at 50 ids per request. Every id is
  resolved in the caller's tenant/owner scope before anything else happens, so
  an unknown id is a `404` and another tenant's is a `403` — the same pair
  `GET /category/get/{id}` answers — and a refusal at initiate issues no
  presigned URL, while one at PATCH moves no bytes.
  - On the object PATCH the field has **set semantics**: it replaces the whole
    filing, `[]` unfiles the object, and omitting the field leaves the filing
    untouched. Same rule on `complete`, where omitting it keeps whatever
    `initiate` declared.
  - The ids declared at `initiate` are stored on the upload session — the link
    rows cannot exist before the media object does — and replayed at
    completion. That replay is deliberately lenient: the bytes are already in
    storage and the upload cannot be re-run, so a category deleted in between
    is dropped from the filing rather than failing the completion.
  - Both write paths now return the object's `categories` (id, name, resolved
    slug path) instead of an empty array. The list surface still returns it
    empty; populating it per page without an N+1 is the next `U4` step.
- **`upload_session.category_ids`** — new nullable `JSON` column carrying the
  filing declared at initiate. Null reads as "no filing declared", so sessions
  created before the column complete unfiled. Per `D6` no revision is
  hand-written: a fresh stack folds the column into the baseline
  `docker_start.sh` autogenerates, and an already-baselined stack needs a
  discrete autogenerated follow-on.

### Changed

- **Base image digest bumped** for both `media_service/Dockerfile` stages,
  `python:3.14-slim@sha256:c845af93…` → `@sha256:83ff1d24…`. The pinned digest
  was built 2026-05-19 and carried `util-linux` `2.41-5`, which Debian has since
  fixed in `2.41.5-0+deb13u1`; Trivy reported the resulting `CVE-2026-53612`,
  `-53613`, `-53614` and `-53615` 36 times — the same four CVEs across the nine
  binary packages built from that one source (`bsdutils`, `libblkid1`,
  `liblastlog2-2`, `libmount1`, `libsmartcols1`, `libuuid1`, `login`, `mount`,
  `util-linux`) — and the `trivy-image` gate blocks the PR on HIGH findings.
  Nothing was added to a `.trivyignore`: the fix existed upstream, so the pin
  moved to collect it. Same digest and same reasoning as `media-worker-m8`.
- **`pip` removed from the runtime image stage** (and `setuptools`/`wheel` with
  it, where a base ever carries them). The entrypoint is
  `media_service/scripts/docker_start.sh` — alembic, then uvicorn — and the
  image is built from a hash-locked set that never installs at run time, so the
  installer tooling is pure attack surface and is what `media-worker-m8` removed
  for the same reason. Verified against the built image: `python:3.14-slim` at
  this digest ships `pip` only (`setuptools` and `wheel` are already absent, and
  the uninstall reports them skipped), and nothing in `requirements_prod.lock`
  reinstalls them — so this layer removes `pip` today and stands as a guard if a
  future base bump reintroduces the rest, rather than that bump quietly adding a
  `setuptools` CVE to the image. Ordered after `COPY --from=builder` so the
  builder tree cannot reintroduce them, with `pip` uninstalling itself last.
  Two build-time checks follow: an import of the declared runtime dependency
  graph, which fails the build if anything needed `pkg_resources` at import
  time, and an `alembic`/`uvicorn`/`gunicorn` `--version` check, which fails it
  if an entrypoint console script no longer resolves.
- **Category depth is now consistent across CRUD and transfer.** The existing
  `MEDIA_IMPORT_MAX_CATEGORY_DEPTH` ceiling (10 by default) also guards category
  creation and branch reparenting, so an interactively-created tree cannot become
  impossible to export and re-import.
- **Contract `media-service-m8@1.1`** (`U12`). The additive media UX surface is
  now advertised through `/media/meta`: hierarchical user categories, multi-file
  category assignments and filters, plus collection export/import. The surface is
  additive, so a client written against contract `1.0` continues to be served —
  `astro-media-m8` admits both `1.0` and `1.1`.
- **`CONTRACT_RANGE` bumped `>=1.0.0 <2.0.0` → `>=2.0.0 <3.0.0`.** This field is
  the **service-version** range advertised as `contract.range` by `GET
  {prefix}/meta`, not a range of contract versions — the same meaning it carried
  when `1.0.0` moved it to `>=1.0.0 <2.0.0` and `0.0.9` moved it to
  `>=0.0.9 <0.1.0`. It had been left behind by the major bump, so a `2.0.0`
  service was advertising a supported range that **excluded its own version**;
  any client honouring the advertised range would have refused this release.
  `>=2.0.0 <3.0.0` is also exactly what `astro-media-m8` already expects
  (`MEDIA_SERVICE_M8_SERVICE_VERSION_RANGE`), so server and plugin now agree.
  Clients must allow `>=2.0.0`: a pre-tier `1.x` service is deliberately no
  longer admitted, because it cannot serve the authorization behavior the role
  tiers assume.
- `UploadsController.initiate_upload` is now composed from two reusable
  pieces, `stage_upload` (the declared-MIME allowlist, the quota pre-check,
  resolving the caller's user categories, and deriving the object key) and
  `record_upload_session`. Behaviour and ordering are unchanged — the presigned
  URL is still minted before the session row exists — but the import path can
  now re-drive a file through the same checks without minting a URL nobody
  would POST to.
- `media_service.controllers.category` gained `ensure_category_path`, the
  find-or-create counterpart of the create surface's duplicate-slug refusal.
  Both are now expressed over one `_sibling_with_slug` lookup, so a create and
  an idempotent import cannot disagree about what counts as the same sibling.

- **`media-sdk-m8` floor raised `>=0.6.0,<0.7.0` → `>=0.7.0,<0.8.0`** (`U9`).
  The archive export streams its assembled zip into storage from a temporary
  file, which `ObjectStorage.put_object` cannot do — it takes `bytes`, so the
  whole archive would have to be resident in memory. That step landed the
  streaming put as a private `storage/client.put_object_stream` helper and
  recorded the placement as a deferred finding: a reusable storage primitive
  belongs in the platform layer beside the rest of `ObjectStorage`, not at a
  service's storage boundary (`ARCH-LAYER-DIRECTION`). `media-sdk-m8` `0.7.0`
  carries it as `ObjectStorage.put_object_stream`, the private helper is gone,
  and `controllers/export_archive.py` calls the SDK method. Behavior is
  unchanged — the same handle, length and content type reach the same client
  call.
  - **Reflected in `media_service/requirements_prod.lock` after publication.**
    The lock was regenerated with `pip-compile --generate-hashes` on Linux
    against the published `media-sdk-m8` `0.7.0` artifacts. The release image
    now installs the same SDK floor declared by `requirements_base.txt`,
    `constraints.txt` and `constraints-all.txt`; no second SDK release or
    version bump is required for this work. The locked-graph audit also required
    the two narrowly scoped transitive fixes available at regeneration time:
    `cryptography` `49.0.0` → `50.0.0` and `pyasn1` `0.6.3` → `0.6.4`; no other
    dependency version moved. Regeneration also normalizes the lock's legacy
    CRLF bytes to the repository's declared `eol=lf`; the large raw line count
    is line-ending normalization, not additional dependency churn.

- **Tenant extraction has one definition, `core/tenancy.py`.** It existed twice
  (`controllers/objects.py`, `core/presets.py`) and `controllers/category.py`
  imported the objects copy, which pinned the category controller to the
  objects controller. The assignment work above needs that dependency the other
  way round — the objects controller resolves category ids on PATCH — so the
  helper moved to a module neither controller has to import. Behavior is
  unchanged.

- **`routes/category.py` is now a thin router over a new
  `controllers/category.py`** (`U4`, drift finding `D5`). Category was the last
  domain still carrying its CRUD inline on the legacy
  `ResponseModelBase`/`BaseController`/broad-`except` pattern; the logic now
  matches `controllers/objects.py` — module-level scoping/loading helpers, a
  controller class of static methods, and typed `HTTPException` for every
  refusal. The router keeps its reader floor and its `CurrentWriter` mutations
  unchanged (A16), and no route path or method moved.
- **The category CRUD responses are typed schemas, not the `{success, ...}`
  envelope.** This is a breaking change to the served category surface, so it is
  listed here rather than folded into an additive note:
  - `GET /category/get/{item_id}/` returns `CategoryPublic`; a missing category
    is a `404` instead of a `200` carrying `success: false`.
  - `POST /category/add/` returns `CategoryPublic` with `201`, not `200`.
  - `PUT /category/edit/{item_id}/` returns `CategoryPublic`.
  - `DELETE /category/delete/{item_id}/` returns `204` with no body, matching
    `DELETE /v1/presets/{preset_id}`.
  - `GET /category/` is unchanged — it already returned `CategoriesPublic`.
- **A category read or commit failure is no longer swallowed.** The broad
  `except Exception` / `BaseController.handle_exception` pair answered `200` with
  a false `success` flag (or a `500` JSONResponse) for any error, hiding a failed
  commit from the caller. Errors now propagate to the app's error handling.
- `PresetSpec._enforce_cost_bounds` split its per-ceiling checks into helper
  methods (behavior unchanged) to keep each path under the complexity limit.
- `.codacy.yml` excludes `AGENTS.md` from analysis (not repo source code).
- **`fastapi-m8` floor raised `>=4.3.0,<5.0.0` → `>=4.4.0,<5.0.0`** now that
  `4.4.0` is published, and `constraints.txt` / `constraints-all.txt` /
  `requirements_prod.lock` regenerated against it. `auth-sdk-m8` moves
  `3.1.2` → `3.1.3` in those generated files **transitively only** — it stays
  undeclared in `requirements_base.txt`, per the operator ruling that a
  consumer depends on `fastapi-m8` and never on `auth-sdk-m8` directly. The
  two had to move together: `fastapi-m8 4.4.0` requires
  `auth-sdk-m8>=3.1.3`, so pinning `4.4.0` against the old `3.1.2` pin is a
  hard `ResolutionImpossible`.
- `requirements_prod.lock` no longer carries `colorama` — a Windows-only
  transitive of `click` (`platform_system == "Windows"`) that entered the lock
  in `7f7c225` when it was regenerated on a Windows host. The production image
  is `python:3.14-slim` (Linux), so the entry was never installable there;
  this lock was regenerated on Linux to match CI.
- **CI test matrix floor raised to Python 3.12 (3.11 dropped)**, matching the
  fleet's accepted 3.12–3.14 range (`A32` follow-up). The Codecov and Codacy
  coverage uploads were conditioned on the 3.11 leg, so both moved to 3.12 with
  it — dropping the leg alone would have silently stopped every coverage upload.
- **Both stacks re-pin `media-worker-m8` `0.4.0` → `0.4.1`** (four sites: the
  two compose files and the two stack README service tables). `0.4.1` replaces
  the `0.4.0` bits after the same CVE-2026-14456 above — `0.4.0` shipped the
  vulnerable `3.5.6-1~deb13u2`. No runtime behaviour change: task registration,
  payload schemas and dependency floors are identical, so the stacks move
  without a compatibility question. Pull confirmed before the pins were written
  (digest `sha256:67cc1470fbc36df1eb83be853754c2cb1fe22864ffbc4ca25748ada62bb8b731`,
  `worker.__version__ == 0.4.1` and `openssl version == 3.5.7` inside the
  container).
- **`media-sdk-m8` floor raised `>=0.5.1` → `>=0.6.0,<0.7.0`.** The upper bound
  is new: under the SDK's 0.x SemVer a minor bump is breaking (`0.6.0` itself
  raises its Python floor to 3.12), so an unbounded floor would keep pulling
  breaking minors. `constraints.txt`, `constraints-all.txt` and
  `requirements_prod.lock` regenerated on Linux against the published `0.6.0`;
  no other pin moved.

### Security

- **Runtime image patches OpenSSL to `3.5.6-1~deb13u2`** (`openssl`,
  `libssl3t64`, `openssl-provider-legacy`) to close CVE-2026-45447 (heap
  use-after-free in `PKCS7_verify`), which is not yet fixed in the pinned
  `python:3.14-slim` base. Matches the media-worker-m8 remediation.
- **That pin was then raised to `3.5.7-1~deb13u2`** for CVE-2026-14456
  (unbounded memory growth in the OpenSSL QUIC server), which Trivy reported as
  3 HIGH findings against all three packages and which **blocked the `2.0.0`
  publish run** — nothing was pushed until it was fixed. The exact-equals apt
  pin added for CVE-2026-45447 is itself what held the image on the vulnerable
  version: raising the base image digest alone cannot move past a pinned
  `=3.5.6-1~deb13u2`, so this block must be raised per advisory. No application
  code, dependency floor or lock changed.

---

## [1.0.0] — 2026-07-03 · OWASP security remediation + platform alignment + 1.0 promotion

### Changed

- **Service version `0.0.10→1.0.0`; `CONTRACT_VERSION` promoted to `1.0`;
  `CONTRACT_RANGE` bumped to `>=1.0.0 <2.0.0`.** The service is considered
  stable: 902 tests at 100% coverage, full supply-chain hardening (hashed lock,
  SBOM, provenance, cosign), and OWASP remediation complete. Clients must allow
  `>=1.0.0`.

- **Platform floors lifted: `fastapi-m8>=3.3.0`, `auth-sdk-m8>=2.1.1` (transitive),
  `media-sdk-m8>=0.5.1`.** `fastapi-m8` 3.3.0 is the minimum that carries the
  `build_internal_auth` per-consumer bootstrap, the static-`PRIVATE_API_SECRET`
  retirement, and the full Design-B health surface. `auth-sdk-m8` 2.1.1 is pulled
  transitively. `media-sdk-m8` 0.5.1 carries the `public_endpoint` presigned-URL
  overrides consumed by `MINIO_PUBLIC_ENDPOINT`. `requirements_prod.lock` regenerated;
  all packages resolve from public PyPI only.

### Security

- **11.8: hash-locked dependency set for release Docker builds.** Release
  (non-development) images now install from `media_service/requirements_prod.lock`
  — a fully pinned, `sha256`-hashed lock generated with
  `pip-compile --generate-hashes --no-emit-index-url` — via
  `pip install --require-hashes`, so rebuilding the same source cannot silently
  resolve a different dependency graph and the published SBOM describes exactly
  what shipped. The loose lower-bound ranges in `requirements_base.txt` /
  `requirements_prod.txt` remain the source of truth; the lock is their pinned
  resolution. All packages — including the internal `media-sdk-m8` and
  `fastapi-m8` — resolve from public PyPI only (no custom index URL). The
  development Dockerfile branch keeps the unpinned base+dev install.
  `tests/test_dependency_lock.py` (10 tests) locks the invariants: every
  requirement pinned + hashed, no version ranges, no custom index, internal
  packages pinned, all declared deps covered, Dockerfile copies the lock and
  installs it with `--require-hashes`, and the publish workflow's SBOM reflects
  the locked production environment. README gains a "Reproducible release builds"
  section documenting the regenerate + `pip-audit` gate.

- **9.4 (Design B): expose `/media/health` on the public HTTPS entrypoint.** The
  ungated `/media/health` response is a constant `{"status":"ok"}` with HTTP 200 —
  no dependency state (Redis, DB, degraded flag) ever leaks to anonymous callers.
  The detail body (`checks`, `service`) still requires `HEALTH_DETAIL_CREDENTIAL`
  (item 9.3, fail-closed). All five Traefik `dynamic_conf.yml` / `production_dynamic_conf.yml`
  files updated: `/media/health` dropped from the `media-public-router` exclusion
  (only `/media/metrics` remains blocked); SECURITY CONTRACT comment updated in each.
  `tests/test_compose_traefik_routing.py` (20 tests) asserts the contract statically:
  `/media/health` not excluded, `/media/metrics` excluded, `/user/private` and
  `/user/metrics` still excluded from `auth-public-router`. Four new tests in
  `test_health_guard.py` assert the constant ungated body and that failing checks
  never leak into the anonymous response.

- **Auth issuer `/user/health` exposed on the public HTTPS entrypoint (Design B,
  item 9.4), symmetric with `/media/health`.** All five Traefik configs
  (`dynamic_conf.yml` ×4 + `production_dynamic_conf.yml`) drop `/user/health`
  from the `auth-public-router` exclusion — only `/user/metrics` and
  `/user/private` stay blocked. The issuer's ungated `/health` body is a constant
  `{"status":"ok"}` (no dependency state leaks); the deep detail stays app-gated
  by `HEALTH_DETAIL_CREDENTIAL` (fail-closed, item 9.3), not by Traefik. The
  SECURITY CONTRACT comments are updated in each file, and
  `test_compose_traefik_routing.py` gains `TestUserHealthPubliclyExposed` (asserts
  `/user/health` is not excluded in any stack) alongside the existing
  `/user/private` + `/user/metrics` exclusion checks. Aligns media with the
  canonical `fa-auth-m8` example stacks, which already expose `/user/health`.

- **Compose `init-common.sh` hardened to the fleet-canonical version.** The shared
  init script now enforces `chmod 600` on every runtime `*.env` file and private
  key before `docker compose up` (closing a group/world-readable-secret regression),
  and keeps media's safer DB reset: `--reset-db` falls back to a throwaway root
  container to remove a postgres-owned `db_data/` bind mount that a host `rm`
  cannot delete. The script is now byte-identical to
  `fa-auth-m8/examples/docker_compose/shared/scripts/init-common.sh`.

### Changed

- **`PRIVATE_API_CONSUMERS` aligned to the canonical compact form across all four
  stacks' `auth.env.example`.** `dev_media_m8`, `worspace_dev_media_m8`, and
  `hardened_media_m8` dropped the stale spaced placeholder
  (`{"media-service": {"secret": "sha256$salt$hash", "scopes": ["introspection"]}}`)
  for the compact `{"media-service":{"secret":"changethis","scopes":["introspection","event-stream"]}}`
  already used by `dev_local_media_m8` — adding the `event-stream` scope so the
  SSE bridge works. Non-secret placeholders aligned to fa-auth
  (`DB_USER=changethis_auth_user`, `ACCESS_KEY_ID=changethis_hex_kid`).

- **Bundled issuer migrated to the per-consumer `1.0.0` image + live-test harness
  alignment (security-tests-m8 ≥ 0.2.0).**
  - `dev_media_m8` and `hardened_media_m8` now pin `tepochtli/fa-auth-m8:1.0.0`
    (was `0.9.9`); `worspace_dev_media_m8` / `dev_local_media_m8` build the issuer
    from source (already `1.0.0`). Every stack now runs a **per-consumer** issuer
    with no legacy single-secret fallback.
  - `PRIVATE_API_CONSUMERS` is now **active** (uncommented) in all four
    `auth.env.example` files — the `1.0.0` issuer fails closed without it, so the
    `media-service` consumer (`INTERNAL_CLIENT_ID=media-service`, already set)
    must be registered. `test_consumer_auth_config.py` flips from asserting the
    registry is commented to asserting it is active and registers `media-service`.
  - All stack `test.env` / `test.env.example` + `shared_live_tests/env.example`
    gain `LIVE_TEST_PRIVATE_API_CLIENT_ID=media-service` (`X-Internal-Client`;
    enables the harness F06 legacy-detection check) and a documented opt-in
    `LIVE_TEST_HEALTH_DETAIL_CREDENTIAL` (deep `/health` detail via the dedicated
    credential decoupled from `PRIVATE_API_SECRET`). `shared_live_tests` README
    env table aligned.

### Added

- **`dev_local_media_m8` local compose stack.** A source-built dev stack (auth +
  media + worker + MinIO/Redis/Postgres/observability) that runs the per-consumer
  `1.0.0` issuer from source, with `PRIVATE_API_CONSUMERS` active and the
  live-test harness env (`LIVE_TEST_PRIVATE_API_CLIENT_ID=media-service`,
  opt-in `LIVE_TEST_HEALTH_DETAIL_CREDENTIAL`) wired like the other stacks.
- **README per-consumer / health-detail consumer-auth documentation.** The root
  `README.md` documents per-consumer internal auth (`INTERNAL_CLIENT_ID` +
  `PRIVATE_API_CONSUMERS`, bootstrap vs. service-token), the revocation
  failure-mode (`ACCESS_REVOCATION_FAILURE_MODE`), and the dedicated
  `HEALTH_DETAIL_CREDENTIAL` health gate (decoupled from `PRIVATE_API_SECRET`).

- **Production overlay with `_FILE` secret mounts (plan 6.1).** Added
  `docker_compose/hardened_media_m8/docker-compose.production.yml` — a thin
  production overlay applied on top of the base stack via
  `docker compose -f docker-compose.yml -f docker-compose.production.yml up -d`.
  Secrets are sourced from operator-managed `./secrets/<name>.txt` files mounted
  at `/run/secrets/` inside each container; the corresponding `*_FILE` env vars
  (e.g. `DB_PASSWORD_FILE`, `MEDIA_INTERNAL_SERVICE_TOKEN_FILE`,
  `MEDIA_SHARE_SIGNING_SECRET_FILE`, `MEDIA_REDIS_PASSWORD_FILE`,
  `MINIO_ACCESS_KEY_FILE`, `MINIO_SECRET_KEY_FILE`, and auth/event-signing
  secrets) are injected by the overlay so values never appear in `docker inspect`.
  Source-code bind mounts are removed from `media_service` / `media_service_worker`
  (pinned published images are used as-is). Production env example files
  (`auth.env.production.example`, `media.env.production.example`,
  `worker.env.production.example`) carry `ENVIRONMENT=production` +
  `STRICT_PRODUCTION_MODE=true` and omit all plaintext secret fields.
  `traefik/production_dynamic_conf.yml` replaces `localhost` host rules with FQDN
  placeholders and raises the TLS floor to 1.3. `tests/test_compose_secrets_policy.py`
  (47 tests) asserts all five `_FILE` categories from plan 6.1, the Docker
  `secrets:` block, no `changethis` in the overlay YAML, and that production env
  examples omit plaintext secrets. 665 tests, 100% cov, ruff + mypy green.

- **`MINIO_PUBLIC_ENDPOINT` setting** — optional full URL (e.g.
  `http://127.0.0.1:9005` or `https://storage.example.com`) that, when set,
  makes presigned upload and download URLs target the browser-reachable MinIO
  endpoint instead of the internal `MINIO_HOST:MINIO_PORT`. All other ops
  (stat, copy, verify, health) continue to use the internal endpoint. Empty
  string (default) preserves existing behaviour.

- **Per-consumer internal auth (9.1 — fastapi-m8 ≥ 3.1.0).** `INTERNAL_CLIENT_ID`
  is now documented and set in all three compose stacks (`dev_media_m8`,
  `hardened_media_m8`, `worspace_dev_media_m8`). When set to `media-service`,
  `build_internal_auth` (fastapi-m8 3.1.0) switches the revocation/introspection
  private call from the legacy single `X-Internal-Token` to per-consumer
  `X-Internal-Client` + `X-Internal-Token` bootstrap mode. `PRIVATE_API_SECRET`
  then carries this consumer's per-consumer bootstrap secret (matched against its
  entry in the issuer's `PRIVATE_API_CONSUMERS` registry). The optional
  `SERVICE_TOKEN_EXCHANGE_ENABLED` flag (commented out — opt-in only) enables
  short-TTL Bearer service-token exchange. `PRIVATE_API_CONSUMERS` is documented
  in all three `auth.env.example` files to show the issuer-side configuration.
  `tests/test_consumer_auth_config.py` audits the env examples and verifies the
  legacy/bootstrap header selection via `build_internal_auth`. 609 tests, 100% cov.

### Changed

- **Bump `fastapi-m8` floor to `>=3.1.0,<4.0.0`** (from `>=3.0.0,<4.0.0`; the
  `3.0.0` floor was set in the SDK-v2 alignment pass on this branch).
  `fastapi-m8` 3.1.0 adds `build_internal_auth` + per-consumer `INTERNAL_CLIENT_ID`
  / `SERVICE_TOKEN_EXCHANGE_ENABLED` settings on `ConsumerServiceSettings`; it
  consumes `auth-sdk-m8>=2.0.1,<3.0.0`. `constraints.txt` / `constraints-all.txt`
  updated to pin `fastapi-m8==3.1.0` and `auth-sdk-m8==2.1.0`.
- **Prior SDK-v2 alignment (on this branch — `fastapi-m8` 3.0.0 / `auth-sdk-m8` 2.0.1).**
  `fastapi-m8` 3.0.0 consumes `auth-sdk-m8>=2.0.1,<3.0.0`; this carried SDK 2.x
  transitively. (Merged into the 3.1.0 bump above.)
- **Activate `tenant_id` in the upload object-key path.**  `initiate_upload` now
  passes `tenant_id` from the authenticated principal to `build_object_key`, so
  tenanted uploads are stored under `tenants/{tenant_id}/users/{owner}/...` rather
  than the flat `users/{owner}/...` path.  Non-tenanted callers (no `tenant_id`
  claim) are unaffected — they continue to use the flat path.  This completes the
  `TENANT`-visibility activation started in the 0.0.9 security pass and ensures
  `build_variant_key` (which already receives `media_object.tenant_id`) produces
  a consistent key when the worker processes the original object.
- **`/ping` route is single-mount at `{prefix}/ping` (SDK 2.0.0).** `auth-sdk-m8`
  2.0.0 dropped the dual-mount pattern (bare root `/ping` + prefixed `/ping`);
  with a configured prefix the route is registered exactly once at `/media/ping`.
  Tests updated accordingly: `test_ping_route_prefix_independent` is replaced by
  `test_ping_route_not_at_bare_root` (asserts 404), and
  `test_ping_schema_carries_single_operation` now asserts `/media/ping` is in the
  schema and `/ping` is absent.

- **Service version → `0.0.9`** (`media_service.__version__`, from `0.0.8`). The
  `GET {prefix}/meta` contract id stays `media-service-m8@0.0` (the whole pre-1.0
  line shares contract `0.0`); its service-version `range` tracks the bump to
  `>=0.0.9 <0.1.0` (`CONTRACT_RANGE` in `core/config.py`). The hardened compose
  stack pins the matching published image `tepochtli/media-service-m8:0.0.9`
  (alongside `tepochtli/fa-auth-m8:0.9.9` and `tepochtli/media-worker-m8:0.2.0`).
- **`/health` + OpenAPI now report the package version.** `create_app` in
  `main.py` was passing a hard-coded `service_version="1.0.0"`; it now passes
  `settings.SERVICE_VERSION`, so the readiness body and the OpenAPI `info.version`
  agree with `GET {prefix}/meta` (`0.0.9`) instead of reporting a stale `1.0.0`.
- **Bundled `fa-auth-m8` image bumped `0.9.8` → `0.9.9`** in the `dev_media_m8`
  and `hardened_media_m8` compose stacks (`worspace_dev_media_m8` builds
  `fa-auth-m8` from source and is unaffected).
- **`docker_compose` documentation realigned with the stacks.** All compose
  READMEs were rewritten to match the actual services and pins: stale per-stack
  titles fixed (`dev_media_m8` / `worspace_dev_media_m8` were copies of the
  hardened README), the previously-undocumented `clamav` / `media_worker` /
  `media_service_worker` services added, MinIO image tags + the `quay.io/minio/mc`
  registry corrected, and the hardened README no longer advertises the MinIO host
  ports removed in security item 0.2. The top-level `docker_compose/README.md`
  (a leftover `fa-auth-m8` template listing stacks that do not exist here) now
  describes the three real media stacks. The `worspace_dev_media_m8` local
  cross-repo dev stack is now tracked (config only — `*.env`, generated keys, and
  runtime volume data stay git-ignored).
- **Standalone `media_service/.example_env` completed.** Added the two required
  secrets it was missing (`MEDIA_INTERNAL_SERVICE_TOKEN`,
  `MEDIA_SHARE_SIGNING_SECRET`) and corrected `MEDIA_REDIS_USER` from the
  retired `appuser` default to the scoped `media` user, so the non-Docker local
  example boots without the fail-closed settings error.

### Fixed

- **`/ping` schema assertion is FastAPI 0.137+ compatible.** `test_meta.py` read
  `app.routes` to assert the prefixed `/media/ping` copy stays out of the schema;
  FastAPI 0.137 stopped flattening included routers onto `app.routes` (they become
  nested entries with `path=None`), so the walk found nothing. The test now asserts
  the schema contract through the public `app.openapi()["paths"]` document instead.

- **Pin `media-sdk-m8>=0.4.0`** (from `>=0.3.0`) — the streaming SHA-256
  verification (6.x.3) calls the SDK's new chunked `ObjectStorage.stream_object`
  primitive, which first ships in 0.4.0, so the floor is now a hard requirement,
  not just an alignment. The `media-sdk-m8` pin in `constraints.txt` /
  `constraints-all.txt` is moved to `==0.4.0` to keep the lockfiles consistent
  with the floor; both should be regenerated via `pip-compile` against the
  published 0.4.0 release as part of the final remediation PR.

### Security

- **P0.3 Variant preset/job fan-out bounded by cost (service-side).** An
  authenticated caller could multiply CPU, memory, queue time, and storage writes
  with oversized presets or large/duplicate variant jobs — the request path had no
  cost ceilings. media-service is now the request-policy owner with fixed,
  single-validated-path bounds: per preset, each fixed dimension/`fixed_size` ≤
  **8192 px**, `fixed_width × fixed_height` ≤ **32 MP**, `max_byte_size` ≤
  **25 MiB**, and ≤ **5** distinct formats (`PresetSpec` enforces these on every
  construction path — user create/update *and* loading a stored row or a built-in
  default). Per `:generate` request, ≤ **16** preset names (raw, then
  order-preserving de-duplication before resolution), the expansion may not exceed
  **32** outputs, and the summed per-output pixel-area cost (unspecified dimensions
  charged at the per-side max) may not exceed **256 MP** — any overrun is a
  deterministic **422** before a `VariantJob` is created or enqueued. Ceilings are
  fixed code constants (not per-deployment tunables), so no user-facing policy is
  duplicated into clients; `media-worker-m8` keeps its own independent runtime
  ceilings as defense in depth. New `tests/test_variant_cost_bounds.py` covers the
  per-preset, per-request, and per-job bounds plus the `_geometry_cost` upper-bound
  helper; `tests/test_variants_generate.py` adds end-to-end dedupe and
  too-many-presets cases. README variant + preset sections updated. 745 tests,
  100% cov, ruff + mypy + bandit green.

- **P0.2 Upload quota enforced against actual stored size.** Upload quota could
  be bypassed by under-declaring `expected_size_bytes`: initiate checked the
  *declared* size and completion never re-checked the actual object against the
  quota. Now `UploadInitiateRequest` requires `expected_size_bytes >= 1` and
  within the category maximum (**422** otherwise), and the presigned POST policy
  is signed for the **declared** size, not the category maximum, so a small
  declaration cannot smuggle a large object through the signed form. Completion
  rejects when the actual `stat.size` exceeds the declared/category ceiling, and
  a new `quotas.reserve_storage_for_object` takes a **row lock** (`FOR UPDATE`)
  on the owner's `storage_usage` row to enforce the byte/object quota against the
  *actual* stored size in the same transaction that promotes the object —
  closing the under-declare bypass and serialising concurrent completions so they
  cannot both overrun the ceiling. Over-quota completions are rejected (**422**,
  staged bytes removed, `media_uploads_quota_rejected_total` incremented) and
  never credited. `tests/test_uploads.py` / `tests/test_quotas.py` cover zero /
  negative / over-category declarations, under-declared completion, actual-size
  over-quota at completion, tenant scoping, and a serialised concurrent-completion
  no-overrun case. README storage-quota section updated. 725 tests, 100% cov,
  ruff + mypy + bandit green.

- **P0.1 Variant generation scan-readiness gate.** `:generate`
  (`VariantsController.generate`) now requires the source object to have cleared
  antivirus scanning **and** reached its ready lifecycle state
  (`scan_status == CLEAN` and `status == READY`) before a `VariantJob` is created
  or enqueued — previously it accepted any `UPLOADED` object regardless of scan
  outcome, so unscanned/quarantined/infected bytes could be handed to the image
  worker for decoding. All pre-ready, pending, failed, quarantined, infected, or
  mismatched states now return a uniform **409** (matching the download/share scan
  gates) before any ARQ enqueue; soft-deleted sources remain **404**.
  `tests/test_variants_generate.py` is reworked to assert the `READY/CLEAN` happy
  path enqueues exactly one job and that every rejected state fails with no job
  row and no enqueue. README variant section updated.

- **9.3 Decouple the deep-`/health` detail gate from `PRIVATE_API_SECRET`.** The
  `/{prefix}/health/` detail body is now gated by a dedicated, separately-rotatable
  `HEALTH_DETAIL_CREDENTIAL` (+`_FILE`) instead of reusing the private-API secret —
  **fail-closed** when unset (shallow status only, no detail body). A startup
  assertion makes reuse of `PRIVATE_API_SECRET` as either `HEALTH_DETAIL_CREDENTIAL`
  or `METRICS_SCRAPE_CREDENTIAL` a fatal `ConfigurationError`. `HEALTH_DETAIL_CREDENTIAL`
  is documented (commented-out, fail-closed by default) in all three stack
  `media.env.example` files and in `media.env.production.example` (with its `_FILE`
  sourcing note). `tests/test_health_guard.py` gains 5 tests: fail-closed when unset;
  `PRIVATE_API_SECRET` no longer opens detail; both reuse variants fatal; distinct
  credentials accepted. Mirrors the fastapi-m8 / fa-auth-m8 decoupling so no
  operational surface reuses the private-API secret. 699 tests, 100% cov, ruff +
  mypy + bandit green.

- **9.2 Compose `SECURITY.md` — inter-service trust model + mTLS guidance.** Added
  `docker_compose/SECURITY.md`: an inter-service trust-model table
  (`media_service` → auth private API, `media_worker` → `media_service` internal
  callback), a network-segmentation diagram, and single-host vs. multi-host mTLS
  guidance cross-referencing the canonical auth-sdk-m8 `SECURITY.md` section. The
  app-layer per-consumer credential check is stated as the **primary** control,
  mTLS as defense-in-depth. `docker_compose/README.md` and the root README link to
  it. 694 tests, 100% cov, ruff + mypy + bandit green.

- **5.5 Consumer-side revocation-503 degradation matrix.**
  `ACCESS_REVOCATION_FAILURE_MODE` is documented in all three `media.env.example`
  files (`fail_closed` commented-out in the dev stacks; explicit `fail_closed` in
  `hardened_media_m8`). When introspection is unavailable, `fail_closed` returns
  **503** end-to-end through `get_current_user`; `fail_open` accepts the token and
  logs the conscious opt-out (`security.revocation_fail_open`). New
  `tests/test_revocation_degradation.py` (9 tests) covers the matrix, verifies
  `fail_closed` is the default, and audits all three env examples for the setting.
  auth-sdk-m8 2.0.1 / fastapi-m8 3.0.0 minimum. 618 tests, 100% cov, ruff + mypy +
  bandit green.

- **5.4 `API_BIND_IP` static compose-policy tests.** New
  `tests/test_compose_api_bind_ip.py` (29 tests): all three dev stacks assert
  `${API_BIND_IP:-127.0.0.1}:9000` (never `0.0.0.0:9000`); the production overlay
  is verified to drop `:9000` entirely (`traefik ports: !override` → `:80`/`:443`
  only); 18 env examples are scanned for `API_BIND_IP=0.0.0.0`; the merge-tag
  (`!reset`/`!override`) loader is exercised. Mirrors the fa-auth-m8 static suite.
  694 tests, 100% cov, ruff + mypy + bandit green.

- **6.x.1 Per-service scoped Redis ACLs.** Both compose stacks (`dev_media_m8`,
  `hardened_media_m8`) replaced the open `appuser ~* +@all` ACL on **both** Redis
  services with scoped per-service users. `redis_cache` (the bundled auth
  service's Redis) now creates a scoped `auth` user restricted to the auth key
  prefixes (`oauth_session:`/`auth_code:`/`login:`/`refresh:`/`exchange:`/`rt:`/
  `jwt:blacklist:`/`rate:`/`api_key:`), mirroring fa-auth-m8. `media_redis_cache`
  (the media-owned Redis) creates a scoped `media` user restricted to the
  `media:*` namespace plus the `arq:*` queue keys. Both grant only the command
  categories the apps use (`+@read +@write +@transaction +@connection +eval
  -@dangerous +client|setinfo`); the `media` user additionally re-grants `+info`
  **after** `-@dangerous` (ACL rules apply left-to-right) because ARQ issues
  `INFO server` on startup to read the Redis version — without it the worker dies
  with `NoPermissionError running 'info'`. The `default` user is locked to
  `resetkeys -@all +@connection -@dangerous` (healthcheck `PING` only). Env
  examples wire `REDIS_USER=auth` / `MEDIA_REDIS_USER=media` (auth.env, media.env,
  worker.env), and the `MEDIA_REDIS_USER` settings default moved `appuser`→`media`.
  Locked by `tests/test_compose_redis_acl_policy.py` (no open ACL, scoped key
  patterns, category allow/deny, default-user lockdown, env wiring, + source-linked
  guards re-deriving the media namespace default and ARQ usage). 100% coverage,
  ruff + mypy + bandit green.

- **4.3 Dependency constraint files for reproducible builds.** `constraints.txt`
  and `constraints-all.txt` generated via `pip-compile` (pip-tools) from
  `requirements_base.txt` and `requirements_dev.txt` respectively, pinning every
  transitive dependency to a specific version. CI already runs `pip-audit`,
  `bandit`, and Trivy fs+image scans; the constraint files add a reproducible
  build surface so deployable images can be assembled from a fully pinned
  dependency set. Locked by `tests/test_dependency_constraints.py` (6 tests):
  both files exist, carry the pip-compile autogeneration header, and pin every
  direct dependency (excluding pip-compile "unsafe" packages `pip`/`setuptools`
  which are intentionally omitted). 523 tests, 100% coverage, ruff + mypy +
  bandit green.

- **4.1 Pin all bare/unversioned image references.** Both `dev_media_m8` and
  `hardened_media_m8` compose stacks previously referenced three images without
  any version tag: `alpine` (cert-init), `quay.io/minio/minio`, and `minio/mc`
  (untagged = pulls whatever `latest` is at pull time, non-reproducible and
  unauditable). All three are now pinned to explicit version tags:
  `alpine:3.21.3`, `quay.io/minio/minio:RELEASE.2025-09-07T16-13-09Z.hotfix.7aa24e772`,
  `quay.io/minio/mc:RELEASE.2025-08-13T08-35-41Z` (switched from Docker Hub
  `minio/mc` to `quay.io/minio/mc` for registry consistency with the server
  image). Static policy tests in `tests/test_compose_image_pins.py` (13 tests)
  assert both stacks: no bare image names, no `:latest` tag, and the three
  previously-bare images resolve to the expected pinned prefixes.

- **6.x.5 Outbound webhook SSRF controls.** Webhook subscriber URLs are
  operator-supplied, so the transactional-outbox delivery path could otherwise be
  steered at the cloud-metadata endpoint, a loopback admin port, or an internal
  service. A new guard (`core/ssrf.py`) validates a target by **resolving its host
  at send time and inspecting every resolved IP** — DNS rebinding included — and is
  applied at two points: a static pass at subscription create time (scheme, the
  production HTTPS rule, and literal-IP targets; a loopback/metadata literal is now
  rejected with `400`) and the authoritative pass before every delivery POST
  (`OutboxDeliveryController` threads a `url_guard`; a blocked target is never
  requested and settles via the existing retry/backoff path). Honouring the
  home-lab rule, the posture degrades gracefully: loopback, link-local, the
  `169.254.169.254` cloud-metadata address, multicast and reserved ranges are
  **always** blocked, while private (RFC1918/ULA/CGNAT) targets and plain `http://`
  are allowed in local/dev but **rejected under production/strict** — so a
  Docker-network subscriber still works in dev without weakening production. A
  trusted in-cluster subscriber can be exempted by exact hostname via the new
  `MEDIA_WEBHOOK_ALLOWED_INTERNAL_HOSTS` setting (documented in the dev + hardened
  `media.env.example`). New `tests/test_ssrf.py` plus create-time and send-time
  cases in `test_subscriptions.py` / `test_outbox.py`. Full suite 510 tests, 100%
  coverage, ruff + mypy + bandit green.

- **6.x.4 Atomic share `max_uses` consumption.** Resolving a share link no
  longer reads `uses`, checks it against `max_uses`, and writes back in separate
  steps — a window in which two concurrent resolves of a `max_uses`-bounded link
  could both pass the check and both increment, overshooting the limit. A use is
  now consumed by a single conditional `UPDATE ... SET uses = uses + 1 WHERE
  id = ? AND NOT revoked AND expires_at > now AND (max_uses IS NULL OR uses <
  max_uses)` (`SharesController._consume_use`). The database evaluates the
  predicate and the increment as one statement, so concurrent resolves serialise
  there: exactly one caller wins the last use and any loser — having passed the
  read-time check — gets a uniform `403`. The read-time check in
  `_load_active_share` is retained purely to return a precise reason for an
  already-dead link. New tests cover the single-winner guarantee, unlimited
  links, and revoked/expired rejection at the DB layer. Full suite 468 tests,
  100% coverage, ruff + mypy + bandit green.

- **Proxy-routable media liveness probe.** Bumped the `fastapi-m8` floor to
  `>=2.1.0`, which guarantees `auth-sdk-m8 >= 1.5.0` and the shared
  dual-mounted ping route. Media-service now serves both root `GET /ping` for
  direct container probes and `GET /media/ping` for Traefik routes that only
  forward `PathPrefix(/media)`. The prefixed copy is hidden from OpenAPI, so the
  schema still carries a single `ping` operation.

- **6.x.3 Streaming SHA-256 upload verification.** The optional integrity check
  on `complete` no longer downloads the whole object into memory
  (`get_object` → `verify_sha256(content, expected)`). It now streams the object
  from storage in bounded chunks via the new SDK primitive
  `ObjectStorage.stream_object(...)` and hashes incrementally
  (`verify_sha256_stream`), so a large (size-capped) upload is never buffered
  whole. Hard max-size enforcement still runs **before** hashing (step 1), so
  only size-validated objects are read. A process-wide
  `sha256_verification_guard()` (bounded semaphore) caps how many verifications
  run at once, preventing a burst of completions from fanning out into
  unbounded concurrent full-object reads. Two new settings (both defaulted,
  backward-compatible): `MEDIA_SHA256_VERIFY_CHUNK_SIZE` (default 1 MiB) and
  `MEDIA_SHA256_VERIFY_MAX_CONCURRENCY` (default 4); documented in both
  `dev_media_m8` / `hardened_media_m8` `media.env.example`. New tests cover
  streamed valid/invalid/empty hashes, a `tracemalloc`-asserted no-full-buffer
  guarantee, and the concurrency cap. Full suite 461 tests, 100% coverage,
  ruff + mypy + bandit green.

- **6.x.2 Rate-limiter Redis-error failure mode** (`MEDIA_RATE_LIMIT_FAILURE_MODE`).
  Adds an explicit, observable policy for what the rate limiter does when its
  Redis backend is unreachable.
  - `fail_open` (default, backward-compatible): traffic passes through; a Redis
    outage never blocks media uploads, but limits are temporarily unenforced.
  - `fail_closed`: returns HTTP 503 on Redis error; prevents unenforced upload
    bursts during outages. **Recommended for production.**
  Both modes emit a `{api_prefix}_media_rate_limit_redis_errors_total{mode=…}`
  Prometheus counter on every Redis error so outages and policy decisions are
  observable. `hardened_media_m8/media.env.example` sets `fail_closed`;
  `dev_media_m8/media.env.example` documents the option (commented out,
  defaults to `fail_open`).
  7 new tests (both modes, metric emission, settings-read-at-call-time, no-metric
  on success); full suite 457 tests, 100% coverage, ruff + mypy + bandit green.

- **0.4 Advisory deployment preflight wired into init** (P0 consolidation).
  `docker_compose/shared/scripts/init-common.sh` now shells out to the
  `security-tests-m8 preflight` Python scanner after copying env files. The
  invocation is **advisory only** — a non-zero exit is captured, reported, and
  ignored; `compose up` is never blocked. When `security-tests-m8` is not
  installed a clear install note is printed instead. The scanner (updated in
  `security-tests-m8`) now covers two new P0 generic gates that apply to this
  stack: Docker socket mounts and `0.0.0.0` public-bind for any service in
  hardened/production stacks. MinIO-specific compose-policy tests (stronger
  "no `ports:` at all" assertion) are already owned by this repo
  (`tests/test_compose_minio_policy.py`) from item 0.2.

- **0.2 MinIO host-port exposure removed** (P0 stop-the-bleed).
  `hardened_media_m8`: MinIO `ports:` block removed entirely — the API
  (`:9000`) and console (`:9001`) are reachable only on the Docker network
  (`minio:9000`), never from the host or LAN.
  `dev_media_m8`: ports bound to loopback (`127.0.0.1:9005:9000`,
  `127.0.0.1:9006:9001`) for local tooling; no LAN exposure.
  Static compose-policy tests added (`tests/test_compose_minio_policy.py`,
  5 tests) asserting the above for both stacks.

---

## [0.0.8] — 2026-06-16 · Service `/meta` + `/ping` routes (contract discoverability)

Closes item 6 of `dev-stack-runtime-errors.md`: the service exposed no
service/contract version metadata for clients to assert compatibility.

> **Requires `fastapi-m8 >= 2.0.0`** (which auto-mounts the routes from
> `ConsumerServiceSettings`, in turn requiring `auth-sdk-m8 >= 1.4.0`).

### Added

- **`GET /media/meta`** — static, cacheable service identity
  (`service`/`version`/`api_version`/`contract`) read by clients pre-auth;
  satisfies `@fa-m8/astro-media-m8`'s `assertMediaServiceM8Compatibility`.
  Contract `media-service-m8@0.0` (pre-1.0, tracks the package major.minor),
  service-version range `>=0.0.8 <0.1.0` (0.0.8 is the first release exposing
  the route).
- **`GET /ping`** — prefix-independent, dependency-free liveness (`{"status": "ok"}`),
  kept separate from the dependency-aware `/media/health/` readiness probe.

### Changed

- `fastapi-m8` dependency bumped to `>=2.0.0,<3.0.0`; the now-required
  `SERVICE_VERSION` / `CONTRACT_VERSION` / `CONTRACT_RANGE` (+ `CONTRACT_NAME`)
  settings are declared in `.env`.

---

## [0.0.7] — 2026-06-15 · Phase 16 · events / webhooks (transactional outbox)

Reliable, at-least-once event delivery to subscriber URLs. Each state change
writes an outbox row **in the same DB transaction** as the change, so no committed
state change is ever silently un-notified; the service-owned maintenance worker
drains and POSTs them, HMAC-signed, with retry/backoff and a poison-message cap.

### Added

- **`db_models/outbox.py`** — `OutboxEvent` (`event_type`, `object_id`, JSON
  `payload`, `status` `PENDING|DELIVERED|FAILED`, `attempts`, `next_attempt_at`,
  `created_at`, `delivered_at`) and `Subscription` (`url`, per-row signing
  `secret`, `event_types` filter, `active`).
- **`core/outbox.py`** — `record_event(session, ...)` stages an outbox row on the
  caller's session **without committing**, so it flushes atomically with the
  state change (and rolls back with it). Named `outbox` (not `events`) to avoid
  colliding with `core/events.py`, the unrelated inbound auth event-stream.
- **Transactional emit at every state change** — `object.ready` /
  `scan.failed` (`ObjectsController.apply_scan_result`), `object.deleted`
  (`delete_object`, guarded by the existing idempotency check), and
  `variant.ready` (`VariantsController.register_variant`).
- **`controllers/outbox.py`** — sync `OutboxDeliveryController.deliver_pending`:
  claims due `PENDING` rows (batch-bounded), POSTs each as a signed
  `OutboxEventPayload` to every active matching subscription (empty `event_types`
  = all), settles `DELIVERED` else increments `attempts` with exponential backoff
  (`base * 2**(attempts-1)`) until `OUTBOX_MAX_ATTEMPTS` marks it terminally
  `FAILED`. The `X-Signature` header is `sha256=<HMAC-SHA256(body, secret)>`.
- **`deliver_outbox` cron** added to `maintenance_worker.WorkerSettings`
  (functions + cron). DB-heavy, so by the topology rule it lands in the
  service-owned worker — **no new image, container, port, or credential surface**;
  `media-worker-m8` stays DB-free. Runs once per minute (latency-sensitive).
- **Subscription admin routes** (superuser): `POST /v1/admin/subscriptions`
  (201; rejects non-HTTP(S) URLs and short secrets at validation),
  `GET /v1/admin/subscriptions` (list), `DELETE /v1/admin/subscriptions/{id}`
  (204; 404 unknown). Responses **never** include the signing secret.
- **`schemas/admin.py`** — `SubscriptionCreateRequest` (URL-scheme validator),
  `SubscriptionPublic`, `SubscriptionListResponse`.
- **Settings** (non-secret literals): `OUTBOX_DELIVERY_CRON_SECOND`,
  `OUTBOX_BATCH_LIMIT`, `OUTBOX_MAX_ATTEMPTS`, `OUTBOX_BACKOFF_BASE_SECONDS`,
  `OUTBOX_DELIVERY_TIMEOUT_SECONDS`; documented in `.example_env`.
- **`tests/test_outbox.py`**, **`tests/test_subscriptions.py`**, and an extended
  `tests/test_maintenance_worker.py` — transactional writes (incl. rollback drops
  the event), delivery happy-path with **signature verified by a fake subscriber**
  (`httpx.MockTransport`), retry/backoff, connection-error retry, max-attempts
  terminal, subscriber matching (filter / wildcard / inactive / multi-subscriber),
  due/limit claiming, and the admin 201/403/404/422 paths. **100% line + branch**.

### Changed

- Pins **`media-sdk-m8>=0.3.0`** for the new `OutboxEventPayload` webhook contract
  and adds **`httpx>=0.27.0`** (the delivery worker's outbound HTTP client).

### Notes

- The `m8_app` Alembic migration for the new `app_outbox_event` /
  `app_subscription` tables is **generated and applied automatically on
  `compose up`** (the hardened stack autoruns migrations); it is not hand-authored
  here.
- Delivery is at-least-once; subscribers dedupe on the event id and verify the
  `X-Signature` header.

## [0.0.6] — 2026-06-15 · Phase 15b · share links

Adds time-boxed, signed, shareable download links for a media object. The owner
mints and revokes them; anyone holding the token resolves it to a presigned
download — subject to the same antivirus scan-gating and after the visibility
rules from Phase 15a.

### Added

- **`db_models/share_tokens.py`** — `ShareToken` table (multi-tenant scope
  mirroring `StorageUsage`): `expires_at`, optional `max_uses` + `uses`
  counter, `revoked` flag, `created_at`. The `media_object_id` foreign key is
  **`ON DELETE CASCADE`** so Phase 14's hard-purge (a real `DELETE` on the
  parent object) drops dependent tokens instead of stranding them.
- **`schemas/shares.py`** — `ShareTokenCreate` (`expires_in?`, `max_uses?`),
  `ShareTokenPublic` (embeds the signed token), and `ShareTokenListResponse`.
  The caller chooses `expires_in`; the default and the upper bound are
  operator-configurable (`MEDIA_SHARE_DEFAULT_EXPIRES_SECONDS` /
  `MEDIA_SHARE_MAX_EXPIRES_SECONDS`), and a request above the cap is rejected
  (**422**).
- **`controllers/shares.py`** — `SharesController` with sync `@staticmethod`s:
  - `create` / `list_for_object` / `revoke` — owner-only (reuse `_load_object`
    ownership; superusers may also revoke).
  - `resolve` — verifies the HMAC signature, rejects expired / revoked /
    exhausted links (**403**), refuses objects that have not cleared antivirus
    scanning (**409**), records one use, and returns a short-lived presigned
    GET.
  - Tokens are HMAC-SHA256 authenticators over the row id, signed with a
    **dedicated, media-owned `MEDIA_SHARE_SIGNING_SECRET`** — kept independent of
    any auth-sdk token secret (e.g. `ACCESS_SECRET_KEY`) so the auth layer's key
    lifecycle/contract can never break share-link verification. Required setting
    (fails validation at startup if unset); rotation invalidates open links.
- **`app/routes/shares.py`** — `POST /v1/objects/{id}/shares` (201),
  `GET /v1/objects/{id}/shares`, `DELETE /v1/shares/{token_id}` (204), and the
  **public** `GET /v1/shares/{token}`; router registered in `app/main.py`.
- **`tests/test_shares.py`** — create / list / revoke, expiry, `max_uses`
  exhaustion, revoked + bad-signature rejection, scan-gating, and cascade-delete
  on hard-purge. 100% line + branch coverage.

### Notes

- New settings in `docker_compose/hardened_media_m8/media.env.example`: required
  `MEDIA_SHARE_SIGNING_SECRET` (literal `changethis`, complexity in the comment)
  plus the operator-tunable `MEDIA_SHARE_DEFAULT_EXPIRES_SECONDS` /
  `MEDIA_SHARE_MAX_EXPIRES_SECONDS`.
- The `m8_app` Alembic migration for the `share_token` table is **generated and
  applied automatically on `compose up`** (the hardened stack autoruns
  migrations); it is not hand-authored here.

## [0.0.5] — 2026-06-15 · Phase 14 · lifecycle, retention & orphan reconciliation

Introduces a **service-owned arq maintenance worker** — a second run-mode of the
*same* media-service image (no new build / Docker Hub publish), launched with a
command override. It owns the DB-coupled housekeeping jobs that must run on a
schedule with direct DB + storage access; `media-worker-m8` stays DB-free.

### Added

- **`controllers/maintenance.py`** — sync controller with three operations:
  - `hard_purge_expired` — the **true hard-delete** the API never performed
    (it only soft-deletes). Removes bytes (from the bucket *as stored*) **and**
    the row for DELETED objects past `MEDIA_RETENTION_PURGE_DAYS`, batch-bounded,
    with an execution-time invariant re-check guarding against a restore racing
    the delete. Does **not** re-debit quota (already debited at soft-delete).
  - `expire_stale_uploads` — thin pass-through to
    `AdminController.purge_stale_uploads` (single code path) for scheduled runs.
  - `reconcile_orphans` — both directions: DB-rows-without-bytes (report-only)
    and storage-keys-without-rows (opt-in repair). Excludes rows within a grace
    window and keys of in-flight (`INITIATED`) uploads.
- **`maintenance_worker.py`** — the only async surface: arq `WorkerSettings`
  reusing `core/arq.get_arq_redis_settings()`, with daily hard-purge / reconcile
  and hourly stale-expiry crons, each calling straight into the sync controller.
- **Admin routes** (superuser): `GET /v1/admin/maintenance/orphans` (report),
  `POST …/orphans/repair?confirm=true` (dry-run unless confirmed; only deletes
  storage-orphans), `POST …/maintenance/purge-expired` (operator parity). No new
  internal-HTTP / service-token surface — the worker runs in-process.
- **`schemas/maintenance.py`** — `HardPurgeResponse`, `OrphanRecord`,
  `OrphanReport`.
- **Settings** (not secrets — literal defaults): `MEDIA_RETENTION_PURGE_DAYS`,
  `MEDIA_PURGE_BATCH_LIMIT`, `MEDIA_RECONCILE_GRACE_MINUTES`,
  `MEDIA_RECONCILE_BATCH_LIMIT`, `MEDIA_PURGE_CRON_HOUR`, `MEDIA_STALE_CRON_MINUTE`.
- **Compose** — `media_service_worker` service: same image, command override to
  `arq media_service.maintenance_worker.WorkerSettings`, `deploy.replicas: 1`
  (single scheduler — prevents arq cron double-fire), hardened opts
  (`no-new-privileges`, `cap_drop: ALL`, `read_only`), runs **no** migrations.
- Pins **`media-sdk-m8>=0.2.0`** for the new `ObjectStorage.list_object_keys`
  primitive the orphan reconciler needs.

### Changed

- Bumped `arq>=0.28.0` (from `>=0.26.0`) — adds Python 3.14 support (the service
  Dockerfile base image) and pulls the cron-freeze (0.26.3) and task-retry
  race-condition (0.26.2) fixes, which directly harden the new
  `maintenance_worker` cron jobs and the producer pool; no API changes. Pinned
  `redis` to `>=5.3.1,<6.0.0`, making arq's hard `redis<6` constraint
  explicit/fail-closed.

### Notes

- **Audit** is structured-log-only this phase (no new model/migration); the
  immutable `audit_log` table is deferred to Phase 17.
- Destructive datetime comparisons run in SQL with an **aware** cutoff so they
  behave identically under SQLite (naive read-back) and Postgres (aware).

---

## [0.0.4] — 2026-06-14 · Phase 12 · worker backbone · antivirus · image variants · dynamic presets

Media-service becomes the **producer** for asynchronous background work handled
by `media-worker-m8`, consuming the shared `media-sdk-m8` for object storage and
the producer↔consumer job contracts.

### Added

- **SDK consumption** — `media-sdk-m8>=0.1.0` and `arq>=0.26.0` added to
  `requirements_base.txt`. `storage/client.py` is now a thin shim that builds an
  `ObjectStorageConfig` from `settings` and re-exports the SDK's `ObjectStorage`
  / `get_minio_client`; `app/deps.get_storage()` injects an SDK `ObjectStorage`
  from that config.
- **`core/arq.py`** — ARQ pool dependency (`get_arq_pool`, overridable in tests;
  real `create_pool` is live-only) plus `enqueue_scan` / `enqueue_variants`
  helpers built from `MEDIA_REDIS_*`.
- **Internal service auth** — `core/deps.require_service_token` compares
  `Authorization: Bearer <token>` to the new `MEDIA_INTERNAL_SERVICE_TOKEN`
  setting via `secrets.compare_digest` (**403** otherwise). New
  `app/routes/internal.py` router (all routes service-token guarded).
- **Antivirus flow** — `complete_upload` enqueues a `scan_object` job (object is
  `PENDING`); `POST /v1/internal/objects/{id}/scan-result` applies the verdict
  (CLEAN → `READY`/downloadable, else `QUARANTINED`; idempotent).
- **Download gating** — `…/download-url` now returns **409** until
  `scan_status == CLEAN`.
- **Image variants (producer)** — `core/media_types.py`
  (`is_processable_image` / `content_type_for_format`),
  `storage/keys.build_variant_key`, `db_models/variant_jobs.py` (`VariantJob`),
  `schemas/variants.py`, `controllers/variants.py`, and `app/routes/variants.py`:
  `POST /v1/objects/{id}/variants:generate` (202 + job, enqueues
  `generate_variants`), `GET …/variants`, `GET …/variants/jobs/{jid}`,
  `DELETE …/variants/{vid}`, plus internal register/job-status endpoints.
- **Dynamic presets** — `db_models/image_presets.py` (`ImagePreset`),
  `schemas/presets.py` (imgtools-free local mirror), `core/presets.py`
  (`BUILTIN_PRESETS` thumb/small/medium/large + `resolve_presets` that merges
  built-ins with user rows, user shadows same-named built-in, expands per format
  into `VariantSpec`s), `controllers/presets.py`, and `app/routes/presets.py`
  (`GET/POST /v1/presets`, `PATCH/DELETE /v1/presets/{id}`).
- **Tests** — `test_arq`, `test_internal_scan`, `test_scan_gating`,
  `test_media_types`, `test_variant_presets`, `test_variants_generate`,
  `test_variants_query`, `test_variants_internal`, `test_presets`, extended
  `test_storage_keys` / `test_core_deps`; `conftest` gains a `fake_arq_pool`
  override and a `service_client`. **100% line+branch coverage** maintained.

### Changed

- **`storage/client.py`** reduced to the SDK shim (the `ObjectStorage` wrapper
  now lives in and is tested by `media-sdk-m8`); `test_storage_client.py`
  rewritten to cover the shim only.
- **Config / env** — new `MEDIA_INTERNAL_SERVICE_TOKEN`, consumed by the
  `media_service` container via its `media.env` env_file (added to
  `media.env.example` as literal `changethis`, with entropy guidance in
  comments). It is a service-level secret, not a compose-interpolated one, so it
  is not added to the root `.env.example`.

> New tables `app_variant_job` and `app_image_preset` are created by an Alembic
> migration generated against the live database and applied automatically on
> compose up.

---

## [0.0.3] — 2026-06-13 · Phase 15a + 13 · access control (visibility & tenant enforcement) + storage quotas & accounting

> **`A32` note (2026-08-15):** this heading previously appeared twice under
> `[0.0.3]` (Phase 15a and Phase 13 as separate entries). Only one `v0.0.3` tag
> was ever cut — both phases shipped in the same release — so the two entries
> are merged here rather than left as duplicate headings.

### Added

- **`require_visibility_access(obj, current_user)`** in
  `controllers/objects.py` — authorizes read/download by the object's
  `visibility`: owner and superusers always pass; `PUBLIC` is readable by any
  authenticated user; `TENANT` only by callers in the same (non-null) tenant;
  `PRIVATE`/`SENSITIVE` by nobody else (**403** otherwise). A null caller tenant
  never matches a `TENANT` object.
- **Tenant stamping at `initiate_upload`** — the upload session (and the object
  it promotes to) is now tagged with the caller's `tenant_id` taken from the
  authenticated principal's signed claim (never the request body). Quota checks
  are scoped to the same `(owner, tenant)`. This activates `TENANT` visibility
  and per-tenant quota end to end; untenanted callers yield `None` and behave
  exactly as before.
- **`tests/test_access_control.py`** — full visibility matrix over the helper,
  the `GET`/`download-url` routes, and list scoping (incl. tenant isolation);
  plus a tenant-stamping upload test.
- **`db_models/storage_usage.py`** — `StorageUsage` table tracking
  `total_bytes` / `object_count` and optional `quota_bytes` / `quota_objects`
  overrides per `(owner_user_id, tenant_id)` scope, unique on the scope pair.
  (Alembic migration autogenerated at deploy.)
- **`core/quotas.py`** — single accounting helper used by every path that adds
  or removes stored bytes: `check_quota` (read-only enforcement),
  `record_object_added` / `record_object_removed` (uncommitted mutation in the
  caller's transaction), and `effective_quota_*` resolution (per-scope override
  else settings default). Removal totals clamp at zero so usage converges if
  accounting and storage ever drift.
- **Quota enforcement at `initiate_upload`** — refuses before issuing a
  presigned URL when the declared `expected_size_bytes` would exceed the byte
  quota (**413**) or the object-count quota (**409**).
- **Admin quota endpoints** — `GET`/`PUT /v1/admin/quotas/{owner_user_id}`
  (optional `?tenant_id=`) to read usage/effective quotas and set per-scope
  overrides; `GET /v1/admin/storage/stats` now also returns a per-owner `usage`
  list.
- **Metric** `media_uploads_quota_rejected_total{reason}` (`bytes` | `objects`).
- **Settings** `MEDIA_DEFAULT_QUOTA_BYTES` / `MEDIA_DEFAULT_QUOTA_OBJECTS`
  (both default unset = unlimited), documented in every `*.env.example`.

### Changed

- **`GET /v1/objects/{id}` and `…/download-url`** now enforce `visibility`
  instead of bare ownership: previously every non-owner was refused, so `PUBLIC`
  and same-tenant `TENANT` objects were unreachable by users entitled to them.
- **`GET /v1/objects` (listing)** — a non-superuser now sees their own objects
  **plus** anything `PUBLIC` and same-tenant `TENANT` objects, mirroring
  `require_visibility_access` so the list never surfaces a row the caller could
  not also fetch by id. `PRIVATE`/`SENSITIVE` objects of other owners stay
  hidden. Owner-scoping and superuser scoping are unchanged.
- **Requirements** — `fastapi-m8` floor bumped `>=1.5.0` → `>=1.6.0`, which
  pins `auth-sdk-m8>=1.3.0` (the release that carries the `tenant_id` claim on
  `UserModel`). No new direct dependency.
- **`complete_upload`** credits, and **`delete_object`** debits, the owner's
  `StorageUsage` totals in the same transaction as the state change, so usage
  never diverges from the object set.

> No schema change (`MediaObject.tenant_id` already existed). Tenant matching is
> now live wherever the auth layer issues a `tenant_id` claim; objects created
> by untenanted callers stay `tenant_id IS NULL` and `TENANT` behaves as
> owner/superuser-only for them.

---

## [0.0.2] — 2026-06-12 · SD + Phase 11 · auth event-stream consumer + platform alignment + upload validation & integrity hardening

> **`A32` note (2026-08-15):** this heading previously appeared twice under
> `[0.0.2]` (the "SD" auth event-stream entry and the Phase 11 upload-validation
> entry, separately). Only one `v0.0.2` tag was ever cut, so the two are merged
> here rather than left as duplicate headings.
>
> Tracks **`fastapi-m8 1.5.0`** / **`auth-sdk-m8 1.2.1`** / **`fa-auth-m8`** latest.

### Added

- **`core/events.py`** — wires fa-auth's private SSE bridge into the app lifespan
  via `build_event_stream_client` (`fastapi-m8 >= 1.5.0`). `handle_auth_event`
  dispatches on the signed `payload["event_type"]` (`session.revoked` →
  `evict_jti` / `evict_user`; `user.deleted` → `evict_user`); `handle_auth_gap`
  flushes the validation cache on an unresumable gap. Best-effort cache
  accelerator only — the JTI blacklist behind `INTROSPECTION_URL` stays
  authoritative and stream loss is non-fatal. The client starts only when
  `INTROSPECTION_URL` is configured. New tunables `EVENT_STREAM_CONNECT_TIMEOUT`
  / `EVENT_STREAM_READ_TIMEOUT` (inherited from `ConsumerServiceSettings`).
- **`core/validation.py`** — pure content-validation helpers:
  - `sniff_mime(head)` — magic-byte MIME detection via `filetype`.
  - `mime_consistent(declared, sniffed)` — tolerant same-major check for
    `image/*`, `video/*`, `audio/*`; rejects cross-major spoofs.
  - `verify_sha256(data, expected)` — constant-time-comparable hex digest check.
  - `max_size_for_category(category)` — returns the category-specific limit from
    `MEDIA_MAX_UPLOAD_SIZE_BYTES_PER_CATEGORY` or the global default.
- **`storage/client.py`** — two new `ObjectStorage` methods:
  - `get_object_head(*, bucket, object_key, length=512)` — reads a partial object
    for magic-byte sniffing.
  - `get_object(*, bucket, object_key)` — downloads an entire object for SHA-256
    verification.
- **`MediaObjectStatus.REJECTED`** — new enum member (no migration; `String(32)`
  column).
- **`media_uploads_rejected_total{reason}`** Prometheus counter in `metrics.py`;
  `inc_upload_rejected(reason)` helper.
- **`MEDIA_MAX_UPLOAD_SIZE_BYTES_PER_CATEGORY`** setting (`dict[str, int]`,
  default `{}`); parsed from a JSON environment variable.
- **Three validation checks in `complete_upload`** (after the `stat_object` call):
  1. Size enforcement — `stat.size > max_size_for_category(category)` → 422
     `size_exceeded`.
  2. Magic-byte MIME check — `sniff_mime(head)` inconsistent with declared type
     → 422 `mime_mismatch`; failure to read head silently skips the check.
  3. SHA-256 verification — when `req.sha256` is present, stream the full object
     and compare; mismatch → 422 `sha256_mismatch`; storage error → 422.
  On any rejection: upload session marked `ABORTED`, a `REJECTED` `MediaObject`
  is persisted for the audit trail, `media_uploads_rejected_total` is incremented.
- **`tests/test_upload_validation.py`** — 29 new tests covering all validation
  helpers and HTTP rejection/pass scenarios.

### Changed

- **`requirements_base.txt`** — `fastapi-m8` pin `>=1.4.0` → `>=1.5.0`, picking up
  the tiered response-header model (`auth-sdk-m8 1.2.1`). No service code change:
  `create_app` wires `add_security_headers_middleware` and the two new knobs
  (`HSTS_ENABLED`, `CONTENT_SECURITY_POLICY_ENABLED`) are inherited from
  `CommonSettings`. Also added `filetype>=1.2.0`.
- **Response security headers — tiered model.** HSTS and CSP, previously inferred
  from the production gate, are now **express opt-in** (both default off) and are
  **never emitted when `ENVIRONMENT=local`** even when enabled. Documented in
  README and every `.example_env` / `*.env.example`.
- **Env examples** (`media_service/.example_env`,
  `docker_compose/hardened_media_m8/{media,auth}.env.example`) — added the
  three-tier **Response security headers** block and the **Auth event stream**
  (SSE bridge) settings; corrected the stale "event bus not wired into any
  service yet" note now that the SSE consumer is live. `auth.env.example` gains
  the fa-auth publisher-side stream knobs (`EVENT_STREAM_ENABLED`,
  `EVENT_STREAM_BUFFER_SIZE`, `EVENT_STREAM_HEARTBEAT_SECONDS`,
  `EVENT_STREAM_MAX_QUEUE`).
- **Compose stack** (`docker_compose/hardened_media_m8`) — image bumps
  (PostgreSQL 18, Redis 8.8, Traefik v3.7.5, Prometheus 26.04); Traefik hardened
  to mirror `fa-auth-m8`: TLS 1.2 floor + strong ciphers, pinned `172.16.0.0/16`
  subnet with gateway-trust allowlists, dashboard on the loopback `traefik`
  entrypoint (`api.insecure=false`), encoded-character path hardening, and a
  longer DB `start_period` for slow first-boot init.
- `tests/test_metrics.py` — added noop + counter assertions for
  `inc_upload_rejected`; `test_setup_disabled` asserts `_uploads_rejected` is
  `None`.
- `tests/test_uploads.py` — `test_complete_upload_with_sha256` updated to provide
  a correct SHA-256 (now actually verified by the controller).
- `tests/test_storage_client.py` — added three tests for `get_object_head` and
  `get_object`.

---

## [0.0.1] — 2026-06-07 · Phase 10 · object listing, filtering & pagination

### Added

- **`GET /v1/objects`** — list endpoint with cursor pagination and filters
  (`controllers/objects.py`, `app/routes/objects.py`, `schemas/objects.py`).
  - Filters: `category`, `visibility`, `status`, `mime_prefix`,
    `created_from`/`created_to`, `q` (filename contains).
  - Sorting on `created_at` or `size_bytes`, `asc`/`desc`, with a stable
    secondary `id` tiebreak.
  - Opaque base64 keyset cursor (`next_cursor`); `limit` 1–100 (default 50);
    rate-limited at 120/min (`objects:list`).
  - Owner-scoped for regular users; superusers see all and may pass
    `owner_user_id` / `include_deleted`. Soft-deleted objects excluded by default.
- `ObjectListParams` / `ObjectListResponse` schemas.

### Changed

- `media_service/alembic/env.py` — `render_item` return type narrowed to
  `Literal[False]` so `mypy` reports zero issues.

### CI/CD

- **GitHub Actions added** (`.github/workflows/`), mirroring `fa-auth-m8` with
  SHA-pinned actions:
  - `CI.yaml` — `lint` (ruff format/check), `typecheck` (mypy), `security`
    (bandit + Trivy fs scan), and `test` (pytest matrix 3.11–3.14,
    `--cov-fail-under=100`, Codecov + Codacy upload).
  - `docker-publish.yaml` — multi-arch image build + Trivy image scan + push on
    release/dispatch.
- `mypy` added to `media_service/requirements_dev.txt` (required by the policy
  toolchain; the `typecheck` job depends on it).

### Tooling / quality config (mirrors `fa-auth-m8`)

- Added repo-root tool configs so `ruff`, `mypy`, `pytest`, and Codacy run with
  the same conventions as `fa-auth-m8`:
  - `ruff.toml` (line-length 88; excludes `docker_compose/` and
    `**/alembic/versions/`).
  - `mypy.ini` (`ignore_missing_imports`; excludes generated migrations).
  - `pytest.ini` — **`pythonpath = .`** (fixes `ModuleNotFoundError: media_service`
    in CI), `testpaths`, registered markers, and `addopts` (`--strict-markers`,
    `--ignore=tests/live`, `--cov=media_service`, `--cov-branch`).
  - `setup.cfg` (`pycodestyle max-line-length = 88`).
  - `.coveragerc` — `branch = True` + expanded `[report] exclude_lines`.
  - `.codacy.yml` — bandit/ruff/markdownlint engines; excludes `tests/**`,
    `docker_compose/**`, `**/alembic/versions/**`.
- **Branch coverage** now enforced; covered the slug-validator false branch in
  `db_models/categories.py`.
- **Codacy complexity fixes:** `list_objects` now takes `ObjectListParams` as a
  query-model dependency (15 → 3 params); `complete_upload` refactored under the
  50-line limit via shared `_load_owned_session` / `_ensure_completable` helpers
  (also reused by `abort_upload`).
- **Dockerfile:** pinned `pip==26.1.1` (matches `fa-auth-m8`).
- **`CLAUDE.md` untracked** (added to `.git/info/exclude`) — meta files are not
  version-controlled, consistent with `fa-auth-m8`.

Tested at 100% line+branch coverage (165 unit tests); ruff/mypy/bandit clean.

---

## [0.9.0] — 2026-06-07 · fastapi-m8 1.2.0 + docs/compose reconciliation

### Changed

- **`fastapi-m8` requirement bumped to `>=1.2.0`** (`media_service/requirements_base.txt`),
  which pulls in `auth-sdk-m8 1.0.0`. Under 1.0.0 the consumer is **secure-by-default**:
  - `TOKEN_STRICT_VALIDATION` defaults to `true` → `TOKEN_ISSUER` / `TOKEN_AUDIENCE`
    are required at boot (opt out with `TOKEN_STRICT_VALIDATION=false` for local dev).
  - `EVENT_SIGNING_ENABLED` defaults to `true` → a strong `EVENT_SIGNING_KEY` is
    required at boot or the process **fails closed**. Note: the auth-state event
    bus is not wired into any service yet, so this is a boot-time requirement
    only; the key is not used at runtime until the bus lands.
- **`README.md` rewritten** from the legacy `fa-media-m8` stub to a full overview
  aligned with the current code: API surface (uploads / objects / admin / category /
  dashboard), presigned upload flow, visibility→bucket mapping, auth modes, media
  Redis namespace, and custom metrics. Documents that `variants` are reserved stubs.
- **`media_service/.example_env` rebuilt** as a real media-consumer example
  (RS256/JWKS default, MinIO, `MEDIA_REDIS_*`, `EVENT_SIGNING_*`, boundary claims).
  It was previously a verbatim copy of the generic `fastapi_full` consumer example.

### Fixed

- **Metrics startup crash + missing `/metrics` endpoint** (`media_service/main.py`).
  `main.py` called `auth_sdk_m8.observability.metrics.setup()` itself, but `create_app`
  already calls it, so with `METRICS_ENABLED=true` the shared HTTP collectors registered
  twice and the app crashed with `Duplicated timeseries in CollectorRegistry:
  {'media_http_requests…'}`. The explicit call is removed (the media-specific counters are
  still registered), and — like the reference consumer — `main.py` now mounts the read-only
  `/metrics` endpoint, which previously was never registered despite the README/Prometheus
  expecting `/media/metrics`. Covered by two new tests (143 unit tests, 100% coverage).
- **Container boot crash** (`media_service/fastapi_pre_start.py`). The pre-start DB
  probe still imported `media_service.core.engine_sync` — a module that never existed
  after the fastapi-m8 1.1.0 migration moved the engine into `core/deps.py`. In Docker
  this raised `ModuleNotFoundError`, the container exited, and Traefik reported it
  could not find the media_service IP. The probe now uses the shared `DbEngine` from
  `core/deps.py` via its public `session()` API (the same engine the app uses).
- **Migration generation crash** (`media_service/alembic/env.py`). Autogenerated
  migrations referenced `media_service.core.db_models.UUIDString(...)` without
  importing the module, so `alembic upgrade` raised `NameError: name 'media_service'
  is not defined` and the container's DB init failed. Added a `render_item` hook
  (wired into both offline and online `context.configure`) that registers the import
  for any `media_service` custom column type, so generated scripts import it.
- **Test bootstrap for secure-by-default** (`tests/conftest.py`). Added the documented
  local opt-outs (`TOKEN_STRICT_VALIDATION=false`, `EVENT_SIGNING_ENABLED=false`) so the
  unit suite boots under auth-sdk-m8 1.0.0 without cross-service claim binding or a
  shared event-signing key. Suite remains 141 unit tests at 100% coverage.

### Removed

- **Legacy `slugify>=0.0.1`** dropped from `requirements_base.txt`. `python-slugify`
  (imported as `slugify`) is the sole slug dependency, matching the 0.5.0 migration.

### Compose (`docker_compose/hardened_media_m8`)

- **Added `media_redis_cache` service** (`redis:7.4-alpine`, `data_net` only) — the
  media-owned Redis the code (`core/media_redis.py`, `core/rate_limit.py`) targets via
  `MEDIA_REDIS_*`. Previously referenced by README/envs/code but never defined.
- **Added `minio-init` one-shot** — creates the five logical buckets and a scoped
  `media-rw` user/policy from the `media.env` credentials before `media_service` starts.
- **`media_service` now `depends_on` `minio`, `minio-init`, and `media_redis_cache`**;
  fixed the MinIO healthcheck to probe the in-container API port (`:9000`).
- **`auth.env.example` / `media.env.example` aligned** with the live `auth.env` /
  `media.env`: added the `EVENT_SIGNING` block and the `TOKEN_ISSUER`/`TOKEN_AUDIENCE`
  boundary-claim block.
- **README corrected**: directory name (`hardened_media_m8`), removed the inaccurate
  "media uses the auth Redis for revocation" claim (revocation is HTTP introspection),
  documented `minio-init` + `media_redis_cache`, and added `EVENT_SIGNING` setup notes.
- **Runtime secret env files untracked** — `.env`, `auth.env`, and `media.env` are now
  git-ignored (`*.env`) and removed from version control; only the `*.example` files
  remain tracked.
- **`init.sh --reset-db` fixed** (`docker_compose/shared/scripts/init-common.sh`).
  `rm -rf db_data/` failed with `Permission denied` because the directory is owned by the
  Postgres container's uid (0700); it now falls back to a throwaway root container to
  delete container-owned bind-mount data. The env bootstrap loop also matched only
  `.env`/`auth.env`/`api.env`, so `media.env` was never created — it now copies every
  `*.env.example` (dotglob-aware), so `media.env` is bootstrapped for this stack.

---

## [0.8.4] — 2026-06-05 · Shell script permissions + Traefik security hardening

### Fixed

- **All `.sh` scripts now stored as `100755` in git** (`media_service/scripts/`,
  `docker_compose/hardened_media_m8/init.sh`, `docker_compose/shared/`).
  Files were stored as `100644`; on hosts with `core.filemode=false` (WSL2, Windows,
  CI runners) the missing execute bit caused `Permission denied` from bind-mounted volumes.
  Fixed via `git update-index --chmod=+x` — independent of host `core.filemode`.

- **Traefik `auth-public-router` now excludes `/user/private/` and `/user/metrics`**
  (`docker_compose/hardened_media_m8/traefik/dynamic_conf.yml`).
  Both paths were reachable from the public internet. Traefik now returns 404 for
  these paths before requests reach the app.

- **Traefik `media-public-router` now excludes `/media/health/` and `/media/metrics`**
  (`docker_compose/hardened_media_m8/traefik/dynamic_conf.yml`).
  Both internal-only endpoints were fully routed to the public internet.
  A SECURITY CONTRACT comment block documents excluded paths with pointers to live tests.

- **`fastapi-m8` requirement bumped to `>=1.1.3`** (`media_service/requirements_base.txt`).

### Added

- **`tests/live/test_security_live.py`** — live security test suite for the
  `hardened_media_m8` compose stack. Verifies Traefik-level blocks for:
  - Auth `/user/private/` (private inter-service API)
  - Auth `/user/metrics` (Prometheus endpoint)
  - Media `/media/metrics` (Prometheus endpoint)
  - Media `/media/health/` (readiness probe)
  Failures print `[TRAEFIK MISCONFIGURATION]` with the exact fix required.

---

## [0.8.2] — 2026-06-03 · Phase 9: Custom Prometheus metrics + fastapi-m8 1.1.0 migration

### Changed

- **`create_app` migrated to `HealthConfig`/`AppLifecycle` API** (`media_service/main.py`).
  The flat kwargs `auth_deps=`, `db_engine=`, `health_checks=` are replaced by two structured
  objects. Requires `fastapi-m8>=1.1.0`.

- **`settings_customise_sources` no-op removed** (`media_service/core/config.py`).
  The key was passed in `SettingsConfigDict` which ignores unknown keys (hence the
  `# type: ignore[typeddict-unknown-key]` suppressor). Vault injection is handled by
  `CommonSettings.settings_customise_sources` classmethod via normal inheritance — the
  explicit key was silently redundant.

### Added

- **`media_service/metrics.py`** — five media-specific Prometheus counters registered
  against the shared `auth_sdk_m8` `REGISTRY`:
  - `media_uploads_initiated_total` (labels: `category`, `visibility`)
  - `media_uploads_completed_total` (label: `category`)
  - `media_uploads_failed_total`
  - `media_bytes_uploaded_total` (label: `category`)
  - `media_download_urls_generated_total`
  All counters are `None` when `METRICS_ENABLED=false` — `inc_*` helpers are always
  callable and simply no-op in that case.
- **`media_service/main.py`** — calls `_media_metrics.setup()` immediately after the
  shared `_metrics.setup()` so counters are registered at startup.
- **`controllers/uploads.py`** — `inc_upload_initiated` after `initiate_upload` commit,
  `inc_upload_completed` after `complete_upload` commit, `inc_upload_failed` after
  `abort_upload` commit.
- **`controllers/objects.py`** — `inc_download_url_generated` after `create_download_url`.
- **Tests** — `tests/test_metrics.py` (9 unit tests using `monkeypatch` to inject mock
  counters; covers both None-guard branches and actual `.inc()` / `.labels().inc()` paths).
  Total: 147 tests, 100% coverage maintained.

---

## [0.8.0] — Phase 8: Admin routes

### Added

- **`schemas/admin.py`** — `StorageStatsResponse`, `StaleUploadsResponse`, `PurgeStaleResponse`
  and their nested types (`StorageStatsByStatus`, `StorageStatsByCategory`, `StaleUploadSession`).
- **`controllers/admin.py`** — `AdminController` with three static methods:
  - `get_storage_stats`: GROUP BY status and category aggregations using
    `func.count` + `func.coalesce(func.sum, 0)`.
  - `get_stale_uploads`: SELECT sessions with `status=INITIATED` and `expires_at < now`.
  - `purge_stale_uploads`: bulk UPDATE to `EXPIRED` + returns `rowcount`.
- **`app/routes/admin.py`** — three superuser-gated endpoints under `/v1/admin`:
  - `GET /v1/admin/storage/stats`
  - `GET /v1/admin/uploads/stale`
  - `POST /v1/admin/uploads/purge-stale`
  Guard applied at router level via `dependencies=[Depends(get_current_active_superuser)]`.
- **Tests** — `tests/test_admin.py` (13 tests: empty DB, non-empty, multi-status,
  active-session exclusion, purge idempotency, 403 guards).
  Total: 138 tests, 100% coverage maintained.

---

## [0.6.0] — Phase 6: Redis rate limiting

### Added

- **`core/rate_limit.py`** — `RateLimiter` callable dependency and `get_redis_client` factory.
  Uses a fixed-window counter (INCR + EXPIRE) keyed as `media:ratelimit:{action}:{user_id}`.
  Fails open on Redis errors so a cache outage never blocks uploads.
- **Per-endpoint limits** applied via `dependencies=[Depends(...)]` on route decorators:
  - `POST /v1/uploads/initiate` — 20 req/min per user
  - `POST /v1/uploads/{id}/complete` — 20 req/min per user
  - `GET /v1/objects/{id}/download-url` — 60 req/min per user
- **`anyio_backend` fixture** in `conftest.py` restricts async test parametrization to
  `asyncio` only (trio is not installed in this environment).
- **Tests** — `tests/test_rate_limit.py` (10 unit tests covering all `RateLimiter` branches),
  plus 429 integration tests in `test_uploads.py` and `test_objects.py`.
  Total: 125 tests, 100% coverage maintained.

---

## [0.5.0] — Phase 5: Upload API, Object API, and full test suite

### Added

- **Upload API** (`/v1/uploads`): presigned PUT flow with `initiate`, `complete`, and `abort` endpoints backed by `UploadsController`.
- **Object API** (`/v1/objects`): `get`, `download-url` (presigned GET), `update` (PATCH), and soft-delete endpoints backed by `ObjectsController`.
- **Schemas** — `schemas/uploads.py` (`UploadInitiateRequest/Response`, `UploadCompleteRequest/Response`) and `schemas/objects.py` (`MediaObjectUpdate`, `DownloadUrlResponse`).
- **Full test suite** — 117 tests, 100% line/branch coverage enforced via `pytest-cov --cov-fail-under=100`.
  - `tests/conftest.py`: SQLite in-memory fixtures, `mock_storage`, `current_user`, `superuser`, `client`, `superuser_client`.
  - `tests/test_uploads.py`, `tests/test_objects.py`: end-to-end route + controller tests including edge cases (expired session, ownership 403, MinIO stat failure, tz-aware datetime, soft-delete idempotency).
  - `tests/test_category.py`, `tests/test_controllers_dashboard.py`, `tests/test_dashboard.py`: route and controller coverage including exception-handler branches.
  - `tests/test_storage_keys.py`, `tests/test_storage_buckets.py`, `tests/test_storage_presign.py`, `tests/test_storage_client.py`: storage layer unit tests.
  - `tests/test_policies.py`, `tests/test_core_db_models.py`, `tests/test_media_redis.py`, `tests/test_core_deps.py`: infrastructure unit tests. (Note: `tests/test_revocation.py` was removed — revocation is delegated to `fastapi-m8`'s `RemoteRevocationClient`.)
- **`.coveragerc`**: excludes `fastapi_pre_start.py` (startup script) from coverage measurement.
- **`python-slugify 8.0.4`** dependency replacing the Python-2-only `slugify 0.0.1`.

### Fixed

- `storage/buckets.py`: removed duplicate `MediaVisibility` enum; now imports from `db_models/media_objects.py` and adds `TENANT` mapping to `private-media`.
- `db_models/media_objects.py`: `MediaObject.status` default changed from `UPLOADED` to `PENDING_UPLOAD`.
- `core/deps.py`, `main.py`: extracted boolean helpers (`_need_revocation_client`, `is_stateful_consumer`) to keep pragma-annotated conditional lines within the 88-character limit.

### Changed

- `app/main.py`: registered `/v1/uploads` and `/v1/objects` routers.
- `README.md`: added full API overview (endpoints, presigned upload flow, visibility/bucket mapping, auth modes, dev commands).
