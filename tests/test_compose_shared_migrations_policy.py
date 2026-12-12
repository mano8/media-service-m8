"""No media container mounts ``shared_migrations`` (T36b).

Alembic imports every ``.py`` file of every version location to build its
revision map, ``upgrade pkg@head`` included. A directory another container can
write, listed as a version location, lets that container run code in
``media_service`` at its next start. The image ships every revision it
resolves (``alembic/versions`` and ``alembic/legacy_heads``), so no media
container needs the stack's ``shared_migrations`` directory at all.

Every compose file of every stack is checked, overlays included, so a new
stack or an ``!override`` cannot bring the mount back.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
COMPOSE_FILES = sorted(REPO.glob("docker_compose/*/docker-compose*.yml"))


class _ComposeLoader(yaml.SafeLoader):
    """SafeLoader that reads Compose's ``!override`` / ``!reset`` merge tags."""


def _tagged(loader: yaml.SafeLoader, node: yaml.Node) -> object:
    if isinstance(node, yaml.SequenceNode):
        return loader.construct_sequence(node, deep=True)
    if isinstance(node, yaml.MappingNode):
        return loader.construct_mapping(node, deep=True)
    return loader.construct_scalar(node)


_ComposeLoader.add_constructor("!override", _tagged)
_ComposeLoader.add_constructor("!reset", _tagged)


def _services(path: Path) -> dict:
    data = yaml.load(path.read_text(encoding="utf-8"), Loader=_ComposeLoader)
    return (data or {}).get("services") or {}


def _sources(block: dict) -> list[str]:
    """Every volume source of a service, short and long syntax alike."""
    sources = []
    for volume in block.get("volumes") or []:
        if isinstance(volume, dict):
            sources.append(str(volume.get("source", "")))
        else:
            sources.append(str(volume).split(":", 1)[0])
    return sources


def _is_media(name: str) -> bool:
    return name.startswith("media_service") or name.startswith("media_worker")


def test_every_stack_is_covered():
    stacks = {p.parent.name for p in COMPOSE_FILES}
    assert {
        "hardened_media_m8",
        "dev_media_m8",
        "dev_local_media_m8",
        "worspace_dev_media_m8",
    } <= stacks
    assert REPO / "docker_compose/hardened_media_m8/docker-compose.production.yml" in (
        COMPOSE_FILES
    )


@pytest.mark.parametrize(
    "compose", COMPOSE_FILES, ids=lambda p: str(p.relative_to(REPO))
)
def test_no_media_container_mounts_shared_migrations(compose):
    for name, block in _services(compose).items():
        if not _is_media(name):
            continue
        offending = [s for s in _sources(block or {}) if "shared_migrations" in s]
        assert not offending, f"{compose.name}: {name} mounts {offending}"


@pytest.mark.parametrize(
    "compose", COMPOSE_FILES, ids=lambda p: str(p.relative_to(REPO))
)
def test_no_media_container_mounts_anything_at_opt_shared_migrations(compose):
    """Whatever the host path, nothing lands where the old location was."""
    for name, block in _services(compose).items():
        if not _is_media(name):
            continue
        for volume in (block or {}).get("volumes") or []:
            target = (
                volume.get("target", "")
                if isinstance(volume, dict)
                else (str(volume).split(":") + [""])[1]
            )
            assert not str(target).startswith("/opt/shared_migrations"), (
                compose.name,
                name,
                volume,
            )


def test_web_service_is_seen_by_the_check():
    """Guard the guard: the web service is found and parsed in each stack."""
    for compose in COMPOSE_FILES:
        if compose.name in ("docker-compose.yml", "docker-compose.production.yml"):
            assert "media_service" in _services(compose), compose


def test_the_short_and_long_syntax_are_both_read():
    block = {
        "volumes": [
            "./shared_migrations:/opt/shared_migrations",
            {"type": "bind", "source": "./x", "target": "/opt/y"},
        ]
    }
    assert _sources(block) == ["./shared_migrations", "./x"]
