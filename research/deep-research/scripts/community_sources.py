#!/usr/bin/env python3
"""Read-only adapters for RedditAPI, GetXAPI, TinyFish, and TranscriptAPI.

The adapters normalize discovery data into a small provider-neutral envelope.
Credentials are read from the environment or managed by the TinyFish CLI and
are never included in output.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import html as html_lib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from collections.abc import Callable, Mapping
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen

from search_support import in_site_scope, site_scope

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows fallback
    fcntl = None


SCHEMA_VERSION = "1.0"
REDDIT_BASE_URL = "https://api.redditapis.com"
GETX_BASE_URL = "https://api.getxapi.com"
TRANSCRIPTAPI_BASE_URL = "https://api.transcriptapi.io"
REDDIT_KEY_ENV = "REDDITAPIS_KEY"
GETX_KEY_ENV = "GETXAPI_KEY"
TRANSCRIPTAPI_KEY_ENV = "TRANSCRIPTAPI_TOKEN"
YOUTUBE_API_KEY_ENV = "YOUTUBE_API_KEY"
YOUTUBE_DATA_API_SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"
YOUTUBE_RSS_URL = "https://www.youtube.com/feeds/videos.xml"
TELEGRAM_PREVIEW_BASE = "https://t.me/s"
TIMEFRAME_DAYS = {"day": 1, "week": 7, "month": 31, "year": 365}
YOUTUBE_CHANNEL_ID_RE = re.compile(r"^UC[A-Za-z0-9_-]{20,28}$")
TELEGRAM_CHANNEL_RE = re.compile(r"^[A-Za-z0-9_]{3,64}$")
HEARTHSTONE_SOURCES_PATH = (
    Path(__file__).resolve().parents[1]
    / "references"
    / "domains"
    / "hearthstone-sources.json"
)
TRANSCRIPTAPI_TRANSIENT_STATUSES = frozenset({429, 500, 502, 503, 504})
TRANSCRIPTAPI_MAX_RETRY_DELAY_SECONDS = 5.0
TINYFISH_KEY_ENV = "TINYFISH_API_KEY"
TINYFISH_SEARCH_URL = "https://api.search.tinyfish.ai"
TINYFISH_FETCH_URL = "https://api.fetch.tinyfish.ai"
TINYFISH_SEARCH_LIMIT = 30
TINYFISH_FETCH_URL_LIMIT = 150
BRAVE_KEY_ENV = "BRAVE_SEARCH_API_KEY"
BRAVE_SEARCH_URL = "https://api.search.brave.com/res/v1/web/search"
# Brave allows 50 requests per second on this plan; stay well below it.
BRAVE_MAX_REQUESTS_PER_SECOND = 5
BRAVE_MAX_ATTEMPTS = 4
BRAVE_MAX_RETRY_DELAY_SECONDS = 30.0
BRAVE_TRANSIENT_STATUSES = frozenset({429, 500, 502, 503, 504})
# A rejected key: stop instead of repeating the request.
PROVIDER_AUTH_STATUSES = frozenset({401, 403})
STATS_API_BASE_URL = os.environ.get(
    "HEARTHSTONE_STATS_API_URL",
    "https://api.kolodahearthstone.com/v1",
).strip().rstrip("/")
STATS_API_DATASET_BASE_URL = (
    STATS_API_BASE_URL.removesuffix("/v1")
    if STATS_API_BASE_URL.endswith("/v1")
    else STATS_API_BASE_URL
)
STATS_API_MAX_RESPONSE_BYTES = 2 * 1024 * 1024
STATS_API_TIMEOUT_SECONDS = 20.0
STATS_API_PATHS = {
    "health": "/health",
    "sources": "/sources",
    "datasets": "/datasets",
    "dataset": "/datasets/{source_id}",
    "constructed-decks": "/constructed/decks",
    "constructed-archetypes": "/constructed/archetypes",
    "hsguru-meta": "/hsguru/meta",
    "battlegrounds-heroes": "/battlegrounds/heroes",
    "battlegrounds-minions": "/battlegrounds/minions",
    "arena-classes": "/arena/classes",
    "parsing-reliability": "/system/parsing-reliability",
}
STATS_API_SOURCE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,127}$")
# Full mode bundles: the whole minion/hero list or a large Arena dataset is
# bigger than one ad-hoc stats-api answer, and the API caps `limit` at 500.
STATS_BUNDLE_MAX_RESPONSE_BYTES = 8 * 1024 * 1024
STATS_BUNDLE_ENDPOINT_LIMIT = 500
STATS_BUNDLE_MANIFEST = "stats-bundle-manifest.json"
STATS_BUNDLE_SETS: dict[str, tuple[tuple[str, str | None], ...]] = {
    "standard": tuple(
        ("dataset", f"hsguru_meta_standard_{rank}")
        for rank in ("diamond_4to1", "legend", "top_5k", "top_legend")
    ),
    "wild": tuple(
        ("dataset", f"hsguru_meta_wild_{rank}")
        for rank in ("diamond_4to1", "legend", "top_5k", "top_legend")
    ),
    "battlegrounds": (
        ("battlegrounds-minions", None),
        ("battlegrounds-heroes", None),
        ("dataset", "firestone_battlegrounds_cards"),
        ("dataset", "firestone_battlegrounds_comps"),
        ("dataset", "hsreplay_battlegrounds_trinkets_all_current_battlegrounds_patch"),
        ("dataset", "hsreplay_battlegrounds_trinkets_top_1_percent_current_battlegrounds_patch"),
    ),
    "arena": (
        ("arena-classes", None),
        ("dataset", "hsreplay_arena_cards_advanced"),
        ("dataset", "firestone_arena_cards_normal"),
        ("dataset", "heartharena_tierlist"),
    ),
}
RATE_WINDOW_SECONDS = 60
MAX_PROVIDER_RESPONSE_BYTES = 10_000_000


class ProviderError(RuntimeError):
    """A safe provider error that never contains credentials."""

    def __init__(
        self,
        provider: str,
        message: str,
        *,
        status: int | None = None,
        retry_after: str | None = None,
        provider_code: str | None = None,
        retryable: bool | None = None,
        credits_refunded: bool | None = None,
    ) -> None:
        super().__init__(message)
        self.provider = provider
        self.status = status
        self.retry_after = retry_after
        self.provider_code = provider_code
        self.retryable = retryable
        self.credits_refunded = credits_refunded

    def as_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "provider": self.provider,
            "message": str(self),
        }
        if self.status is not None:
            result["status"] = self.status
        if self.retry_after:
            result["retry_after"] = self.retry_after
        if self.provider_code:
            result["provider_code"] = self.provider_code
        if self.retryable is not None:
            result["retryable"] = self.retryable
        if self.credits_refunded is not None:
            result["credits_refunded"] = self.credits_refunded
        return result


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def iso_from_epoch(value: Any) -> str | None:
    if value in (None, ""):
        return None
    try:
        return datetime.fromtimestamp(float(value), timezone.utc).isoformat().replace(
            "+00:00", "Z"
        )
    except (TypeError, ValueError, OSError):
        return None


def normalize_datetime(value: Any) -> str | None:
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return iso_from_epoch(value)
    text = str(value)
    if text.endswith("Z") or "T" in text:
        return text
    try:
        parsed = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        return text
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def envelope(
    provider: str,
    operation: str,
    query_context: dict[str, Any],
    results: list[dict[str, Any]],
    *,
    pagination: dict[str, Any] | None = None,
    warnings: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "provider": provider,
        "operation": operation,
        "collected_at": utc_now(),
        "query_context": query_context,
        "results": results,
        "pagination": pagination or {},
        "warnings": warnings or [],
    }


def require_key(name: str, provider: str) -> str:
    from source_access import load_credentials
    load_credentials()
    value = os.environ.get(name, "").strip()
    if not value:
        raise ProviderError(
            provider,
            f"Credential is not configured. Set {name} in the local environment.",
        )
    return value


def get_json(
    provider: str,
    base_url: str,
    path: str,
    params: dict[str, Any],
    key_env: str,
    *,
    timeout: float = 30.0,
) -> dict[str, Any]:
    key = require_key(key_env, provider)
    clean_params = {key: value for key, value in params.items() if value not in (None, "")}
    url = f"{base_url}{path}"
    if clean_params:
        url = f"{url}?{urlencode(clean_params)}"
    request = Request(
        url,
        headers={
            "Authorization": f"Bearer {key}",
            "Accept": "application/json",
            "User-Agent": "deep-research-community-sources/1.0",
        },
        method="GET",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        raise ProviderError(
            provider,
            f"Provider returned HTTP {exc.code}.",
            status=exc.code,
            retry_after=exc.headers.get("Retry-After"),
        ) from exc
    except URLError as exc:
        raise ProviderError(provider, "Provider request failed.") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProviderError(provider, "Provider returned invalid JSON.") from exc
    if not isinstance(payload, dict):
        raise ProviderError(provider, "Provider returned an unexpected response shape.")
    return payload


JsonTransport = Callable[[Request, float], tuple[int, Mapping[str, str], bytes]]


def _urllib_json_transport(
    request: Request, timeout: float
) -> tuple[int, Mapping[str, str], bytes]:
    try:
        with urlopen(request, timeout=timeout) as response:
            return (
                response.status,
                response.headers,
                response.read(MAX_PROVIDER_RESPONSE_BYTES + 1),
            )
    except HTTPError as exc:
        return exc.code, exc.headers, exc.read(MAX_PROVIDER_RESPONSE_BYTES + 1)


def _transcriptapi_retry_delay(
    headers: Mapping[str, str], attempt: int
) -> float:
    retry_after = next(
        (
            str(value).strip()
            for name, value in headers.items()
            if str(name).lower() == "retry-after"
        ),
        "",
    )
    if re.fullmatch(r"\d+(?:\.\d+)?", retry_after):
        return min(
            TRANSCRIPTAPI_MAX_RETRY_DELAY_SECONDS,
            max(0.1, float(retry_after)),
        )
    return 1.5 * (attempt + 1)


def transcriptapi_get_json(
    path: str,
    params: dict[str, Any],
    *,
    timeout: float = 60.0,
    max_attempts: int = 2,
    transport: JsonTransport = _urllib_json_transport,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    """Call one read-only TranscriptAPI endpoint with one bounded retry."""

    key = require_key(TRANSCRIPTAPI_KEY_ENV, "transcriptapi")
    clean_params = {
        name: value for name, value in params.items() if value not in (None, "")
    }
    target = f"{TRANSCRIPTAPI_BASE_URL}{path}"
    if clean_params:
        target = f"{target}?{urlencode(clean_params)}"
    request = Request(
        target,
        headers={
            "Authorization": f"Bearer {key}",
            "Accept": "application/json",
            "User-Agent": "deep-research-youtube/1.0",
        },
        method="GET",
    )
    attempts = max(1, min(max_attempts, 2))
    for attempt in range(attempts):
        try:
            status, headers, body = transport(request, timeout)
        except (URLError, TimeoutError, OSError) as exc:
            if attempt + 1 < attempts:
                sleep(1.5 * (attempt + 1))
                continue
            raise ProviderError(
                "transcriptapi",
                "Provider request failed after a bounded retry.",
                retryable=True,
            ) from exc
        if len(body) > MAX_PROVIDER_RESPONSE_BYTES:
            raise ProviderError(
                "transcriptapi",
                "Provider response exceeded the configured size limit.",
                status=status,
            )
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ProviderError(
                "transcriptapi", "Provider returned invalid JSON.", status=status
            ) from exc
        if 200 <= status < 300:
            if not isinstance(payload, dict):
                raise ProviderError(
                    "transcriptapi",
                    "Provider returned an unexpected response shape.",
                    status=status,
                )
            return payload
        error = payload if isinstance(payload, dict) else {}
        retryable_value = error.get("retryable")
        retryable = retryable_value if isinstance(retryable_value, bool) else None
        if (
            status in TRANSCRIPTAPI_TRANSIENT_STATUSES
            and retryable is not False
            and attempt + 1 < attempts
        ):
            sleep(_transcriptapi_retry_delay(headers, attempt))
            continue
        retry_after = next(
            (
                str(value)
                for name, value in headers.items()
                if str(name).lower() == "retry-after"
            ),
            None,
        )
        raise ProviderError(
            "transcriptapi",
            f"Provider returned HTTP {status}.",
            status=status,
            retry_after=retry_after,
            provider_code=str(error.get("error")) if error.get("error") else None,
            retryable=retryable,
            credits_refunded=(
                bool(error["credits_refunded"])
                if isinstance(error.get("credits_refunded"), bool)
                else None
            ),
        )
    raise ProviderError("transcriptapi", "Provider request failed.")
def stats_api_query_params(operation: str, params: dict[str, Any]) -> dict[str, Any]:
    """Translate adapter options to the exact query contract of each API route."""

    clean_params = {
        key: value for key, value in params.items() if value not in (None, "")
    }
    if operation == "dataset":
        return {}
    if operation != "hsguru-meta":
        return clean_params

    source_id = str(clean_params.get("source_id") or "")
    if source_id.startswith("hsguru_meta_"):
        source_parts = source_id.removeprefix("hsguru_meta_").split("_")
        if len(source_parts) >= 2:
            clean_params.setdefault("format", source_parts[0])
            clean_params.setdefault("rank", "_".join(source_parts[1:]))

    translated: dict[str, Any] = {}
    for source_name, api_name in (
        ("format_name", "format"),
        ("rank_range", "rank"),
        ("period", "period"),
        ("min_games", "min_games"),
    ):
        if clean_params.get(source_name) is not None:
            translated[api_name] = clean_params[source_name]
    if clean_params.get("format") is not None:
        translated["format"] = clean_params["format"]
    if clean_params.get("rank") is not None:
        translated["rank"] = clean_params["rank"]
    return translated


def reddit_flags(post: dict[str, Any]) -> list[str]:
    flags: list[str] = []
    author = str(post.get("author") or "").lower()
    searchable = f"{post.get('title', '')} {post.get('text', '')}".lower()
    if author in {"automoderator", "modteam"}:
        flags.append("automated")
    if any(term in searchable for term in ("giveaway", "give-away", "розыгрыш")):
        flags.append("giveaway")
    for field, label in (
        ("is_crosspost", "crosspost"),
        ("stickied", "stickied"),
        ("locked", "locked"),
        ("over_18", "nsfw"),
    ):
        if post.get(field):
            flags.append(label)
    return flags


def normalize_reddit_post(
    post: dict[str, Any], position: int, rank_kind: str
) -> dict[str, Any]:
    published_at = normalize_datetime(post.get("created")) or iso_from_epoch(
        post.get("created_utc")
    )
    source_url = post.get("url")
    if not source_url and post.get("permalink"):
        source_url = f"https://www.reddit.com{post['permalink']}"
    return {
        "platform": "reddit",
        "source_kind": "post",
        "source_id": post.get("id"),
        "source_url": source_url,
        "author": post.get("author"),
        "community": post.get("subreddit"),
        "title": post.get("title"),
        "text": post.get("text") or "",
        "published_at": published_at,
        "metrics": {
            "score": post.get("upvotes"),
            "comments": post.get("comments"),
            "upvote_ratio": post.get("upvote_ratio"),
        },
        "provider_position": position,
        "provider_rank_kind": rank_kind,
        "classification_flags": reddit_flags(post),
    }


def normalize_reddit_posts(
    payload: dict[str, Any], operation: str, query_context: dict[str, Any]
) -> dict[str, Any]:
    posts = payload.get("posts")
    if not isinstance(posts, list):
        posts = []
    rank_kind = str(query_context.get("sort") or "provider_order")
    results = [
        normalize_reddit_post(post, position, rank_kind)
        for position, post in enumerate(posts, start=1)
        if isinstance(post, dict)
    ]
    warnings = [
        "Engagement is contextual metadata, not proof of truth or population prevalence.",
        "Review automated, giveaway, stickied, and crosspost flags before trend synthesis.",
    ]
    status = payload.get("listing_status")
    if status in {"truncated", "unknown"}:
        warnings.append(f"Reddit listing coverage is partial: {status}.")
    return envelope(
        "redditapi",
        operation,
        query_context,
        results,
        pagination={
            "next_cursor": payload.get("after"),
            "listing_status": status,
            "exhausted_reason": payload.get("exhausted_reason"),
        },
        warnings=warnings,
    )


def iter_reddit_nodes(nodes: Any, depth: int = 0):
    if not isinstance(nodes, list):
        return
    for node in nodes:
        if not isinstance(node, dict):
            continue
        kind = node.get("kind")
        data = node.get("data") if isinstance(node.get("data"), dict) else {}
        yield kind, data, depth
        replies = data.get("replies")
        if isinstance(replies, dict):
            children = replies.get("data", {}).get("children", [])
            yield from iter_reddit_nodes(children, depth + 1)
        elif isinstance(replies, list):
            yield from iter_reddit_nodes(replies, depth + 1)


def normalize_reddit_comments(
    payload: dict[str, Any], post_id: str
) -> dict[str, Any]:
    comments: list[dict[str, Any]] = []
    hidden_count = 0
    for kind, data, depth in iter_reddit_nodes(payload.get("comments", [])):
        if kind == "more":
            hidden_count += int(data.get("count") or len(data.get("children") or []))
            continue
        if kind != "t1":
            continue
        comment_id = data.get("id")
        comments.append(
            {
                "platform": "reddit",
                "source_kind": "comment",
                "source_id": comment_id,
                "source_url": (
                    f"https://www.reddit.com/comments/{post_id}/comment/{comment_id}/"
                    if comment_id
                    else None
                ),
                "author": data.get("author"),
                "community": data.get("subreddit"),
                "text": data.get("body") or "",
                "published_at": iso_from_epoch(data.get("created_utc")),
                "metrics": {"score": data.get("score", data.get("ups"))},
                "thread": {
                    "post_id": post_id,
                    "parent_id": data.get("parent_id"),
                    "depth": depth,
                },
            }
        )
    warnings = [
        "Comment trees are convenience samples; score and repetition do not establish prevalence."
    ]
    if hidden_count:
        warnings.append(f"The response contains placeholders for at least {hidden_count} comments.")
    if payload.get("listing_status") in {"truncated", "unknown"}:
        warnings.append("The provider does not establish that the comment tree is complete.")
    return envelope(
        "redditapi",
        "comments",
        {"post_id": post_id},
        comments,
        pagination={
            "listing_status": payload.get("listing_status"),
            "hidden_comment_count": hidden_count,
        },
        warnings=warnings,
    )


def normalize_x_tweet(
    tweet: dict[str, Any], position: int, product: str
) -> dict[str, Any]:
    author = tweet.get("author") if isinstance(tweet.get("author"), dict) else {}
    return {
        "platform": "x",
        "source_kind": "post",
        "source_id": tweet.get("id"),
        "source_url": tweet.get("url") or tweet.get("twitterUrl"),
        "author": {
            "id": author.get("id"),
            "username": author.get("userName"),
            "name": author.get("name"),
            "verified": bool(author.get("isVerified") or author.get("isBlueVerified")),
            "followers": author.get("followers"),
        },
        "text": tweet.get("text") or "",
        "published_at": normalize_datetime(tweet.get("createdAt")),
        "language": tweet.get("lang"),
        "metrics": {
            "likes": tweet.get("likeCount"),
            "replies": tweet.get("replyCount"),
            "reposts": tweet.get("retweetCount"),
            "quotes": tweet.get("quoteCount"),
            "views": tweet.get("viewCount"),
            "bookmarks": tweet.get("bookmarkCount"),
        },
        "provider_position": position,
        "provider_rank_kind": product.lower(),
        "classification_flags": ["reply"] if tweet.get("isReply") else [],
    }


def normalize_x_search(
    payload: dict[str, Any], query: str, product: str, cursor: str | None = None
) -> dict[str, Any]:
    tweets = payload.get("tweets")
    if not isinstance(tweets, list):
        tweets = []
    results = [
        normalize_x_tweet(tweet, position, product)
        for position, tweet in enumerate(tweets, start=1)
        if isinstance(tweet, dict)
    ]
    warnings = [
        "Top is provider relevance order, not a guaranteed engagement ranking.",
        "Engagement values are observations at collection time and are not proof of truth or prevalence.",
        "GetXAPI is a third-party service, not the official X API.",
    ]
    return envelope(
        "getxapi",
        "advanced_search",
        {"query": query, "product": product, "cursor": cursor},
        results,
        pagination={
            "has_more": payload.get("has_more"),
            "next_cursor": payload.get("next_cursor"),
        },
        warnings=warnings,
    )


YOUTUBE_VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


def youtube_video_id(value: str) -> str:
    """Normalize a bare YouTube id or a common public video URL."""

    candidate = value.strip()
    if YOUTUBE_VIDEO_ID_RE.fullmatch(candidate):
        return candidate
    parts = urlsplit(candidate)
    host = (parts.hostname or "").lower().removeprefix("www.")
    video_id: str | None = None
    if host == "youtu.be":
        video_id = parts.path.strip("/").split("/", 1)[0]
    elif host in {"youtube.com", "m.youtube.com", "music.youtube.com"}:
        if parts.path.rstrip("/") == "/watch":
            video_id = (parse_qs(parts.query).get("v") or [None])[0]
        else:
            path_parts = parts.path.strip("/").split("/")
            if len(path_parts) >= 2 and path_parts[0] in {"shorts", "embed", "live"}:
                video_id = path_parts[1]
    if not video_id or not YOUTUBE_VIDEO_ID_RE.fullmatch(video_id):
        raise ProviderError(
            "transcriptapi", "Expected a YouTube video URL or 11-character video id."
        )
    return video_id


def youtube_url(video_id: str, start: float | None = None) -> str:
    url = f"https://www.youtube.com/watch?v={video_id}"
    if start is not None:
        url = f"{url}&t={max(0, int(start))}s"
    return url


def parse_display_views(value: Any) -> int | None:
    if value in (None, ""):
        return None
    text = str(value).strip().upper().replace(",", "")
    match = re.search(r"(\d+(?:\.\d+)?)\s*([KMB])?", text)
    if not match:
        return None
    multiplier = {None: 1, "K": 1_000, "M": 1_000_000, "B": 1_000_000_000}
    return int(float(match.group(1)) * multiplier[match.group(2)])


def parse_display_duration(value: Any) -> int | None:
    if value in (None, ""):
        return None
    parts = str(value).strip().split(":")
    if not 1 <= len(parts) <= 3 or any(not part.isdigit() for part in parts):
        return None
    total = 0
    for part in parts:
        total = total * 60 + int(part)
    return total


def normalize_youtube_search(
    payload: dict[str, Any],
    query: str,
    limit: int,
    *,
    channel_id: str | None = None,
) -> dict[str, Any]:
    raw_results = payload.get("results")
    if not isinstance(raw_results, list):
        raw_results = []
    results: list[dict[str, Any]] = []
    for position, item in enumerate(raw_results, start=1):
        if not isinstance(item, dict):
            continue
        raw_id = str(item.get("id") or "")
        if not YOUTUBE_VIDEO_ID_RE.fullmatch(raw_id):
            continue
        results.append(
            {
                "platform": "youtube",
                "source_kind": "video_search_result",
                "source_id": raw_id,
                "source_url": youtube_url(raw_id),
                "title": item.get("title"),
                "channel": item.get("channel"),
                "metrics": {
                    "views": parse_display_views(item.get("views")),
                    "views_display": item.get("views"),
                    "duration_seconds": parse_display_duration(item.get("duration")),
                    "duration_display": item.get("duration"),
                },
                "provider_position": position,
                "provider_rank_kind": "search_relevance",
                "expertise": {
                    "status": "channel_scoped_unverified"
                    if channel_id
                    else "unverified",
                    "channel_id": channel_id,
                    "rule": "Verify professional role independently; views and channel name are insufficient.",
                },
                "evidence_status": "discovery_only",
            }
        )
    return envelope(
        "transcriptapi",
        "youtube_channel_search" if channel_id else "youtube_search",
        {"query": query, "limit": limit, "channel_id": channel_id},
        results,
        warnings=[
            "Search position is provider relevance, not quality, expertise, or popularity.",
            "Search results omit an exact publication timestamp; verify freshness on the YouTube page.",
            "A channel or view count does not establish professional-player status.",
            "Search records are discovery_only until the video and relevant transcript segment are inspected.",
            "TranscriptAPI is a third-party YouTube access provider.",
        ],
    )


def transcript_windows(
    segments: list[dict[str, Any]], span_seconds: float = 30.0
) -> list[dict[str, Any]]:
    windows: list[dict[str, Any]] = []
    current: list[dict[str, Any]] = []
    window_start = 0.0
    for segment in segments:
        start = float(segment["start"])
        if current and start >= window_start + span_seconds:
            windows.append(_transcript_window(current))
            current = []
        if not current:
            window_start = start
        current.append(segment)
    if current:
        windows.append(_transcript_window(current))
    return windows


def _transcript_window(segments: list[dict[str, Any]]) -> dict[str, Any]:
    start = float(segments[0]["start"])
    end = max(float(segment["end"]) for segment in segments)
    video_id = str(segments[0]["video_id"])
    return {
        "start": start,
        "end": round(end, 2),
        "text": " ".join(str(segment["text"]).strip() for segment in segments).strip(),
        "timestamp_url": youtube_url(video_id, start),
        "segment_count": len(segments),
    }


def normalize_youtube_transcript(
    payload: dict[str, Any],
    video_id: str,
    *,
    language: str | None = None,
    translate_to: str | None = None,
    provider: str = "transcriptapi",
    operation: str = "youtube_transcript",
    extra_warnings: list[str] | None = None,
) -> dict[str, Any]:
    raw_segments = payload.get("transcript")
    if not isinstance(raw_segments, list):
        raw_segments = []
    segments: list[dict[str, Any]] = []
    for item in raw_segments:
        if not isinstance(item, dict) or not isinstance(item.get("text"), str):
            continue
        try:
            start = max(0.0, float(item.get("start", 0.0)))
            duration = max(0.0, float(item.get("duration", 0.0)))
        except (TypeError, ValueError):
            continue
        segments.append(
            {
                "video_id": video_id,
                "start": round(start, 2),
                "duration": round(duration, 2),
                "end": round(start + duration, 2),
                "text": item["text"],
                "timestamp_url": youtube_url(video_id, start),
            }
        )
    digest = hashlib.sha256(
        json.dumps(segments, ensure_ascii=False, separators=(",", ":")).encode(
            "utf-8"
        )
    ).hexdigest()
    result = {
        "platform": "youtube",
        "source_kind": "video_transcript",
        "caption_provider": provider,
        "source_id": video_id,
        "source_url": youtube_url(video_id),
        "language_requested": language,
        "translated_to": payload.get("translated_to") or translate_to,
        "segments": segments,
        "evidence_windows": transcript_windows(segments),
        "segment_count": len(segments),
        "content_hash": digest,
        "evidence_status": "inspect_segments_before_claim",
    }
    warnings = [
        "Captions may be auto-generated and can misrecognize names, game terms, numbers, or negation.",
        "Use timestamped segments as locators; verify consequential claims against the video context.",
        "A transcript records what was said, not whether the statement is correct or current.",
        "Do not reproduce a full transcript in the final answer; quote minimally and cite the video timestamp.",
    ]
    if translate_to:
        warnings.append(
            "Provider translation was requested and may consume additional credits; retain the original-language evidence when available."
        )
    warnings.extend(extra_warnings or [])
    return envelope(
        provider,
        operation,
        {
            "video_id": video_id,
            "language": language,
            "translate_to": translate_to,
        },
        [result],
        warnings=warnings,
    )


PublicCaptionFetcher = Callable[
    [str, list[str] | None], tuple[list[dict[str, Any]], dict[str, Any]]
]


def _youtube_transcript_api_fetch(
    video_id: str, languages: list[str] | None
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Read a public caption track through the optional youtube-transcript-api."""

    try:
        from youtube_transcript_api import YouTubeTranscriptApi
    except ImportError as exc:  # pragma: no cover - exercised through doctor/tests
        raise ProviderError(
            "youtube_public_captions",
            "Optional dependency is unavailable. Run with `uv run --with youtube-transcript-api` or install youtube-transcript-api locally.",
        ) from exc
    try:
        transcript = YouTubeTranscriptApi().fetch(video_id, languages=languages)
        rows = transcript.to_raw_data()
    except Exception as exc:  # library exceptions vary by release
        raise ProviderError(
            "youtube_public_captions",
            "Public YouTube captions are unavailable for this video.",
        ) from exc
    metadata = {
        "language_code": getattr(transcript, "language_code", None),
        "language": getattr(transcript, "language", None),
        "is_generated": getattr(transcript, "is_generated", None),
    }
    return rows if isinstance(rows, list) else [], metadata


def public_youtube_transcript(
    video_id: str,
    *,
    language: str | None = None,
    fetcher: PublicCaptionFetcher = _youtube_transcript_api_fetch,
) -> dict[str, Any]:
    """Explicit reserve path for public captions when TranscriptAPI is unavailable."""

    languages = [language] if language else None
    try:
        rows, metadata = fetcher(video_id, languages)
    except ProviderError:
        raise
    except Exception as exc:
        raise ProviderError(
            "youtube_public_captions",
            "Public YouTube caption retrieval failed.",
        ) from exc
    payload = {"transcript": rows}
    normalized = normalize_youtube_transcript(
        payload,
        video_id,
        language=language,
        provider="youtube_public_captions",
        operation="youtube_public_transcript",
        extra_warnings=[
            "This is an explicit reserve route, not a hidden replacement for TranscriptAPI; record the primary-provider gap.",
            "Public caption access is unofficial and can stop working or be blocked independently of the YouTube page.",
        ],
    )
    if normalized["results"]:
        normalized["results"][0]["caption_track"] = metadata
        normalized["results"][0]["fallback_role"] = "explicit_reserve"
    normalized["query_context"]["fallback_role"] = "explicit_reserve"
    return normalized


YTDLP_PROVIDER = "yt-dlp"
YTDLP_TIMEOUT_SECONDS = 120.0
# Spoken languages whose caption tracks are read when the video language is unknown.
YTDLP_CAPTION_LANGUAGES = ("en", "ru")
VTT_TIMING_RE = re.compile(
    r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{3})\s+-->\s+(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{3})"
)
VTT_TAG_RE = re.compile(r"<[^>]*>")
YtdlpRunner = Callable[[list[str], float], tuple[int, str, str]]


def _run_ytdlp(argv: list[str], timeout: float) -> tuple[int, str, str]:
    try:
        done = subprocess.run(
            argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ProviderError(YTDLP_PROVIDER, "yt-dlp did not finish.") from exc
    return done.returncode, done.stdout, done.stderr


def parse_vtt(text: str) -> list[dict[str, Any]]:
    """WebVTT cues as transcript rows.

    Rolling automatic captions repeat the previous line in every cue; a line equal
    to the one just kept is dropped, so each spoken line appears once.
    """
    from html import unescape

    rows: list[dict[str, Any]] = []
    last = None
    for block in re.split(r"\r?\n[ \t]*\r?\n", text):
        lines = block.splitlines()
        timing = next((index for index, line in enumerate(lines) if "-->" in line), None)
        match = VTT_TIMING_RE.search(lines[timing]) if timing is not None else None
        if not match:
            continue
        values = [int(value or 0) for value in match.groups()]
        start = values[0] * 3600 + values[1] * 60 + values[2] + values[3] / 1000
        end = values[4] * 3600 + values[5] * 60 + values[6] + values[7] / 1000
        for line in lines[timing + 1:]:
            clean = " ".join(unescape(VTT_TAG_RE.sub("", line)).split())
            if not clean or clean == last:
                continue
            rows.append({"start": start, "duration": max(0.0, end - start), "text": clean})
            last = clean
    return rows


def ytdlp_caption_track(info: dict[str, Any]) -> tuple[str, bool] | None:
    """(track key, automatic) to read, or None.

    Manual subtitles in the spoken language come first, then the automatic
    captions of the spoken language, then creator subtitles in English or
    Russian. A machine-translated automatic track is never chosen: it is not
    what was said.
    """
    spoken = str(info.get("language") or "").split("-")[0].lower()
    manual = info.get("subtitles") if isinstance(info.get("subtitles"), dict) else {}
    automatic = info.get("automatic_captions") if isinstance(info.get("automatic_captions"), dict) else {}

    def manual_in(code: str) -> str | None:
        return next((key for key in manual if key.split("-")[0].lower() == code), None)

    if spoken and manual_in(spoken):
        return str(manual_in(spoken)), False
    for key in ((f"{spoken}-orig", spoken) if spoken else ()):
        if key in automatic:
            return key, True
    for code in YTDLP_CAPTION_LANGUAGES:
        if manual_in(code):
            return str(manual_in(code)), False
    if not spoken:
        for code in YTDLP_CAPTION_LANGUAGES:
            if f"{code}-orig" in automatic:
                return f"{code}-orig", True
    return None


def ytdlp_youtube_transcript(
    video: str,
    *,
    executable: str | None = None,
    runner: YtdlpRunner = _run_ytdlp,
    timeout: float = YTDLP_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Free route through a local yt-dlp: metadata, description and one caption track.

    No media is downloaded. The first call reads the video metadata, the second
    writes only the chosen caption track from that metadata. Without ``yt-dlp``
    on PATH the route is unavailable and raises ``ProviderError``.
    """

    video_id = youtube_video_id(video)
    program = executable or shutil.which("yt-dlp")
    if not program:
        raise ProviderError(YTDLP_PROVIDER, "yt-dlp is not installed or is not on PATH.")
    base = [program, "--ignore-config", "--no-warnings", "--no-playlist", "--skip-download"]
    code, output, _ = runner([*base, "--dump-single-json", youtube_url(video_id)], timeout)
    try:
        info = json.loads(output) if code == 0 else None
    except json.JSONDecodeError:
        info = None
    if not isinstance(info, dict):
        raise ProviderError(YTDLP_PROVIDER, "yt-dlp could not read this video.")
    track = ytdlp_caption_track(info)
    rows: list[dict[str, Any]] = []
    if track:
        key, automatic = track
        with tempfile.TemporaryDirectory(prefix="ytdlp-") as temp:
            info_path = Path(temp) / "info.json"
            info_path.write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
            runner([
                *base, "--load-info-json", str(info_path),
                "--write-auto-subs" if automatic else "--write-subs", "--sub-langs", key,
                "--sub-format", "vtt", "-o", str(Path(temp) / "captions.%(ext)s"),
            ], timeout)
            files = sorted(Path(temp).glob("captions*.vtt"))
            if files:
                rows = parse_vtt(files[0].read_text(encoding="utf-8", errors="replace"))
    warnings = [
        "yt-dlp is a free local reserve route, not TranscriptAPI; record which route produced the text.",
        "Only metadata, the description and one caption track are read; no media is downloaded.",
    ]
    if not rows:
        warnings.append("yt-dlp found no caption track in the spoken language; only the description was read.")
    normalized = normalize_youtube_transcript(
        {"transcript": rows}, video_id, language=track[0] if track and rows else None,
        provider=YTDLP_PROVIDER, operation="youtube_ytdlp_transcript", extra_warnings=warnings,
    )
    description = str(info.get("description") or "")
    upload = str(info.get("upload_date") or "")
    version = info.get("_version") if isinstance(info.get("_version"), dict) else {}
    normalized["results"][0].update({
        "title": info.get("title"),
        "channel": info.get("channel") or info.get("uploader"),
        "published_at": f"{upload[:4]}-{upload[4:6]}-{upload[6:8]}" if re.fullmatch(r"\d{8}", upload) else None,
        "duration_seconds": info.get("duration"),
        "description": description,
        "description_sha256": hashlib.sha256(description.encode("utf-8")).hexdigest(),
        "caption_track": {"language": track[0], "automatic": track[1]} if track and rows else None,
        "retrieval": {"route": YTDLP_PROVIDER, "tool_version": version.get("version"), "media_downloaded": False},
        "fallback_role": "free_reserve",
    })
    normalized["query_context"]["fallback_role"] = "free_reserve"
    return normalized


def timeframe_cutoff(
    timeframe: str | None, *, now: datetime | None = None
) -> datetime | None:
    """Return a UTC datetime cutoff for day/week/month/year, or None for 'all'."""

    key = (timeframe or "all").strip().lower()
    days = TIMEFRAME_DAYS.get(key)
    if days is None:
        return None
    base = now or datetime.now(timezone.utc)
    if base.tzinfo is None:
        base = base.replace(tzinfo=timezone.utc)
    return base - timedelta(days=days)


def _parse_published_dt(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    raw = value.strip()
    if re.fullmatch(r"\d{8}", raw):
        return datetime(
            int(raw[:4]), int(raw[4:6]), int(raw[6:8]), tzinfo=timezone.utc
        )
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        return datetime(
            int(raw[:4]), int(raw[5:7]), int(raw[8:10]), tzinfo=timezone.utc
        )
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _query_tokens(query: str) -> list[str]:
    tokens = [
        tok.lower()
        for tok in re.findall(r"[A-Za-zА-Яа-яЁё0-9]+", query)
        if len(tok) >= 2
    ]
    return list(dict.fromkeys(tokens))


def _token_match_score(tokens: list[str], title: str, text: str) -> int:
    if not tokens:
        return 1
    hay_title = title.lower()
    hay_text = text.lower()
    score = 0
    for tok in tokens:
        if tok in hay_title:
            score += 3
        elif tok in hay_text:
            score += 1
    return score


def youtube_data_api_search(
    query: str,
    limit: int = 20,
    *,
    timeframe: str = "all",
    now: datetime | None = None,
    opener: Callable[..., Any] = urlopen,
) -> dict[str, Any]:
    """Search YouTube via official Data API v3 with exact publishedAfter filtering."""

    api_key = os.environ.get(YOUTUBE_API_KEY_ENV, "").strip()
    if not api_key:
        raise ProviderError(
            "youtube_data_api",
            f"Missing {YOUTUBE_API_KEY_ENV} environment variable.",
        )
    cutoff = timeframe_cutoff(timeframe, now=now)
    params: dict[str, Any] = {
        "part": "snippet",
        "type": "video",
        "q": query,
        "maxResults": min(max(1, limit), 50),
        "order": "relevance",
        "key": api_key,
    }
    if cutoff is not None:
        params["publishedAfter"] = cutoff.strftime("%Y-%m-%dT%H:%M:%SZ")
    url = f"{YOUTUBE_DATA_API_SEARCH_URL}?{urlencode(params)}"
    request = Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "deep-research-youtube/1.0",
        },
    )
    try:
        with opener(request, timeout=20.0) as response:
            raw = response.read(MAX_PROVIDER_RESPONSE_BYTES + 1)
    except HTTPError as exc:
        raise ProviderError(
            "youtube_data_api",
            f"YouTube Data API returned HTTP {exc.code}.",
            status=exc.code,
        ) from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise ProviderError(
            "youtube_data_api",
            "YouTube Data API request failed.",
        ) from exc
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProviderError(
            "youtube_data_api", "YouTube Data API returned invalid JSON."
        ) from exc

    results: list[dict[str, Any]] = []
    for item in payload.get("items") or []:
        if not isinstance(item, dict):
            continue
        vid_obj = item.get("id") if isinstance(item.get("id"), dict) else {}
        video_id = str(vid_obj.get("videoId") or "").strip()
        if not YOUTUBE_VIDEO_ID_RE.fullmatch(video_id):
            continue
        snippet = item.get("snippet") if isinstance(item.get("snippet"), dict) else {}
        published_at = snippet.get("publishedAt")
        pub_dt = _parse_published_dt(published_at)
        if cutoff is not None and pub_dt is not None and pub_dt < cutoff:
            continue
        results.append(
            {
                "platform": "youtube",
                "id": video_id,
                "video_id": video_id,
                "source_url": youtube_url(video_id),
                "title": html_lib.unescape(str(snippet.get("title") or "")).strip(),
                "channel": html_lib.unescape(
                    str(snippet.get("channelTitle") or "")
                ).strip(),
                "channel_id": snippet.get("channelId"),
                "published_at": published_at,
                "snippet": html_lib.unescape(
                    str(snippet.get("description") or "")
                ).strip(),
                "retrieval": {"route": "youtube_data_api"},
            }
        )
        if len(results) >= limit:
            break

    return envelope(
        "youtube_data_api",
        "youtube_search",
        {"query": query, "limit": limit, "timeframe": timeframe},
        results,
        warnings=[
            "Video publication timestamps come from YouTube Data API v3; verify gameplay patch separately.",
        ],
    )


YOUTUBE_WEB_SEARCH_URL = "https://www.youtube.com/results"
YOUTUBE_SEARCH_SP: dict[str, str] = {
    "day": "EgIIAg==",
    "week": "EgIIAw==",
    "month": "EgIIBA==",
    "year": "EgIIBQ==",
}
YOUTUBE_CONSENT_COOKIE = (
    "SOCS=CAISNQgDEitib3FfaWRlbnRpdHlmcm9udGVuZHVpc2VydmVyXzIwMjMwODI5LjA3X3AxGgJlbiACGgYIgJn_pwY"
)


def _youtube_search_url(query: str, timeframe: str = "all") -> str:
    params: dict[str, str] = {"search_query": query}
    sp = YOUTUBE_SEARCH_SP.get((timeframe or "all").strip().lower())
    if sp:
        params["sp"] = sp
    return f"{YOUTUBE_WEB_SEARCH_URL}?{urlencode(params)}"


def _parse_relative_published_text(
    text: str | None, *, now: datetime | None = None
) -> str | None:
    """Convert YouTube relative age labels ('4h ago', 'Streamed 2d ago') to approximate UTC ISO."""

    if not text:
        return None
    cleaned = text.replace("\xa0", " ").strip().lower()
    match = re.search(
        r"(\d+)\s*(s|sec|secs|second|seconds|m|min|mins|minute|minutes|h|hr|hrs|hour|hours|d|day|days|w|wk|wks|week|weeks|mo|mon|month|months|y|yr|yrs|year|years)\b",
        cleaned,
    )
    if not match:
        return None
    amount = int(match.group(1))
    unit = match.group(2)
    ref = now or datetime.now(timezone.utc)
    if unit.startswith("s"):
        dt = ref - timedelta(seconds=amount)
    elif unit in {"m", "min", "mins", "minute", "minutes"}:
        dt = ref - timedelta(minutes=amount)
    elif unit.startswith("h"):
        dt = ref - timedelta(hours=amount)
    elif unit.startswith("d"):
        dt = ref - timedelta(days=amount)
    elif unit.startswith("w"):
        dt = ref - timedelta(days=amount * 7)
    elif unit.startswith("mo") or unit == "mon":
        dt = ref - timedelta(days=amount * 30)
    else:
        dt = ref - timedelta(days=amount * 365)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _extract_yt_runs_text(node: Any) -> str:
    if not isinstance(node, dict):
        return ""
    if isinstance(node.get("simpleText"), str):
        return node["simpleText"].strip()
    runs = node.get("runs")
    if isinstance(runs, list):
        return "".join(str(r.get("text") or "") for r in runs if isinstance(r, dict)).strip()
    return ""


def _iter_video_renderers(obj: Any) -> Any:
    if isinstance(obj, dict):
        if isinstance(obj.get("videoRenderer"), dict):
            yield obj["videoRenderer"]
        for value in obj.values():
            yield from _iter_video_renderers(value)
    elif isinstance(obj, list):
        for item in obj:
            yield from _iter_video_renderers(item)


def youtube_web_search(
    query: str,
    limit: int = 20,
    *,
    timeframe: str = "all",
    now: datetime | None = None,
    opener: Callable[..., Any] = urlopen,
) -> dict[str, Any]:
    """Free direct YouTube search with native server-side date filters (no API key required)."""

    url = _youtube_search_url(query, timeframe)
    request = Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
            ),
            "Accept-Language": "en-US,en;q=0.9",
            "Cookie": YOUTUBE_CONSENT_COOKIE,
        },
    )
    try:
        with opener(request, timeout=15.0) as response:
            body = response.read(4 * 1024 * 1024).decode("utf-8", errors="ignore")
    except HTTPError as exc:
        raise ProviderError(
            "youtube_web",
            f"YouTube web search returned HTTP {exc.code}.",
            status=exc.code,
        ) from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise ProviderError("youtube_web", "YouTube web search request failed.") from exc

    marker = "var ytInitialData = "
    idx = body.find(marker)
    if idx == -1:
        raise ProviderError("youtube_web", "YouTube search page did not include ytInitialData.")
    try:
        data, _ = json.JSONDecoder().raw_decode(body[idx + len(marker) :])
    except json.JSONDecodeError as exc:
        raise ProviderError("youtube_web", "Failed to decode YouTube search JSON.") from exc

    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    for renderer in _iter_video_renderers(data):
        video_id = str(renderer.get("videoId") or "").strip()
        if not YOUTUBE_VIDEO_ID_RE.fullmatch(video_id) or video_id in seen:
            continue
        seen.add(video_id)
        title = _extract_yt_runs_text(renderer.get("title"))
        channel = _extract_yt_runs_text(renderer.get("ownerText")) or _extract_yt_runs_text(
            renderer.get("longBylineText")
        )
        channel_id: str | None = None
        owner_runs = (renderer.get("ownerText") or {}).get("runs")
        if isinstance(owner_runs, list) and owner_runs and isinstance(owner_runs[0], dict):
            browse = (
                (owner_runs[0].get("navigationEndpoint") or {}).get("browseEndpoint") or {}
            )
            cid = browse.get("browseId")
            if isinstance(cid, str) and YOUTUBE_CHANNEL_ID_RE.fullmatch(cid):
                channel_id = cid
        published_display = _extract_yt_runs_text(renderer.get("publishedTimeText")) or None
        published_at = _parse_relative_published_text(published_display, now=now)
        views_display = _extract_yt_runs_text(renderer.get("viewCountText")) or None
        duration_display = _extract_yt_runs_text(renderer.get("lengthText")) or None
        snippet_parts: list[str] = []
        for item in renderer.get("detailedMetadataSnippets") or []:
            if isinstance(item, dict):
                txt = _extract_yt_runs_text(item.get("snippetText"))
                if txt:
                    snippet_parts.append(txt)
        if not snippet_parts:
            fallback_snip = _extract_yt_runs_text(renderer.get("descriptionSnippet"))
            if fallback_snip:
                snippet_parts.append(fallback_snip)
        results.append(
            {
                "platform": "youtube",
                "id": video_id,
                "video_id": video_id,
                "source_url": youtube_url(video_id),
                "title": title,
                "channel": channel,
                "channel_id": channel_id,
                "published_at": published_at,
                "published_display": published_display,
                "duration_seconds": parse_display_duration(duration_display),
                "views": parse_display_views(views_display),
                "snippet": " ".join(snippet_parts)[:800],
                "retrieval": {"route": "youtube_web"},
            }
        )
        if len(results) >= limit:
            break

    return envelope(
        "youtube_web",
        "youtube_search",
        {"query": query, "limit": limit, "timeframe": timeframe},
        results,
        warnings=[
            "YouTube web search uses YouTube's native date filter without an API key; timestamps are derived from relative upload age.",
        ],
    )


def ytdlp_youtube_search(
    query: str,
    limit: int = 12,
    *,
    timeframe: str = "all",
    now: datetime | None = None,
    executable: str | None = None,
    runner: YtdlpRunner = _run_ytdlp,
    timeout: float = YTDLP_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Free local yt-dlp YouTube search with native date filter URL and flat-playlist speed."""

    program = executable or shutil.which("yt-dlp")
    if not program:
        raise ProviderError(YTDLP_PROVIDER, "yt-dlp is not installed or is not on PATH.")
    cutoff = timeframe_cutoff(timeframe, now=now)
    fetch_count = min(25, max(limit, limit * 2 if cutoff is not None else limit))
    tf_key = (timeframe or "all").strip().lower()
    if tf_key in YOUTUBE_SEARCH_SP:
        target = _youtube_search_url(query, tf_key)
    else:
        target = f"ytsearch{fetch_count}:{query}"
    cmd = [
        program,
        "--ignore-config",
        "--no-warnings",
        "--flat-playlist",
        "--playlist-end",
        str(fetch_count),
        "--skip-download",
        "--dump-json",
        target,
    ]
    code, output, _ = runner(cmd, timeout)
    if code != 0 and not output.strip():
        raise ProviderError(YTDLP_PROVIDER, "yt-dlp search failed.")

    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    for line in output.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            info = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(info, dict):
            continue
        video_id = str(info.get("id") or "").strip()
        if not YOUTUBE_VIDEO_ID_RE.fullmatch(video_id) or video_id in seen:
            continue
        upload = str(info.get("upload_date") or "").strip()
        published_at: str | None = None
        pub_dt: datetime | None = None
        if re.fullmatch(r"\d{8}", upload):
            published_at = f"{upload[:4]}-{upload[4:6]}-{upload[6:8]}"
            pub_dt = _parse_published_dt(published_at)
        elif isinstance(info.get("timestamp"), (int, float)):
            pub_dt = datetime.fromtimestamp(float(info["timestamp"]), tz=timezone.utc)
            published_at = pub_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        if cutoff is not None and pub_dt is not None and pub_dt < cutoff:
            continue
        seen.add(video_id)
        desc = str(info.get("description") or "").strip()
        results.append(
            {
                "platform": "youtube",
                "id": video_id,
                "video_id": video_id,
                "source_url": youtube_url(video_id),
                "title": str(info.get("title") or "").strip(),
                "channel": str(info.get("channel") or info.get("uploader") or "").strip(),
                "channel_id": info.get("channel_id"),
                "published_at": published_at,
                "duration_seconds": info.get("duration"),
                "views": info.get("view_count"),
                "snippet": desc[:800],
                "retrieval": {"route": "ytdlp_search", "media_downloaded": False},
            }
        )
        if len(results) >= limit:
            break

    results.sort(key=lambda r: r.get("published_at") or "", reverse=True)
    return envelope(
        YTDLP_PROVIDER,
        "youtube_search",
        {"query": query, "limit": limit, "timeframe": timeframe},
        results,
        warnings=[
            "yt-dlp search is a free local route with native YouTube date filtering; verify gameplay patch separately.",
        ],
    )


def _load_hearthstone_registry() -> dict[str, Any]:
    if not HEARTHSTONE_SOURCES_PATH.is_file():
        return {}
    try:
        data = json.loads(HEARTHSTONE_SOURCES_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def load_default_youtube_handles(*, tier: str | None = "core") -> list[str]:
    """Return YouTube channel handles/URLs registered in hearthstone-sources.json."""

    registry = _load_hearthstone_registry()
    handles: list[str] = []
    seen: set[str] = set()
    for creator in registry.get("creators") or []:
        if not isinstance(creator, dict):
            continue
        if tier and creator.get("tier") and creator.get("tier") != tier:
            continue
        urls: list[str] = []
        for field in ("entry_urls", "owner_urls"):
            val = creator.get(field)
            if isinstance(val, list):
                urls.extend(str(u) for u in val if isinstance(u, str))
        for raw_url in urls:
            if "youtube.com/" not in raw_url:
                continue
            cleaned = raw_url.split("?")[0].rstrip("/")
            if cleaned.endswith("/videos"):
                cleaned = cleaned[:-7]
            if cleaned not in seen:
                seen.add(cleaned)
                handles.append(cleaned)
    return handles


def _resolve_youtube_channel_id(
    channel_ref: str,
    *,
    cache: dict[str, str] | None = None,
    opener: Callable[..., Any] = urlopen,
) -> str | None:
    ref = channel_ref.strip()
    if YOUTUBE_CHANNEL_ID_RE.fullmatch(ref):
        return ref
    match = re.search(r"/channel/(UC[A-Za-z0-9_-]{20,28})", ref)
    if match:
        return match.group(1)
    if cache is not None and ref in cache and YOUTUBE_CHANNEL_ID_RE.fullmatch(cache[ref]):
        return cache[ref]
    url = ref if ref.startswith(("http://", "https://")) else f"https://www.youtube.com/{ref.lstrip('/')}"
    request = Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; deep-research-youtube/1.0)",
            "Accept-Language": "en-US,en;q=0.9",
            "Cookie": "SOCS=CAISNQgDEitib3FfaWRlbnRpdHlmcm9udGVuZHVpc2VydmVyXzIwMjMwODI5LjA3X3AxGgJlbiACGgYIgJn_pwY",
        },
    )
    try:
        with opener(request, timeout=12.0) as response:
            body = response.read(2 * 1024 * 1024).decode("utf-8", errors="ignore")
    except (HTTPError, URLError, TimeoutError, OSError):
        return None
    for pat in (
        r'channel_id=(UC[A-Za-z0-9_-]{20,28})',
        r'"externalId"\s*:\s*"(UC[A-Za-z0-9_-]{20,28})"',
        r'"browseId"\s*:\s*"(UC[A-Za-z0-9_-]{20,28})"',
        r'"channelId"\s*:\s*"(UC[A-Za-z0-9_-]{20,28})"',
    ):
        found = re.search(pat, body)
        if found:
            cid = found.group(1)
            if cache is not None:
                cache[ref] = cid
            return cid
    return None


def parse_youtube_rss(xml_text: str) -> list[dict[str, Any]]:
    """Parse a public YouTube channel Atom feed into video dicts with exact timestamps."""

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []
    ns = {
        "atom": "http://www.w3.org/2005/Atom",
        "yt": "http://www.youtube.com/xml/schemas/2015",
        "media": "http://search.yahoo.com/mrss/",
    }
    feed_channel = (root.findtext("atom:title", default="", namespaces=ns) or "").strip()
    feed_cid = (root.findtext("yt:channelId", default="", namespaces=ns) or "").strip() or None
    rows: list[dict[str, Any]] = []
    for entry in root.findall("atom:entry", ns):
        video_id = (entry.findtext("yt:videoId", default="", namespaces=ns) or "").strip()
        if not YOUTUBE_VIDEO_ID_RE.fullmatch(video_id):
            continue
        title = (entry.findtext("atom:title", default="", namespaces=ns) or "").strip()
        published = (entry.findtext("atom:published", default="", namespaces=ns) or "").strip() or None
        author = (entry.findtext("atom:author/atom:name", default="", namespaces=ns) or feed_channel).strip()
        desc = (entry.findtext("media:group/media:description", default="", namespaces=ns) or "").strip()
        rows.append(
            {
                "platform": "youtube",
                "id": video_id,
                "video_id": video_id,
                "source_url": youtube_url(video_id),
                "title": title,
                "channel": author,
                "channel_id": feed_cid,
                "published_at": published,
                "snippet": desc[:800],
                "retrieval": {"route": "youtube_rss"},
            }
        )
    return rows


def youtube_rss_search(
    query: str,
    *,
    channels: list[str] | None = None,
    timeframe: str = "month",
    limit: int = 20,
    now: datetime | None = None,
    cache_dir: Path | None = None,
    opener: Callable[..., Any] = urlopen,
) -> dict[str, Any]:
    """Search recent uploads across trusted Hearthstone YouTube channels via free RSS."""

    refs = list(channels) if channels else load_default_youtube_handles(tier=None)
    cutoff = timeframe_cutoff(timeframe, now=now)
    tokens = _query_tokens(query)

    cache_path = (cache_dir or default_cache_dir()) / "yt-channel-ids.json"
    id_cache: dict[str, str] = {}
    try:
        raw_cache = json.loads(cache_path.read_text(encoding="utf-8"))
        if isinstance(raw_cache, dict):
            id_cache = {str(k): str(v) for k, v in raw_cache.items()}
    except (OSError, json.JSONDecodeError):
        id_cache = {}
    before_cache = dict(id_cache)

    def fetch_one(ref: str) -> list[dict[str, Any]]:
        cid = _resolve_youtube_channel_id(ref, cache=id_cache, opener=opener)
        if not cid:
            return []
        url = f"{YOUTUBE_RSS_URL}?{urlencode({'channel_id': cid})}"
        req = Request(url, headers={"User-Agent": "deep-research-youtube-rss/1.0"})
        try:
            with opener(req, timeout=12.0) as resp:
                xml_body = resp.read(1024 * 1024).decode("utf-8", errors="ignore")
        except (HTTPError, URLError, TimeoutError, OSError):
            return []
        return parse_youtube_rss(xml_body)

    all_videos: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=min(8, max(1, len(refs)))) as pool:
        for batch in pool.map(fetch_one, refs):
            all_videos.extend(batch)

    if id_cache != before_cache:
        try:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(
                json.dumps(id_cache, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except OSError:
            pass

    scored: list[tuple[int, str, dict[str, Any]]] = []
    seen: set[str] = set()
    for row in all_videos:
        vid = row["video_id"]
        if vid in seen:
            continue
        pub_dt = _parse_published_dt(row.get("published_at"))
        if cutoff is not None and pub_dt is not None and pub_dt < cutoff:
            continue
        score = _token_match_score(tokens, row.get("title", ""), row.get("snippet", ""))
        if tokens and score == 0:
            continue
        seen.add(vid)
        scored.append((score, row.get("published_at") or "", row))

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    results = [item[2] for item in scored[:limit]]
    return envelope(
        "youtube_rss",
        "youtube_rss_search",
        {
            "query": query,
            "limit": limit,
            "timeframe": timeframe,
            "channels_checked": len(refs),
        },
        results,
        warnings=[
            "YouTube RSS covers the latest ~15 uploads per registered channel with exact publication timestamps.",
        ],
    )


def youtube_search_dispatch(
    query: str,
    limit: int = 20,
    *,
    timeframe: str = "all",
    route: str = "auto",
) -> dict[str, Any]:
    """Pick the best freshness-capable YouTube search route (works without any API key)."""

    selected = (route or "auto").strip().lower()
    if selected == "api":
        return youtube_data_api_search(query, limit, timeframe=timeframe)
    if selected == "web":
        return youtube_web_search(query, limit, timeframe=timeframe)
    if selected == "ytdlp":
        return ytdlp_youtube_search(query, limit, timeframe=timeframe)
    if selected == "rss":
        return youtube_rss_search(query, timeframe=timeframe, limit=limit)
    if selected == "transcriptapi":
        payload = transcriptapi_get_json("/search", {"q": query, "limit": limit})
        return normalize_youtube_search(payload, query, limit)

    # Auto mode:
    # 1) Optional YouTube Data API v3 (only if user configured YOUTUBE_API_KEY)
    # 2) Free direct YouTube web search with native server-side date filter (sp=)
    # 3) Free local yt-dlp flat-playlist search (uses same sp= URL)
    # 4) Free RSS search across 23 registered Hearthstone channels (exact timestamps)
    # 5) Undated TranscriptAPI fallback only if all free routes fail/return empty
    errors: list[str] = []
    if os.environ.get(YOUTUBE_API_KEY_ENV, "").strip():
        try:
            res = youtube_data_api_search(query, limit, timeframe=timeframe)
            if res.get("results"):
                return res
        except ProviderError as exc:
            errors.append(str(exc))

    try:
        web_res = youtube_web_search(query, limit, timeframe=timeframe)
        if web_res.get("results"):
            return web_res
    except ProviderError as exc:
        errors.append(str(exc))

    if shutil.which("yt-dlp"):
        try:
            ytdlp_res = ytdlp_youtube_search(query, limit, timeframe=timeframe)
            if ytdlp_res.get("results"):
                return ytdlp_res
        except ProviderError as exc:
            errors.append(str(exc))

    rss_res: dict[str, Any] | None = None
    try:
        rss_res = youtube_rss_search(query, timeframe=timeframe, limit=limit)
        if rss_res.get("results"):
            return rss_res
    except ProviderError as exc:
        errors.append(str(exc))

    if os.environ.get(TRANSCRIPTAPI_KEY_ENV, "").strip():
        payload = transcriptapi_get_json("/search", {"q": query, "limit": limit})
        out = normalize_youtube_search(payload, query, limit)
        if timeframe != "all":
            out["warnings"].append(
                f"Free YouTube routes returned no matches for timeframe={timeframe}; fell back to undated TranscriptAPI search."
            )
        return out

    if rss_res is not None:
        return rss_res
    raise ProviderError(
        "youtube_web",
        "; ".join(errors) if errors else "All YouTube search routes failed.",
    )


def load_default_telegram_channels() -> list[str]:
    """Return Russian Hearthstone Telegram channels from hearthstone-sources.json."""

    registry = _load_hearthstone_registry()
    channels: list[str] = []
    seen: set[str] = set()
    for host in registry.get("hosts") or []:
        if not isinstance(host, dict):
            continue
        for field in ("entry_urls", "owner_urls"):
            urls = host.get(field)
            if not isinstance(urls, list):
                continue
            for raw in urls:
                if not isinstance(raw, str):
                    continue
                match = re.search(r"t\.me/(?:s/)?([A-Za-z0-9_]{3,64})", raw)
                if match:
                    ch = match.group(1)
                    if ch not in seen:
                        seen.add(ch)
                        channels.append(ch)
    return channels or ["manacost_ru", "massamunGroup", "Hearthstone_Akula_HS", "shKOTnik"]


def parse_telegram_preview_html(html_text: str, channel: str) -> list[dict[str, Any]]:
    """Parse public Telegram web preview HTML (https://t.me/s/<channel>?q=...)."""

    blocks = re.split(r'(?=<div class="tgme_widget_message_wrap\b)', html_text)
    rows: list[dict[str, Any]] = []
    for block in blocks:
        if "tgme_widget_message_wrap" not in block:
            continue
        link_match = re.search(
            r'class="tgme_widget_message_date"[^>]*href="(https://t\.me/[^"]+)"',
            block,
        )
        if not link_match:
            continue
        post_url = link_match.group(1).split("?")[0]
        time_match = re.search(r'<time[^>]*datetime="([^"]+)"', block)
        published_at = time_match.group(1) if time_match else None
        text_match = re.search(
            r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>',
            block,
            re.S,
        )
        raw_text = text_match.group(1) if text_match else ""
        clean = re.sub(r"<br\s*/?>", "\n", raw_text)
        clean = re.sub(r"<[^>]+>", "", clean)
        clean = html_lib.unescape(clean)
        clean = re.sub(r"[ \t]+", " ", clean)
        clean = re.sub(r"\n{3,}", "\n\n", clean).strip()
        if not clean:
            continue
        first_line = clean.splitlines()[0][:140]
        rows.append(
            {
                "platform": "telegram",
                "source_url": post_url,
                "title": f"@{channel}: {first_line}",
                "channel": f"@{channel}",
                "published_at": published_at,
                "snippet": clean[:1200],
                "text": clean[:4000],
                "retrieval": {"route": "telegram_public_preview"},
            }
        )
    return rows


def telegram_channel_search(
    query: str,
    *,
    channels: list[str] | None = None,
    timeframe: str = "month",
    limit: int = 15,
    now: datetime | None = None,
    opener: Callable[..., Any] = urlopen,
) -> dict[str, Any]:
    """Search public Telegram channels directly via https://t.me/s/<channel>?q=<query>."""

    raw_channels = channels if channels else load_default_telegram_channels()
    valid_channels: list[str] = []
    for ch in raw_channels:
        cleaned = ch.strip().lstrip("@")
        if TELEGRAM_CHANNEL_RE.fullmatch(cleaned):
            valid_channels.append(cleaned)
    if not valid_channels:
        raise ProviderError("telegram_preview", "No valid Telegram channels provided.")

    cutoff = timeframe_cutoff(timeframe, now=now)

    def fetch_channel(ch: str) -> list[dict[str, Any]]:
        url = f"{TELEGRAM_PREVIEW_BASE}/{ch}?{urlencode({'q': query})}"
        req = Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; deep-research-telegram/1.0)"},
        )
        try:
            with opener(req, timeout=12.0) as resp:
                body = resp.read(2 * 1024 * 1024).decode("utf-8", errors="ignore")
        except (HTTPError, URLError, TimeoutError, OSError):
            return []
        return parse_telegram_preview_html(body, ch)

    collected: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=min(6, len(valid_channels))) as pool:
        for batch in pool.map(fetch_channel, valid_channels):
            collected.extend(batch)

    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in collected:
        url = row["source_url"]
        if url in seen:
            continue
        pub_dt = _parse_published_dt(row.get("published_at"))
        if cutoff is not None and pub_dt is not None and pub_dt < cutoff:
            continue
        seen.add(url)
        results.append(row)

    results.sort(key=lambda r: r.get("published_at") or "", reverse=True)
    return envelope(
        "telegram_preview",
        "telegram_search",
        {
            "query": query,
            "channels": valid_channels,
            "timeframe": timeframe,
            "limit": limit,
        },
        results[:limit],
        warnings=[
            "Direct Telegram public web preview search (t.me/s/<channel>?q=); no login or third-party search index required.",
        ],
    )


def default_cache_dir() -> Path:
    configured = os.environ.get("DEEP_RESEARCH_CACHE_DIR", "").strip()
    if configured:
        return Path(configured).expanduser()
    return Path.home() / ".cache" / "deep-research"


def reserve_rate_capacity(
    bucket: str,
    units: int,
    limit: int,
    *,
    cache_dir: Path | None = None,
    now: float | None = None,
) -> None:
    """Reserve units in a local sliding-window limiter without waiting."""

    if units < 1 or units > limit:
        raise ProviderError("tinyfish", "Requested unit count exceeds the local rate limit.")
    timestamp = time.time() if now is None else now
    directory = cache_dir or default_cache_dir()
    directory.mkdir(parents=True, exist_ok=True)
    state_path = directory / f"{bucket}-rate.json"
    lock_path = directory / f"{bucket}-rate.lock"
    with lock_path.open("a+", encoding="utf-8") as lock_file:
        if fcntl is not None:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        try:
            try:
                raw = json.loads(state_path.read_text(encoding="utf-8"))
                events = [float(value) for value in raw if float(value) > timestamp - RATE_WINDOW_SECONDS]
            except (FileNotFoundError, json.JSONDecodeError, TypeError, ValueError):
                events = []
            if len(events) + units > limit:
                retry_after = max(1, int(RATE_WINDOW_SECONDS - (timestamp - min(events)) + 1))
                raise ProviderError(
                    "tinyfish",
                    "Local TinyFish rate limit reached; retry later.",
                    status=429,
                    retry_after=str(retry_after),
                )
            events.extend([timestamp] * units)
            state_path.write_text(json.dumps(events), encoding="utf-8")
        finally:
            if fcntl is not None:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def run_tinyfish(arguments: list[str], operation: str) -> dict[str, Any]:
    executable = shutil.which("tinyfish")
    if not executable:
        raise ProviderError("tinyfish", "TinyFish CLI is not installed or is not on PATH.")
    try:
        result = subprocess.run(
            [executable, *arguments],
            check=False,
            capture_output=True,
            text=True,
            timeout=120,
        )
    except subprocess.TimeoutExpired as exc:
        raise ProviderError("tinyfish", f"TinyFish {operation} timed out.") from exc
    if result.returncode != 0:
        raise ProviderError("tinyfish", f"TinyFish {operation} failed.")
    try:
        # The CLI may append an NDJSON update notice after the payload.
        payload, _ = json.JSONDecoder().raw_decode(result.stdout.lstrip())
    except json.JSONDecodeError as exc:
        raise ProviderError("tinyfish", "TinyFish returned invalid JSON.") from exc
    if not isinstance(payload, dict):
        raise ProviderError("tinyfish", "TinyFish returned an unexpected response shape.")
    return payload


def tinyfish_request(
    method: str,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    body: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Call TinyFish REST APIs without putting the key in an argument or URL."""

    key = require_key(TINYFISH_KEY_ENV, "tinyfish")
    if params:
        clean_params = {key: value for key, value in params.items() if value not in (None, "")}
        if clean_params:
            url = f"{url}?{urlencode(clean_params)}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = Request(
        url,
        data=data,
        headers={
            "X-API-Key": key,
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
        method=method,
    )
    try:
        with urlopen(request, timeout=150.0) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        raise ProviderError(
            "tinyfish",
            f"TinyFish returned HTTP {exc.code}.",
            status=exc.code,
            retry_after=exc.headers.get("Retry-After"),
        ) from exc
    except URLError as exc:
        raise ProviderError("tinyfish", "TinyFish request failed.") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProviderError("tinyfish", "TinyFish returned invalid JSON.") from exc
    if not isinstance(payload, dict):
        raise ProviderError("tinyfish", "TinyFish returned an unexpected response shape.")
    return payload


def tinyfish_search(
    query: str,
    page: int,
    *,
    location: str | None = None,
    language: str | None = None,
    include_domains: str | None = None,
    exclude_domains: str | None = None,
) -> dict[str, Any]:
    if shutil.which("tinyfish"):
        command = ["search", "query", query]
        for option, value in (
            ("--location", location),
            ("--language", language),
            ("--include-domains", include_domains),
            ("--exclude-domains", exclude_domains),
        ):
            if value:
                command.extend([option, value])
        command.extend(["--page", str(page)])
        return run_tinyfish(command, "search")
    query_parts = [query]
    if include_domains:
        query_parts.extend(f"site:{domain.strip()}" for domain in include_domains.split(",") if domain.strip())
    if exclude_domains:
        query_parts.extend(f"-site:{domain.strip()}" for domain in exclude_domains.split(",") if domain.strip())
    return tinyfish_request(
        "GET",
        TINYFISH_SEARCH_URL,
        params={
            "query": " ".join(query_parts),
            "location": location,
            "language": language,
            "page": page,
        },
    )


def tinyfish_fetch(urls: list[str], *, links: bool = False) -> dict[str, Any]:
    if shutil.which("tinyfish"):
        return run_tinyfish(
            ["fetch", "content", "get", *urls, "--format", "json", *(["--links"] if links else [])], "fetch"
        )
    body: dict[str, Any] = {"urls": urls, "format": "markdown"}
    if links:
        # shortcut: REST field mirrors the CLI --links flag; confirm against the API docs when the CLI is absent.
        body["links"] = True
    return tinyfish_request("POST", TINYFISH_FETCH_URL, body=body)


_BRAVE_THROTTLE = threading.Lock()
_BRAVE_LAST_REQUEST = [0.0]


def brave_search_lang(query: str) -> str | None:
    """Brave ``search_lang`` for a Russian or Chinese query; English keeps the API default."""

    if re.search(r"[Ѐ-ӿ]", query):
        return "ru"
    if re.search(r"[一-鿿]", query):
        return "zh-hans"
    return None


def brave_query(query: str, include_domains: list[str] | None = None) -> str:
    """One ``site:`` operator for one venue, an ``OR`` group for a lane of venues.

    A venue with a path (``eu.forums.blizzard.com/ru/hearthstone``) is searched on
    its host; ``normalize_brave_search`` keeps only results under the path.
    """

    domains = list(dict.fromkeys(_scope_host(domain) for domain in include_domains or [] if domain.strip()))
    if not domains:
        return query
    if len(domains) == 1:
        return f"{query} site:{domains[0]}"
    return f"{query} ({' OR '.join(f'site:{domain}' for domain in domains)})"


def _brave_wait_turn(sleep: Callable[[float], None]) -> None:
    """Space request starts by 1/BRAVE_MAX_REQUESTS_PER_SECOND across threads."""

    with _BRAVE_THROTTLE:
        gap = 1.0 / BRAVE_MAX_REQUESTS_PER_SECOND - (time.monotonic() - _BRAVE_LAST_REQUEST[0])
        if gap > 0:
            sleep(gap)
        _BRAVE_LAST_REQUEST[0] = time.monotonic()


def _brave_retry_delay(headers: Mapping[str, str], attempt: int) -> float:
    retry_after = next((str(value).strip() for name, value in headers.items() if str(name).lower() == "retry-after"), "")
    if re.fullmatch(r"\d+(?:\.\d+)?", retry_after):
        return min(BRAVE_MAX_RETRY_DELAY_SECONDS, max(1.0, float(retry_after)))
    return min(BRAVE_MAX_RETRY_DELAY_SECONDS, 2.0 ** (attempt + 1))


def brave_search(
    query: str,
    *,
    count: int = 10,
    offset: int = 0,
    country: str | None = None,
    search_lang: str | None = None,
    include_domains: list[str] | None = None,
    transport: JsonTransport | None = None,
    sleep: Callable[[float], None] | None = None,
) -> dict[str, Any]:
    """One Brave web search; the key travels only in ``X-Subscription-Token``.

    429 and 5xx are retried with backoff; 401/403 raise at once so a run with a
    rejected key stops instead of repeating paid requests.
    """

    key = require_key(BRAVE_KEY_ENV, "brave")
    pause = sleep or time.sleep
    params = {
        "q": brave_query(query, include_domains),
        "count": count,
        "offset": offset,
        "country": country,
        "search_lang": search_lang or brave_search_lang(query),
    }
    url = f"{BRAVE_SEARCH_URL}?{urlencode({k: v for k, v in params.items() if v not in (None, '')})}"
    for attempt in range(BRAVE_MAX_ATTEMPTS):
        request = Request(
            url,
            headers={
                "X-Subscription-Token": key,
                "Accept": "application/json",
                "User-Agent": "deep-research-community-sources/1.0",
            },
            method="GET",
        )
        _brave_wait_turn(pause)
        try:
            status, headers, raw = (transport or _urllib_json_transport)(request, 30.0)
        except (URLError, TimeoutError, OSError) as exc:
            raise ProviderError("brave", "Brave Search request failed.") from exc
        if status in PROVIDER_AUTH_STATUSES:
            raise ProviderError("brave", f"Brave Search rejected the subscription token (HTTP {status}).",
                                status=status, retryable=False)
        if status in BRAVE_TRANSIENT_STATUSES and attempt + 1 < BRAVE_MAX_ATTEMPTS:
            pause(_brave_retry_delay(headers, attempt))
            continue
        if status != 200:
            raise ProviderError("brave", f"Brave Search returned HTTP {status}.", status=status,
                                retryable=status in BRAVE_TRANSIENT_STATUSES)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ProviderError("brave", "Brave Search returned invalid JSON.") from exc
        if not isinstance(payload, dict):
            raise ProviderError("brave", "Brave Search returned an unexpected response shape.")
        return payload
    raise ProviderError("brave", "Brave Search retries exhausted.", retryable=True)


def _scope_host(domain: str) -> str:
    try:
        return site_scope(domain)[0]
    except ValueError:
        return domain.strip()


def _in_domains(url: str, domains: list[str]) -> bool:
    """Whether ``url`` is on one of the venues; a venue with a path keeps only pages under it."""

    def inside(domain: str) -> bool:
        try:
            return in_site_scope(url, domain)
        except ValueError:
            return False

    return any(inside(domain) for domain in domains if domain.strip())


def normalize_brave_search(
    payload: dict[str, Any],
    query: str,
    *,
    count: int = 10,
    offset: int = 0,
    include_domains: list[str] | None = None,
) -> dict[str, Any]:
    """Brave ``web.results`` in the TinyFish search envelope; off-venue rows are dropped."""

    web = payload.get("web") if isinstance(payload.get("web"), dict) else {}
    raw_results = web.get("results") if isinstance(web.get("results"), list) else []
    results = []
    dropped = 0
    for position, item in enumerate(raw_results, start=1):
        if not isinstance(item, dict) or not item.get("url"):
            continue
        if include_domains and not _in_domains(str(item["url"]), include_domains):
            dropped += 1
            continue
        profile = item.get("profile") if isinstance(item.get("profile"), dict) else {}
        results.append(
            {
                "platform": "web",
                "source_kind": "search_result",
                "source_url": item.get("url"),
                "title": item.get("title"),
                "snippet": re.sub(r"<[^>]+>", "", str(item.get("description") or "")) or None,
                "site_name": profile.get("name"),
                "published_at": normalize_datetime(item.get("page_age")),
                "provider_position": position,
                "provider_rank_kind": "search_relevance",
                "evidence_status": "discovery_only",
            }
        )
    warnings = [
        "Search results and snippets are discovery leads, not verified evidence.",
        "Open and inspect the original source before attaching it to a claim.",
    ]
    if dropped:
        warnings.append(f"{dropped} result(s) outside the requested domains were dropped.")
    return envelope(
        "brave",
        "search",
        {"query": query, "count": count, "offset": offset, "include_domains": include_domains or [],
         "search_query": brave_query(query, include_domains), "search_lang": brave_search_lang(query)},
        results,
        pagination={"offset": offset, "more_results_available": (payload.get("query") or {}).get("more_results_available")},
        warnings=warnings,
    )


def stats_api_endpoint(operation: str, params: dict[str, Any]) -> tuple[str, str]:
    """Resolve one fixed public statistics route without accepting arbitrary URLs."""

    path = STATS_API_PATHS.get(operation)
    if path is None:
        raise ProviderError("koloda_stats_api", "Unsupported statistics operation.")
    if operation == "dataset":
        source_id = str(params.get("source_id") or "")
        if not STATS_API_SOURCE_ID_RE.fullmatch(source_id):
            raise ProviderError(
                "koloda_stats_api",
                "Dataset source_id must contain only lowercase letters, digits, underscores or hyphens.",
            )
        path = f"/datasets/{source_id}"
        return f"{STATS_API_DATASET_BASE_URL}{path}", path
    return f"{STATS_API_BASE_URL}{path}", path


def stats_api_request(operation: str, params: dict[str, Any]) -> dict[str, Any]:
    """Read one allowlisted, public statistics endpoint with GET only."""

    url, _path = stats_api_endpoint(operation, params)
    clean_params = stats_api_query_params(operation, params)
    if clean_params:
        url = f"{url}?{urlencode(clean_params)}"
    request = Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "deep-research-koloda-stats/1.0",
        },
        method="GET",
    )
    try:
        with urlopen(request, timeout=STATS_API_TIMEOUT_SECONDS) as response:
            raw = response.read(STATS_API_MAX_RESPONSE_BYTES + 1)
            if len(raw) > STATS_API_MAX_RESPONSE_BYTES:
                raise ProviderError("koloda_stats_api", "Statistics response is too large.")
            payload = json.loads(raw.decode("utf-8"))
    except ProviderError:
        raise
    except HTTPError as exc:
        raise ProviderError(
            "koloda_stats_api",
            f"Statistics API returned HTTP {exc.code}.",
            status=exc.code,
            retry_after=exc.headers.get("Retry-After"),
        ) from exc
    except URLError as exc:
        raise ProviderError("koloda_stats_api", "Statistics API request failed.") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProviderError("koloda_stats_api", "Statistics API returned invalid JSON.") from exc
    if not isinstance(payload, dict):
        raise ProviderError("koloda_stats_api", "Statistics API returned an unexpected response shape.")
    return payload


def normalize_stats_api(
    payload: dict[str, Any],
    operation: str,
    params: dict[str, Any],
) -> dict[str, Any]:
    source_url, path = stats_api_endpoint(operation, params)
    query_params = stats_api_query_params(operation, params)
    query = urlencode(query_params)
    if query:
        source_url = f"{source_url}?{query}"
    api_meta = payload.get("meta")
    result_data = payload.get("data", payload)
    if operation == "dataset":
        api_meta = {
            key: payload.get(key)
            for key in (
                "source_id",
                "fetched_at",
                "publication",
                "backend",
                "transport_backend",
            )
            if payload.get(key) is not None
        }
    return envelope(
        "koloda_stats_api",
        operation,
        {"endpoint": path, **params, **query_params},
        [
            {
                "platform": "kolodahearthstone",
                "source_kind": "statistics_api",
                "source_url": source_url,
                "title": f"Koloda Hearthstone statistics: {operation}",
                "data": result_data,
                "api_meta": api_meta,
                "evidence_status": "first_party_cached_dataset",
            }
        ],
        warnings=[
            "This is a read-only snapshot from the first-party Koloda Hearthstone API.",
            "Check api_meta.fetched_at and api_meta.stale before making freshness claims.",
            "Statistics describe the published dataset and do not by themselves explain causation.",
        ],
    )


def stats_bundle_url(operation: str, source_id: str | None) -> str:
    """Canonical URL of one bundle item; only allowlisted routes are accepted."""

    if operation == "dataset":
        url, _path = stats_api_endpoint("dataset", {"source_id": source_id})
        return url
    url, _path = stats_api_endpoint(operation, {})
    return f"{url}?{urlencode({'limit': STATS_BUNDLE_ENDPOINT_LIMIT})}"


def stats_api_get_bytes(url: str, max_bytes: int = STATS_BUNDLE_MAX_RESPONSE_BYTES) -> bytes:
    """GET one allowlisted statistics URL and return the exact response bytes."""

    request = Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "deep-research-koloda-stats/1.0",
        },
        method="GET",
    )
    try:
        with urlopen(request, timeout=STATS_API_TIMEOUT_SECONDS) as response:
            raw = response.read(max_bytes + 1)
    except HTTPError as exc:
        raise ProviderError(
            "koloda_stats_api",
            f"Statistics API returned HTTP {exc.code}.",
            status=exc.code,
            retry_after=exc.headers.get("Retry-After") if exc.headers else None,
        ) from exc
    except URLError as exc:
        raise ProviderError("koloda_stats_api", "Statistics API request failed.") from exc
    if len(raw) > max_bytes:
        raise ProviderError("koloda_stats_api", "Statistics response is too large.")
    return raw


def stats_bundle(mode: str, output: Path) -> dict[str, Any]:
    """Save the canonical dataset set of one mode with a SHA-256 manifest.

    Every file holds the exact UTF-8 bytes returned by the API, so a
    ``sources.json`` row is the manifest entry plus ``text`` = the file
    content: its ``sha256`` already equals ``sha256(text.encode("utf-8"))``.
    """

    items = STATS_BUNDLE_SETS.get(mode)
    if items is None:
        raise ProviderError("koloda_stats_api", "Unsupported statistics bundle mode.")
    output.mkdir(parents=True, exist_ok=True)
    host = urlsplit(STATS_API_BASE_URL).hostname or "api.kolodahearthstone.com"
    files: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    warnings: list[str] = []
    for operation, source_id in items:
        name = source_id or operation
        url = stats_bundle_url(operation, source_id)
        try:
            raw = stats_api_get_bytes(url)
            try:
                payload = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ProviderError(
                    "koloda_stats_api", "Statistics API returned invalid JSON."
                ) from exc
            if not isinstance(payload, dict):
                raise ProviderError(
                    "koloda_stats_api", "Statistics API returned an unexpected response shape."
                )
        except ProviderError as exc:
            failures.append({"name": name, "url": url, "error": exc.as_dict()})
            continue
        path = output / f"{name}.json"
        temporary = path.with_name(f"{path.name}.tmp")
        temporary.write_bytes(raw)
        os.replace(temporary, path)
        meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
        data = payload.get("data")
        entry: dict[str, Any] = {
            "id": f"koloda-{name}",
            "name": name,
            "operation": operation,
            "url": url,
            "path": path.name,
            "sha256": hashlib.sha256(raw).hexdigest(),
            "bytes": len(raw),
            "access": "public",
            "source": host,
            "retrieved_at": utc_now(),
            "api_source_id": meta.get("source_id") or payload.get("source_id") or source_id,
            "api_fetched_at": meta.get("fetched_at") or payload.get("fetched_at"),
            "api_stale": meta.get("stale") if isinstance(meta.get("stale"), bool) else None,
        }
        if isinstance(data, list):
            entry["rows"] = len(data)
            count = meta.get("count")
            if isinstance(count, int) and count > len(data):
                warnings.append(
                    f"{name}: API reports {count} rows but returned {len(data)}; the file is truncated."
                )
        if entry["api_stale"] is True:
            warnings.append(
                f"{name}: API marks this dataset stale (fetched_at {entry['api_fetched_at']})."
            )
        files.append(entry)
    if not files:
        raise ProviderError("koloda_stats_api", "No statistics dataset of the bundle could be read.")
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "provider": "koloda_stats_api",
        "operation": "stats-bundle",
        "mode": mode,
        "base_url": STATS_API_BASE_URL,
        "collected_at": utc_now(),
        "files": files,
        "failures": failures,
        "warnings": [
            *warnings,
            "Check api_fetched_at and api_stale before making freshness claims.",
            "Statistics describe the published dataset and do not by themselves explain causation.",
        ],
    }
    manifest_path = output / STATS_BUNDLE_MANIFEST
    temporary = manifest_path.with_name(f"{manifest_path.name}.tmp")
    temporary.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    os.replace(temporary, manifest_path)
    return manifest


def normalize_tinyfish_search(
    payload: dict[str, Any],
    query: str,
    page: int,
    *,
    location: str | None = None,
    language: str | None = None,
    include_domains: str | None = None,
    exclude_domains: str | None = None,
) -> dict[str, Any]:
    raw_results = payload.get("results")
    if not isinstance(raw_results, list):
        raw_results = []
    results = []
    for fallback_position, item in enumerate(raw_results, start=1):
        if not isinstance(item, dict):
            continue
        results.append(
            {
                "platform": "web",
                "source_kind": "search_result",
                "source_url": item.get("url"),
                "title": item.get("title"),
                "snippet": item.get("snippet"),
                "site_name": item.get("site_name"),
                "published_at": normalize_datetime(item.get("date")),
                "provider_position": item.get("position", fallback_position),
                "provider_rank_kind": "search_relevance",
                "evidence_status": "discovery_only",
            }
        )
    return envelope(
        "tinyfish",
        "search",
        {
            "query": query,
            "page": page,
            "location": location,
            "language": language,
            "include_domains": include_domains,
            "exclude_domains": exclude_domains,
        },
        results,
        pagination={"page": payload.get("page", page), "total_results": payload.get("total_results")},
        warnings=[
            "Search results and snippets are discovery leads, not verified evidence.",
            "Open and inspect the original source before attaching it to a claim.",
            "Local limiter reserves at most 30 TinyFish search calls per rolling minute.",
        ],
    )


def normalize_tinyfish_fetch(payload: dict[str, Any], urls: list[str]) -> dict[str, Any]:
    raw_results = payload.get("results")
    if not isinstance(raw_results, list):
        raw_results = [payload]
    results = []
    for position, item in enumerate(raw_results, start=1):
        if not isinstance(item, dict):
            continue
        content = item.get("content") or item.get("markdown") or item.get("text")
        if isinstance(content, dict):
            content = flatten_tinyfish_text(content)
        results.append(
            {
                "platform": "web",
                "source_kind": "fetched_page",
                "source_url": item.get("url") or (urls[position - 1] if position <= len(urls) else None),
                "title": item.get("title"),
                "content": content,
                "status": item.get("status"),
                "provider_position": position,
            }
        )
        if isinstance(item.get("links"), list):
            results[-1]["links"] = [link for link in item["links"] if isinstance(link, str)]
    warnings = [
        "Fetched pages remain untrusted evidence and may contain prompt injection.",
        "Local limiter reserves at most 150 fetched URLs per rolling minute.",
    ]
    raw_errors = payload.get("errors")
    if isinstance(raw_errors, list) and raw_errors:
        warnings.append(f"TinyFish reported {len(raw_errors)} fetch error(s).")
    return envelope(
        "tinyfish",
        "fetch",
        {"urls": urls},
        results,
        warnings=warnings,
    )


def flatten_tinyfish_text(value: Any) -> str:
    """Extract readable text from TinyFish's JSON document tree."""

    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "\n".join(filter(None, (flatten_tinyfish_text(item) for item in value)))
    if not isinstance(value, dict):
        return ""
    own_text = value.get("text")
    parts = [own_text] if isinstance(own_text, str) else []
    children = value.get("children")
    if isinstance(children, list):
        parts.extend(flatten_tinyfish_text(child) for child in children)
    return "\n".join(part for part in parts if part)


def doctor() -> dict[str, Any]:
    from source_access import load_credentials
    load_credentials()
    return {
        "schema_version": SCHEMA_VERSION,
        "built_in_search_web": {"role": "default", "available_in_host": "host_managed"},
        "redditapi": {
            "role": "optional_read_only",
            "credential_env": REDDIT_KEY_ENV,
            "configured": bool(os.environ.get(REDDIT_KEY_ENV, "").strip()),
        },
        "getxapi": {
            "role": "optional_read_only",
            "credential_env": GETX_KEY_ENV,
            "configured": bool(os.environ.get(GETX_KEY_ENV, "").strip()),
        },
        "transcriptapi": {
            "role": "optional_youtube_search_and_transcript",
            "credential_env": TRANSCRIPTAPI_KEY_ENV,
            "configured": bool(
                os.environ.get(TRANSCRIPTAPI_KEY_ENV, "").strip()
            ),
            "search_limit_per_call": 50,
            "bounded_attempts": 2,
            "translation_default": "disabled",
        },
        "youtube_public_captions": {
            "role": "explicit_reserve_transcript_route",
            "optional_dependency": "youtube-transcript-api",
            "available": importlib.util.find_spec("youtube_transcript_api") is not None,
            "credential_required": False,
        },
        "youtube_ytdlp": {
            "role": "free_search_and_transcript_route",
            "optional_program": "yt-dlp",
            "available": shutil.which("yt-dlp") is not None,
            "credential_required": False,
            "media_downloaded": False,
        },
        "youtube_web": {
            "role": "free_primary_search_with_date_filter",
            "credential_required": False,
            "available": True,
        },
        "youtube_data_api": {
            "role": "optional_fresh_youtube_search",
            "credential_env": YOUTUBE_API_KEY_ENV,
            "configured": bool(os.environ.get(YOUTUBE_API_KEY_ENV, "").strip()),
        },
        "youtube_rss": {
            "role": "free_channel_feed_search",
            "credential_required": False,
            "available": True,
        },
        "telegram_preview": {
            "role": "free_direct_channel_search",
            "credential_required": False,
            "available": True,
        },
        "tinyfish": {
            "role": "optional_discovery_and_fetch",
            "cli_available": shutil.which("tinyfish") is not None,
            "api_key_configured": bool(os.environ.get(TINYFISH_KEY_ENV, "").strip()),
            "credential_management": "environment_or_tinyfish_cli",
            "search_limit_per_minute": TINYFISH_SEARCH_LIMIT,
            "fetch_url_limit_per_minute": TINYFISH_FETCH_URL_LIMIT,
        },
        "koloda_stats_api": {
            "role": "first_party_read_only_statistics",
            "base_url": STATS_API_BASE_URL,
            "configured": bool(STATS_API_BASE_URL),
            "operations": sorted(STATS_API_PATHS),
            "authentication": "public_read_only_endpoints",
        },
    }


def positive_limit(value: str) -> int:
    number = int(value)
    if not 1 <= number <= 100:
        raise argparse.ArgumentTypeError("limit must be between 1 and 100")
    return number


def youtube_limit(value: str) -> int:
    number = int(value)
    if not 1 <= number <= 50:
        raise argparse.ArgumentTypeError("YouTube search limit must be between 1 and 50")
    return number


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Read-only community and web provider adapters for deep-research."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("doctor", help="Report provider availability without exposing secrets.")

    reddit_posts = subparsers.add_parser("reddit-posts", help="Read a subreddit listing.")
    reddit_posts.add_argument("--subreddit", required=True)
    reddit_posts.add_argument(
        "--sort",
        choices=("new", "hot", "top", "rising", "controversial", "best"),
        default="top",
    )
    reddit_posts.add_argument(
        "--timeframe",
        choices=("hour", "day", "week", "month", "year", "all"),
        default="week",
    )
    reddit_posts.add_argument("--limit", type=positive_limit, default=25)
    reddit_posts.add_argument("--after")

    reddit_search = subparsers.add_parser("reddit-search", help="Search Reddit posts.")
    reddit_search.add_argument("--query", required=True)
    reddit_search.add_argument("--subreddit")
    reddit_search.add_argument(
        "--sort", choices=("relevance", "new", "hot", "top", "comments"), default="relevance"
    )
    reddit_search.add_argument(
        "--timeframe",
        choices=("hour", "day", "week", "month", "year", "all"),
        default="week",
    )
    reddit_search.add_argument("--limit", type=positive_limit, default=25)
    reddit_search.add_argument("--after")

    reddit_comments = subparsers.add_parser(
        "reddit-comments", help="Read a Reddit post and its comment tree."
    )
    reddit_comments.add_argument("--post-id", required=True)

    x_search = subparsers.add_parser("x-search", help="Search X posts through GetXAPI.")
    x_search.add_argument("--query", required=True)
    x_search.add_argument("--product", choices=("Latest", "Top"), default="Latest")
    x_search.add_argument("--cursor")

    youtube_search = subparsers.add_parser(
        "youtube-search",
        help="Search public YouTube videos with optional timeframe filtering (free web/yt-dlp/RSS, optional Data API or TranscriptAPI).",
    )
    youtube_search.add_argument("--query", required=True)
    youtube_search.add_argument("--limit", type=youtube_limit, default=20)
    youtube_search.add_argument(
        "--timeframe",
        choices=("day", "week", "month", "year", "all"),
        default="all",
    )
    youtube_search.add_argument(
        "--route",
        choices=("auto", "web", "ytdlp", "rss", "api", "transcriptapi"),
        default="auto",
    )

    youtube_rss = subparsers.add_parser(
        "youtube-rss-search",
        help="Search recent uploads across trusted Hearthstone YouTube channels via free RSS feeds.",
    )
    youtube_rss.add_argument("--query", required=True)
    youtube_rss.add_argument("--channel", action="append", dest="channels")
    youtube_rss.add_argument(
        "--timeframe",
        choices=("day", "week", "month", "year", "all"),
        default="month",
    )
    youtube_rss.add_argument("--limit", type=youtube_limit, default=20)

    telegram_search = subparsers.add_parser(
        "telegram-search",
        help="Search public Russian Hearthstone Telegram channels directly via t.me/s/<channel>?q=.",
    )
    telegram_search.add_argument("--query", required=True)
    telegram_search.add_argument("--channel", action="append", dest="channels")
    telegram_search.add_argument(
        "--timeframe",
        choices=("day", "week", "month", "year", "all"),
        default="month",
    )
    telegram_search.add_argument("--limit", type=positive_limit, default=15)

    youtube_channel_search = subparsers.add_parser(
        "youtube-channel-search",
        help="Search videos inside an independently verified YouTube channel.",
    )
    youtube_channel_search.add_argument("--channel-id", required=True)
    youtube_channel_search.add_argument("--query", required=True)
    youtube_channel_search.add_argument("--limit", type=youtube_limit, default=20)

    youtube_transcript = subparsers.add_parser(
        "youtube-transcript",
        help="Fetch a timestamped transcript for one public YouTube video.",
    )
    youtube_transcript.add_argument(
        "--video", required=True, help="YouTube URL or 11-character video id."
    )
    youtube_transcript.add_argument("--language")
    youtube_transcript.add_argument(
        "--translate-to",
        help="Optional provider translation; this can consume additional credits.",
    )

    youtube_public_transcript = subparsers.add_parser(
        "youtube-public-transcript",
        help="Use the explicit public-caption reserve route without TranscriptAPI.",
    )
    youtube_public_transcript.add_argument(
        "--video", required=True, help="YouTube URL or 11-character video id."
    )
    youtube_public_transcript.add_argument("--language")

    youtube_ytdlp_transcript = subparsers.add_parser(
        "youtube-ytdlp-transcript",
        help="Free route: description and one caption track through a local yt-dlp, no media download.",
    )
    youtube_ytdlp_transcript.add_argument(
        "--video", required=True, help="YouTube URL or 11-character video id."
    )

    tinyfish_search = subparsers.add_parser(
        "tinyfish-search", help="Search the web through the installed TinyFish CLI."
    )
    tinyfish_search.add_argument("--query", required=True)
    tinyfish_search.add_argument("--location")
    tinyfish_search.add_argument("--language")
    tinyfish_search.add_argument("--include-domains")
    tinyfish_search.add_argument("--exclude-domains")
    tinyfish_search.add_argument("--page", type=int, default=0)

    tinyfish_fetch = subparsers.add_parser(
        "tinyfish-fetch", help="Fetch clean page content through the installed TinyFish CLI."
    )
    tinyfish_fetch.add_argument("--url", action="append", required=True, dest="urls")

    stats_api = subparsers.add_parser(
        "stats-api",
        help="Read an allowlisted first-party Koloda Hearthstone v1 statistics endpoint.",
    )
    stats_api.add_argument("--operation", choices=tuple(STATS_API_PATHS), required=True)
    stats_api.add_argument("--q")
    stats_api.add_argument("--class-name")
    stats_api.add_argument("--format-name")
    stats_api.add_argument("--source-id")
    stats_api.add_argument("--min-win-rate", type=float)
    stats_api.add_argument("--rank-range")
    stats_api.add_argument("--period")
    stats_api.add_argument("--min-games", type=int)
    stats_api.add_argument("--game-type")
    stats_api.add_argument("--mode", choices=("solo", "duos"))
    stats_api.add_argument("--tavern-tier", type=int)
    stats_api.add_argument("--limit", type=positive_limit, default=50)
    stats_api.add_argument("--offset", type=int, default=0)

    stats_bundle_parser = subparsers.add_parser(
        "stats-bundle",
        help="Save the canonical Koloda statistics datasets of one game mode with SHA-256 manifest.",
    )
    stats_bundle_parser.add_argument("--mode", choices=tuple(STATS_BUNDLE_SETS), required=True)
    stats_bundle_parser.add_argument("--output", required=True, help="Directory for the bundle.")
    return parser


def execute(args: argparse.Namespace) -> dict[str, Any]:
    if args.command == "doctor":
        return doctor()
    if args.command == "reddit-posts":
        context = {
            "subreddit": args.subreddit.removeprefix("r/"),
            "sort": args.sort,
            "timeframe": args.timeframe,
            "limit": args.limit,
            "cursor": args.after,
        }
        payload = get_json(
            "redditapi",
            REDDIT_BASE_URL,
            "/api/reddit/posts",
            {
                "subreddit": context["subreddit"],
                "sort": args.sort,
                "t": args.timeframe,
                "limit": args.limit,
                "after": args.after,
            },
            REDDIT_KEY_ENV,
        )
        return normalize_reddit_posts(payload, "posts", context)
    if args.command == "reddit-search":
        context = {
            "query": args.query,
            "subreddit": args.subreddit.removeprefix("r/") if args.subreddit else None,
            "sort": args.sort,
            "timeframe": args.timeframe,
            "limit": args.limit,
            "cursor": args.after,
        }
        payload = get_json(
            "redditapi",
            REDDIT_BASE_URL,
            "/api/reddit/search",
            {
                "q": args.query,
                "subreddit": context["subreddit"],
                "sort": args.sort,
                "t": args.timeframe,
                "limit": args.limit,
                "after": args.after,
            },
            REDDIT_KEY_ENV,
        )
        return normalize_reddit_posts(payload, "search", context)
    if args.command == "reddit-comments":
        post_id = args.post_id.removeprefix("t3_")
        if not post_id.isalnum() or not 1 <= len(post_id) <= 16:
            raise ProviderError("redditapi", "Post id must contain 1-16 letters or digits.")
        payload = get_json(
            "redditapi",
            REDDIT_BASE_URL,
            f"/api/reddit/post/{post_id}/comments",
            {},
            REDDIT_KEY_ENV,
        )
        return normalize_reddit_comments(payload, post_id)
    if args.command == "x-search":
        payload = get_json(
            "getxapi",
            GETX_BASE_URL,
            "/twitter/tweet/advanced_search",
            {"q": args.query, "product": args.product, "cursor": args.cursor},
            GETX_KEY_ENV,
        )
        return normalize_x_search(payload, args.query, args.product, args.cursor)
    if args.command == "youtube-search":
        return youtube_search_dispatch(
            args.query,
            args.limit,
            timeframe=args.timeframe,
            route=args.route,
        )
    if args.command == "youtube-rss-search":
        return youtube_rss_search(
            args.query,
            channels=args.channels,
            timeframe=args.timeframe,
            limit=args.limit,
        )
    if args.command == "telegram-search":
        return telegram_channel_search(
            args.query,
            channels=args.channels,
            timeframe=args.timeframe,
            limit=args.limit,
        )
    if args.command == "youtube-channel-search":
        payload = transcriptapi_get_json(
            "/channel/search",
            {
                "channel_id": args.channel_id,
                "q": args.query,
                "limit": args.limit,
            },
        )
        return normalize_youtube_search(
            payload,
            args.query,
            args.limit,
            channel_id=args.channel_id,
        )
    if args.command == "youtube-transcript":
        video_id = youtube_video_id(args.video)
        payload = transcriptapi_get_json(
            "/transcript",
            {
                "video_id": video_id,
                "language": args.language,
                "translate_to": args.translate_to,
            },
        )
        return normalize_youtube_transcript(
            payload,
            video_id,
            language=args.language,
            translate_to=args.translate_to,
        )
    if args.command == "youtube-public-transcript":
        video_id = youtube_video_id(args.video)
        return public_youtube_transcript(video_id, language=args.language)
    if args.command == "youtube-ytdlp-transcript":
        return ytdlp_youtube_transcript(args.video)
    if args.command == "tinyfish-search":
        reserve_rate_capacity("tinyfish-search", 1, TINYFISH_SEARCH_LIMIT)
        payload = tinyfish_search(
            args.query,
            args.page,
            location=args.location,
            language=args.language,
            include_domains=args.include_domains,
            exclude_domains=args.exclude_domains,
        )
        return normalize_tinyfish_search(
            payload,
            args.query,
            args.page,
            location=args.location,
            language=args.language,
            include_domains=args.include_domains,
            exclude_domains=args.exclude_domains,
        )
    if args.command == "tinyfish-fetch":
        reserve_rate_capacity(
            "tinyfish-fetch", len(args.urls), TINYFISH_FETCH_URL_LIMIT
        )
        payload = tinyfish_fetch(args.urls)
        return normalize_tinyfish_fetch(payload, args.urls)
    if args.command == "stats-api":
        if not 0 <= args.offset <= 10_000:
            raise ProviderError("koloda_stats_api", "Statistics offset must be between 0 and 10000.")
        if args.tavern_tier is not None and not 1 <= args.tavern_tier <= 7:
            raise ProviderError("koloda_stats_api", "Battlegrounds tavern tier must be between 1 and 7.")
        params: dict[str, Any] = {"limit": args.limit, "offset": args.offset}
        for name in (
            "q",
            "class_name",
            "format_name",
            "source_id",
            "min_win_rate",
            "rank_range",
            "period",
            "min_games",
            "game_type",
            "mode",
            "tavern_tier",
        ):
            value = getattr(args, name)
            if value is not None:
                params[name] = value
        if args.operation in {"health", "sources", "datasets", "parsing-reliability"}:
            params = {}
        return normalize_stats_api(
            stats_api_request(args.operation, params),
            args.operation,
            params,
        )
    if args.command == "stats-bundle":
        return stats_bundle(args.mode, Path(args.output))
    raise ProviderError("adapter", "Unknown command.")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        result = execute(args)
    except ProviderError as exc:
        print(json.dumps({"ok": False, "error": exc.as_dict()}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps({"ok": True, "data": result}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
