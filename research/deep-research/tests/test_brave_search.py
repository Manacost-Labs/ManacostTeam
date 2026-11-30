#!/usr/bin/env python3
"""Brave Search as a recall search backend: adapter, fail-fast and run records."""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any
from unittest import mock
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import community_sources  # noqa: E402
import fetch_source  # noqa: E402
import run_recall  # noqa: E402

KEY = "test-brave-token"
REDDIT_URL = "https://www.reddit.com/r/hearthstone/comments/abc/plan/"
BRAVE_OK = {
    "type": "search",
    "web": {
        "type": "search",
        "results": [
            {"url": REDDIT_URL, "title": "Plan", "description": "<strong>Aberrations</strong> plan",
             "page_age": "2026-10-01T10:00:00", "profile": {"name": "Reddit"}},
            {"url": "https://unrelated.example/page", "title": "Off-site", "description": "x"},
        ],
    },
}


def response(status: int, payload: Any = None, headers: dict[str, str] | None = None) -> tuple[int, dict[str, str], bytes]:
    return status, headers or {}, json.dumps(payload if payload is not None else {}).encode("utf-8")


class FakeBrave:
    """Records every request; answers from a status script, then with ``BRAVE_OK``."""

    def __init__(self, statuses: list[int] | None = None, headers: dict[str, str] | None = None,
                 fail_queries: tuple[str, ...] = ()) -> None:
        self.statuses = list(statuses or [])
        self.headers = headers or {}
        self.fail_queries = fail_queries
        self.requests: list[Any] = []

    def __call__(self, request: Any, timeout: float) -> tuple[int, dict[str, str], bytes]:
        self.requests.append(request)
        query = parse_qs(urlsplit(request.full_url).query).get("q", [""])[0]
        if any(part in query for part in self.fail_queries):
            return response(500)
        if self.statuses:
            return response(self.statuses.pop(0), headers=self.headers)
        return response(200, BRAVE_OK)


def environment(temp: str) -> dict[str, str]:
    return {"BRAVE_SEARCH_API_KEY": KEY, "MANACOST_SOURCE_CREDENTIALS": str(Path(temp) / "absent.json"),
            "DEEP_RESEARCH_CACHE_DIR": str(Path(temp) / "rate")}


class BraveAdapterTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, environment(self.temp.name))
        self.env.start()

    def tearDown(self) -> None:
        self.env.stop()
        self.temp.cleanup()

    def test_request_carries_the_token_header_site_operators_and_language(self) -> None:
        fake = FakeBrave()
        payload = community_sources.brave_search("Аберрации гайд", include_domains=["reddit.com", "old.reddit.com"],
                                                 transport=fake, sleep=lambda _: None)
        request = fake.requests[0]
        parts = urlsplit(request.full_url)
        params = parse_qs(parts.query)
        self.assertEqual(f"{parts.scheme}://{parts.netloc}{parts.path}", community_sources.BRAVE_SEARCH_URL)
        self.assertEqual(request.get_header("X-subscription-token"), KEY)
        self.assertNotIn(KEY, request.full_url)
        self.assertEqual(params["q"], ["Аберрации гайд (site:reddit.com OR site:old.reddit.com)"])
        self.assertEqual((params["count"], params["offset"], params["search_lang"]), (["10"], ["0"], ["ru"]))
        envelope = community_sources.normalize_brave_search(payload, "Аберрации гайд",
                                                             include_domains=["reddit.com", "old.reddit.com"])
        self.assertEqual(envelope["provider"], "brave")
        self.assertEqual([row["source_url"] for row in envelope["results"]], [REDDIT_URL],
                         "a result outside the requested venues is dropped")
        self.assertEqual(envelope["results"][0]["snippet"], "Aberrations plan")
        self.assertEqual(envelope["results"][0]["provider_position"], 1)

    def test_one_venue_uses_a_plain_site_operator_and_english_keeps_the_default_language(self) -> None:
        fake = FakeBrave()
        community_sources.brave_search("Aberrations guide", include_domains=["reddit.com"], transport=fake,
                                       sleep=lambda _: None)
        params = parse_qs(urlsplit(fake.requests[0].full_url).query)
        self.assertEqual(params["q"], ["Aberrations guide site:reddit.com"])
        self.assertNotIn("search_lang", params)
        self.assertEqual(community_sources.brave_search_lang("炉石传说 补丁"), "zh-hans")

    def test_a_path_scope_searches_the_host_and_keeps_only_pages_under_the_path(self) -> None:
        scope = "eu.forums.blizzard.com/ru/hearthstone"
        fake = FakeBrave()
        community_sources.brave_search("мета", include_domains=[scope, "t.me"], transport=fake, sleep=lambda _: None)
        community_sources.brave_search("мета", include_domains=[scope], transport=fake, sleep=lambda _: None)
        queries = [parse_qs(urlsplit(request.full_url).query)["q"][0] for request in fake.requests]
        self.assertEqual(queries, ["мета (site:eu.forums.blizzard.com OR site:t.me)", "мета site:eu.forums.blizzard.com"])
        topic = "https://eu.forums.blizzard.com/ru/hearthstone/t/meta/41460"
        payload = {"web": {"results": [{"url": topic, "title": "RU"},
                                       {"url": "https://eu.forums.blizzard.com/en/hearthstone/t/meta/1", "title": "EN"},
                                       {"url": "https://eu.forums.blizzard.com/ru/wow/t/meta/2", "title": "WoW"}]}}
        envelope = community_sources.normalize_brave_search(payload, "мета", include_domains=[scope])
        self.assertEqual([row["source_url"] for row in envelope["results"]], [topic])

    def test_rate_limit_is_retried_with_backoff(self) -> None:
        fake, waits = FakeBrave([429], headers={"Retry-After": "2"}), []
        payload = community_sources.brave_search("Aberrations", transport=fake, sleep=waits.append)
        self.assertEqual(len(fake.requests), 2)
        self.assertIn(2.0, waits)
        self.assertEqual(payload["web"]["results"][0]["url"], REDDIT_URL)

    def test_rejected_key_raises_at_once_without_retry(self) -> None:
        for status in (401, 403):
            fake = FakeBrave([status, status, status])
            with self.assertRaises(community_sources.ProviderError) as caught:
                community_sources.brave_search("Aberrations", transport=fake, sleep=lambda _: None)
            self.assertEqual(caught.exception.status, status)
            self.assertEqual(len(fake.requests), 1)
            self.assertNotIn(KEY, str(caught.exception))


class SearcherBackendTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, environment(self.temp.name))
        self.env.start()
        self.cache = Path(self.temp.name) / "cache"

    def tearDown(self) -> None:
        self.env.stop()
        self.temp.cleanup()

    def test_brave_results_are_cached_and_every_paid_request_is_counted(self) -> None:
        fake = FakeBrave()
        with mock.patch.object(community_sources, "_urllib_json_transport", fake):
            searcher = run_recall.Searcher(self.cache, backend="brave")
            first = searcher.search("Aberrations guide", ["reddit.com"])
            again = run_recall.Searcher(self.cache, backend="brave").search("Aberrations guide", ["reddit.com"])
        self.assertEqual([row["source_url"] for row in first], [REDDIT_URL])
        self.assertEqual(again, first)
        self.assertEqual(len(fake.requests), 1)
        self.assertEqual(searcher.provider_requests, 1)

    def test_a_rejected_brave_key_stops_the_searcher(self) -> None:
        fake = FakeBrave([401])
        with mock.patch.object(community_sources, "_urllib_json_transport", fake):
            searcher = run_recall.Searcher(self.cache, backend="brave")
            with self.assertRaises(run_recall.SearchAborted) as caught:
                searcher.search("Aberrations", [])
            with self.assertRaises(run_recall.SearchAborted):
                searcher.search("Another query", [])
        self.assertIn("401", str(caught.exception))
        self.assertEqual(len(fake.requests), 1, "no request after the provider rejected the key")

    def test_a_rejected_tinyfish_key_stops_the_searcher(self) -> None:
        calls = []

        def refuse(request: Any, timeout: float = 0) -> Any:
            calls.append(request.full_url)
            raise HTTPError(request.full_url, 401, "Unauthorized", {}, io.BytesIO(b"{}"))

        with mock.patch.dict(os.environ, {"TINYFISH_API_KEY": "tinyfish-test"}), \
                mock.patch.object(community_sources.shutil, "which", return_value=None), \
                mock.patch.object(community_sources, "urlopen", refuse):
            searcher = run_recall.Searcher(self.cache)
            with self.assertRaises(run_recall.SearchAborted):
                searcher.search("Aberrations", [])
            with self.assertRaises(run_recall.SearchAborted):
                searcher.fetch("https://hearthstone.blizzard.com/en-us/news/1")
        self.assertEqual(len(calls), 1)

    def test_brave_backend_opens_pages_directly_and_keeps_failures(self) -> None:
        body = ("<html><head><title>Patch notes</title></head><body><p>" + "Aberrations change. " * 30
                + '</p><a href="/en-us/news/2">next</a></body></html>').encode()
        pages = {"https://hearthstone.blizzard.com/en-us/news/1": (200, body), "https://blocked.example/x": (403, b"")}
        calls: list[str] = []

        def transport(request: Any, timeout: float) -> tuple[int, str, dict[str, str], bytes]:
            calls.append(request.full_url)
            status, data = pages[request.full_url]
            return status, request.full_url, {"Content-Type": "text/html; charset=utf-8"}, data

        with mock.patch.object(fetch_source, "_urllib_transport", transport):
            searcher = run_recall.Searcher(self.cache, backend="brave")
            page = searcher.fetch("https://hearthstone.blizzard.com/en-us/news/1")
            self.assertIsNone(searcher.fetch("https://blocked.example/x"))
            self.assertIsNone(searcher.fetch("https://blocked.example/x"))
        self.assertEqual(page["title"], "Patch notes")
        self.assertIn("Aberrations change.", page["content"])
        self.assertEqual(page["links"], ["https://hearthstone.blizzard.com/en-us/news/2"])
        self.assertEqual(calls.count("https://blocked.example/x"), 1, "a refused page is cached, not re-requested")
        self.assertEqual(searcher.provider_requests, 0, "page opens are not paid search requests")


class RecordedRunTest(unittest.TestCase):
    CASE = {
        "case_id": "RECALL-901", "title": "Aberrations", "as_of": "2026-10-05",
        "search_setup": {"topic": {"en": "Aberrations", "ru": "Аберрации", "zh": "畸变体"},
                         "version_markers": ["36.6.3"], "entities": [], "depth": "deep"},
        "gold_sources": [
            {"match": "url", "url": REDDIT_URL, "source_class": "reddit", "why": "r"},
        ],
    }

    def run_search(self, fake: FakeBrave, temp: str, planner: str = "waves") -> tuple[int, str]:
        args = run_recall.parse_args(["--directory", temp, "search", "--planner", planner, "--record", "--label", "probe",
                                      "--search-backend", "brave", "--budget", "20", "--out", str(Path(temp) / "out")])
        page = b"<html><head><title>t</title></head><body><p>" + b"text " * 100 + b"</p></body></html>"

        def direct(request: Any, timeout: float) -> tuple[int, str, dict[str, str], bytes]:
            return 200, request.full_url, {"Content-Type": "text/html"}, page

        errors = io.StringIO()
        with mock.patch.dict(os.environ, environment(temp)), \
                mock.patch.object(community_sources, "_urllib_json_transport", fake), \
                mock.patch.object(fetch_source, "_urllib_transport", direct), \
                mock.patch.object(community_sources.time, "sleep", lambda _: None), \
                redirect_stdout(io.StringIO()), redirect_stderr(errors):
            code = run_recall.live_search(args, [self.CASE])
        return code, errors.getvalue()

    def test_a_clean_run_is_recorded_with_its_backend_and_request_count(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            fake = FakeBrave()
            code, _ = self.run_search(fake, temp)
            entries = [json.loads(line) for line in (Path(temp) / run_recall.HISTORY_FILE).read_text("utf-8").splitlines()]
        self.assertEqual(code, 0)
        self.assertEqual(len(entries), 1)
        self.assertEqual((entries[0]["provider"], entries[0]["search_backend"]), ("brave", "brave"))
        self.assertEqual(entries[0]["provider_requests"], len(fake.requests))
        self.assertEqual(entries[0]["failed_searches"], 0)

    def test_a_rejected_key_stops_the_run_and_records_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            fake = FakeBrave([401] * 50)
            code, errors = self.run_search(fake, temp)
            self.assertFalse((Path(temp) / run_recall.HISTORY_FILE).exists())
        self.assertNotEqual(code, 0)
        self.assertIn("HTTP 401", errors)
        self.assertLessEqual(len(fake.requests), 10, "each lane stops at its first rejected request")

    def test_both_planners_are_recorded_only_when_neither_was_stopped(self) -> None:
        # The baseline searches en/ru only; the waves planner's Chinese queries meet a rejected key.
        class ChineseRejected(FakeBrave):
            def __call__(self, request: Any, timeout: float) -> tuple[int, dict[str, str], bytes]:
                query = parse_qs(urlsplit(request.full_url).query).get("q", [""])[0]
                if any("一" <= char <= "鿿" for char in query):
                    self.requests.append(request)
                    return response(401)
                return super().__call__(request, timeout)

        with tempfile.TemporaryDirectory() as temp:
            fake = ChineseRejected()
            code, errors = self.run_search(fake, temp, planner="both")
            self.assertFalse((Path(temp) / run_recall.HISTORY_FILE).exists(),
                             "the finished baseline was written although the waves planner was stopped")
        self.assertEqual(code, 3)
        self.assertIn("HTTP 401", errors)

    def test_a_run_with_a_failed_search_is_not_recorded(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            fake = FakeBrave(fail_queries=("Аберрации",))
            code, errors = self.run_search(fake, temp)
            self.assertFalse((Path(temp) / run_recall.HISTORY_FILE).exists())
        self.assertEqual(code, 0)
        self.assertIn("history not recorded", errors)
        self.assertIn("failed", errors)


if __name__ == "__main__":
    unittest.main()
