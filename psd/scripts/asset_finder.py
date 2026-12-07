#!/usr/bin/env python3
"""Search Hearthstone card full-art (Wiki + HearthstoneJSON) and prepare clean board crops."""

from __future__ import annotations

import argparse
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
) -> list[dict[str, Any]]:
    """Search Hearthstone cards by Russian name, English name, or exact card ID."""
    q = _norm(query)
    if not q:
        return []
    en_by_id = {str(c.get("id", "")): str(c.get("name", "")) for c in (cards_en or []) if c.get("id")}
    matches: list[tuple[int, dict[str, Any]]] = []
    for card in cards_ru:
        cid = str(card.get("id", ""))
        if not cid:
            continue
        if not include_golden and cid.endswith(("_G", "e", "e2")):
            continue
        name_ru = str(card.get("name", ""))
        name_en = en_by_id.get(cid, "")
        nr, ne, nc = _norm(name_ru), _norm(name_en), _norm(cid)
        score = 0
        if q == nc or q == nr or (ne and q == ne):
            score = 100
        elif q in nr or (ne and q in ne) or q in nc:
            score = 60
        if score:
            if card.get("type") in {"MINION", "HERO", "SPELL", "BATTLEGROUND_SPELL"}:
                score += 10
            if card.get("techLevel"):
                score += 5
            matches.append(
                (
                    score,
                    {
                        "id": cid,
                        "name_ru": name_ru,
                        "name_en": name_en,
                        "type": card.get("type"),
                        "set": card.get("set"),
                        "techLevel": card.get("techLevel"),
                        "urls": art_urls_for_id(cid),
                    },
                )
            )
    matches.sort(key=lambda item: (-item[0], item[1]["id"]))
    return [row for _, row in matches[:limit]]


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


def query_wiki_full_art(en_name: str, *, min_side: int = 600) -> dict[str, Any] | None:
    """Query hearthstone.wiki.gg MediaWiki API (Battlegrounds + card pages + File search) for native full art."""
    clean_name = en_name.strip()
    if not clean_name:
        return None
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

    # 2. Also run File namespace search for alternate names (e.g. `Eliza Goreblade full.jpg`)
    params = urllib.parse.urlencode(
        {
            "action": "query",
            "list": "search",
            "srsearch": f"{clean_name} full",
            "srnamespace": "6",
            "srlimit": "6",
            "format": "json",
        }
    )
    data = json.loads(_http_get_bytes(f"{WIKI_API_URL}?{params}", timeout=20).decode("utf-8"))
    for item in data.get("query", {}).get("search", []):
        t = str(item.get("title", ""))
        if t and t not in titles:
            titles.append(t)
    if not titles:
        return None
    info_params = urllib.parse.urlencode(
        {
            "action": "query",
            "titles": "|".join(titles[:15]),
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
    return best[0][1] if best else None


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
    )
    print(json.dumps({"query": args.query, "count": len(results), "matches": results}, ensure_ascii=False, indent=2))
    return 0


def cmd_fetch_art(args: argparse.Namespace) -> int:
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cid = args.card_id.strip()
    saved: dict[str, Any] = {"card_id": cid, "source": None, "path": None}

    if args.en_name and not args.skip_wiki:
        hit = query_wiki_full_art(args.en_name)
        if hit:
            ext = ".png" if hit["url"].lower().split("?")[0].endswith(".png") else ".jpg"
            dest = out_dir / f"{cid}_wiki_full{ext}"
            dest.write_bytes(_http_get_bytes(hit["url"], timeout=45))
            saved.update({"source": hit["source"], "url": hit["url"], "path": str(dest), "bytes": dest.stat().st_size})
            print(json.dumps(saved, ensure_ascii=False, indent=2))
            return 0

    urls = art_urls_for_id(cid)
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
    p_s.set_defaults(func=cmd_search)

    p_f = sub.add_parser("fetch-art", help="Download best available card full art (Wiki full -> HSJSON orig/512x)")
    p_f.add_argument("card_id", help="Hearthstone card ID (e.g. BE_017, BG37_173)")
    p_f.add_argument("--en-name", help="English card name for hearthstone.wiki.gg full-art lookup")
    p_f.add_argument("--out-dir", required=True, help="Output directory")
    p_f.add_argument("--skip-wiki", action="store_true", help="Go directly to art.hearthstonejson.com")
    p_f.add_argument("--trim-letterbox", action="store_true", help="Auto-trim white sidebars on HSJSON orig PNG")
    p_f.set_defaults(func=cmd_fetch_art)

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
