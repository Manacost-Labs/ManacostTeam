#!/usr/bin/env python3
"""Shared search taxonomy and normalization helpers for research bundles.

This module is imported by ``plan_queries.py``, ``search_coverage.py``,
``fetch_source.py``, and the bundle validator. It has no side effects and no
dependencies beyond the standard library.
"""

from __future__ import annotations

import hashlib
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# Canonical research passes from references/search-strategy.md "Pass discipline".
QUERY_PASSES: frozenset[str] = frozenset(
    {"discovery", "collection", "gap", "contradiction", "freshness", "audit"}
)

# Canonical query families from references/search-strategy.md "Search from
# research-tree leaves". ``localized`` covers non-English or regional
# vocabulary passes that the table describes under query expansion.
QUERY_FAMILIES: frozenset[str] = frozenset(
    {
        "general",
        "primary",
        "statistics",
        "experts",
        "reddit",
        "x",
        "youtube",
        "mistakes",
        "synergies",
        "counterargument",
        "freshness",
        "localized",
        "background",
        "archetype",
        "decklist",
        "matchup",
        "mulligan",
        "ru_community",
    }
)

QUERY_STATUSES: frozenset[str] = frozenset(
    {"planned", "executed", "completed", "partial", "blocked", "skipped"}
)

# Families whose absence on a material branch is a coverage warning by depth.
FAMILY_MINIMUMS: dict[str, frozenset[str]] = {
    "quick": frozenset({"primary", "counterargument", "freshness"}),
    "deep": frozenset(
        {"primary", "statistics", "experts", "counterargument", "freshness", "reddit"}
    ),
    "exhaustive": frozenset(
        {
            "general",
            "primary",
            "statistics",
            "experts",
            "reddit",
            "x",
            "youtube",
            "mistakes",
            "counterargument",
            "freshness",
        }
    ),
}

CANDIDATE_DECISIONS: frozenset[str] = frozenset({"opened", "rejected", "deferred"})

CANDIDATE_REJECT_REASONS: frozenset[str] = frozenset(
    {
        "duplicate_lineage",
        "off_topic",
        "stale_version",
        "low_authority",
        "snippet_only",
        "paywalled",
        "login_required",
        "unavailable",
        "wrong_mode",
        "wrong_language",
        "already_saturated",
        "other",
    }
)

_TRACKING_PARAM_PREFIXES = ("utm_",)
_TRACKING_PARAMS = frozenset(
    {
        "fbclid",
        "gclid",
        "dclid",
        "msclkid",
        "yclid",
        "mc_cid",
        "mc_eid",
        "igshid",
        "ref",
        "ref_src",
        "ref_url",
        "feature",
        "si",
        "spm",
        "share_source",
        "share_medium",
        "vd_source",
    }
)
_DEFAULT_PORTS = {"http": 80, "https": 443}
_WHITESPACE_RE = re.compile(r"\s+")
_QUERY_PUNCTUATION_RE = re.compile(r"[\"'“”‘’«»]")
_MOBILE_HOST_PREFIXES = ("m.", "mobile.", "amp.")


def canonical_url(url: str) -> str:
    """Return a stable comparison form of ``url`` without changing its identity.

    Lowercases scheme and host, removes default ports, fragments, tracking
    parameters, and common mobile/AMP host prefixes, and sorts the remaining
    query parameters. The result is for deduplication and lineage hints, not
    for fetching; always fetch the URL the source actually exposes.
    """

    parts = urlsplit(url.strip())
    scheme = parts.scheme.lower()
    host = parts.hostname or ""
    host = host.lower()
    for prefix in _MOBILE_HOST_PREFIXES:
        if host.startswith(prefix) and host.count(".") >= 2:
            host = host[len(prefix) :]
            break
    if host.startswith("www."):
        host = host[4:]
    port = parts.port
    netloc = host
    if port is not None and _DEFAULT_PORTS.get(scheme) != port:
        netloc = f"{host}:{port}"
    path = parts.path or "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/") or "/"
    kept = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if key not in _TRACKING_PARAMS and not key.startswith(_TRACKING_PARAM_PREFIXES)
    ]
    query = urlencode(sorted(kept), doseq=True)
    return urlunsplit((scheme, netloc, path, query, ""))


def url_host(url: str) -> str:
    return (urlsplit(canonical_url(url)).hostname or "").lower()


# Blizzard serves one article under several hosts and slugs; the numeric
# article id is the identity (registry note: news.blizzard.com mirrors it).
BLIZZARD_ARTICLE_HOSTS = frozenset(
    {"hearthstone.blizzard.com", "playhearthstone.com", "news.blizzard.com", "hs.blizzard.cn"}
)
BLIZZARD_ARTICLE_RE = re.compile(r"/(?:[a-z]{2}-[a-z]{2}/)?(?:news|blog|article)/(?:[a-z]+/)?(\d{7,9})(?:/|$)")


def page_identity(url: str) -> str:
    """One identity for every mirror of a page: a Blizzard article id per region, else the canonical URL.

    A Telegram post and its public preview (``t.me/s/<channel>/<id>``) are one page.
    """
    canonical = canonical_url(url)
    host = url_host(url)
    if host in BLIZZARD_ARTICLE_HOSTS:
        match = BLIZZARD_ARTICLE_RE.search(urlsplit(canonical).path)
        if match:
            region = "cn" if host == "hs.blizzard.cn" else "global"
            return f"blizzard-article:{region}:{match.group(1)}"
    if host in TELEGRAM_HOSTS:
        parts = urlsplit(canonical)
        return urlunsplit((parts.scheme, "t.me", telegram_channel_path(parts.path), parts.query, ""))
    return canonical


# Telegram serves a channel's posts without a login only as the public web
# preview ``t.me/s/<channel>[/<post>]``; ``t.me/<channel>[/<post>]`` is an
# almost empty "open in Telegram" page.
TELEGRAM_HOSTS = frozenset({"t.me", "telegram.me"})
TELEGRAM_CHANNEL_RE = re.compile(r"^/([A-Za-z][A-Za-z0-9_]{3,})(/\d+)?/?$")
TELEGRAM_RESERVED = frozenset({"s", "joinchat", "share", "addstickers", "addemoji", "addlist", "iv", "proxy", "socks",
                               "login", "contact", "setlanguage", "boost", "invoice"})


def telegram_channel_path(path: str) -> str:
    """``/s/<channel>…`` (the public preview) as the channel's own path ``/<channel>…``."""
    return path[2:] if path.lower().startswith("/s/") else path


def telegram_preview_url(url: str) -> str:
    """The public preview of a Telegram channel or post; any other URL unchanged."""
    parts = urlsplit(url)
    if (parts.hostname or "").lower().removeprefix("www.") not in TELEGRAM_HOSTS:
        return url
    match = TELEGRAM_CHANNEL_RE.match(parts.path)
    if not match or match.group(1).lower() in TELEGRAM_RESERVED:
        return url
    return urlunsplit(("https", "t.me", f"/s/{match.group(1)}{match.group(2) or ''}", parts.query, ""))


SITE_SCOPE_RE = re.compile(r"(?:www\.)?([a-z0-9-]+(?:\.[a-z0-9-]+)+)(/[^\s?#]*)?")


def site_scope(value: str) -> tuple[str, str]:
    """``(host, path prefix)`` of a ``site:`` scope; the prefix is ``""`` for a whole host.

    Search engines get ``site:<host>``; results are then kept only under the
    path prefix, so ``eu.forums.blizzard.com/ru/hearthstone`` keeps the Russian
    Hearthstone forum and drops the other forums on that host.
    """
    match = SITE_SCOPE_RE.fullmatch(value.strip().lower())
    if not match:
        raise ValueError(f"site scope must be a hostname with an optional path: {value!r}")
    path = (match.group(2) or "").rstrip("/")
    return match.group(1), path


def in_site_scope(url: str, scope: str) -> bool:
    """Whether ``url`` lies on the scope's host (or a subdomain) and under its path prefix."""
    host, prefix = site_scope(scope)
    try:
        parts = urlsplit(url)
        page_host = (parts.hostname or "").lower().removeprefix("www.")
    except ValueError:
        return False
    if page_host != host and not page_host.endswith("." + host):
        return False
    path = (parts.path or "/").lower()
    return not prefix or path == prefix or path.startswith(prefix + "/")


def lineage_hint(url: str) -> str:
    """Derive a default lineage ID from the canonical URL.

    A lineage ID identifies the upstream origin of content. When the
    researcher has not established that a page reposts another, the page is
    its own origin, so the hint is a stable digest of its canonical URL.
    """

    canonical = canonical_url(url)
    host = (urlsplit(canonical).hostname or "unknown").upper().replace(".", "-")
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:8].upper()
    return f"LIN-{host}-{digest}"


def normalize_query(text: str) -> str:
    """Normalize a search query for duplicate detection."""

    lowered = _QUERY_PUNCTUATION_RE.sub("", text.strip().lower())
    return _WHITESPACE_RE.sub(" ", lowered)


def next_id(prefix: str, existing: set[str], width: int = 4) -> str:
    """Return the next ``PREFIX-0001``-style ID after the largest existing one."""

    highest = 0
    pattern = re.compile(rf"^{re.escape(prefix)}-(\d+)$")
    for value in existing:
        match = pattern.match(value)
        if match:
            highest = max(highest, int(match.group(1)))
    return f"{prefix}-{highest + 1:0{width}d}"


MIN_EXCERPT_WORDS = 4
_MATCH_TRANSLATION = str.maketrans(
    {
        "‘": "'",
        "’": "'",
        "‚": "'",
        "“": '"',
        "”": '"',
        "„": '"',
        "«": '"',
        "»": '"',
        "–": "-",
        "—": "-",
        "−": "-",
        " ": " ",
        "­": "",
        "…": "...",
    }
)


def normalize_for_match(text: str) -> str:
    """Normalize text for tolerant substring matching of quotes."""

    translated = text.translate(_MATCH_TRANSLATION).casefold()
    return _WHITESPACE_RE.sub(" ", translated).strip()


_ELLIPSIS_RE = re.compile(r"\s*(?:\.\.\.|…)\s*")


def quote_in_text(text: str, quote: str) -> bool:
    """Return whether ``quote`` appears in ``text`` after normalization.

    An excerpt may elide words with ``...``; each fragment must then appear in
    order, and every fragment needs at least two words so a lone token cannot
    anchor a claim.
    """

    haystack = normalize_for_match(text)
    fragments = [
        fragment.strip() for fragment in _ELLIPSIS_RE.split(normalize_for_match(quote))
    ]
    fragments = [fragment for fragment in fragments if fragment]
    if not fragments:
        return False
    if len(fragments) > 1 and any(len(fragment.split()) < 2 for fragment in fragments):
        return False
    position = 0
    for fragment in fragments:
        found = haystack.find(fragment, position)
        if found < 0:
            return False
        position = found + len(fragment)
    return True


GAME_MODE_KEYS = ("mode", "game_mode", "format", "format_name")


def infer_game_mode(context: object) -> str:
    """Map a manifest ``current_context`` to battlegrounds, constructed, arena, or all."""

    if not isinstance(context, dict):
        return "all"
    text = " ".join(
        str(context.get(key, "")) for key in GAME_MODE_KEYS if context.get(key)
    ).casefold()
    if "battleground" in text or "поля сражений" in text:
        return "battlegrounds"
    if "arena" in text or "арена" in text:
        return "arena"
    if any(word in text for word in ("standard", "wild", "twist", "constructed", "стандарт", "вольн")):
        return "constructed"
    return "all"


def request_key(record: dict) -> tuple[str, str]:
    """Distinct target venues are distinct requests, even with identical words."""
    # Deferred import keeps the base URL/text helpers independently importable.
    from source_classes import source_class

    platform = record.get("target_platform")
    if platform not in {"web", "reddit", "x", "youtube"}:
        family = record.get("family")
        platform = family if family in {"reddit", "x", "youtube"} else "web"
    if platform == "web":
        for site in re.findall(r"(?:^|\s)site:([^\s]+)", str(record.get("query", "")), re.IGNORECASE):
            lane = source_class("https://" + site)
            if lane in {"reddit", "x", "youtube"}:
                platform = lane
                break
    return platform, normalize_query(str(record.get("query", "")))
