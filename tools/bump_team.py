#!/usr/bin/env python3
"""Bump one portable skill and the Teams release in every place that stores the version.

Updates `teams/<skill>/skill.yaml`, the `metadata.version` in its `SKILL.md`,
`teams/registry.json` (skill version + `release_version`) and adds the CHANGELOG entry.

    python tools/bump_team.py psd-team minor -m "`psd`: что изменилось"
    python tools/bump_team.py article-titles patch -m "..." --keep-release   # second skill in the same release
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEMVER_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")


def next_version(current: str, part: str) -> str:
    if SEMVER_RE.match(part):
        return part
    m = SEMVER_RE.match(current)
    if not m:
        raise ValueError(f"current version {current!r} is not X.Y.Z")
    major, minor, patch = (int(x) for x in m.groups())
    if part == "major":
        return f"{major + 1}.0.0"
    if part == "minor":
        return f"{major}.{minor + 1}.0"
    if part == "patch":
        return f"{major}.{minor}.{patch + 1}"
    raise ValueError(f"part must be major/minor/patch or X.Y.Z, got {part!r}")


def _read(path: Path) -> str:
    return path.read_bytes().decode("utf-8")


def _write(path: Path, text: str) -> None:
    path.write_bytes(text.encode("utf-8"))  # keep the file's own newlines


def _sub_once(pattern: str, repl: str, text: str, where: str) -> str:
    new, n = re.subn(pattern, repl, text, count=1, flags=re.MULTILINE)
    if n != 1:
        raise ValueError(f"version line not found in {where}")
    return new


def bump(root: Path, skill: str, part: str, note: str, *, keep_release: bool = False, today: str | None = None) -> dict[str, str]:
    reg_path = root / "teams" / "registry.json"
    reg_text = _read(reg_path)
    registry = json.loads(reg_text)
    entry = next((s for s in registry["skills"] if s["name"] == skill), None)
    if entry is None:
        raise ValueError(f"unknown skill {skill!r}; known: {[s['name'] for s in registry['skills']]}")
    old_v, new_v = entry["version"], next_version(entry["version"], part)
    if new_v == old_v:
        raise ValueError(f"{skill} is already {old_v}")
    old_rel = registry["release_version"]
    new_rel = old_rel if keep_release else next_version(old_rel, "patch")

    # registry.json: textual edit keeps the existing formatting
    block = re.search(r'"name": "' + re.escape(skill) + r'",.*?"version": "' + re.escape(old_v) + '"', reg_text, flags=re.DOTALL)
    if block is None:
        raise ValueError(f"cannot locate {skill} version in registry.json")
    reg_text = reg_text[: block.start()] + block.group(0)[: -len(old_v) - 1] + new_v + '"' + reg_text[block.end() :]
    reg_text = reg_text.replace(f'"release_version": "{old_rel}"', f'"release_version": "{new_rel}"', 1)
    json.loads(reg_text)

    src = root / entry["source"]
    yaml_path, md_path = src / "skill.yaml", src / "SKILL.md"
    yaml_text = _sub_once(r'^version: "' + re.escape(old_v) + '"', f'version: "{new_v}"', _read(yaml_path), str(yaml_path))
    md_text = _sub_once(r'^  version: "' + re.escape(old_v) + '"', f'  version: "{new_v}"', _read(md_path), str(md_path))

    log_path = root / "CHANGELOG.md"
    log = _read(log_path)
    nl = "\r\n" if "\r\n" in log else "\n"
    bullet = f"- {note.strip()} Подготовлены пакеты {new_rel}: {skill} {new_v}."
    header = f"## [{new_rel}]"
    if header in log:
        if not keep_release:
            raise ValueError(f"CHANGELOG already has {header}; use --keep-release to add to it")
        idx = log.index(header)
        end = log.find(nl + "## [", idx + len(header))
        end = len(log) if end == -1 else end
        section = log[idx:end].rstrip()
        rest = log[end:].lstrip("\r\n")
        log = log[:idx] + section + nl + bullet + nl + (nl + rest if rest else "")
    else:
        anchor = "## [Unreleased]" + nl
        if anchor not in log:
            raise ValueError("CHANGELOG has no '## [Unreleased]' section")
        date = today or dt.date.today().isoformat()
        log = log.replace(anchor, f"{anchor}{nl}{header} — {date}{nl}{nl}{bullet}{nl}", 1)

    _write(reg_path, reg_text)
    _write(yaml_path, yaml_text)
    _write(md_path, md_text)
    _write(log_path, log)
    return {"skill": skill, "from": old_v, "to": new_v, "release_from": old_rel, "release_to": new_rel}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("skill", help="Skill name from teams/registry.json")
    p.add_argument("part", help="major | minor | patch | explicit X.Y.Z")
    p.add_argument("-m", "--message", required=True, help="CHANGELOG bullet text (short, what changed and why)")
    p.add_argument("--keep-release", action="store_true", help="Add to the current release instead of bumping release_version")
    p.add_argument("--root", default=str(ROOT), help=argparse.SUPPRESS)
    args = p.parse_args(argv)
    try:
        result = bump(Path(args.root), args.skill, args.part, args.message, keep_release=args.keep_release)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False))
    print("next: python tools/build_team_skills.py && python tools/build_team_skills.py --check")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
