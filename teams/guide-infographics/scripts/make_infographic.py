#!/usr/bin/env python3
"""Generate clean, non-parchment editorial Hearthstone guide SVGs (920px wide).

Supports four layouts matching kolodahearthstone.com editorial guides:
  - mulligan: featured keep/tech top cards + detailed 2-column bottom cards + rule bar
  - columns:  2 or 3 themed vertical columns (disruption, discover tiers, packages)
  - combos:   2-column chain/pair showcase + optional 3-card bottom strip (e.g. E.T.C.)
  - matchups: 2-column grid of opponent matchup cards with class icons and key card circles

Pure Python standard library; runs both inside the ManacostTeam checkout and from
an unpacked portable skill ZIP under `python -S`.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import tempfile
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from html import escape
from pathlib import Path
from typing import Any

WIDTH = 920
MARGIN = 16
CONTENT_W = WIDTH - MARGIN * 2  # 888

CLASS_PALETTES: dict[str, dict[str, str | None]] = {
    "shaman": {"primary": "#163B50", "accent": "#1E5573", "icon": "class-shaman.png"},
    "warlock": {"primary": "#3B1E4A", "accent": "#5D2E73", "icon": "class-warlock.png"},
    "warrior": {"primary": "#54211D", "accent": "#7A322B", "icon": "class-warrior.png"},
    "priest": {"primary": "#353D4B", "accent": "#525E73", "icon": "class-priest.png"},
    "druid": {"primary": "#3D2B1F", "accent": "#634632", "icon": "class-druid.png"},
    "rogue": {"primary": "#2B3036", "accent": "#47505A", "icon": "class-rogue.png"},
    "mage": {"primary": "#1B3A5C", "accent": "#2B5A8C", "icon": "class-mage.png"},
    "paladin": {"primary": "#574118", "accent": "#806024", "icon": "class-paladin.png"},
    "hunter": {"primary": "#1F422B", "accent": "#2E6340", "icon": "class-hunter.png"},
    "demonhunter": {
        "primary": "#163F34",
        "accent": "#226150",
        "icon": "class-demonhunter.png",
    },
    "deathknight": {
        "primary": "#1E3342",
        "accent": "#2E4E66",
        "icon": "class-deathknight.png",
    },
    "neutral": {"primary": "#3A342E", "accent": "#5A5148", "icon": None},
}

GOLD = "#C89B3C"
GOLD_DARK = "#6B4E1B"
CREAM = "#FAF7F0"
CARD_BG = "#FAF7F1"
SOFT_BG = "#F0EAE0"
BORDER = "#CEC4B1"
INK = "#241D17"
MUTED = "#5E5449"
CAPTION = "#8A7F70"
GREEN = "#2B6E44"
RED = "#9E3629"

FONT_SERIF = "Georgia,Times New Roman,serif"
FONT_SANS = "Segoe UI,Arial,sans-serif"
FONT_MONO = "Consolas,Courier New,monospace"

ART_URL_TEMPLATE = "https://art.hearthstonejson.com/v1/256x/{card_id}.jpg"
CARD_ID_RE = re.compile(r"^[A-Za-z0-9_]+$")


def resolve_assets_dir(explicit: Path | None = None) -> Path:
    if explicit is not None:
        if not explicit.is_dir():
            raise ValueError(f"assets directory not found: {explicit}")
        return explicit
    script_dir = Path(__file__).resolve().parent
    candidates = [
        script_dir.parent / "assets",
        script_dir.parents[2] / "svg" / "hearthstone-svg-charts" / "assets",
    ]
    for candidate in candidates:
        if (candidate / "mana.png").is_file():
            return candidate
    raise ValueError(
        "could not locate bundled class/mana assets; pass --assets-dir explicitly"
    )


def file_data_uri(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".png":
        mime = "image/png"
    elif suffix in {".jpg", ".jpeg"}:
        mime = "image/jpeg"
    elif suffix == ".webp":
        mime = "image/webp"
    else:
        raise ValueError(f"unsupported image format: {path.name}")
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def as_lines(value: str | list[str] | None) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return value
    raise ValueError("text field must be a string or list of strings")


def estimate_ribbon_width(label: str, min_width: int = 160, max_width: int = 620) -> int:
    # Uppercase Cyrillic bold 12.5px averages ~8.8px/char + 36px padding for slanted edge.
    estimated = int(len(label) * 9.1 + 42)
    return max(min_width, min(max_width, estimated))


class AssetStore:
    """Loads bundled icons and card art (local cache or HearthstoneJSON 256x256)."""

    def __init__(
        self,
        assets_dir: Path,
        art_dir: Path | None = None,
        *,
        allow_fetch: bool = True,
    ) -> None:
        self.assets_dir = assets_dir
        self.art_dir = art_dir
        self.allow_fetch = allow_fetch
        self._icon_defs: dict[str, str] = {}
        self._art_defs: list[str] = []
        self._art_counter = 0

    def ensure_icon(self, sym_id: str, filename: str) -> str:
        if sym_id not in self._icon_defs:
            path = self.assets_dir / filename
            if not path.is_file():
                raise ValueError(f"missing icon asset: {path}")
            uri = file_data_uri(path)
            self._icon_defs[sym_id] = (
                f'    <symbol id="{sym_id}" viewBox="0 0 100 100">\n'
                f'      <image width="100" height="100" href="{uri}"/>\n'
                f"    </symbol>"
            )
        return sym_id

    def ensure_class_icon(self, hs_class: str) -> str | None:
        palette = CLASS_PALETTES.get(hs_class)
        if palette is None:
            raise ValueError(
                f"unknown class '{hs_class}'; valid: {', '.join(sorted(CLASS_PALETTES))}"
            )
        icon_file = palette["icon"]
        if not icon_file:
            return None
        return self.ensure_icon(f"ico-{hs_class}", icon_file)

    def ensure_mana_icon(self) -> str:
        return self.ensure_icon("ico-mana", "mana.png")

    def _resolve_card_art_path(self, card_id: str) -> Path:
        if not isinstance(card_id, str) or not CARD_ID_RE.fullmatch(card_id):
            raise ValueError(f"invalid card_id: {card_id!r}")
        if self.art_dir is not None:
            for ext in (".jpg", ".jpeg", ".png", ".webp"):
                candidate = self.art_dir / f"{card_id}{ext}"
                if candidate.is_file() and candidate.stat().st_size > 0:
                    return candidate
        if not self.allow_fetch:
            raise ValueError(
                f"card art for '{card_id}' not found in {self.art_dir} (--no-fetch enabled)"
            )
        target_dir = self.art_dir
        if target_dir is None:
            target_dir = Path(tempfile.gettempdir()) / "manacost-guide-infographics-art"
        target_dir.mkdir(parents=True, exist_ok=True)
        cached = target_dir / f"{card_id}.jpg"
        if cached.is_file() and cached.stat().st_size > 0:
            return cached
        url = ART_URL_TEMPLATE.format(card_id=card_id)
        request = urllib.request.Request(
            url, headers={"User-Agent": "ManacostGuideInfographics/1.0"}
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                payload = response.read()
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ValueError(f"failed to fetch art for '{card_id}': {exc}") from exc
        if not payload:
            raise ValueError(f"empty art response for '{card_id}'")
        cached.write_bytes(payload)
        return cached

    def add_card_art(
        self,
        card_id: str,
        w: int,
        h: int,
        *,
        rx: int = 4,
        circle: bool = False,
        zoom: float = 1.26,
    ) -> str:
        path = self._resolve_card_art_path(card_id)
        uri = file_data_uri(path)
        self._art_counter += 1
        art_id = f"art-{self._art_counter}"
        clip_id = f"clip-{art_id}"
        if circle:
            r = w / 2
            clip = f'<circle cx="{r:.1f}" cy="{r:.1f}" r="{r:.1f}"/>'
        else:
            clip = f'<rect width="{w}" height="{h}" rx="{rx}"/>'
        zw = w * zoom
        zh = h * zoom
        ox = -(zw - w) / 2
        oy = -(zh - h) / 2
        self._art_defs.append(
            f'    <image id="{art_id}" x="{ox:.1f}" y="{oy:.1f}" width="{zw:.1f}" '
            f'height="{zh:.1f}" preserveAspectRatio="xMidYMid slice" href="{uri}"/>\n'
            f'    <clipPath id="{clip_id}">{clip}</clipPath>'
        )
        return art_id

    def render_defs(self) -> list[str]:
        return [*self._icon_defs.values(), *self._art_defs]


def resolve_palette(spec: dict[str, Any]) -> tuple[str, str, str]:
    hs_class = str(spec.get("class", "neutral")).strip().lower()
    if hs_class not in CLASS_PALETTES:
        raise ValueError(
            f"unknown class '{hs_class}'; valid: {', '.join(sorted(CLASS_PALETTES))}"
        )
    base = CLASS_PALETTES[hs_class]
    primary = str(base["primary"])
    accent = str(base["accent"])
    override = spec.get("palette")
    if isinstance(override, dict):
        if isinstance(override.get("primary"), str) and override["primary"].strip():
            primary = override["primary"].strip()
        if isinstance(override.get("accent"), str) and override["accent"].strip():
            accent = override["accent"].strip()
    return hs_class, primary, accent


def resolve_tone(tone: str | None, primary: str, accent: str) -> str:
    key = (tone or "primary").strip().lower()
    mapping = {
        "primary": primary,
        "accent": accent,
        "gold": GOLD_DARK,
        "green": GREEN,
        "red": RED,
    }
    if key in mapping:
        return mapping[key]
    if key.startswith("#") and len(key) in {4, 7}:
        return key
    raise ValueError(f"unknown tone '{tone}'")


def render_header(
    title: str,
    subtitle: str,
    primary: str,
    class_icon_id: str | None,
) -> list[str]:
    text_x = 90 if class_icon_id else 32
    lines = [
        f'  <path d="M16 22 Q16 16 22 16 H904 V67 L890 81 H16 Z" fill="{primary}"/>',
    ]
    if class_icon_id:
        lines.extend(
            [
                f'  <path d="M18 69 H73 L85 56" fill="none" stroke="{GOLD}" stroke-width="2" stroke-linejoin="round"/>',
                f'  <use href="#{class_icon_id}" x="24" y="20" width="45" height="45"/>',
            ]
        )
    else:
        lines.append(f'  <rect x="16" y="16" width="5" height="65" fill="{GOLD}"/>')
    lines.append(
        f'  <text x="{text_x}" y="45" font-family="{FONT_SERIF}" font-size="21" '
        f'font-weight="700" fill="{CREAM}">{escape(title)}</text>'
    )
    if subtitle:
        lines.append(
            f'  <text x="{text_x}" y="68" font-family="{FONT_SANS}" font-size="14.5" '
            f'fill="{CREAM}" opacity="0.92">{escape(subtitle)}</text>'
        )
    return lines


def render_ribbon(x: int, y: int, label: str, fill: str, width: int | None = None) -> list[str]:
    w = width if width is not None else estimate_ribbon_width(label)
    if x + w > WIDTH - MARGIN:
        w = WIDTH - MARGIN - x
    return [
        f'  <path d="M{x} {y} h{w} l-10 28 h-{w - 10} z" fill="{fill}"/>',
        f'  <text x="{x + 12}" y="{y + 19}" font-family="{FONT_SANS}" font-size="12.5" '
        f'font-weight="700" fill="{CREAM}">{escape(label)}</text>',
    ]


def render_mana_badge(
    x: int,
    y: int,
    cost: str | int,
    primary: str,
    *,
    size: int = 34,
    font_size: int = 17,
) -> list[str]:
    cost_text = str(cost)
    cx = x + size / 2
    cy = y + size * 0.69
    return [
        f'  <use href="#ico-mana" x="{x}" y="{y}" width="{size}" height="{size}"/>',
        f'  <text x="{cx:.1f}" y="{cy:.1f}" font-family="{FONT_SANS}" font-size="{font_size}" '
        f'font-weight="700" fill="#FFFFFF" text-anchor="middle" stroke="{primary}" '
        f'stroke-width="2.6" paint-order="stroke">{escape(cost_text)}</text>',
    ]


def render_multiline(
    x: int,
    y: int,
    lines: list[str],
    *,
    size: float = 14,
    fill: str = MUTED,
    family: str = FONT_SANS,
    weight: int = 400,
    lh: float = 19,
    anchor: str = "start",
) -> list[str]:
    out = []
    anchor_attr = f' text-anchor="{anchor}"' if anchor != "start" else ""
    for i, line in enumerate(lines):
        out.append(
            f'  <text x="{x}" y="{y + i * lh:.1f}" font-family="{family}" font-size="{size}" '
            f'font-weight="{weight}" fill="{fill}"{anchor_attr}>{escape(line)}</text>'
        )
    return out


def wrap_svg(height: int, title: str, store: AssetStore, body: list[str]) -> str:
    return "\n".join(
        [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" '
            f'role="img" aria-labelledby="title">',
            f'  <title id="title">{escape(title)}</title>',
            "  <defs>",
            *store.render_defs(),
            "  </defs>",
            *body,
            "</svg>",
            "",
        ]
    )


# ---------------------------------------------------------------------------
# Layout 1: mulligan
# ---------------------------------------------------------------------------
def render_mulligan(spec: dict[str, Any], store: AssetStore) -> str:
    hs_class, primary, accent = resolve_palette(spec)
    title = str(spec.get("title", "")).strip()
    subtitle = str(spec.get("subtitle", "")).strip()
    if not title:
        raise ValueError("mulligan spec requires a non-empty 'title'")

    top_cards = spec.get("top_cards") or []
    bottom_cards = spec.get("bottom_cards") or []
    if not isinstance(top_cards, list) or not (1 <= len(top_cards) <= 5):
        raise ValueError("mulligan spec requires 1..5 entries in 'top_cards'")

    class_icon_id = store.ensure_class_icon(hs_class)
    store.ensure_mana_icon()

    body = render_header(title, subtitle, primary, class_icon_id)

    n_top = len(top_cards)
    gap = 12
    card_w = (CONTENT_W - gap * (n_top - 1)) // n_top
    art_w = min(136, card_w - 32)
    art_h = int(round(art_w * 129 / 136))

    ribbons = spec.get("ribbons") or []
    y = 97
    if ribbons:
        for rb in ribbons:
            start_col = int(rb.get("start_col", 0))
            rx = MARGIN + start_col * (card_w + gap)
            rfill = resolve_tone(rb.get("tone"), primary, accent)
            rwidth = int(rb["width"]) if rb.get("width") else None
            body.extend(render_ribbon(rx, y, str(rb["label"]), rfill, width=rwidth))
        y += 41

    top_h = 258
    for i, card in enumerate(top_cards):
        x = MARGIN + i * (card_w + gap)
        highlight = str(card.get("highlight", "")).lower()
        is_gold = highlight == "gold" or bool(card.get("gold"))
        stroke = GOLD if is_gold else BORDER
        top_bar = GOLD if is_gold else resolve_tone(card.get("tone", "accent"), primary, accent)

        art_id = store.add_card_art(card["card_id"], art_w, art_h, zoom=1.28)
        art_x = x + (card_w - art_w) // 2
        art_y = y + 13

        body.append(
            f'  <rect x="{x}" y="{y}" width="{card_w}" height="{top_h}" rx="6" '
            f'fill="{CARD_BG}" stroke="{stroke}" stroke-width="1.5"/>'
        )
        body.append(
            f'  <rect x="{x + 4}" y="{y}" width="{card_w - 8}" height="3" fill="{top_bar}"/>'
        )
        body.append(
            f'  <g transform="translate({art_x} {art_y})">'
            f'<use href="#{art_id}" clip-path="url(#clip-{art_id})"/></g>'
        )
        body.append(
            f'  <rect x="{art_x}" y="{art_y}" width="{art_w}" height="{art_h}" '
            f'rx="4" fill="none" stroke="{primary}" stroke-width="1.5"/>'
        )
        body.extend(
            render_mana_badge(
                art_x - 9, art_y - 6, card["cost"], primary, size=36, font_size=18
            )
        )
        badge = card.get("badge")
        if badge:
            badge_str = str(badge)
            badge_bg = primary if is_gold else accent
            badge_w = max(44, len(badge_str) * 11 + 16)
            bx = art_x + art_w - badge_w
            by = art_y + art_h - 24
            body.append(
                f'  <rect x="{bx}" y="{by}" width="{badge_w}" height="23" rx="2" fill="{badge_bg}"/>'
            )
            body.append(
                f'  <text x="{bx + badge_w / 2:.1f}" y="{by + 16}" font-family="{FONT_MONO}" '
                f'font-size="13.5" font-weight="700" fill="{CREAM}" text-anchor="middle">{escape(badge_str)}</text>'
            )

        name_lines = as_lines(card.get("name"))
        desc_lines = as_lines(card.get("desc"))
        body.extend(
            render_multiline(
                x + 13,
                art_y + art_h + 24,
                name_lines,
                size=15,
                fill=INK,
                family=FONT_SERIF,
                weight=700,
                lh=19,
            )
        )
        desc_y = art_y + art_h + 24 + len(name_lines) * 19 + 6
        body.extend(
            render_multiline(x + 13, desc_y, desc_lines, size=13, fill=MUTED, lh=17)
        )

    y += top_h + 18

    if bottom_cards:
        bottom_ribbon = spec.get("bottom_ribbon")
        if bottom_ribbon:
            body.extend(render_ribbon(MARGIN, y, str(bottom_ribbon), primary))
            y += 41

        b_w = 437
        b_h = 110
        for i, card in enumerate(bottom_cards):
            col = i % 2
            row = i // 2
            x = MARGIN + col * (b_w + 14)
            cy = y + row * (b_h + 14)
            tone_color = resolve_tone(card.get("tone", "accent"), primary, accent)
            border_col = RED if tone_color == RED else BORDER
            art_id = store.add_card_art(card["card_id"], 82, 82, zoom=1.26)

            body.append(
                f'  <rect x="{x}" y="{cy}" width="{b_w}" height="{b_h}" rx="6" '
                f'fill="{CARD_BG}" stroke="{border_col}" stroke-width="1.5"/>'
            )
            body.append(
                f'  <rect x="{x}" y="{cy + 10}" width="3.5" height="{b_h - 20}" fill="{tone_color}"/>'
            )
            body.append(
                f'  <g transform="translate({x + 14} {cy + 14})">'
                f'<use href="#{art_id}" clip-path="url(#clip-{art_id})"/></g>'
            )
            body.append(
                f'  <rect x="{x + 14}" y="{cy + 14}" width="82" height="82" rx="4" '
                f'fill="none" stroke="{primary}" stroke-width="1.5"/>'
            )
            body.extend(
                render_mana_badge(
                    x + 4, cy + 5, card["cost"], primary, size=32, font_size=16
                )
            )
            tag = str(card.get("tag", ""))
            if tag:
                body.append(
                    f'  <text x="{x + 111}" y="{cy + 26}" font-family="{FONT_SANS}" '
                    f'font-size="11.5" font-weight="700" fill="{tone_color}">{escape(tag)}</text>'
                )
            name_text = " ".join(as_lines(card.get("name")))
            body.append(
                f'  <text x="{x + 111}" y="{cy + 49}" font-family="{FONT_SERIF}" '
                f'font-size="17" font-weight="700" fill="{primary}">{escape(name_text)}</text>'
            )
            body.extend(
                render_multiline(
                    x + 111, cy + 72, as_lines(card.get("desc")), size=13.5, fill=MUTED, lh=18
                )
            )

        rows = (len(bottom_cards) + 1) // 2
        y += rows * (b_h + 14)

    footer = spec.get("footer")
    if isinstance(footer, dict) and footer.get("text"):
        lead = str(footer.get("lead", "")).strip()
        text = str(footer["text"]).strip()
        body.append(
            f'  <rect x="{MARGIN}" y="{y}" width="{CONTENT_W}" height="44" rx="6" '
            f'fill="{SOFT_BG}" stroke="{BORDER}" stroke-width="1.2"/>'
        )
        body.append(
            f'  <rect x="{MARGIN}" y="{y}" width="4" height="44" rx="2" fill="{GOLD}"/>'
        )
        lead_span = (
            f'<tspan font-weight="700" fill="{primary}">{escape(lead)}</tspan> '
            if lead
            else ""
        )
        body.append(
            f'  <text x="32" y="{y + 27}" font-family="{FONT_SANS}" font-size="14" '
            f'fill="{INK}">{lead_span}{escape(text)}</text>'
        )
        y += 62
    else:
        y += 8

    return wrap_svg(y, title, store, body)


# ---------------------------------------------------------------------------
# Layout 2: columns
# ---------------------------------------------------------------------------
def render_columns(spec: dict[str, Any], store: AssetStore) -> str:
    hs_class, primary, accent = resolve_palette(spec)
    title = str(spec.get("title", "")).strip()
    subtitle = str(spec.get("subtitle", "")).strip()
    columns = spec.get("columns") or []
    if not title:
        raise ValueError("columns spec requires a non-empty 'title'")
    if not isinstance(columns, list) or not (2 <= len(columns) <= 3):
        raise ValueError("columns spec requires 2 or 3 entries in 'columns'")

    class_icon_id = store.ensure_class_icon(hs_class)
    store.ensure_mana_icon()
    body = render_header(title, subtitle, primary, class_icon_id)

    n_cols = len(columns)
    gap = 12
    col_w = (CONTENT_W - gap * (n_cols - 1)) // n_cols
    max_cards = max(len(col.get("cards") or []) for col in columns)
    if max_cards < 1:
        raise ValueError("columns spec requires at least 1 card in a column")

    row_step = 132
    col_h = 68 + max_cards * row_step + 12
    y = 97

    for ci, col in enumerate(columns):
        x = MARGIN + ci * (col_w + gap)
        hdr_bg = resolve_tone(col.get("tone", "primary"), primary, accent)
        body.append(
            f'  <rect x="{x}" y="{y}" width="{col_w}" height="{col_h}" rx="6" '
            f'fill="{CARD_BG}" stroke="{BORDER}" stroke-width="1.5"/>'
        )
        body.append(
            f'  <path d="M{x} {y + 6} Q{x} {y} {x + 6} {y} H{x + col_w - 6} '
            f'Q{x + col_w} {y} {x + col_w} {y + 6} V{y + 56} H{x} Z" fill="{hdr_bg}"/>'
        )
        body.append(
            f'  <text x="{x + 14}" y="{y + 26}" font-family="{FONT_SANS}" '
            f'font-size="14" font-weight="700" fill="{CREAM}">{escape(str(col.get("title", "")))}</text>'
        )
        col_sub = str(col.get("subtitle", ""))
        if col_sub:
            body.append(
                f'  <text x="{x + 14}" y="{y + 45}" font-family="{FONT_SANS}" '
                f'font-size="12.5" fill="{CREAM}" opacity="0.88">{escape(col_sub)}</text>'
            )

        for ri, card in enumerate(col.get("cards") or []):
            cy = y + 72 + ri * row_step
            if ri > 0:
                body.append(
                    f'  <line x1="{x + 14}" y1="{cy - 12}" x2="{x + col_w - 14}" '
                    f'y2="{cy - 12}" stroke="{BORDER}" stroke-width="1"/>'
                )
            art_id = store.add_card_art(card["card_id"], 66, 66, zoom=1.26)
            body.append(
                f'  <g transform="translate({x + 14} {cy + 4})">'
                f'<use href="#{art_id}" clip-path="url(#clip-{art_id})"/></g>'
            )
            body.append(
                f'  <rect x="{x + 14}" y="{cy + 4}" width="66" height="66" rx="4" '
                f'fill="none" stroke="{primary}" stroke-width="1.5"/>'
            )
            body.extend(
                render_mana_badge(
                    x + 5, cy - 4, card["cost"], primary, size=28, font_size=14
                )
            )
            name_lines = as_lines(card.get("name"))
            body.extend(
                render_multiline(
                    x + 92,
                    cy + 18,
                    name_lines,
                    size=14.2,
                    fill=primary,
                    family=FONT_SERIF,
                    weight=700,
                    lh=17,
                )
            )
            desc_y = cy + (54 if len(name_lines) >= 2 else 39)
            body.extend(
                render_multiline(
                    x + 92, desc_y, as_lines(card.get("desc")), size=12.6, fill=MUTED, lh=16.5
                )
            )
            note = card.get("note")
            if note:
                note_color = resolve_tone(card.get("note_tone", "red"), primary, accent)
                wy = cy + 86
                body.append(
                    f'  <rect x="{x + 14}" y="{wy}" width="{col_w - 28}" height="22" '
                    f'rx="3" fill="{SOFT_BG}"/>'
                )
                body.append(
                    f'  <text x="{x + 22}" y="{wy + 15}" font-family="{FONT_SANS}" '
                    f'font-size="11.3" font-weight="600" fill="{note_color}">{escape(str(note))}</text>'
                )

    y += col_h + 16
    takeaway = spec.get("takeaway")
    if isinstance(takeaway, dict) and takeaway.get("title"):
        body.append(
            f'  <rect x="{MARGIN}" y="{y}" width="{CONTENT_W}" height="64" rx="6" '
            f'fill="{SOFT_BG}" stroke="{GOLD}" stroke-width="1.5"/>'
        )
        body.append(
            f'  <rect x="{MARGIN}" y="{y}" width="5" height="64" rx="2" fill="{GOLD}"/>'
        )
        body.append(
            f'  <text x="34" y="{y + 25}" font-family="{FONT_SERIF}" font-size="15.5" '
            f'font-weight="700" fill="{primary}">{escape(str(takeaway["title"]))}</text>'
        )
        if takeaway.get("text"):
            body.append(
                f'  <text x="34" y="{y + 48}" font-family="{FONT_SANS}" font-size="13.8" '
                f'fill="{MUTED}">{escape(str(takeaway["text"]))}</text>'
            )
        y += 82

    return wrap_svg(y, title, store, body)


# ---------------------------------------------------------------------------
# Layout 3: combos
# ---------------------------------------------------------------------------
def _render_combo_panel(
    panel: dict[str, Any],
    x: int,
    y: int,
    w: int,
    h: int,
    primary: str,
    accent: str,
    store: AssetStore,
) -> list[str]:
    out = [
        f'  <rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" '
        f'fill="{CARD_BG}" stroke="{BORDER}" stroke-width="1.5"/>',
    ]
    hdr_bg = resolve_tone(panel.get("tone", "primary"), primary, accent)
    out.append(f'  <rect x="{x}" y="{y}" width="{w}" height="36" rx="6" fill="{hdr_bg}"/>')
    out.append(f'  <rect x="{x}" y="{y + 26}" width="{w}" height="10" fill="{hdr_bg}"/>')
    out.append(
        f'  <text x="{x + 14}" y="{y + 23}" font-family="{FONT_SANS}" font-size="13" '
        f'font-weight="700" fill="{CREAM}">{escape(str(panel.get("title", "")))}</text>'
    )

    kind = str(panel.get("kind", "chain")).lower()
    if kind == "chain":
        steps = panel.get("steps") or []
        if not (2 <= len(steps) <= 3):
            raise ValueError("combos chain panel requires 2 or 3 steps")
        step_span = (w - 32) // len(steps)
        for idx, step in enumerate(steps):
            cx = x + 16 + idx * step_span
            cy = y + 56
            art_x = cx + (step_span - 68) // 2
            if idx > 0:
                ax = art_x - 36
                out.append(
                    f'  <path d="M{ax} {cy + 34} H{ax + 22} M{ax + 16} {cy + 28} '
                    f'L{ax + 22} {cy + 34} L{ax + 16} {cy + 40}" fill="none" '
                    f'stroke="{GOLD}" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>'
                )
            art_id = store.add_card_art(step["card_id"], 68, 68, zoom=1.26)
            out.append(
                f'  <g transform="translate({art_x} {cy})">'
                f'<use href="#{art_id}" clip-path="url(#clip-{art_id})"/></g>'
            )
            out.append(
                f'  <rect x="{art_x}" y="{cy}" width="68" height="68" rx="4" '
                f'fill="none" stroke="{primary}" stroke-width="1.5"/>'
            )
            out.extend(
                render_mana_badge(
                    art_x - 10, cy - 8, step["cost"], primary, size=30, font_size=15
                )
            )
            center = art_x + 34
            out.append(
                f'  <text x="{center}" y="{cy + 88}" font-family="{FONT_SERIF}" '
                f'font-size="13.5" font-weight="700" fill="{primary}" text-anchor="middle">'
                f'{escape(str(step.get("name", "")))}</text>'
            )
            if step.get("sub"):
                out.append(
                    f'  <text x="{center}" y="{cy + 105}" font-family="{FONT_SANS}" '
                    f'font-size="11.5" fill="{MUTED}" text-anchor="middle">'
                    f'{escape(str(step["sub"]))}</text>'
                )

        notes = as_lines(panel.get("notes"))
        if notes:
            out.append(
                f'  <rect x="{x + 14}" y="{y + 182}" width="{w - 28}" height="{h - 198}" '
                f'rx="5" fill="{SOFT_BG}"/>'
            )
            out.extend(render_multiline(x + 26, y + 206, notes, size=13, fill=INK, lh=19))

    elif kind == "pairs":
        items = panel.get("items") or []
        if not (1 <= len(items) <= 2):
            raise ValueError("combos pairs panel requires 1 or 2 items")
        for idx, item in enumerate(items):
            iy = y + 54 + idx * 116
            if idx > 0:
                out.append(
                    f'  <line x1="{x + 16}" y1="{iy - 20}" x2="{x + w - 16}" '
                    f'y2="{iy - 20}" stroke="{BORDER}" stroke-width="1"/>'
                )
            cards = item.get("cards") or []
            cur_x = x + 16
            for ci, c in enumerate(cards):
                if ci > 0:
                    op = str(c.get("op", "+"))
                    op_color = GOLD if op == "+" else CAPTION
                    op_size = 20 if op == "+" else 15
                    out.append(
                        f'  <text x="{cur_x + 10}" y="{iy + 36}" font-family="{FONT_SANS}" '
                        f'font-size="{op_size}" font-weight="700" fill="{op_color}" '
                        f'text-anchor="middle">{escape(op)}</text>'
                    )
                    cur_x += 20
                art_id = store.add_card_art(c["card_id"], 58, 58, zoom=1.26)
                out.append(
                    f'  <g transform="translate({cur_x} {iy})">'
                    f'<use href="#{art_id}" clip-path="url(#clip-{art_id})"/></g>'
                )
                out.append(
                    f'  <rect x="{cur_x}" y="{iy}" width="58" height="58" rx="4" '
                    f'fill="none" stroke="{primary}" stroke-width="1.5"/>'
                )
                out.extend(
                    render_mana_badge(
                        cur_x - 8, iy - 7, c["cost"], primary, size=26, font_size=13
                    )
                )
                cur_x += 58

            if len(cards) <= 2:
                tx = cur_x + 14
                out.append(
                    f'  <text x="{tx}" y="{iy + 16}" font-family="{FONT_SERIF}" '
                    f'font-size="15.5" font-weight="700" fill="{primary}">{escape(str(item.get("title", "")))}</text>'
                )
                out.extend(
                    render_multiline(
                        tx, iy + 36, as_lines(item.get("desc")), size=13, fill=MUTED, lh=17.5
                    )
                )
            else:
                out.append(
                    f'  <text x="{x + 16}" y="{iy + 84}" font-family="{FONT_SERIF}" '
                    f'font-size="15.5" font-weight="700" fill="{primary}">{escape(str(item.get("title", "")))}</text>'
                )
                out.extend(
                    render_multiline(
                        x + 16,
                        iy + 104,
                        as_lines(item.get("desc")),
                        size=13,
                        fill=MUTED,
                        lh=18,
                    )
                )
    else:
        raise ValueError(f"unknown combos panel kind '{kind}'; use 'chain' or 'pairs'")
    return out


def render_combos(spec: dict[str, Any], store: AssetStore) -> str:
    hs_class, primary, accent = resolve_palette(spec)
    title = str(spec.get("title", "")).strip()
    subtitle = str(spec.get("subtitle", "")).strip()
    if not title:
        raise ValueError("combos spec requires a non-empty 'title'")
    left = spec.get("left_panel")
    right = spec.get("right_panel")
    if not isinstance(left, dict) or not isinstance(right, dict):
        raise ValueError("combos spec requires both 'left_panel' and 'right_panel'")

    class_icon_id = store.ensure_class_icon(hs_class)
    store.ensure_mana_icon()
    body = render_header(title, subtitle, primary, class_icon_id)

    panel_h = 312
    body.extend(_render_combo_panel(left, MARGIN, 97, 434, panel_h, primary, accent, store))
    body.extend(_render_combo_panel(right, 470, 97, 434, panel_h, primary, accent, store))

    y = 97 + panel_h + 18
    strip = spec.get("bottom_strip")
    if isinstance(strip, dict) and strip.get("cards"):
        ribbon_label = str(strip.get("ribbon", ""))
        rw = estimate_ribbon_width(ribbon_label)
        if ribbon_label:
            body.extend(render_ribbon(MARGIN, y, ribbon_label, primary, width=rw))
        badge_cid = strip.get("badge_card_id")
        if badge_cid:
            bx = MARGIN + rw + 12
            art_id = store.add_card_art(badge_cid, 42, 42, circle=True, zoom=1.26)
            body.append(
                f'  <g transform="translate({bx} {y - 7})">'
                f'<use href="#{art_id}" clip-path="url(#clip-{art_id})"/></g>'
            )
            body.append(
                f'  <circle cx="{bx + 21}" cy="{y + 14}" r="21" fill="none" '
                f'stroke="{GOLD}" stroke-width="2"/>'
            )

        cards = strip["cards"]
        n = len(cards)
        if not (2 <= n <= 3):
            raise ValueError("combos bottom_strip supports 2 or 3 cards")
        gap = 12
        cw = (CONTENT_W - gap * (n - 1)) // n
        cy = y + 40
        ch = 176
        for idx, card in enumerate(cards):
            cx = MARGIN + idx * (cw + gap)
            tone_col = resolve_tone(card.get("tone", "accent"), primary, accent)
            border_col = RED if tone_col == RED else BORDER
            art_id = store.add_card_art(card["card_id"], 74, 74, zoom=1.26)

            body.append(
                f'  <rect x="{cx}" y="{cy}" width="{cw}" height="{ch}" rx="6" '
                f'fill="{CARD_BG}" stroke="{border_col}" stroke-width="1.5"/>'
            )
            body.append(
                f'  <rect x="{cx + 4}" y="{cy}" width="{cw - 8}" height="3.5" fill="{tone_col}"/>'
            )
            body.append(
                f'  <g transform="translate({cx + 14} {cy + 16})">'
                f'<use href="#{art_id}" clip-path="url(#clip-{art_id})"/></g>'
            )
            body.append(
                f'  <rect x="{cx + 14}" y="{cy + 16}" width="74" height="74" rx="4" '
                f'fill="none" stroke="{primary}" stroke-width="1.5"/>'
            )
            body.extend(
                render_mana_badge(
                    cx + 5, cy + 7, card["cost"], primary, size=30, font_size=15
                )
            )
            tag = str(card.get("tag", ""))
            if tag:
                body.append(
                    f'  <text x="{cx + 100}" y="{cy + 31}" font-family="{FONT_SANS}" '
                    f'font-size="11.5" font-weight="700" fill="{tone_col}">{escape(tag)}</text>'
                )
            body.extend(
                render_multiline(
                    cx + 100,
                    cy + 52,
                    as_lines(card.get("name")),
                    size=15.5,
                    fill=primary,
                    family=FONT_SERIF,
                    weight=700,
                    lh=19,
                )
            )
            body.extend(
                render_multiline(
                    cx + 14, cy + 114, as_lines(card.get("desc")), size=13, fill=MUTED, lh=18
                )
            )
        y = cy + ch + 18

    return wrap_svg(y, title, store, body)


# ---------------------------------------------------------------------------
# Layout 4: matchups
# ---------------------------------------------------------------------------
def render_matchups(spec: dict[str, Any], store: AssetStore) -> str:
    hs_class, primary, accent = resolve_palette(spec)
    title = str(spec.get("title", "")).strip()
    subtitle = str(spec.get("subtitle", "")).strip()
    matchups = spec.get("matchups") or []
    if not title:
        raise ValueError("matchups spec requires a non-empty 'title'")
    if not isinstance(matchups, list) or not matchups:
        raise ValueError("matchups spec requires a non-empty 'matchups' list")

    class_icon_id = store.ensure_class_icon(hs_class)
    body = render_header(title, subtitle, primary, class_icon_id)

    card_w = 437
    card_h = 180
    y0 = 97
    for i, item in enumerate(matchups):
        col = i % 2
        row = i // 2
        x = MARGIN + col * (card_w + 14)
        y = y0 + row * (card_h + 14)
        tone_col = resolve_tone(item.get("tone", "accent"), primary, accent)
        border_col = RED if tone_col == RED else BORDER
        opp_class = str(item.get("opponent_class", "neutral")).strip().lower()
        opp_icon_id = store.ensure_class_icon(opp_class)

        body.append(
            f'  <rect x="{x}" y="{y}" width="{card_w}" height="{card_h}" rx="6" '
            f'fill="{CARD_BG}" stroke="{border_col}" stroke-width="1.5"/>'
        )
        body.append(
            f'  <rect x="{x}" y="{y + 10}" width="3.5" height="{card_h - 20}" fill="{tone_col}"/>'
        )
        text_x = x + 16
        if opp_icon_id:
            body.append(
                f'  <use href="#{opp_icon_id}" x="{x + 14}" y="{y + 12}" width="32" height="32"/>'
            )
            text_x = x + 54

        tag = str(item.get("tag", ""))
        if tag:
            body.append(
                f'  <text x="{text_x}" y="{y + 26}" font-family="{FONT_SANS}" '
                f'font-size="11" font-weight="700" fill="{tone_col}">{escape(tag)}</text>'
            )
        body.append(
            f'  <text x="{text_x}" y="{y + 45}" font-family="{FONT_SERIF}" '
            f'font-size="16" font-weight="700" fill="{primary}">{escape(str(item.get("title", "")))}</text>'
        )
        body.extend(
            render_multiline(
                x + 16, y + 70, as_lines(item.get("desc")), size=13, fill=MUTED, lh=18
            )
        )

        key_cards = item.get("key_cards") or []
        key_label = str(item.get("key_label", ""))
        body.append(
            f'  <rect x="{x + 14}" y="{y + 126}" width="{card_w - 28}" height="44" '
            f'rx="5" fill="{SOFT_BG}"/>'
        )
        for ci, cid in enumerate(key_cards[:4]):
            ix = x + 22 + ci * 44
            iy = y + 129
            art_id = store.add_card_art(cid, 38, 38, circle=True, zoom=1.28)
            body.append(
                f'  <g transform="translate({ix} {iy})">'
                f'<use href="#{art_id}" clip-path="url(#clip-{art_id})"/></g>'
            )
            body.append(
                f'  <circle cx="{ix + 19}" cy="{iy + 19}" r="19" fill="none" '
                f'stroke="{primary}" stroke-width="1.5"/>'
            )
        label_x = x + 28 + len(key_cards[:4]) * 44
        if key_label:
            body.append(
                f'  <text x="{label_x}" y="{y + 153}" font-family="{FONT_SANS}" '
                f'font-size="12.5" font-weight="600" fill="{INK}">{escape(key_label)}</text>'
            )

    rows = (len(matchups) + 1) // 2
    total_h = y0 + rows * (card_h + 14) + 4
    return wrap_svg(total_h, title, store, body)


RENDERERS = {
    "mulligan": render_mulligan,
    "columns": render_columns,
    "combos": render_combos,
    "matchups": render_matchups,
}


def render_spec(spec: dict[str, Any], store: AssetStore) -> str:
    if not isinstance(spec, dict):
        raise ValueError("spec root must be a JSON object")
    kind = str(spec.get("type", "")).strip().lower()
    renderer = RENDERERS.get(kind)
    if renderer is None:
        raise ValueError(
            f"unknown infographic type '{kind}'; valid: {', '.join(sorted(RENDERERS))}"
        )
    return renderer(spec, store)


def validate_svg(svg_text: str) -> list[str]:
    errors: list[str] = []
    try:
        root = ET.fromstring(svg_text)
    except ET.ParseError as exc:
        return [f"invalid XML: {exc}"]

    if not root.tag.endswith("svg"):
        errors.append(f"root element must be <svg>, got {root.tag}")
    view_box = root.attrib.get("viewBox", "")
    parts = view_box.split()
    if len(parts) != 4 or parts[0] != "0" or parts[1] != "0":
        errors.append(f"unexpected viewBox: {view_box!r}")
    else:
        try:
            vb_w, vb_h = float(parts[2]), float(parts[3])
            if vb_w != WIDTH or vb_h <= 100:
                errors.append(f"viewBox dimensions out of range: {view_box!r}")
        except ValueError:
            errors.append(f"non-numeric viewBox: {view_box!r}")

    title_el = root.find("{http://www.w3.org/2000/svg}title")
    if title_el is None or not (title_el.text or "").strip():
        errors.append("missing non-empty <title> element")

    stripped = svg_text.replace("http://www.w3.org/2000/svg", "")
    if "http://" in stripped or "https://" in stripped:
        errors.append("external http(s):// reference found inside SVG")

    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate clean editorial Hearthstone guide SVGs (920px, no parchment)."
    )
    parser.add_argument("spec", nargs="?", type=Path, help="Path to JSON spec (or '-' for stdin)")
    parser.add_argument("-o", "--output", type=Path, help="Output SVG path")
    parser.add_argument("--assets-dir", type=Path, help="Override class/mana PNG assets directory")
    parser.add_argument(
        "--art-dir",
        "--art-cache",
        dest="art_dir",
        type=Path,
        help="Directory to read/cache 256x256 card art images",
    )
    parser.add_argument(
        "--no-fetch",
        action="store_true",
        help="Do not download missing card art; require local files in --art-dir",
    )
    parser.add_argument(
        "--validate",
        action="store_true",
        help="Validate generated SVG for XML syntax, viewBox, title, and autonomy",
    )
    parser.add_argument(
        "--list-classes",
        action="store_true",
        help="Print supported class palettes as JSON and exit",
    )
    args = parser.parse_args(argv)

    if args.list_classes:
        print(json.dumps(CLASS_PALETTES, ensure_ascii=False, indent=2))
        return 0

    if args.spec is None or args.output is None:
        parser.error("spec and -o/--output are required unless --list-classes is set")

    temporary: Path | None = None
    try:
        if str(args.spec) == "-":
            raw = sys.stdin.read()
        else:
            raw = args.spec.read_text(encoding="utf-8")
        spec = json.loads(raw)
        assets_dir = resolve_assets_dir(args.assets_dir)
        store = AssetStore(assets_dir, args.art_dir, allow_fetch=not args.no_fetch)
        svg_text = render_spec(spec, store)
        if args.validate:
            errors = validate_svg(svg_text)
            if errors:
                raise ValueError("SVG validation failed: " + "; ".join(errors))

        args.output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            dir=args.output.parent, suffix=".svg.tmp", delete=False
        ) as handle:
            temporary = Path(handle.name)
            handle.write(svg_text.encode("utf-8"))
        os.replace(temporary, args.output)
        temporary = None
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)

    m = re.search(r'viewBox="0 0 (\d+) (\d+)"', svg_text)
    width = int(m.group(1)) if m else WIDTH
    height = int(m.group(2)) if m else 0
    print(
        json.dumps(
            {
                "output": str(args.output),
                "type": spec.get("type"),
                "class": spec.get("class", "neutral"),
                "width": width,
                "height": height,
                "bytes": len(svg_text.encode("utf-8")),
                "validated": bool(args.validate),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
