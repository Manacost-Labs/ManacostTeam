#!/usr/bin/env python3
"""Hearthstone live client asset bridge for PSDTeam (powered by Manacost-Labs/extract-hs).

Core discovery, Unity version parsing, alpha classification, and SQLite/CSV index search
use Python's standard library only (100% offline testable). Live `.unity3d` extraction
delegates to the `Manacost-Labs/extract-hs` Python environment (`UnityPy` + `Pillow`).
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any

UNITY_VERSION_RE = re.compile(rb"(\d{4}\.\d+\.\d+[a-z]\d+)")

COMMON_GAME_DIRS = [
    Path(r"D:\Hearthstone"),
    Path(r"C:\Program Files (x86)\Hearthstone"),
    Path(r"C:\Program Files\Hearthstone"),
    Path(r"E:\Hearthstone"),
    Path(r"C:\Games\Hearthstone"),
    Path(r"D:\Games\Hearthstone"),
    Path("/Applications/Hearthstone"),
]

COMMON_EXTRACTOR_DIRS = [
    Path.home() / "Documents" / "extract-hs",
    Path.home() / "extract-hs",
    Path.cwd().parent / "extract-hs",
]


def detect_unity_version(game_dir: Path) -> str | None:
    """Read Unity engine version string (e.g. '6000.3.25f1') from Hearthstone_Data/globalgamemanagers."""
    candidates = [
        game_dir / "Hearthstone_Data" / "globalgamemanagers",
        game_dir / "Hearthstone.app" / "Contents" / "Resources" / "Data" / "globalgamemanagers",
    ]
    for cfg in candidates:
        if cfg.is_file():
            try:
                head = cfg.read_bytes()[:512]
            except OSError:
                continue
            m = UNITY_VERSION_RE.search(head)
            if m:
                return m.group(1).decode("ascii")
    return None


def _windows_registry_game_dir() -> Path | None:
    if os.name != "nt":
        return None
    try:
        import winreg
    except ImportError:
        return None
    uninstall_paths = [
        r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Hearthstone",
        r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Hearthstone",
    ]
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for subkey in uninstall_paths:
            try:
                with winreg.OpenKey(root, subkey) as key:
                    val, _ = winreg.QueryValueEx(key, "InstallLocation")
                    if val:
                        p = Path(str(val))
                        if (p / "Data" / "Win").is_dir():
                            return p
            except OSError:
                continue
    return None


def find_game_dir(explicit: str | Path | None = None) -> Path | None:
    """Locate the local Hearthstone installation directory."""
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    env_dir = os.environ.get("HEARTHSTONE_DIR")
    if env_dir:
        candidates.append(Path(env_dir))
    reg_dir = _windows_registry_game_dir()
    if reg_dir:
        candidates.append(reg_dir)
    candidates.extend(COMMON_GAME_DIRS)
    for cand in candidates:
        if (cand / "Data" / "Win").is_dir() or (cand / "Data" / "OSX").is_dir():
            return cand
    return None


def resolve_data_dir(game_dir: Path) -> Path:
    for sub in ("Win", "OSX"):
        d = game_dir / "Data" / sub
        if d.is_dir():
            return d
    return game_dir / "Data" / "Win"


def find_default_index_db() -> Path | None:
    """Locate HearthstoneAssetStudio / extract-hs SQLite index.db if present."""
    candidates: list[Path] = []
    env_db = os.environ.get("HS_ASSET_INDEX_DB")
    if env_db:
        candidates.append(Path(env_db))
    local_app = os.environ.get("LOCALAPPDATA")
    if local_app:
        candidates.append(Path(local_app) / "HearthstoneAssetStudio" / "index.db")
    candidates.append(Path.home() / ".cache" / "HearthstoneAssetStudio" / "index.db")
    for p in candidates:
        if p.is_file():
            return p
    return None


def find_extractor(explicit: str | Path | None = None) -> dict[str, Any]:
    """Locate the Manacost-Labs/extract-hs checkout, its Python venv, and index.db."""
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    env_dir = os.environ.get("EXTRACT_HS_DIR")
    if env_dir:
        candidates.append(Path(env_dir))
    candidates.extend(COMMON_EXTRACTOR_DIRS)

    repo_dir: Path | None = None
    for cand in candidates:
        if (cand / "hsextract.py").is_file():
            repo_dir = cand.resolve()
            break

    venv_python: Path | None = None
    if repo_dir:
        for rel in (
            Path(".venv/Scripts/python.exe"),
            Path(".venv/bin/python"),
            Path("venv/Scripts/python.exe"),
            Path("venv/bin/python"),
        ):
            cand_py = repo_dir / rel
            if cand_py.is_file():
                venv_python = cand_py
                break

    index_db = find_default_index_db()
    return {
        "repo_dir": str(repo_dir) if repo_dir else None,
        "hsextract_py": str(repo_dir / "hsextract.py") if repo_dir else None,
        "venv_python": str(venv_python) if venv_python else None,
        "index_db": str(index_db) if index_db else None,
    }


def classify_alpha_extrema(mode: str, alpha_min: int | None, alpha_max: int | None = 255) -> str:
    """Classify an image's alpha channel using the exact extract-hs / hsserver.py rule.

    - 'none': non-RGBA or fully opaque (alpha_min == 255)
    - 'mask': shader shimmer/mask channel where alpha_min > 0 (must drop to RGB!)
    - 'transparent': genuine UI/sprite transparency where alpha_min == 0 (keep RGBA!)
    """
    if mode != "RGBA" or alpha_min is None:
        return "none"
    if alpha_min >= 255:
        return "none"
    return "mask" if alpha_min > 0 else "transparent"


def _parse_query_terms(query: str) -> list[str]:
    if not query or not query.strip():
        return []
    return [tok.strip().lower() for tok in re.split(r"[|,]+", query) if tok.strip()]


def _matches_terms(text: str, terms: list[str]) -> bool:
    if not terms:
        return True
    low = text.lower()
    return any(term in low for term in terms)


def search_index_db(
    db_path: Path,
    *,
    query: str = "",
    asset_types: list[str] | None = None,
    bundle_filter: str = "",
    min_size: int = 0,
    limit: int = 50,
    data_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Search a HearthstoneAssetStudio / extract-hs SQLite index.db offline."""
    terms = _parse_query_terms(query)
    types = [t.strip() for t in (asset_types or ["Texture2D", "Sprite"]) if t.strip()]
    bf = bundle_filter.strip().lower()

    con = sqlite3.connect(str(db_path))
    try:
        cur = con.cursor()
        clauses: list[str] = []
        params: list[Any] = []
        if types:
            placeholders = ",".join("?" for _ in types)
            clauses.append(f"a.type IN ({placeholders})")
            params.extend(types)
        if terms:
            or_parts = ["lower(a.name) LIKE ?" for _ in terms]
            clauses.append("(" + " OR ".join(or_parts) + ")")
            params.extend(f"%{t}%" for t in terms)
        if bf:
            clauses.append("lower(b.name) LIKE ?")
            params.append(f"%{bf}%")
        if min_size > 0:
            clauses.append("max(coalesce(a.w, 0), coalesce(a.h, 0)) >= ?")
            params.append(min_size)

        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        sql = f"""
            SELECT a.type, coalesce(a.w, 0), coalesce(a.h, 0), a.name, b.name, a.path_id
            FROM assets a
            JOIN bundles b ON a.bundle_id = b.id
            {where}
            ORDER BY max(coalesce(a.w, 0), coalesce(a.h, 0)) DESC, a.name ASC
            LIMIT ?
        """
        params.append(max(1, int(limit)))
        disk_set: set[str] | None = None
        if data_dir and data_dir.is_dir():
            disk_set = {p.name for p in data_dir.glob("*.unity3d")}

        results: list[dict[str, Any]] = []
        for t, w, h, name, bundle, path_id in cur.execute(sql, params):
            results.append(
                {
                    "type": t,
                    "width": int(w),
                    "height": int(h),
                    "name": name,
                    "bundle": bundle,
                    "path_id": int(path_id),
                    "on_disk": (bundle in disk_set) if disk_set is not None else None,
                }
            )
        return results
    finally:
        con.close()


def search_scan_csv(
    csv_path: Path,
    *,
    query: str = "",
    asset_types: list[str] | None = None,
    bundle_filter: str = "",
    limit: int = 50,
    data_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Search a CSV produced by `hsextract.py scan` (`bundle,type,name,path_id`)."""
    terms = _parse_query_terms(query)
    allowed = {t.strip() for t in (asset_types or ["Texture2D", "Sprite"]) if t.strip()}
    bf = bundle_filter.strip().lower()
    disk_set: set[str] | None = None
    if data_dir and data_dir.is_dir():
        disk_set = {p.name for p in data_dir.glob("*.unity3d")}

    results: list[dict[str, Any]] = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            atype = (row.get("type") or "").strip()
            if allowed and atype not in allowed:
                continue
            name = (row.get("name") or "").strip()
            bundle = (row.get("bundle") or "").strip()
            if terms and not _matches_terms(name, terms):
                continue
            if bf and bf not in bundle.lower():
                continue
            pid_raw = (row.get("path_id") or "0").strip()
            try:
                pid = int(pid_raw)
            except ValueError:
                pid = 0
            results.append(
                {
                    "type": atype,
                    "width": int(row.get("width") or 0),
                    "height": int(row.get("height") or 0),
                    "name": name,
                    "bundle": bundle,
                    "path_id": pid,
                    "on_disk": (bundle in disk_set) if disk_set is not None else None,
                }
            )
            if len(results) >= max(1, int(limit)):
                break
    return results


def combine_split_mask_atlas(
    src_path: Path,
    out_path: Path,
    *,
    quadrant: str = "top",
    invert_mask: bool = True,
    trim_alpha: bool = True,
    fringe_cutoff: int = 18,
) -> dict[str, Any]:
    """Reconstruct a Blizzard split RGB + Alpha-Mask atlas into a clean transparent RGBA PNG.

    Many Battlegrounds UI atlases (e.g. `Bacon_AllTierGuide_TimewarpTavernTier`) store RGB in
    the left half and a grayscale mask (black=opaque, white=transparent) in the right half.
    """
    from PIL import Image, ImageOps

    im = Image.open(src_path).convert("RGB")
    w, h = im.size
    half_w = w // 2
    if quadrant == "top":
        y0, y1 = 0, h // 2
    elif quadrant == "bottom":
        y0, y1 = h // 2, h
    else:
        y0, y1 = 0, h

    rgb = im.crop((0, y0, half_w, y1))
    mask = im.crop((half_w, y0, w, y1)).convert("L")
    if invert_mask:
        mask = ImageOps.invert(mask)

    if fringe_cutoff > 0:
        span = max(1, 255 - fringe_cutoff)
        lut = [0 if i <= fringe_cutoff else min(255, int(round((i - fringe_cutoff) * 255.0 / span))) for i in range(256)]
        mask = mask.point(lut)

    rgba = rgb.convert("RGBA")
    rgba.putalpha(mask)
    if trim_alpha:
        bbox = rgba.getbbox()
        if bbox:
            rgba = rgba.crop(bbox)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rgba.save(out_path)
    return {"output": str(out_path), "size": [rgba.width, rgba.height], "quadrant": quadrant}


_WORKER_EXTRACT_CODE = r'''
import json, re, sys
from pathlib import Path
from PIL import Image, ImageDraw
import UnityPy

cfg = json.loads(sys.argv[1])
if cfg.get("unity_version"):
    UnityPy.config.FALLBACK_UNITY_VERSION = cfg["unity_version"]

def classify_alpha(img):
    if img.mode != "RGBA":
        return "none"
    lo, hi = img.getchannel("A").getextrema()
    if lo >= 255:
        return "none"
    return "mask" if lo > 0 else "transparent"

data_dir = Path(cfg["data_dir"])
out_dir = Path(cfg["out_dir"])
out_dir.mkdir(parents=True, exist_ok=True)
alpha_policy = cfg.get("alpha", "auto")
trim_alpha = bool(cfg.get("trim_alpha", False))
allowed_types = set(cfg.get("types") or ["Texture2D", "Sprite"])
path_ids = set(cfg.get("path_ids") or [])
match_terms = [t.lower() for t in (cfg.get("match_terms") or []) if t]
safe_re = re.compile(r"[^A-Za-z0-9._-]+")

saved = []
for bname in cfg["bundles"]:
    bpath = data_dir / bname
    if not bpath.is_file():
        continue
    env = UnityPy.load(str(bpath))
    for obj in env.objects:
        if obj.type.name not in allowed_types:
            continue
        if path_ids and obj.path_id not in path_ids:
            continue
        try:
            data = obj.read()
            name = getattr(data, "m_Name", "") or f"asset_{obj.path_id}"
            if match_terms and not any(t in name.lower() for t in match_terms):
                continue
            img = data.image
        except Exception:
            continue
        amode = classify_alpha(img)
        if alpha_policy == "drop" or (alpha_policy == "auto" and amode == "mask"):
            img = img.convert("RGB")
        if trim_alpha and img.mode == "RGBA":
            bb = img.getbbox()
            if bb:
                img = img.crop(bb)
        stem = safe_re.sub("_", name).strip("_") or f"asset_{obj.path_id}"
        target = out_dir / f"{stem}.png"
        if target.exists():
            target = out_dir / f"{stem}_{obj.type.name}_{abs(obj.path_id)}.png"
        img.save(target)
        saved.append({
            "name": name,
            "type": obj.type.name,
            "bundle": bname,
            "path_id": obj.path_id,
            "width": img.width,
            "height": img.height,
            "alpha_mode": amode,
            "file": str(target),
        })

sheet_path = cfg.get("contact_sheet")
if sheet_path and saved:
    cols, cw, ch = 4, 340, 260
    rows = (len(saved) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cw + 20, rows * (ch + 30) + 20), (16, 17, 24))
    draw = ImageDraw.Draw(sheet)
    for idx, item in enumerate(saved):
        r, c = divmod(idx, cols)
        x0, y0 = 10 + c * cw, 10 + r * (ch + 30)
        chk = Image.new("RGB", (cw - 12, ch - 12), (30, 32, 42))
        cd = ImageDraw.Draw(chk)
        for yy in range(0, chk.height, 12):
            for xx in range(0, chk.width, 12):
                if ((xx // 12) + (yy // 12)) % 2 == 0:
                    cd.rectangle([xx, yy, xx + 11, yy + 11], fill=(44, 47, 60))
        im = Image.open(item["file"])
        im.thumbnail((cw - 16, ch - 16), Image.Resampling.LANCZOS)
        ox, oy = (chk.width - im.width) // 2, (chk.height - im.height) // 2
        if im.mode == "RGBA":
            chk.paste(im, (ox, oy), im)
        else:
            chk.paste(im, (ox, oy))
        sheet.paste(chk, (x0 + 6, y0 + 6))
        draw.text((x0 + 8, y0 + ch - 2), f"{item['name'][:30]} ({item['width']}x{item['height']} {item['alpha_mode']})", fill=(170, 240, 195))
    sp = Path(sheet_path)
    sp.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(sp, quality=90)

print(json.dumps({"count": len(saved), "saved": saved, "contact_sheet": sheet_path if saved else None}, ensure_ascii=False))
'''

_WORKER_FONTS_CODE = r'''
import json, sys
from pathlib import Path
import UnityPy

cfg = json.loads(sys.argv[1])
if cfg.get("unity_version"):
    UnityPy.config.FALLBACK_UNITY_VERSION = cfg["unity_version"]

data_dir = Path(cfg["data_dir"])
out_dir = Path(cfg["out_dir"])
out_dir.mkdir(parents=True, exist_ok=True)
saved = []
for bname in cfg["bundles"]:
    bpath = data_dir / bname
    if not bpath.is_file():
        continue
    env = UnityPy.load(str(bpath))
    for obj in env.objects:
        if obj.type.name != "Font":
            continue
        data = obj.read()
        fname = getattr(data, "m_Name", f"font_{obj.path_id}")
        raw = getattr(data, "m_FontData", None)
        if not raw:
            continue
        raw_bytes = bytes(raw)
        ext = ".otf" if raw_bytes[:4] == b"OTTO" else ".ttf"
        out_f = out_dir / f"{fname}{ext}"
        out_f.write_bytes(raw_bytes)
        saved.append({"name": fname, "bundle": bname, "bytes": len(raw_bytes), "file": str(out_f)})

print(json.dumps({"count": len(saved), "fonts": saved}, ensure_ascii=False))
'''


def _run_extractor_worker(worker_code: str, payload: dict[str, Any], extract_hs_dir: str | None) -> dict[str, Any]:
    info = find_extractor(extract_hs_dir)
    py_exe = info.get("venv_python") or sys.executable
    res = subprocess.run(
        [py_exe, "-c", worker_code, json.dumps(payload, ensure_ascii=False)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if res.returncode != 0:
        raise RuntimeError(
            f"extract-hs worker failed (exit {res.returncode}) using {py_exe}:\n{res.stderr.strip() or res.stdout.strip()}"
        )
    # UnityPy may emit warnings to stderr; stdout holds our single JSON line
    lines = [ln.strip() for ln in res.stdout.splitlines() if ln.strip()]
    return json.loads(lines[-1])


def cmd_find_game(args: argparse.Namespace) -> int:
    game_dir = find_game_dir(args.game)
    if not game_dir:
        print(json.dumps({"found": False, "error": "Hearthstone installation not found"}, ensure_ascii=False, indent=2))
        return 1
    data_dir = resolve_data_dir(game_dir)
    bundles = list(data_dir.glob("*.unity3d")) if data_dir.is_dir() else []
    payload = {
        "found": True,
        "game_dir": str(game_dir),
        "data_dir": str(data_dir),
        "unity_version": detect_unity_version(game_dir),
        "bundle_count": len(bundles),
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def cmd_find_extractor(args: argparse.Namespace) -> int:
    info = find_extractor(args.extract_hs)
    game_dir = find_game_dir(args.game)
    if game_dir and info.get("index_db"):
        live_ver = detect_unity_version(game_dir)
        try:
            con = sqlite3.connect(info["index_db"])
            row = con.execute("SELECT value FROM meta WHERE key='signature'").fetchone()
            con.close()
            sig = row[0] if row else ""
            info["index_signature"] = sig
            info["live_unity_version"] = live_ver
            info["index_stale"] = bool(live_ver and sig and live_ver not in sig)
        except sqlite3.Error:
            pass
    print(json.dumps(info, ensure_ascii=False, indent=2))
    return 0 if info.get("repo_dir") or info.get("index_db") else 1


def cmd_search(args: argparse.Namespace) -> int:
    game_dir = find_game_dir(args.game)
    data_dir = resolve_data_dir(game_dir) if game_dir else None
    types = [t.strip() for t in args.type.split(",") if t.strip()] if args.type else ["Texture2D", "Sprite"]

    index_path = Path(args.index) if args.index else find_default_index_db()
    if not index_path or not index_path.is_file():
        print(json.dumps({"error": "No index.db or scan CSV found. Pass --index or run hsextract.py scan."}, ensure_ascii=False, indent=2))
        return 1

    if index_path.suffix.lower() == ".csv":
        hits = search_scan_csv(
            index_path,
            query=args.query,
            asset_types=types,
            bundle_filter=args.bundle,
            limit=args.limit,
            data_dir=data_dir,
        )
    else:
        hits = search_index_db(
            index_path,
            query=args.query,
            asset_types=types,
            bundle_filter=args.bundle,
            min_size=args.min_size,
            limit=args.limit,
            data_dir=data_dir,
        )
    print(json.dumps({"index": str(index_path), "count": len(hits), "hits": hits}, ensure_ascii=False, indent=2))
    return 0


def cmd_extract(args: argparse.Namespace) -> int:
    game_dir = find_game_dir(args.game)
    if not game_dir:
        print(json.dumps({"error": "Hearthstone installation not found. Pass --game."}, ensure_ascii=False, indent=2))
        return 1
    data_dir = resolve_data_dir(game_dir)
    # Expand bundle globs if user passed wildcards like "initial_base_global-8411aad9-texture-3*.unity3d"
    bundles: list[str] = []
    for pat in args.bundle:
        if any(ch in pat for ch in "*?["):
            bundles.extend(sorted(p.name for p in data_dir.glob(pat)))
        else:
            bundles.append(pat)
    if not bundles:
        print(json.dumps({"error": "No matching .unity3d bundles found."}, ensure_ascii=False, indent=2))
        return 1

    payload = {
        "data_dir": str(data_dir),
        "unity_version": detect_unity_version(game_dir),
        "bundles": bundles,
        "out_dir": str(Path(args.out_dir).resolve()),
        "alpha": args.alpha,
        "trim_alpha": args.trim_alpha,
        "types": [t.strip() for t in args.type.split(",") if t.strip()],
        "path_ids": [int(pid) for pid in (args.path_id or [])],
        "match_terms": _parse_query_terms(args.match),
        "contact_sheet": str(Path(args.contact_sheet).resolve()) if args.contact_sheet else None,
    }
    res = _run_extractor_worker(_WORKER_EXTRACT_CODE, payload, args.extract_hs)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def cmd_extract_fonts(args: argparse.Namespace) -> int:
    game_dir = find_game_dir(args.game)
    if not game_dir:
        print(json.dumps({"error": "Hearthstone installation not found. Pass --game."}, ensure_ascii=False, indent=2))
        return 1
    data_dir = resolve_data_dir(game_dir)
    bundles = args.bundle or [
        "essential_base_ruru-content-0.unity3d",
        "essential_base_global-content-0.unity3d",
    ]
    payload = {
        "data_dir": str(data_dir),
        "unity_version": detect_unity_version(game_dir),
        "bundles": bundles,
        "out_dir": str(Path(args.out_dir).resolve()),
    }
    res = _run_extractor_worker(_WORKER_FONTS_CODE, payload, args.extract_hs)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def cmd_split_mask(args: argparse.Namespace) -> int:
    res = combine_split_mask_atlas(
        Path(args.src),
        Path(args.out),
        quadrant=args.quadrant,
        invert_mask=not args.no_invert,
        trim_alpha=not args.no_trim,
        fringe_cutoff=args.fringe_cutoff,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="PSDTeam bridge to local Hearthstone client assets via extract-hs")
    p.add_argument("--game", help="Path to Hearthstone install directory (auto-detected if omitted)")
    p.add_argument("--extract-hs", dest="extract_hs", help="Path to Manacost-Labs/extract-hs checkout")
    sub = p.add_subparsers(dest="cmd", required=True)

    s_game = sub.add_parser("find-game", help="Detect local Hearthstone client and live Unity version")
    s_game.set_defaults(func=cmd_find_game)

    s_ex = sub.add_parser("find-extractor", help="Locate Manacost-Labs/extract-hs, its venv, and index.db")
    s_ex.set_defaults(func=cmd_find_extractor)

    s_search = sub.add_parser("search", help="Search SQLite index.db or hsextract.py scan CSV")
    s_search.add_argument("--index", help="Path to index.db or index.csv (auto-detects index.db if omitted)")
    s_search.add_argument("--query", default="", help="Substring or '|' separated keywords")
    s_search.add_argument("--type", default="Texture2D,Sprite", help="Comma-separated Unity asset types")
    s_search.add_argument("--bundle", default="", help="Bundle filename substring filter")
    s_search.add_argument("--min-size", type=int, default=0, help="Minimum width or height (SQLite index)")
    s_search.add_argument("--limit", type=int, default=50)
    s_search.set_defaults(func=cmd_search)

    s_ext = sub.add_parser("extract", help="Extract Texture2D/Sprite assets via extract-hs with smart alpha handling")
    s_ext.add_argument("--bundle", action="append", required=True, help="Bundle filename or glob pattern (repeatable)")
    s_ext.add_argument("--match", default="", help="Substring or '|' separated name filter")
    s_ext.add_argument("--path-id", action="append", help="Exact Unity path_id filter (repeatable)")
    s_ext.add_argument("--type", default="Texture2D,Sprite", help="Comma-separated Unity asset types")
    s_ext.add_argument("--alpha", choices=("auto", "keep", "drop"), default="auto", help="auto drops mask-alpha to RGB and keeps true transparent RGBA")
    s_ext.add_argument("--trim-alpha", action="store_true", help="Tightly crop transparent margins")
    s_ext.add_argument("--out-dir", required=True, help="Output directory for PNG files")
    s_ext.add_argument("--contact-sheet", help="Optional checkerboard contact sheet JPG path")
    s_ext.set_defaults(func=cmd_extract)

    s_fonts = sub.add_parser("extract-fonts", help="Extract official Hearthstone TTF/OTF fonts (incl. Cyrillic BNT85)")
    s_fonts.add_argument("--bundle", action="append", help="Override font bundle filenames")
    s_fonts.add_argument("--out-dir", required=True, help="Output directory for extracted font files")
    s_fonts.set_defaults(func=cmd_extract_fonts)

    s_split = sub.add_parser("split-mask", help="Reconstruct split RGB + Alpha-Mask atlas into clean RGBA PNG")
    s_split.add_argument("src", help="Input atlas PNG")
    s_split.add_argument("--out", required=True, help="Output RGBA PNG path")
    s_split.add_argument("--quadrant", choices=("full", "top", "bottom"), default="top")
    s_split.add_argument("--no-invert", action="store_true", help="Do not invert the grayscale mask half")
    s_split.add_argument("--no-trim", action="store_true", help="Keep original quadrant canvas without tight alpha crop")
    s_split.add_argument("--fringe-cutoff", type=int, default=18, help="Alpha threshold cutoff to strip white mask fringe")
    s_split.set_defaults(func=cmd_split_mask)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
