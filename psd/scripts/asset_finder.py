#!/usr/bin/env python3
"""Search Hearthstone card full-art (Wiki + HearthstoneJSON) and prepare clean board crops."""

from __future__ import annotations

import argparse
import base64
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

HSJSON_RU_URL = "https://api.hearthstonejson.com/v1/latest/ruRU/cards.json"
HSJSON_EN_URL = "https://api.hearthstonejson.com/v1/latest/enUS/cards.json"
WIKI_API_URL = "https://hearthstone.wiki.gg/api.php"
USER_AGENT = "ManacostPSDTeam/1.0"


def art_urls_for_id(card_id: str) -> dict[str, str]:
    """Return canonical HearthstoneJSON artwork & Russian render URLs for a card ID."""
    cid = card_id.strip()
    return {
        "orig_png": f"https://art.hearthstonejson.com/v1/orig/{cid}.png",
        "square_512_jpg": f"https://art.hearthstonejson.com/v1/512x/{cid}.jpg",
        "render_ru_png": f"https://art.hearthstonejson.com/v1/render/latest/ruRU/512x/{cid}.png",
        "render_en_png": f"https://art.hearthstonejson.com/v1/render/latest/enUS/512x/{cid}.png",
        "render_bgs_ru_png": f"https://art.hearthstonejson.com/v1/bgs/latest/ruRU/512x/{cid}.png",
        "render_bgs_en_png": f"https://art.hearthstonejson.com/v1/bgs/latest/enUS/512x/{cid}.png",
    }


def _norm(text: str) -> str:
    return text.lower().replace("’", "'").replace("ё", "е").strip()


def search_cards(
    query: str,
    cards_ru: list[dict[str, Any]],
    cards_en: list[dict[str, Any]] | None = None,
    *,
    limit: int = 10,
    include_golden: bool = False,
    bg_pool_only: bool = False,
    race: str | None = None,
) -> list[dict[str, Any]]:
    """Search Hearthstone cards by Russian name, English name, or exact card ID.

    Pass ``bg_pool_only=True`` (and optional ``race='ABERRATION'|'BEAST'|...``) to restrict
    results strictly to minions/spells currently active in the live Battlegrounds pool
    (prevents rotated cards from sneaking onto current-season covers).
    """
    q = _norm(query)
    wildcard = q in {"", "*"}
    if wildcard and not bg_pool_only and not race:
        return []
    want_race = race.strip().upper() if race else None
    en_by_id = {str(c.get("id", "")): str(c.get("name", "")) for c in (cards_en or []) if c.get("id")}
    matches: list[tuple[int, int, dict[str, Any]]] = []
    for card in cards_ru:
        cid = str(card.get("id", ""))
        if not cid:
            continue
        if not include_golden and cid.endswith(("_G", "e", "e2")):
            continue
        in_bg_pool = bool(card.get("isBattlegroundsPoolMinion") or card.get("isBattlegroundsPoolSpell"))
        if bg_pool_only and not in_bg_pool:
            continue
        races = [str(r).upper() for r in (card.get("races") or ([card["race"]] if card.get("race") else []))]
        if want_race and want_race not in races:
            continue
        name_ru = str(card.get("name", ""))
        name_en = en_by_id.get(cid, "")
        nr, ne, nc = _norm(name_ru), _norm(name_en), _norm(cid)
        score = 0
        if wildcard:
            score = 50
        elif q == nc or q == nr or (ne and q == ne):
            score = 100
        elif q in nr or (ne and q in ne) or q in nc:
            score = 60
        if score:
            if card.get("type") in {"MINION", "HERO", "SPELL", "BATTLEGROUND_SPELL"}:
                score += 10
            if card.get("techLevel"):
                score += 5
            if in_bg_pool:
                score += 15
            tier = int(card.get("techLevel") or 0)
            matches.append(
                (
                    score,
                    tier,
                    {
                        "id": cid,
                        "name_ru": name_ru,
                        "name_en": name_en,
                        "type": card.get("type"),
                        "set": card.get("set"),
                        "techLevel": card.get("techLevel"),
                        "races": races,
                        "in_bg_pool": in_bg_pool,
                        "urls": art_urls_for_id(cid),
                    },
                )
            )
    matches.sort(key=lambda item: (-item[0], -item[1], item[2]["id"]))
    return [row for _, _, row in matches[:limit]]


def _http_get_bytes(url: str, timeout: int = 30) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _load_or_fetch_catalog(explicit: str | None, url: str, cache_dir: Path, filename: str) -> list[dict[str, Any]]:
    if explicit:
        return json.loads(Path(explicit).read_text(encoding="utf-8"))
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached = cache_dir / filename
    if not cached.is_file():
        cached.write_bytes(_http_get_bytes(url, timeout=60))
    return json.loads(cached.read_text(encoding="utf-8"))


def query_wiki_full_art_candidates(
    en_name: str,
    *,
    card_id: str | None = None,
    min_side: int = 600,
) -> list[dict[str, Any]]:
    """Return ranked candidate native full-art files from hearthstone.wiki.gg (largest first)."""
    clean_name = en_name.strip()
    if not clean_name:
        return []
    titles: list[str] = []

    # 1. Inspect actual Wiki pages (`Battlegrounds/<name>` and `<name>`) so reused full-arts
    #    like `LT24_019H_01_full.jpg` or `Sunken_Defector_full.jpg` are discovered automatically.
    page_params = urllib.parse.urlencode(
        {
            "action": "query",
            "titles": f"Battlegrounds/{clean_name}|{clean_name}",
            "prop": "images",
            "imlimit": "max",
            "redirects": "1",
            "format": "json",
        }
    )
    try:
        page_data = json.loads(_http_get_bytes(f"{WIKI_API_URL}?{page_params}", timeout=20).decode("utf-8"))
        for pg in page_data.get("query", {}).get("pages", {}).values():
            for img in pg.get("images", []):
                t = str(img.get("title", ""))
                if "full" in t.lower() and t not in titles:
                    titles.append(t)
    except Exception:
        pass

    # 2. Also search File namespace by card name (and card_id if supplied)
    queries = [f"{clean_name} full"]
    if card_id and card_id.strip():
        queries.append(f"{card_id.strip()} full")
    for srq in queries:
        params = urllib.parse.urlencode(
            {
                "action": "query",
                "list": "search",
                "srsearch": srq,
                "srnamespace": "6",
                "srlimit": "8",
                "format": "json",
            }
        )
        try:
            data = json.loads(_http_get_bytes(f"{WIKI_API_URL}?{params}", timeout=20).decode("utf-8"))
            for item in data.get("query", {}).get("search", []):
                t = str(item.get("title", ""))
                if t and t not in titles:
                    titles.append(t)
        except Exception:
            pass
    if not titles:
        return []
    info_params = urllib.parse.urlencode(
        {
            "action": "query",
            "titles": "|".join(titles[:20]),
            "prop": "imageinfo",
            "iiprop": "url|size|mime",
            "format": "json",
        }
    )
    info = json.loads(_http_get_bytes(f"{WIKI_API_URL}?{info_params}", timeout=20).decode("utf-8"))
    best: list[tuple[int, dict[str, Any]]] = []
    for pid, page in info.get("query", {}).get("pages", {}).items():
        if pid == "-1" or not page.get("imageinfo"):
            continue
        ii = page["imageinfo"][0]
        w, h = int(ii.get("width", 0)), int(ii.get("height", 0))
        if max(w, h) >= min_side and "full" in page.get("title", "").lower():
            best.append(
                (
                    w * h,
                    {
                        "source": "hearthstone.wiki.gg",
                        "title": page["title"],
                        "width": w,
                        "height": h,
                        "url": ii["url"],
                    },
                )
            )
    best.sort(key=lambda item: -item[0])
    return [row for _, row in best]


def query_wiki_full_art(en_name: str, *, min_side: int = 600) -> dict[str, Any] | None:
    """Query hearthstone.wiki.gg MediaWiki API (Battlegrounds + card pages + File search) for native full art."""
    cands = query_wiki_full_art_candidates(en_name, min_side=min_side)
    return cands[0] if cands else None


def _trim_pil_white(im: Any, thresh: int = 242) -> Any:
    rgb = im.convert("RGB")
    w, h = rgb.size
    data = rgb.tobytes()
    min_x, min_y, max_x, max_y = w, h, -1, -1
    for y in range(h):
        off = y * w * 3
        for x in range(w):
            i = off + x * 3
            if data[i] < thresh or data[i + 1] < thresh or data[i + 2] < thresh:
                if x < min_x:
                    min_x = x
                if x > max_x:
                    max_x = x
                if y < min_y:
                    min_y = y
                if y > max_y:
                    max_y = y
    if max_x >= min_x and max_y >= min_y:
        return rgb.crop((min_x, min_y, max_x + 1, max_y + 1))
    return rgb


def compute_art_similarity(ref_bytes: bytes, cand_bytes: bytes) -> float:
    """Compute best normalized RGB Pearson correlation [-1..1] between a 512x card art and a candidate full-art.

    Tests multiple aspect/crop windows so wider or taller studio paintings with copyright footers
    still score >= 0.65, while mismatched Wiki cards (e.g. Eliza Goreblade vs Dread Admiral Eliza)
    score far lower and are rejected automatically.
    """
    import io
    import math
    from PIL import Image

    with Image.open(io.BytesIO(ref_bytes)) as r_im:
        ref = _trim_pil_white(r_im)
    with Image.open(io.BytesIO(cand_bytes)) as c_im:
        cand = _trim_pil_white(c_im)

    rw, rh = ref.size
    cw, ch = cand.size
    # Use central 88% of ref to ignore card-edge shading
    ref_core = ref.crop((int(rw * 0.06), int(rh * 0.06), max(1, int(rw * 0.94)), max(1, int(rh * 0.94))))
    ref_vec = [float(b) for b in ref_core.resize((16, 16), Image.Resampling.BILINEAR).tobytes()]
    rm = sum(ref_vec) / len(ref_vec)
    rc = [v - rm for v in ref_vec]
    rnorm = math.sqrt(sum(v * v for v in rc)) or 1.0

    # Test full + top/center windows on candidate (studio paintings often extend below or around the card crop)
    windows = [
        (0.0, 0.0, 1.0, 1.0),
        (0.04, 0.04, 0.96, 0.92),
        (0.08, 0.02, 0.92, 0.84),
        (0.12, 0.08, 0.88, 0.88),
        (0.0, 0.0, 1.0, 0.78),
    ]
    best_score = -1.0
    for fx0, fy0, fx1, fy1 in windows:
        crop = cand.crop((int(cw * fx0), int(ch * fy0), max(1, int(cw * fx1)), max(1, int(ch * fy1))))
        # Fit-aspect window matching ref_core aspect ratio inside crop
        target_ar = ref_core.width / max(1.0, float(ref_core.height))
        cur_ar = crop.width / max(1.0, float(crop.height))
        if cur_ar > target_ar * 1.05:
            nw = int(round(crop.height * target_ar))
            x0 = max(0, (crop.width - nw) // 2)
            sub_crops = [crop, crop.crop((x0, 0, x0 + nw, crop.height))]
        elif cur_ar < target_ar * 0.95:
            nh = int(round(crop.width / target_ar))
            sub_crops = [
                crop,
                crop.crop((0, 0, crop.width, min(crop.height, nh))),
                crop.crop((0, max(0, (crop.height - nh) // 2), crop.width, min(crop.height, (crop.height + nh) // 2))),
            ]
        else:
            sub_crops = [crop]
        for sc in sub_crops:
            c_vec = [float(b) for b in sc.resize((16, 16), Image.Resampling.BILINEAR).tobytes()]
            cm = sum(c_vec) / len(c_vec)
            cc = [v - cm for v in c_vec]
            cnorm = math.sqrt(sum(v * v for v in cc)) or 1.0
            corr = sum(a * b for a, b in zip(rc, cc)) / (rnorm * cnorm)
            mae = sum(abs(a - b) for a, b in zip(ref_vec, c_vec)) / (len(ref_vec) * 255.0)
            score = corr - max(0.0, mae - 0.14) * 1.4
            if score > best_score:
                best_score = score
    return round(float(best_score), 4)


def trim_white_letterbox(src: Path, dst: Path, threshold: int = 245) -> tuple[int, int]:
    """Remove white sidebars from HearthstoneJSON orig PNGs so Select Subject cuts cleanly."""
    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("--trim-letterbox requires Pillow (PIL)") from exc
    with Image.open(src) as im:
        rgb = im.convert("RGB")
        w, h = rgb.size
        pix = rgb.load()
        min_x, min_y, max_x, max_y = w, h, -1, -1
        for y in range(h):
            for x in range(w):
                r, g, b = pix[x, y]
                if min(r, g, b) < threshold:
                    if x < min_x:
                        min_x = x
                    if x > max_x:
                        max_x = x
                    if y < min_y:
                        min_y = y
                    if y > max_y:
                        max_y = y
        cropped = im.crop((min_x, min_y, max_x + 1, max_y + 1)) if max_x >= min_x else im
        cropped.save(dst)
        return cropped.size


def crop_board_screenshot(
    src: Path,
    dst: Path,
    *,
    box_frac: tuple[float, float, float, float] = (0.175, 0.175, 0.685, 0.855),
    target_size: tuple[int, int] = (1176, 597),
    bias_y: int = -15,
) -> dict[str, Any]:
    """Crop a 16:9 Hearthstone/Battlegrounds screenshot to a clean overlay-free board canvas."""
    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("crop-board requires Pillow (PIL)") from exc
    x0f, y0f, x1f, y1f = box_frac
    if not (0.0 <= x0f < x1f <= 1.0 and 0.0 <= y0f < y1f <= 1.0):
        raise ValueError("box_frac must satisfy 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1")
    tw, th = target_size
    dst.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        bw, bh = im.size
        crop_px = (int(bw * x0f), int(bh * y0f), int(bw * x1f), int(bh * y1f))
        board = im.convert("RGB").crop(crop_px)
        scale = max(tw / board.width, th / board.height)
        nw, nh = int(round(board.width * scale)), int(round(board.height * scale))
        resized = board.resize((nw, nh), Image.Resampling.LANCZOS)
        cx = (nw - tw) // 2
        cy = max(0, min(nh - th, (nh - th) // 2 + bias_y))
        final = resized.crop((cx, cy, cx + tw, cy + th))
        final.save(dst)
    return {
        "source": str(src),
        "source_size": [bw, bh],
        "crop_px": list(crop_px),
        "output": str(dst),
        "output_size": [tw, th],
    }


def cmd_search(args: argparse.Namespace) -> int:
    cache_dir = Path(args.cache_dir)
    cards_ru = _load_or_fetch_catalog(args.cards_ru, HSJSON_RU_URL, cache_dir, "cards.ruRU.json")
    cards_en = None
    if args.cards_en or not args.no_en:
        try:
            cards_en = _load_or_fetch_catalog(args.cards_en, HSJSON_EN_URL, cache_dir, "cards.enUS.json")
        except Exception:
            cards_en = None
    results = search_cards(
        args.query,
        cards_ru,
        cards_en,
        limit=args.limit,
        include_golden=args.include_golden,
        bg_pool_only=args.bg_pool_only,
        race=args.race,
    )
    print(json.dumps({"query": args.query, "count": len(results), "matches": results}, ensure_ascii=False, indent=2))
    return 0


def cmd_fetch_art(args: argparse.Namespace) -> int:
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cid = args.card_id.strip()
    saved: dict[str, Any] = {"card_id": cid, "source": None, "path": None}
    urls = art_urls_for_id(cid)

    if args.en_name and not args.skip_wiki:
        ref_bytes: bytes | None = None
        if not getattr(args, "no_verify", False):
            try:
                ref_bytes = _http_get_bytes(urls["square_512_jpg"], timeout=20)
            except Exception:
                ref_bytes = None
        min_sim = float(getattr(args, "min_similarity", 0.48))
        rejected: list[dict[str, Any]] = []
        for hit in query_wiki_full_art_candidates(args.en_name, card_id=cid):
            try:
                payload = _http_get_bytes(hit["url"], timeout=45)
            except Exception:
                continue
            sim_score: float | None = None
            if ref_bytes is not None:
                try:
                    sim_score = compute_art_similarity(ref_bytes, payload)
                except Exception:
                    sim_score = None
                if sim_score is not None and sim_score < min_sim:
                    rejected.append({"title": hit["title"], "similarity": sim_score})
                    continue
            ext = ".png" if hit["url"].lower().split("?")[0].endswith(".png") else ".jpg"
            dest = out_dir / f"{cid}_wiki_full{ext}"
            dest.write_bytes(payload)
            saved.update(
                {
                    "source": hit["source"],
                    "title": hit["title"],
                    "width": hit["width"],
                    "height": hit["height"],
                    "url": hit["url"],
                    "path": str(dest),
                    "bytes": dest.stat().st_size,
                    "verified_similarity": sim_score,
                    "rejected_candidates": rejected,
                }
            )
            print(json.dumps(saved, ensure_ascii=False, indent=2))
            return 0
        if rejected:
            saved["rejected_candidates"] = rejected

    for key, ext in [("orig_png", ".png"), ("square_512_jpg", ".jpg")]:
        try:
            payload = _http_get_bytes(urls[key], timeout=30)
            if len(payload) < 2000:
                continue
            dest = out_dir / f"{cid}_{key}{ext}"
            dest.write_bytes(payload)
            trimmed_size = None
            if args.trim_letterbox and key == "orig_png":
                trimmed_size = list(trim_white_letterbox(dest, dest))
            saved.update(
                {
                    "source": f"art.hearthstonejson.com:{key}",
                    "url": urls[key],
                    "path": str(dest),
                    "bytes": dest.stat().st_size,
                    "trimmed_size": trimmed_size,
                }
            )
            print(json.dumps(saved, ensure_ascii=False, indent=2))
            return 0
        except Exception:
            continue
    print(json.dumps({"ok": False, "card_id": cid, "error": "no artwork found"}, ensure_ascii=False), file=sys.stderr)
    return 1


_FORMAT_NAMES = {1: "Wild", 2: "Standard", 3: "Classic", 4: "Twist"}


def decode_deckstring(code: str) -> dict[str, Any]:
    """Decode a Hearthstone deckstring (AAEC... / AAEBA...) into format, hero dbfIds, and (dbfId, count) pairs."""
    cleaned = code.strip()
    for line in cleaned.splitlines():
        s = line.strip()
        if s and not s.startswith("#") and len(s) >= 24:
            cleaned = s
            break
    raw = base64.b64decode(cleaned)
    idx = 0

    def _varint() -> int:
        nonlocal idx
        res, shift = 0, 0
        while idx < len(raw):
            b = raw[idx]
            idx += 1
            res |= (b & 0x7F) << shift
            if not (b & 0x80):
                return res
            shift += 7
        raise ValueError("Unexpected EOF while reading deckstring varint")

    reserved = _varint()
    version = _varint()
    if reserved != 0 or version != 1:
        raise ValueError(f"Unsupported deckstring header: reserved={reserved}, version={version}")
    fmt_id = _varint()
    n_heroes = _varint()
    heroes = [_varint() for _ in range(n_heroes)]
    cards: list[tuple[int, int]] = []
    for count in (1, 2):
        n = _varint()
        for _ in range(n):
            cards.append((_varint(), count))
    n_many = _varint()
    for _ in range(n_many):
        dbf = _varint()
        cnt = _varint()
        cards.append((dbf, cnt))
    sideboards: list[dict[str, int]] = []
    if idx < len(raw) and _varint() == 1:
        for count in (1, 2):
            n = _varint()
            for _ in range(n):
                sideboards.append({"dbfId": _varint(), "ownerDbfId": _varint(), "count": count})
        n_many_sb = _varint()
        for _ in range(n_many_sb):
            dbf = _varint()
            owner = _varint()
            cnt = _varint()
            sideboards.append({"dbfId": dbf, "ownerDbfId": owner, "count": cnt})
    return {
        "format_id": fmt_id,
        "format": _FORMAT_NAMES.get(fmt_id, f"Format({fmt_id})"),
        "hero_dbf_ids": heroes,
        "cards": [{"dbfId": dbf, "count": cnt} for dbf, cnt in cards],
        "sideboards": sideboards,
    }


def cmd_decode_deck(args: argparse.Namespace) -> int:
    decoded = decode_deckstring(args.deck_code)
    cache_dir = Path(args.cache_dir)
    cards_ru = _load_or_fetch_catalog(args.cards_ru, HSJSON_RU_URL, cache_dir, "cards.ruRU.json")
    cards_en = None if args.no_en else _load_or_fetch_catalog(args.cards_en, HSJSON_EN_URL, cache_dir, "cards.enUS.json")
    ru_by_dbf = {int(c["dbfId"]): c for c in cards_ru if c.get("dbfId") is not None}
    en_by_id = {str(c.get("id", "")): str(c.get("name", "")) for c in (cards_en or []) if c.get("id")}

    heroes = []
    for h_dbf in decoded["hero_dbf_ids"]:
        hc = ru_by_dbf.get(h_dbf, {})
        hid = str(hc.get("id", ""))
        heroes.append({"dbfId": h_dbf, "id": hid, "name_ru": hc.get("name"), "name_en": en_by_id.get(hid), "cardClass": hc.get("cardClass")})

    rarity_order = {"LEGENDARY": 0, "EPIC": 1, "RARE": 2, "COMMON": 3, "FREE": 4}
    resolved_cards = []
    for entry in decoded["cards"]:
        dbf = entry["dbfId"]
        c = ru_by_dbf.get(dbf, {})
        cid = str(c.get("id", ""))
        resolved_cards.append(
            {
                "count": entry["count"],
                "dbfId": dbf,
                "id": cid,
                "name_ru": c.get("name"),
                "name_en": en_by_id.get(cid),
                "cost": c.get("cost"),
                "rarity": c.get("rarity"),
                "type": c.get("type"),
                "set": c.get("set"),
                "cardClass": c.get("cardClass"),
                "races": c.get("races") or ([c["race"]] if c.get("race") else []),
                "urls": art_urls_for_id(cid) if cid else None,
            }
        )
    resolved_cards.sort(key=lambda r: (rarity_order.get(str(r.get("rarity") or ""), 9), int(r.get("cost") or 0), str(r.get("id") or "")))
    out = {
        "format": decoded["format"],
        "format_id": decoded["format_id"],
        "heroes": heroes,
        "card_count": sum(int(c["count"]) for c in resolved_cards),
        "cards": resolved_cards,
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def cmd_crop_board(args: argparse.Namespace) -> int:
    parts = [float(v.strip()) for v in args.box.split(",")]
    if len(parts) != 4:
        print("error: --box requires x0,y0,x1,y1 fractions", file=sys.stderr)
        return 2
    res = crop_board_screenshot(
        Path(args.input),
        Path(args.out),
        box_frac=(parts[0], parts[1], parts[2], parts[3]),
        target_size=(args.width, args.height),
        bias_y=args.bias_y,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="PSDTeam Hearthstone art & screenshot sourcing helper")
    sub = parser.add_subparsers(dest="command", required=True)

    p_s = sub.add_parser("search", help="Search Hearthstone cards by RU/EN name or card ID")
    p_s.add_argument("query", help="Russian/English card name or ID")
    p_s.add_argument("--cards-ru", help="Local cards.ruRU.json path (skips download)")
    p_s.add_argument("--cards-en", help="Local cards.enUS.json path (skips download)")
    p_s.add_argument("--no-en", action="store_true", help="Skip fetching enUS catalog")
    p_s.add_argument("--cache-dir", default=str(Path.home() / ".cache" / "manacost-psd"), help="Cache directory")
    p_s.add_argument("--limit", type=int, default=10, help="Max matches")
    p_s.add_argument("--include-golden", action="store_true", help="Include _G / enchantment variants")
    p_s.add_argument("--bg-pool-only", action="store_true", help="Only return cards currently active in the live Battlegrounds pool")
    p_s.add_argument("--race", help="Optional creature type filter (e.g. ABERRATION, BEAST, DRAGON, MECHANICAL, PIRATE, UNDEAD)")
    p_s.set_defaults(func=cmd_search)

    p_f = sub.add_parser("fetch-art", help="Download best available card full art (verified Wiki full -> HSJSON orig/512x)")
    p_f.add_argument("card_id", help="Hearthstone card ID (e.g. BE_017, BG37_173)")
    p_f.add_argument("--en-name", help="English card name for hearthstone.wiki.gg full-art lookup")
    p_f.add_argument("--out-dir", required=True, help="Output directory")
    p_f.add_argument("--skip-wiki", action="store_true", help="Go directly to art.hearthstonejson.com")
    p_f.add_argument("--no-verify", action="store_true", help="Skip visual similarity check against canonical 512x art")
    p_f.add_argument("--min-similarity", type=float, default=0.48, help="Minimum visual match score for Wiki art (default 0.48)")
    p_f.add_argument("--trim-letterbox", action="store_true", help="Auto-trim white sidebars on HSJSON orig PNG")
    p_f.set_defaults(func=cmd_fetch_art)

    p_d = sub.add_parser("decode-deck", help="Decode a Hearthstone deckstring (AAEC.../AAEBA...) into current card IDs, RU/EN names & art URLs")
    p_d.add_argument("deck_code", help="Hearthstone deckstring code")
    p_d.add_argument("--cards-ru", help="Local cards.ruRU.json path (skips download)")
    p_d.add_argument("--cards-en", help="Local cards.enUS.json path (skips download)")
    p_d.add_argument("--no-en", action="store_true", help="Skip fetching enUS catalog")
    p_d.add_argument("--cache-dir", default=str(Path.home() / ".cache" / "manacost-psd"), help="Cache directory")
    p_d.set_defaults(func=cmd_decode_deck)

    p_c = sub.add_parser("crop-board", help="Crop a 16:9 game screenshot cleanly to 1176x597 board canvas")
    p_c.add_argument("input", help="Source screenshot (.png/.jpg/.webp)")
    p_c.add_argument("--out", required=True, help="Output cropped .png")
    p_c.add_argument("--box", default="0.175,0.175,0.685,0.855", help="Crop fractions x0,y0,x1,y1")
    p_c.add_argument("--width", type=int, default=1176, help="Output width (default 1176)")
    p_c.add_argument("--height", type=int, default=597, help="Output height (default 597)")
    p_c.add_argument("--bias-y", type=int, default=-15, help="Vertical center bias in px (default -15)")
    p_c.set_defaults(func=cmd_crop_board)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
