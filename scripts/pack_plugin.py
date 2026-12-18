"""Pakuje plugin do zipa na potrzeby wydania z tagu ``<plugin>-v<wersja>``.

Użycie (CI, job release)::

    python scripts/pack_plugin.py jira-testy-v0.1.0

Sprawdza, że plugin jest w ``.claude-plugin/marketplace.json`` i że wersja w jego
``plugin.json`` (oraz we wpisie marketplace, jeśli ją podano) zgadza się z tagiem.
Tworzy ``dist/<plugin>-<wersja>.zip`` z katalogiem ``<plugin>/`` w środku (tak instaluje go
``diy plugins add <zip>``) oraz ``dist/notes.md`` z opisem wydania z ``CHANGELOG.md`` pluginu.
Na standardowe wyjście wypisuje ścieżkę zipa.
"""

from __future__ import annotations

import json
import re
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TAG = re.compile(
    r"^(?P<name>[a-z0-9]+(?:-[a-z0-9]+)*)-v(?P<version>\d+\.\d+\.\d+(?:[-.+][0-9A-Za-z.-]+)?)$"
)
SKIP_DIRS = {"__pycache__", ".pytest_cache", ".ruff_cache"}
SKIP_SUFFIXES = {".pyc", ".pyo"}
# Stała data plików w zipie: ten sam plugin daje ten sam zip.
ZIP_DATE = (2020, 1, 1, 0, 0, 0)


class ReleaseError(Exception):
    """Tag lub plugin nie nadaje się do wydania."""


@dataclass(frozen=True)
class Release:
    name: str
    version: str
    plugin_dir: Path


def parse_tag(tag: str) -> tuple[str, str]:
    """``jira-testy-v0.1.0`` → (``jira-testy``, ``0.1.0``)."""
    match = TAG.match(tag.strip())
    if not match:
        raise ReleaseError(f"Tag {tag!r} nie ma postaci <plugin>-v<wersja>, np. jira-testy-v0.1.0.")
    return match.group("name"), match.group("version")


def find_release(tag: str, root: Path = ROOT) -> Release:
    """Plugin i wersja z tagu, po sprawdzeniu zgodności z manifestami."""
    name, version = parse_tag(tag)
    market = json.loads((root / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    entry = next((e for e in market.get("plugins", []) if e.get("name") == name), None)
    if entry is None:
        known = ", ".join(e.get("name", "?") for e in market.get("plugins", []))
        raise ReleaseError(f"Brak pluginu {name!r} w marketplace.json (są: {known}).")
    plugin_dir = (root / entry["source"]).resolve()
    manifest = json.loads(
        (plugin_dir / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")
    )
    if manifest.get("version") != version:
        raise ReleaseError(
            f"Wersja w plugin.json ({manifest.get('version')!r}) różni się od tagu ({version!r})."
        )
    if "version" in entry and entry["version"] != version:
        raise ReleaseError(
            f"Wersja w marketplace.json ({entry['version']!r}) różni się od tagu ({version!r})."
        )
    return Release(name, version, plugin_dir)


def plugin_files(plugin_dir: Path) -> list[Path]:
    """Pliki pluginu bez pamięci podręcznych Pythona, posortowane."""
    return sorted(
        p
        for p in plugin_dir.rglob("*")
        if p.is_file()
        and not SKIP_DIRS.intersection(p.relative_to(plugin_dir).parts)
        and p.suffix not in SKIP_SUFFIXES
    )


def pack(release: Release, dist: Path) -> Path:
    """Tworzy ``<dist>/<plugin>-<wersja>.zip`` z katalogiem ``<plugin>/`` w środku."""
    dist.mkdir(parents=True, exist_ok=True)
    target = dist / f"{release.name}-{release.version}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in plugin_files(release.plugin_dir):
            rel = path.relative_to(release.plugin_dir).as_posix()
            info = zipfile.ZipInfo(f"{release.name}/{rel}", date_time=ZIP_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, path.read_bytes())
    return target


def release_notes(release: Release) -> str:
    """Sekcja ``## [wersja]`` z CHANGELOG.md pluginu albo krótki opis domyślny."""
    changelog = release.plugin_dir / "CHANGELOG.md"
    lines: list[str] = []
    if changelog.is_file():
        inside = False
        for line in changelog.read_text(encoding="utf-8").splitlines():
            if line.startswith("## ["):
                inside = line.startswith(f"## [{release.version}]")
                continue
            if inside:
                lines.append(line)
    text = "\n".join(lines).strip()
    return text or f"Plugin {release.name} {release.version}."


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("Użycie: python scripts/pack_plugin.py <plugin>-v<wersja>", file=sys.stderr)
        return 2
    try:
        release = find_release(argv[1])
    except (ReleaseError, OSError, ValueError) as exc:
        print(f"Błąd: {exc}", file=sys.stderr)
        return 1
    dist = ROOT / "dist"
    target = pack(release, dist)
    (dist / "notes.md").write_text(release_notes(release) + "\n", encoding="utf-8")
    print(target.relative_to(ROOT).as_posix())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
