#!/usr/bin/env python3
"""Measure search recall in one command and keep its history.

``score`` scores every research bundle linked in ``results.jsonl`` (see
``validate_recall.py``). ``search`` runs a live discovery search for cases that
carry ``search_setup``: the ``baseline`` planner executes the old en/ru query
matrix in plan order; the ``waves`` planner runs ``search_waves.py`` waves with
one executor per source class (in parallel), en/ru/zh queries, link following,
a refutation pass and the saturation stop. Reading comes before new queries:
a wave's results are opened best page of every lane first, then the strongest
unread pages across lanes (most agreeing queries, then rank), up to
``--max-opens`` pages per read lane on average per wave within ``--budget``;
mirrors of one article are one page; results an earlier wave left unread are
opened before the next wave's queries, and a host that refused two opens and
served none is not read again in the run (``search_waves.host_refused``, the
planner's own rule). Before the first wave the statistics lane reads the
first-party statistics of the case mode from the free Koloda statistics API
(the step 0 of every Hearthstone research run), at one budget action each: the
registry's ``koloda-*`` routes, and for Wild the ``stats-bundle --mode wild``
set. Search goes through the existing
TinyFish adapter in ``community_sources.py`` or, with ``--search-backend brave``,
through Brave Search with pages opened over direct HTTP, Telegram channels and
posts through their public ``t.me/s/`` preview, and YouTube videos read
through a local ``yt-dlp`` when it is on PATH (description and spoken captions,
no media); responses are cached so
planners are compared on identical results. A 401/403 from the search provider
stops the run; a run with a failed search is not recorded, and ``--planner both``
records nothing until both planners finished. ``--record`` appends the result to
``history.jsonl`` with every opened source per lane (gold or not); ``history``
prints the trend. ``check-gold`` re-opens every gold URL and venue.

Live recall is discovery-level by design: a gold page counts when the search
surfaced it (``discovery_recall``) and, separately, when a wave opened it
(``recall``). Neither replaces a researched bundle's inspected recall.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

import validate_recall
from plan_queries import DEFAULT_FAMILIES_BY_DEPTH, build_plan
from search_support import canonical_url, in_site_scope, next_id, page_identity, site_scope, telegram_preview_url
from search_waves import (
    DEFAULT_MAX_LINKS,
    DEFAULT_MAX_READS,
    READ_LANES,
    REFUSED_HOST_REASON,
    WaveContext,
    close_wave,
    fill_entity_names,
    host_refused,
    interleave,
    new_state,
    note_open,
    plan_wave,
    reading_order,
)
from source_classes import REGISTRY, SOURCE_CLASSES

SCRIPTS = Path(__file__).resolve().parent
RESEARCH = SCRIPTS.parents[1]
RECALL_DIR = RESEARCH / "evaluation/recall"
BUILD_DIR = RESEARCH.parent / "build/recall"
HISTORY_FILE = "history.jsonl"
RESULTS_PER_QUERY = 10
MIN_WAVE_ACTIONS = 16
# Same budget as the recorded baselines; reading gets more of it, not more budget.
DEFAULT_BUDGET = 36
DEFAULT_MAX_OPENS = DEFAULT_MAX_READS
# Case mode -> registry dataset mode of the first-party statistics API.
STATS_MODES = {"constructed": "constructed", "battlegrounds": "battlegrounds", "arena": "arena"}
# Wild has no registry route of its own: step 0 reads ``stats-bundle --mode wild``.
STATS_BUNDLE_MODES = {"wild": "wild"}
STATS_HOST = "api.kolodahearthstone.com"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def git_revision() -> dict[str, Any]:
    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=SCRIPTS, capture_output=True, text=True, check=False).stdout.strip()

    return {"commit": git("rev-parse", "--short", "HEAD") or None, "dirty": bool(git("status", "--porcelain", "--", str(SCRIPTS)))}


def append_history(directory: Path, entry: dict[str, Any]) -> None:
    with (directory / HISTORY_FILE).open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")


def history_entry(*, label: str, mode: str, summary: dict[str, Any], extra: dict[str, Any] | None = None) -> dict[str, Any]:
    cases = {
        case_id: {key: report[key] for key in ("recall", "discovery_recall", "gold_found", "gold_discovered", "gold_total", "queries_total")}
        | {key: report[key] for key in ("actions", "waves_closed", "stop_reason", "opened_by_class") if key in report}
        for case_id, report in summary["results"].items()
        if report.get("status") in {"pass", "fail"}
    }
    return {
        "recorded_at": utc_now(),
        "label": label,
        "mode": mode,
        "oracle_version": validate_recall.ORACLE_VERSION,
        "git": git_revision(),
        "cases_scored": len(cases),
        "recall": summary["recall"],
        "discovery_recall": summary["discovery_recall"],
        "by_class": summary["by_class"],
        **{key: summary[key] for key in ("opened_by_class", "cases_with_opened_by_class") if key in summary},
        "cases": cases,
        **(extra or {}),
    }


# --- live search -------------------------------------------------------------


SEARCH_BACKENDS = ("tinyfish", "brave")
SEARCH_BACKEND_ENV = "DEEP_RESEARCH_SEARCH_BACKEND"


class SearchAborted(RuntimeError):
    """The search provider rejected the key: the run stops at once and records nothing."""


class Searcher:
    """Search through TinyFish or Brave, cached on disk.

    TinyFish also opens pages; with Brave pages open over free direct HTTP
    (``fetch_source.py``) and YouTube videos through a local ``yt-dlp``, so
    Brave requests are the only paid calls.
    """

    def __init__(self, cache_dir: Path, *, offline: bool = False, backend: str = "tinyfish") -> None:
        if backend not in SEARCH_BACKENDS:
            raise ValueError(f"unknown search backend {backend!r}; choose {', '.join(SEARCH_BACKENDS)}")
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.offline = offline
        self.backend = backend
        self.provider_requests = 0
        self.failures = {"search": 0}
        self.fatal: str | None = None
        self._lock = threading.Lock()
        self.calls = {"search": 0, "fetch": 0, "stats": 0, "cache_hits": 0}
        self.hits = {"search": 0, "fetch": 0, "stats": 0}

    def _cached(self, kind: str, key: dict[str, Any], produce: Callable[[], dict[str, Any]]) -> dict[str, Any]:
        digest = hashlib.sha256(json.dumps([kind, key], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        path = self.cache_dir / f"{kind}-{digest}.json"
        if path.is_file():
            self.calls["cache_hits"] += 1
            self.hits[kind] += 1
            return json.loads(path.read_text(encoding="utf-8"))
        if self.offline:
            raise RuntimeError(f"offline: no cached {kind} response")
        value = produce()
        self.calls[kind] += 1
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        temporary.replace(path)
        return value

    @staticmethod
    def _with_rate_limit(bucket: str, units: int, limit: int, call: Callable[[], dict[str, Any]]) -> dict[str, Any]:
        from community_sources import ProviderError, reserve_rate_capacity

        for _ in range(20):
            try:
                reserve_rate_capacity(bucket, units, limit)
                break
            except ProviderError as exc:
                if exc.status != 429:
                    raise
                time.sleep(min(float(exc.retry_after or 5), 30.0))
        else:
            raise RuntimeError(f"{bucket}: rate limit did not clear")
        return call()

    def _guarded(self, kind: str, call: Callable[[], dict[str, Any]]) -> dict[str, Any]:
        """Run one provider-backed call; after a rejected key no further call reaches the provider."""
        from community_sources import PROVIDER_AUTH_STATUSES, ProviderError

        if self.fatal:
            raise SearchAborted(self.fatal)
        try:
            return call()
        except ProviderError as exc:
            if exc.status not in PROVIDER_AUTH_STATUSES:
                raise
            with self._lock:
                self.fatal = self.fatal or f"{exc.provider} rejected the API key (HTTP {exc.status}) during {kind}"
            raise SearchAborted(self.fatal) from exc

    def _counted(self, request: Any, timeout: float) -> Any:
        """Brave transport that counts every paid request, retries included."""
        import community_sources

        with self._lock:
            self.provider_requests += 1
        return community_sources._urllib_json_transport(request, timeout)

    def search(self, query: str, include_domains: list[str]) -> list[dict[str, Any]]:
        domains = ",".join(include_domains) or None
        # A scope with a path (the Russian forum) searches its host; rows are kept under the path below.
        hosts = ",".join(dict.fromkeys(site_scope(scope)[0] for scope in include_domains)) or None
        if self.backend == "brave":
            from community_sources import brave_search, normalize_brave_search

            def produce() -> dict[str, Any]:
                payload = brave_search(query, count=RESULTS_PER_QUERY, include_domains=include_domains,
                                       transport=self._counted)
                return normalize_brave_search(payload, query, count=RESULTS_PER_QUERY, include_domains=include_domains)

            key: dict[str, Any] = {"query": query, "domains": domains, "backend": "brave"}
        else:
            from community_sources import TINYFISH_SEARCH_LIMIT, normalize_tinyfish_search, tinyfish_search

            def produce() -> dict[str, Any]:
                payload = self._with_rate_limit(
                    "tinyfish-search", 1, TINYFISH_SEARCH_LIMIT,
                    lambda: tinyfish_search(query, 0, include_domains=hosts),
                )
                return normalize_tinyfish_search(payload, query, 0, include_domains=hosts)

            key = {"query": query, "domains": domains}
        try:
            envelope = self._guarded("search", lambda: self._cached("search", key, produce))
        except SearchAborted:
            raise
        except Exception:
            with self._lock:
                self.failures["search"] += 1
            raise
        rows = [row for row in envelope["results"] if row.get("source_url")]
        if include_domains:
            rows = [row for row in rows if any(in_site_scope(str(row["source_url"]), scope) for scope in include_domains)]
        return rows[:RESULTS_PER_QUERY]

    def fetch(self, url: str) -> dict[str, Any] | None:
        if self.backend == "brave":
            route = page_route(url)
            if route == "telegram-preview":
                preview = telegram_preview_url(url)
                page = self._cached("fetch", {"url": preview, "route": "direct"}, lambda: direct_page(preview))
            else:
                page = self._cached("fetch", {"url": url, "route": route},
                                    lambda: youtube_page(url) if route == "yt-dlp" else direct_page(url))
            return dict(page, route=route) if page.get("content") else None
        from community_sources import TINYFISH_FETCH_URL_LIMIT, normalize_tinyfish_fetch, tinyfish_fetch

        def produce() -> dict[str, Any]:
            payload = self._with_rate_limit(
                "tinyfish-fetch", 1, TINYFISH_FETCH_URL_LIMIT, lambda: tinyfish_fetch([url], links=True)
            )
            return normalize_tinyfish_fetch(payload, [url])

        envelope = self._guarded("fetch", lambda: self._cached("fetch", {"url": url}, produce))
        results = envelope["results"]
        return dict(results[0], route="tinyfish") if results and results[0].get("content") else None

    def stats(self, url: str) -> dict[str, Any] | None:
        """One first-party statistics route, read from the free Koloda API (no search provider)."""
        from community_sources import stats_api_get_bytes

        def produce() -> dict[str, Any]:
            return {"source_url": url, "title": f"Koloda statistics {url}",
                    "content": stats_api_get_bytes(url).decode("utf-8")}

        page = self._cached("stats", {"url": url}, produce)
        return dict(page, route="koloda-stats-api") if page.get("content") else None


def direct_page(url: str) -> dict[str, Any]:
    """Open one page over direct HTTP as ``fetch_source.py`` does; a refusal is an empty page.

    The refusal is cached like a page, so every compared run sees the same answer.
    """
    import http.client
    from urllib.parse import quote

    import fetch_source

    target = quote(url, safe=":/?#[]@!$&'()*+,;=%~")
    try:
        fetch_source.check_url(target, allow_private=False)
        fetched = fetch_source.fetch(target)
    except (fetch_source.FetchError, OSError, ValueError, http.client.HTTPException) as exc:
        return {"source_url": url, "content": None, "error": f"{type(exc).__name__}: {exc}"}
    body = fetched["body"]
    if fetched["content_type"].startswith("text/html") or "<html" in body[:2048].lower():
        title, text = fetch_source.html_to_text(body)
        links = fetch_source.extract_links(body, fetched["final_url"])
    else:
        title, text, links = None, body.strip() + "\n", []
    readable = text.strip()
    if len(readable) < fetch_source.MIN_READABLE_CHARS or any(
        marker in readable.casefold() for marker in fetch_source.JS_SHELL_MARKERS
    ):
        return {"source_url": fetched["final_url"], "content": None, "error": "too little readable text"}
    return {"source_url": fetched["final_url"], "title": title, "content": text, "links": links}


YOUTUBE_HOSTS = frozenset({"youtube.com", "m.youtube.com", "youtu.be"})
URL_IN_TEXT_RE = re.compile(r"https?://[^\s<>\"')\]]+")


def page_route(url: str) -> str:
    """How the Brave backend opens a page.

    ``yt-dlp`` for a YouTube video when the program is on PATH; ``telegram-preview``
    for a Telegram channel or post, opened as its public ``t.me/s/`` preview over
    direct HTTP; ``direct`` HTTP otherwise.
    """
    import community_sources

    if telegram_preview_url(url) != url:
        return "telegram-preview"
    if (urlsplit(url).hostname or "").lower().removeprefix("www.") not in YOUTUBE_HOSTS:
        return "direct"
    try:
        community_sources.youtube_video_id(url)
    except community_sources.ProviderError:
        return "direct"
    return "yt-dlp" if shutil.which("yt-dlp") else "direct"


def youtube_page(url: str) -> dict[str, Any]:
    """Read one video through the free ``yt-dlp`` route: title, description and spoken captions.

    The page text is what a viewer reads and hears; a video without a caption track
    is a partial read of its description. A route failure is an empty page, cached
    like a refusal.
    """
    import community_sources
    import fetch_source

    try:
        item = community_sources.ytdlp_youtube_transcript(url)["results"][0]
    except community_sources.ProviderError as exc:
        return {"source_url": url, "content": None, "error": f"yt-dlp: {exc}", "route": "yt-dlp"}
    description = str(item.get("description") or "")
    lines = [str(item.get("title") or ""), f"Channel: {item.get('channel') or 'unknown'}",
             f"Published: {item.get('published_at') or 'unknown'}", "", description]
    track = item.get("caption_track")
    if track:
        lines += ["", f"Captions ({track['language']}, {'automatic' if track['automatic'] else 'creator'}):"]
        lines += [f"[{int(window['start']) // 60}:{int(window['start']) % 60:02d}] {window['text']}"
                  for window in item.get("evidence_windows", [])]
    text = "\n".join(lines).strip() + "\n"
    if len(text.strip()) < fetch_source.MIN_READABLE_CHARS:
        return {"source_url": url, "content": None, "error": "too little readable text", "route": "yt-dlp"}
    return {"source_url": item["source_url"], "title": item.get("title"), "content": text,
            "links": URL_IN_TEXT_RE.findall(description), "route": "yt-dlp",
            "access_integrity": "transcript" if track else "partial", "retrieval": item.get("retrieval")}


def stats_routes(mode: str | None) -> list[tuple[str, str]]:
    """``(dataset id, URL)`` of the first-party statistics a case mode reads at step 0.

    Constructed, Battlegrounds and Arena read the registry's ``koloda-*`` routes as
    their ``stats-api --operation`` command does, without paging options. Wild reads
    the ``stats-bundle --mode wild`` set (HSGuru Wild meta), not the Standard routes.
    """
    from community_sources import STATS_BUNDLE_SETS, stats_api_endpoint, stats_bundle_url

    bundle = STATS_BUNDLE_MODES.get(str(mode))
    if bundle:
        return [(source_id or operation, stats_bundle_url(operation, source_id))
                for operation, source_id in STATS_BUNDLE_SETS[bundle]]
    wanted = STATS_MODES.get(str(mode))
    if not wanted:
        return []
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    return [
        (str(entry["id"]), stats_api_endpoint(str(entry["operation"]), {})[0])
        for entry in registry.get("datasets", [])
        if str(entry.get("id", "")).startswith("koloda-") and entry.get("host") == STATS_HOST
        and wanted in entry.get("modes", []) and "statistics" in entry.get("use_for", []) and entry.get("operation")
    ]


class LiveRun:
    """One case, one planner: ledgers in a scratch bundle scored like any bundle."""

    def __init__(self, case: dict[str, Any], planner: str, root: Path, searcher: Searcher, *,
                 budget: int, threshold: int, min_new: int, max_waves: int, max_opens: int,
                 names: Callable[[int], dict[str, Any]] | None,
                 refusals: dict[str, list[int]] | None = None) -> None:
        self.case, self.planner, self.root, self.searcher = case, planner, root, searcher
        self.budget, self.max_opens = budget, max_opens
        self.actions = 0
        self.wave = 0
        self.opened_in_wave: dict[tuple[int, str], int] = {}
        # host -> [served, refused] opens; shared by the cases of one run when given.
        self.host_opens: dict[str, list[int]] = {} if refusals is None else refusals
        self.queries: list[dict[str, Any]] = []
        self.candidates: list[dict[str, Any]] = []
        self.sources: list[dict[str, Any]] = []
        self.planned: list[dict[str, Any]] = []
        self.lock = threading.Lock()
        setup = case["search_setup"]
        localization = {
            "topics": {"__all__": dict(setup["topic"])},
            "entities": [dict(entry, names=dict(entry.get("names", {}))) for entry in setup.get("entities", [])],
        }
        if names:
            fill_entity_names(localization, ["en", "ru", "zh"], names)
        languages = ["en", "ru"] if planner == "baseline" else ["en", "ru", "zh"]
        self.ctx = WaveContext(
            branches=[(None, case["title"])], languages=languages, localization=localization,
            markers=list(setup.get("version_markers", [])), year=case["as_of"][:4], coverage_enabled=False,
            genre=case.get("case_type") if planner == "waves" else None,
        )
        self.depth = setup.get("depth", "deep")
        self.state = new_state(threshold, min_new, max_waves, languages)

    def _search(self, record: dict[str, Any], query: str, domains: list[str]) -> None:
        stamp = utc_now()
        try:
            rows = self.searcher.search(query, domains)
            status = "completed" if rows else "no_results"
        except SearchAborted:
            raise
        except Exception as exc:  # noqa: BLE001 -- provider failures are recorded per query, not hidden
            rows, status = [], "failed"
            record["failure_reason"] = f"{type(exc).__name__}: {exc}"
        with self.lock:
            candidate_ids = []
            for rank, row in enumerate(rows, 1):
                candidate_id = f"CAN-{len(self.candidates) + 1:05d}"
                self.candidates.append({"candidate_id": candidate_id, "query_id": record["query_id"], "url": row["source_url"],
                                        "decision": "deferred", "rank": rank, "title": row.get("title")})
                candidate_ids.append(candidate_id)
            record.update({"executed_at": stamp, "status": status, "result_source_ids": [], "result_candidate_ids": candidate_ids})
            self.queries.append(record)

    def _open(self, url: str, record: dict[str, Any], *, source_type: str = "other") -> bool:
        """Open one page as a researcher would: snapshot, outbound links, source record.

        A provider error is recorded on the query record as a failed open, like a failed search.
        """
        try:
            page = self.searcher.stats(url) if source_type == "dataset" else self.searcher.fetch(url)
        except SearchAborted:
            raise
        except Exception as exc:  # noqa: BLE001 -- provider failures are recorded per open, not hidden
            record["failure_reason"] = f"{type(exc).__name__}: {exc}"
            return False
        # A page without content is the host's refusal; a provider error above is not.
        self._note_open(url, source_type, bool(page))
        if not page:
            return False
        source_id = next_id("SRC", {source["source_id"] for source in self.sources})
        snapshot = self.root / "snapshots" / f"{source_id}.txt"
        snapshot.parent.mkdir(parents=True, exist_ok=True)
        snapshot.write_text(str(page["content"]), encoding="utf-8")
        final = page.get("source_url") or url
        self.sources.append({
            "source_id": source_id, "title": page.get("title") or final, "requested_url": url, "final_url": final,
            "canonical_url": canonical_url(final), "access_integrity": page.get("access_integrity") or "full",
            "retrieved_by": str(page.get("route") or "unspecified"),
            "content_sha256": hashlib.sha256(snapshot.read_bytes()).hexdigest(), "source_type": source_type,
            "lineage_id": f"LIN-{hashlib.sha256(canonical_url(final).encode()).hexdigest()[:10]}",
            "snapshot_path": f"snapshots/{source_id}.txt", "outbound_links": page.get("links", [])[:300],
            "found_by_query_ids": [record["query_id"]], "opened_wave": self.wave,
        })
        record.setdefault("result_source_ids", []).append(source_id)
        return True

    def _note_open(self, url: str, source_type: str, success: bool) -> None:
        if source_type != "dataset":
            note_open(self.host_opens, url, success)

    def _refused(self, url: str) -> bool:
        """The planner's rule (``search_waves.host_refused``) on this run's live open counts."""
        return host_refused(self.host_opens, url)

    def _without_refused(self, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Drop carried-over page reads on hosts that refused after they were planned."""
        kept = []
        for record in records:
            url = record.get("follow_url")
            if url and self._refused(str(url)):
                if record.get("query_kind") == "read_candidate":
                    self._decide(str(url), False, reason=REFUSED_HOST_REASON)
                continue
            kept.append(record)
        return kept

    def run_baseline(self) -> None:
        families = list(DEFAULT_FAMILIES_BY_DEPTH[self.depth]) + ["localized"]
        ids: set[str] = set()
        records: list[dict[str, Any]] = []
        for language in self.ctx.languages:
            batch = build_plan(branches=self.ctx.branches, families=families, languages=[language], entities=[],
                               markers=self.ctx.markers, year=self.ctx.year, existing_queries=[r["query"] for r in records],
                               existing_ids=ids, coverage_enabled=False, localization=self.ctx.for_language(language))
            ids.update(record["query_id"] for record in batch)
            records.extend(batch)
        for record in records[: self.budget]:
            self.actions += 1
            self._search(record, record["query"], [])

    def _open_stats(self) -> None:
        """Step 0: read the first-party statistics datasets of the case mode before any search."""
        for dataset_id, url in stats_routes(self.case.get("mode")):
            if self.actions >= self.budget:
                return
            query_id = next_id("QRY", {str(record.get("query_id")) for record in self.queries})
            record = {"query_id": query_id, "pass": "collection", "family": "statistics", "language": "en", "query": url,
                      "topic": self.case["title"], "query_kind": "stats_dataset", "dataset_id": dataset_id,
                      "wave": 1, "executor": "statistics", "include_domains": [STATS_HOST], "executor_query": url,
                      "executed_at": utc_now(), "result_source_ids": [], "result_candidate_ids": []}
            self.actions += 1
            record["status"] = "completed" if self._open(url, record, source_type="dataset") else "failed"
            self.queries.append(record)

    def run_waves(self) -> None:
        wave = 0
        backlog: list[dict[str, Any]] = []
        max_waves = self.state["config"]["max_waves"]
        self._open_stats()
        while self.actions < self.budget and not self.state["saturation"]["stop"]:
            wave += 1
            self.wave = wave
            # Later waves lead with reads of what earlier waves surfaced (search_waves.read_wave),
            # so the budget cut below drops new queries before unread results.
            # The planner skips reads and links on refused hosts. It gets this run's live counts:
            # they span the cases of one run and the in-wave reads that the ledgers attach to searches.
            fresh = plan_wave(self.ctx, wave, root=self.root, queries=self.queries, sources=self.sources, claims=[],
                              planned=self.planned + backlog, candidates=self.candidates, max_links=DEFAULT_MAX_LINKS,
                              max_reads=self.max_opens, host_opens=self.host_opens)
            backlog = self._without_refused(backlog)
            # Spread the budget over the remaining waves so later waves can follow links;
            # queries that do not fit stay in the backlog for the next wave.
            remaining = self.budget - self.actions
            cap = remaining if wave >= max_waves else max(MIN_WAVE_ACTIONS, -(-remaining // (max_waves - wave + 1)))
            queue = interleave([dict(record, wave=wave) for record in fresh + backlog])
            records, backlog = queue[: min(cap, remaining)], queue[min(cap, remaining):]
            self.planned.extend(records)
            self.state["waves_planned"][str(wave)] = [record["query_id"] for record in records]
            follows = [record for record in records if record.get("follow_url")]
            searches = [record for record in records if not record.get("follow_url")]
            self.actions += len(records)
            lanes: dict[str, list[dict[str, Any]]] = {}
            for record in searches:
                lanes.setdefault(record["executor"], []).append(record)

            def run_lane(items: list[dict[str, Any]]) -> None:
                for item in items:
                    self._search(item, item["executor_query"], item["include_domains"])

            # One executor per source class, as the per-platform subagents would run.
            with ThreadPoolExecutor(max_workers=max(1, len(lanes))) as pool:
                list(pool.map(run_lane, lanes.values()))
            for record in follows:
                record.update({"executed_at": utc_now(), "result_source_ids": [], "result_candidate_ids": []})
                record["status"] = "completed" if self._open(record["follow_url"], record) else "failed"
                if record.get("query_kind") == "read_candidate":
                    lane = (wave, record["executor"])
                    self.opened_in_wave[lane] = self.opened_in_wave.get(lane, 0) + 1
                    self._decide(record["follow_url"], record["status"] == "completed")
                elif record["status"] == "completed":
                    self.candidates.append({"candidate_id": f"CAN-{len(self.candidates) + 1:05d}", "query_id": record["query_id"],
                                            "url": record["follow_url"], "decision": "opened", "rank": 1})
                self.queries.append(record)
            self._open_new(wave)
            close_wave(self.state, wave, queries=self.queries, sources=self.sources + self._pseudo_sources(),
                       claims=[], evidence=[], novelty=lambda source: True)

    def _decide(self, url: str, opened: bool, *, reason: str = "open returned no page content") -> None:
        """Mark every unread result of one page (any mirror) as opened, or rejected when the open failed or was skipped."""
        page = page_identity(url)
        for candidate in self.candidates:
            if candidate["decision"] == "deferred" and page_identity(str(candidate["url"])) == page:
                candidate["decision"] = "opened" if opened else "rejected"
                if not opened:
                    candidate["decision_reason"] = reason

    def _open_new(self, wave: int) -> None:
        """Open this wave's results, ``max_opens`` pages per read lane on average.

        Every lane first reads its best unread page (lanes in priority order), so
        one class cannot take the reads of the others. The rest of the wave's
        reads go to the strongest unread pages across lanes: most agreeing
        queries, then the best rank, then lane priority. Mirrors of an opened
        article count as read. Whatever stays unread is picked up by the next
        wave's read pass.
        """
        by_query = {record["query_id"]: record for record in self.queries}
        opened = {page_identity(source[field]) for source in self.sources for field in ("requested_url", "final_url")}
        queues = {
            lane: reading_order([
                candidate for candidate in self.candidates
                if by_query.get(candidate["query_id"], {}).get("executor") == lane
                and by_query[candidate["query_id"]].get("wave") == wave
            ])
            for lane in READ_LANES
        }

        limit = min(self.budget, self.actions + self.max_opens * len(READ_LANES)
                    - sum(count for (number, _), count in self.opened_in_wave.items() if number == wave))

        def read_next(lane: str) -> None:
            """Open the lane's best unread page; skipped pages do not cost an action."""
            while queues[lane] and self.actions < limit:
                group = queues[lane].pop(0)
                best = min(group, key=lambda item: item["rank"] if type(item.get("rank")) is int else 10**6)
                url = str(best["url"])
                if page_identity(url) in opened:
                    self._decide(url, True)
                    continue
                if self._refused(url):
                    self._decide(url, False, reason=REFUSED_HOST_REASON)
                    continue
                self.actions += 1
                self.opened_in_wave[(wave, lane)] = self.opened_in_wave.get((wave, lane), 0) + 1
                success = self._open(url, by_query[best["query_id"]])
                self._decide(url, success)
                if success:
                    opened.update({page_identity(url), page_identity(self.sources[-1]["final_url"])})
                return

        def strength(lane: str) -> tuple[int, int, int]:
            group = queues[lane][0]
            ranks = [item["rank"] for item in group if type(item.get("rank")) is int and item["rank"] > 0]
            return (-len({str(item.get("query_id")) for item in group}), min(ranks, default=10**6), READ_LANES.index(lane))

        for lane in READ_LANES:
            if not self.opened_in_wave.get((wave, lane)):
                read_next(lane)
        while self.actions < limit and any(queues.values()):
            read_next(min((lane for lane in READ_LANES if queues[lane]), key=strength))

    def _pseudo_sources(self) -> list[dict[str, Any]]:
        """Discovery novelty: every surfaced URL is a candidate source for saturation."""
        records = []
        for candidate in self.candidates:
            records.append({"source_id": f"PSEUDO-{candidate['candidate_id']}", "final_url": candidate["url"],
                            "lineage_id": canonical_url(candidate["url"]), "found_by_query_ids": [candidate["query_id"]]})
        return records

    def write(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        for name, records in (("queries.jsonl", self.queries), ("candidates.jsonl", self.candidates),
                              ("sources.jsonl", self.sources), ("query-plan.jsonl", self.planned)):
            (self.root / name).write_text("".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records), encoding="utf-8")
        (self.root / "search-waves.json").write_text(json.dumps(self.state, ensure_ascii=False, indent=2), encoding="utf-8")


def live_search(args: argparse.Namespace, cases: list[dict[str, Any]]) -> int:
    selected = [case for case in cases if "search_setup" in case and (not args.case or case["case_id"] in args.case)]
    missing = sorted(set(args.case) - {case["case_id"] for case in selected})
    if missing:
        print(f"error: no search_setup for {', '.join(missing)}", file=sys.stderr)
        return 2
    planners = ["baseline", "waves"] if args.planner == "both" else [args.planner]
    out = Path(args.out).expanduser().resolve() if args.out else BUILD_DIR
    searcher = Searcher(out / "cache", offline=args.offline, backend=args.search_backend)
    names = None
    if not args.offline:
        from hearthstone_names import HearthstoneJsonNames, KolodaNameResolver, search_names

        koloda, hsjson = KolodaNameResolver(), HearthstoneJsonNames()

        def names(dbf: int) -> dict[str, Any]:
            return search_names(dbf, koloda=koloda, hsjson=hsjson)

    label = args.label or utc_now()
    failed_queries = 0
    # Entries are written after every planner finished: a run stopped by the provider records nothing.
    entries: list[dict[str, Any]] = []
    for planner in planners:
        results: dict[str, Any] = {}
        planner_failed = 0
        refusals: dict[str, list[int]] = {}
        searched_before = searcher.calls["search"] + searcher.hits["search"]
        failures_before, requests_before = searcher.failures["search"], searcher.provider_requests
        for case in selected:
            root = out / label.replace(" ", "_") / planner / case["case_id"]
            run = LiveRun(case, planner, root, searcher, budget=args.budget, threshold=args.threshold,
                          min_new=args.min_new, max_waves=args.max_waves, max_opens=args.max_opens, names=names,
                          refusals=refusals)
            try:
                (run.run_baseline if planner == "baseline" else run.run_waves)()
            except SearchAborted as exc:
                print(f"error: {exc}; run stopped at {case['case_id']}, history not recorded "
                      f"({args.search_backend} requests: {searcher.provider_requests})", file=sys.stderr)
                return 3
            run.write()
            report = validate_recall.score_bundle(case, root)
            planner_failed += sum(1 for record in run.queries if record.get("status") == "failed")
            report.update({"actions": run.actions, "waves_closed": len(run.state["waves"]),
                           "stop_reason": run.state["saturation"]["reason"] if planner == "waves" else "budget"})
            results[case["case_id"]] = report
            print(f"- {planner} {case['case_id']}: discovery {report['discovery_recall']} "
                  f"({report['gold_discovered']}/{report['gold_total']}), opened {report['recall']}, "
                  f"{run.actions} actions" + (f", {report['stop_reason']}" if planner == "waves" else ""))
        summary = summarize(results, len(selected))
        print(f"{planner}: discovery recall {summary['discovery_recall']}, opened recall {summary['recall']}; "
              f"by class: {validate_recall.format_classes(summary['by_class'])}")
        print(f"{planner}: opened sources by lane, gold or not: "
              + ", ".join(f"{lane} {count} in {summary['cases_with_opened_by_class'][lane]}/{len(selected)} cases"
                          for lane, count in summary["opened_by_class"].items()))
        failed_queries += planner_failed
        searched = searcher.calls["search"] + searcher.hits["search"] - searched_before
        failed_searches = searcher.failures["search"] - failures_before
        if args.record and not searched:
            # An empty cache offline (or a dead provider) scores zero; that is not a recall measurement.
            print(f"{planner}: no search response in this run; history not recorded", file=sys.stderr)
        elif args.record and failed_searches:
            # A query that got no answer skews recall; rerun (cached answers are reused) instead of recording.
            print(f"{planner}: {failed_searches} search request(s) failed; history not recorded", file=sys.stderr)
        elif args.record:
            entries.append(history_entry(
                label=label, mode="live-search", summary=summary,
                extra={"planner": planner, "budget": args.budget, "provider": args.search_backend,
                       "search_backend": args.search_backend,
                       "provider_requests": searcher.provider_requests - requests_before, "failed_searches": 0,
                       "max_opens": args.max_opens, "max_waves": args.max_waves, "offline": args.offline,
                       "failed_queries": planner_failed,
                       "saturation": {"threshold_waves": args.threshold, "min_new_sources": args.min_new}},
            ))
    for entry in entries:
        append_history(Path(args.directory), entry)
    print(f"provider calls: {searcher.calls}; {args.search_backend} requests: {searcher.provider_requests}; "
          f"failed searches: {searcher.failures['search']}; failed queries: {failed_queries}")
    return 0


def summarize(results: dict[str, Any], count: int) -> dict[str, Any]:
    reports = list(results.values())
    total = sum(item["gold_total"] for item in reports)
    lanes = sorted({lane for item in reports for lane, opened in item.get("opened_by_class", {}).items() if opened})
    return {
        "cases": count,
        "results": results,
        "recall": round(sum(item["gold_found"] for item in reports) / total, 3) if total else None,
        "discovery_recall": round(sum(item["gold_discovered"] for item in reports) / total, 3) if total else None,
        "by_class": validate_recall.aggregate_by_class(reports),
        # Every opened source per lane, gold or not, and how many cases read that lane at all.
        "opened_by_class": {lane: sum(item.get("opened_by_class", {}).get(lane, 0) for item in reports) for lane in lanes},
        "cases_with_opened_by_class": {
            lane: sum(1 for item in reports if item.get("opened_by_class", {}).get(lane)) for lane in lanes
        },
    }


# --- gold checks ------------------------------------------------------------


def check_url(url: str, searcher: Searcher | None) -> tuple[str, str]:
    """(route, outcome). Direct GET first; then the search backend's page route (TinyFish, or direct text for Brave)."""
    request = Request(url, headers={"User-Agent": "Mozilla/5.0 (Macintosh) ResearchTeam recall check"})
    try:
        with urlopen(request, timeout=45) as response:
            if response.status == 200:
                return "direct", "ok"
    except HTTPError as exc:
        if exc.code == 404:
            return "direct", "not_found"
    except (URLError, TimeoutError, OSError):
        pass
    if searcher is None:
        return "direct", "blocked"
    route = "tinyfish" if searcher.backend == "tinyfish" else "direct"
    try:
        page = searcher.fetch(url)
    except SearchAborted:
        raise
    except Exception as exc:  # noqa: BLE001 -- reported per URL
        return route, f"error: {type(exc).__name__}"
    return route, "ok" if page else "empty"


def check_gold(args: argparse.Namespace, cases: list[dict[str, Any]]) -> int:
    out = Path(args.out).expanduser().resolve() if args.out else BUILD_DIR
    searcher = None if args.direct_only else Searcher(out / "gold-cache", offline=False, backend=args.search_backend)
    failures = 0
    for case in cases:
        if args.case and case["case_id"] not in args.case:
            continue
        for item in case["gold_sources"]:
            target = item.get("probe_url") or validate_recall.gold_target(item)
            try:
                route, outcome = check_url(target, searcher)
            except SearchAborted as exc:
                print(f"error: {exc}; gold check stopped", file=sys.stderr)
                return 3
            failures += outcome != "ok"
            print(f"{case['case_id']} {item['source_class']:<10} {outcome:<10} {route:<8} {target}")
    print(f"gold check: {failures} not reachable")
    return int(bool(failures))


def show_history(directory: Path, last: int) -> int:
    entries = validate_recall.load_jsonl(directory / HISTORY_FILE)
    if not entries:
        print("no recall history yet")
        return 0
    previous: dict[tuple[str, str], dict[str, Any]] = {}
    for entry in entries[-last:]:
        key = (entry["mode"], entry.get("planner", ""))
        before = previous.get(key)
        delta = ""
        if before and before.get("discovery_recall") is not None and entry.get("discovery_recall") is not None:
            delta = f" ({entry['discovery_recall'] - before['discovery_recall']:+.3f} vs previous)"
        classes = ", ".join(f"{lane} {bucket['discovery_recall']}" for lane, bucket in entry["by_class"].items())
        print(f"{entry['recorded_at']} {entry['label']} [{entry['mode']}{'/' + entry['planner'] if entry.get('planner') else ''}] "
              f"cases={entry['cases_scored']} recall={entry['recall']} discovery={entry['discovery_recall']}{delta}; {classes}")
        previous[key] = entry
    return 0


def default_backend() -> str:
    return os.environ.get(SEARCH_BACKEND_ENV, "").strip() or "tinyfish"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--directory", default=str(RECALL_DIR), help="Recall benchmark directory")
    sub = parser.add_subparsers(dest="command", required=True)
    score = sub.add_parser("score", help="Score linked bundles with per-class breakdown")
    score.add_argument("--record", metavar="LABEL", help="Append the result to history.jsonl")
    score.add_argument("--json", action="store_true")
    search = sub.add_parser("search", help="Live discovery search for cases with search_setup")
    search.add_argument("--case", action="append", default=[])
    search.add_argument("--planner", choices=("baseline", "waves", "both"), default="both")
    search.add_argument("--budget", type=int, default=DEFAULT_BUDGET, help="Search queries plus page opens per case")
    search.add_argument("--threshold", type=int, default=2)
    search.add_argument("--min-new", type=int, default=5, help="New surfaced URLs a wave needs to not be dry")
    search.add_argument("--max-waves", type=int, default=4)
    search.add_argument("--max-opens", type=int, default=DEFAULT_MAX_OPENS,
                        help="Pages per read lane a wave opens on average (best page of every lane first, then "
                             "the strongest across lanes); later waves read up to this many unread pages per lane "
                             "before their queries")
    search.add_argument("--label")
    search.add_argument("--record", action="store_true")
    search.add_argument("--offline", action="store_true", help="Use cached provider responses only")
    search.add_argument("--out", help=f"Scratch directory; default {BUILD_DIR}")
    search.add_argument("--search-backend", choices=SEARCH_BACKENDS, default=default_backend(),
                        help=f"Search provider (default from {SEARCH_BACKEND_ENV}, else tinyfish); "
                             "with brave, pages open over direct HTTP")
    gold = sub.add_parser("check-gold", help="Re-open every gold URL and venue")
    gold.add_argument("--case", action="append", default=[])
    gold.add_argument("--direct-only", action="store_true")
    gold.add_argument("--search-backend", choices=SEARCH_BACKENDS, default=default_backend())
    gold.add_argument("--out")
    history = sub.add_parser("history", help="Show recorded recall over time")
    history.add_argument("--last", type=int, default=20)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    directory = Path(args.directory).expanduser().resolve()
    if args.command == "history":
        return show_history(directory, args.last)
    try:
        cases, results, errors = validate_recall.load_benchmark(directory)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if errors:
        print("Recall benchmark: FAIL")
        for error in errors:
            print(f"- {error}")
        return 1
    if args.command == "check-gold":
        return check_gold(args, cases)
    if args.command == "search":
        return live_search(args, cases)
    summary = validate_recall.score_all(directory, cases, results)
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(f"Recall: {summary['scored']}/{summary['cases']} cases scored, recall {summary['recall']}, "
              f"discovery {summary['discovery_recall']}")
        for lane in SOURCE_CLASSES:
            bucket = summary["by_class"].get(lane)
            if bucket:
                print(f"- {lane}: {bucket['found']}/{bucket['gold']} found, {bucket['discovered']}/{bucket['gold']} surfaced")
        for case_id in summary["not_run"]:
            print(f"- not_run: {case_id}")
    if args.record:
        if not summary["scored"]:
            print("nothing scored; history not recorded", file=sys.stderr)
            return 1
        append_history(directory, history_entry(label=args.record, mode="bundle", summary=summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
