"""T36c: debugpy is refused in production (media-documents plan).

With ``VSCODE_DEBUG=true``, ``docker_start.sh`` starts the server under
``debugpy --listen 0.0.0.0:5678 --wait-for-client`` with no authentication:
anyone who reaches the port runs code in the service. Three layers refuse it:

* the start script, from the process environment, before migrations and
  before ``uvicorn`` (a start test runs the real script against stubs);
* the settings, for a value that comes from a ``.env`` file;
* the compose policy: no hardened or production stack sets ``VSCODE_DEBUG``
  or publishes port 5678.
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from media_service.core.config import Settings

ROOT = Path(__file__).resolve().parent.parent
DOCKER_START = ROOT / "media_service" / "scripts" / "docker_start.sh"
HARDENED = ROOT / "docker_compose" / "hardened_media_m8"

DEBUG_PORT = "5678"
REFUSAL = "DEBUGPY_REFUSED_IN_PRODUCTION"


# ── start test: the real docker_start.sh against stub commands ───────────────


def _stub(path: Path, name: str, log: Path) -> None:
    path.write_text(f'#!/bin/sh\necho "{name} $*" >> "{log}"\n', encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


@pytest.fixture
def start(tmp_path: Path):
    """Run docker_start.sh with stubbed pre_start.sh, python and uvicorn."""
    sh = shutil.which("sh")
    if sh is None:  # pragma: no cover
        pytest.skip("no POSIX sh")
    log = tmp_path / "calls.log"
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name in ("python", "uvicorn"):
        _stub(bin_dir / name, name, log)
    scripts = tmp_path / "work" / "media_service" / "scripts"
    scripts.mkdir(parents=True)
    _stub(scripts / "pre_start.sh", "pre_start", log)

    def run(**env: str) -> tuple[subprocess.CompletedProcess[str], list[str]]:
        base = {"PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"}
        result = subprocess.run(  # nosec B603 - fixed argv, test-only
            [sh, str(DOCKER_START)],
            cwd=tmp_path / "work",
            env={**base, **env},
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        calls = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
        return result, calls

    return run


@pytest.mark.parametrize(
    "env",
    [
        pytest.param({"ENVIRONMENT": "production"}, id="environment-production"),
        pytest.param({"STRICT_PRODUCTION_MODE": "true"}, id="strict-true"),
        pytest.param({"STRICT_PRODUCTION_MODE": "1"}, id="strict-1"),
        pytest.param({"STRICT_PRODUCTION_MODE": "TRUE"}, id="strict-upper"),
        pytest.param(
            {"ENVIRONMENT": "local", "STRICT_PRODUCTION_MODE": "yes"},
            id="local-but-strict",
        ),
    ],
)
def test_start_refuses_debugpy_in_production(start, env):
    result, calls = start(VSCODE_DEBUG="true", **env)
    assert result.returncode != 0
    assert REFUSAL in result.stderr
    # Refused before migrations, so before uvicorn and debugpy.
    assert calls == []


@pytest.mark.parametrize(
    "env",
    [
        pytest.param({}, id="unset"),
        pytest.param({"ENVIRONMENT": "local"}, id="local"),
        pytest.param(
            {"ENVIRONMENT": "local", "STRICT_PRODUCTION_MODE": "false"},
            id="strict-false",
        ),
    ],
)
def test_start_allows_debugpy_outside_production(start, env):
    result, calls = start(VSCODE_DEBUG="true", **env)
    assert result.returncode == 0, result.stderr
    assert calls[0] == "pre_start "
    assert calls[1].startswith("python -m debugpy --listen 0.0.0.0:5678")


def test_start_in_production_without_debug_runs_uvicorn(start):
    result, calls = start(ENVIRONMENT="production", STRICT_PRODUCTION_MODE="true")
    assert result.returncode == 0, result.stderr
    assert calls == [
        "pre_start ",
        "uvicorn media_service.main:app --host 0.0.0.0 --port 8000",
    ]


# ── settings ────────────────────────────────────────────────────────────────


def _make_settings(**overrides) -> Settings:
    return Settings(_env_file=None, **overrides)


@pytest.mark.parametrize(
    "mode",
    [
        pytest.param({"ENVIRONMENT": "production"}, id="environment-production"),
        pytest.param({"STRICT_PRODUCTION_MODE": True}, id="strict"),
    ],
)
def test_settings_refuse_debugpy_in_production(mode):
    with pytest.raises(ValidationError, match=REFUSAL):
        _make_settings(VSCODE_DEBUG=True, **mode)


def test_settings_allow_debugpy_outside_production():
    settings = _make_settings(
        VSCODE_DEBUG=True, ENVIRONMENT="local", STRICT_PRODUCTION_MODE=False
    )
    assert settings.VSCODE_DEBUG is True


def test_settings_default_is_off():
    assert Settings.model_fields["VSCODE_DEBUG"].default is False


# ── compose policy: hardened and production stacks ──────────────────────────


class _ComposeLoader(yaml.SafeLoader):
    """SafeLoader that tolerates Compose's !reset / !override tags."""


def _identity(loader: _ComposeLoader, node: yaml.Node) -> object:
    if isinstance(node, yaml.SequenceNode):
        return loader.construct_sequence(node)
    if isinstance(node, yaml.MappingNode):
        return loader.construct_mapping(node)
    return loader.construct_scalar(node)


_ComposeLoader.add_constructor("!reset", _identity)
_ComposeLoader.add_constructor("!override", _identity)

HARDENED_COMPOSE = sorted(HARDENED.glob("docker-compose*.yml"))
HARDENED_ENV = sorted(HARDENED.glob("*.env*.example"))


def _uncommented(path: Path) -> list[str]:
    return [
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]


def test_hardened_stack_files_are_found():
    names = {p.name for p in HARDENED_COMPOSE}
    assert {"docker-compose.yml", "docker-compose.production.yml"} <= names
    assert any(p.name.endswith(".env.production.example") for p in HARDENED_ENV)


@pytest.mark.parametrize("compose", HARDENED_COMPOSE, ids=lambda p: p.name)
def test_hardened_compose_never_sets_vscode_debug(compose: Path):
    assert not [line for line in _uncommented(compose) if "VSCODE_DEBUG" in line]
    data = yaml.load(compose.read_text(encoding="utf-8"), Loader=_ComposeLoader)  # nosec B506
    for name, service in (data.get("services") or {}).items():
        environment = (service or {}).get("environment") or {}
        keys = (
            environment.keys()
            if isinstance(environment, dict)
            else [str(item).split("=", 1)[0] for item in environment]
        )
        assert "VSCODE_DEBUG" not in keys, f"{compose.name}: {name}"


@pytest.mark.parametrize("compose", HARDENED_COMPOSE, ids=lambda p: p.name)
def test_hardened_compose_never_publishes_the_debug_port(compose: Path):
    data = yaml.load(compose.read_text(encoding="utf-8"), Loader=_ComposeLoader)  # nosec B506
    for name, service in (data.get("services") or {}).items():
        for port in (service or {}).get("ports") or []:
            if isinstance(port, dict):
                published = {str(port.get("target")), str(port.get("published"))}
            else:
                published = {
                    part.split("/", 1)[0].split("-", 1)[0]
                    for part in str(port).split(":")
                }
            assert DEBUG_PORT not in published, f"{compose.name}: {name} {port}"
        for port in (service or {}).get("expose") or []:
            assert str(port).split("/", 1)[0] != DEBUG_PORT, f"{compose.name}: {name}"


@pytest.mark.parametrize("env_file", HARDENED_ENV, ids=lambda p: p.name)
def test_hardened_env_examples_never_set_vscode_debug(env_file: Path):
    assert not [
        line for line in _uncommented(env_file) if line.startswith("VSCODE_DEBUG")
    ], env_file.name
