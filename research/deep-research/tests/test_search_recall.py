#!/usr/bin/env python3
"""Search waves, saturation, coverage map, recall harness and localized names."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
WAVES = SCRIPTS / "search_waves.py"
INIT = SCRIPTS / "init_research_run.py"
sys.path.insert(0, str(SCRIPTS))

import community_sources  # noqa: E402
import fetch_source  # noqa: E402
import hearthstone_names  # noqa: E402
import plan_queries  # noqa: E402
import platform_coverage  # noqa: E402
import run_recall  # noqa: E402
import search_waves  # noqa: E402
import validate_recall  # noqa: E402
from source_classes import query_lane, source_class  # noqa: E402

LOCALIZATION = {
    "topics": {"__all__": {"en": "Battlegrounds Aberrations", "ru": "Поля сражений Аберрации", "zh": "酒馆战棋 畸变体"}},
    "entities": [{"entity_id": "hero", "names": {"en": "Drest'agath", "ru": "Дрестагат", "zh": "德雷阿佳丝"}},
                 {"entity_id": "card", "names": {"en": "Windpeak Wyrm"}}],
}


def run(script: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(script), *args], check=False, capture_output=True, text=True)


def write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    path.write_text("".join(json.dumps(item, ensure_ascii=False) + "\n" for item in records), encoding="utf-8")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def context(languages: list[str] | None = None) -> search_waves.WaveContext:
    return search_waves.WaveContext(branches=[(None, "Aberrations")], languages=languages or ["en", "ru", "zh"],
                                    localization=json.loads(json.dumps(LOCALIZATION)), markers=["36.6.3"],
                                    year="2026", coverage_enabled=False)


def executed(record: dict[str, Any], sources: list[str], status: str = "completed") -> dict[str, Any]:
    return {**record, "executed_at": "2026-10-01T10:00:00Z", "status": status, "result_source_ids": sources}


def inspected(source_id: str, url: str, **extra: Any) -> dict[str, Any]:
    return {"source_id": source_id, "final_url": url, "access_integrity": "full", "lineage_id": f"LIN-{source_id}", **extra}


class SourceClassTest(unittest.TestCase):
    def test_lanes_follow_registry_platforms_and_overrides(self) -> None:
        expected = {
            "https://hearthstone.blizzard.com/en-us/news/24301454": "official",
            "https://hs.blizzard.cn/news/24301454/": "chinese",
            "https://www.bilibili.com/video/BV1": "chinese",
            "https://www.vicioussyndicate.com/vs-data-reaper-report-359/": "statistics",
            "https://www.vicioussyndicate.com/vs-data-reaper-podcast-episode-213/": "podcast",
            "https://coinconcede.com/568": "podcast",
            "https://x.com/PlayHearthstone/status/1": "x",
            "https://old.reddit.com/r/hearthstone/": "reddit",
            "https://youtu.be/abc": "youtube",
            "https://liquipedia.net/hearthstone/x": "web",
        }
        for url, lane in expected.items():
            self.assertEqual(source_class(url), lane, url)
        self.assertEqual(query_lane({"family": "primary", "language": "en"}), "official")
        self.assertEqual(query_lane({"family": "general", "language": "zh"}), "chinese")
        self.assertEqual(query_lane({"family": "general", "executor": "podcast"}), "podcast")


class SearchWavesTest(unittest.TestCase):
    def test_seed_wave_covers_every_lane_and_language_with_localized_names(self) -> None:
        records = search_waves.plan_wave(context(), 1, root=None, queries=[], sources=[], claims=[], planned=[], candidates=[])
        lanes = {record["executor"] for record in records}
        self.assertTrue({"official", "statistics", "reddit", "x", "youtube", "chinese", "podcast", "web"} <= lanes)
        self.assertEqual({record["language"] for record in records}, {"en", "ru", "zh"})
        queries = " ".join(record["query"] for record in records)
        self.assertIn("德雷阿佳丝", queries)
        self.assertIn("Дрестагат", queries)
        self.assertNotIn("Windpeak Wyrm 酒馆战棋", queries, "an entity without a zh name is skipped, not translated")
        nga = next(record for record in records if record["query"].startswith("site:nga.cn"))
        self.assertEqual(nga["include_domains"], ["nga.cn"])
        self.assertNotIn("site:", nga["executor_query"])
        # Round-robin: the first eight records already span several lanes.
        self.assertEqual(len({record["executor"] for record in records[2:10]}), 8)

    def test_later_wave_follows_links_refutes_claims_and_fills_gap_lanes(self) -> None:
        ctx = context(["en", "zh"])
        seed = search_waves.plan_wave(ctx, 1, root=None, queries=[], sources=[], claims=[], planned=[], candidates=[])
        official = next(record for record in seed if record["executor"] == "official")
        reddit = next(record for record in seed if record["executor"] == "reddit")
        queries = [executed(official, ["SRC-0001"]), executed(reddit, [], status="no_results")]
        sources = [inspected("SRC-0001", "https://hearthstone.blizzard.com/en-us/news/24302091", outbound_links=[
            "https://us.forums.blizzard.com/en/hearthstone/t/aberrations/1",
            "https://hearthstone.blizzard.com/en-us/news/24303864",
            "https://unrelated.example/page",
            "https://hearthstone.blizzard.com/static/logo.png",
        ])]
        claims = [{"claim_id": "CLM-0001", "importance": "critical", "status": "supported", "challenging_evidence_ids": [],
                   "claim": "Deities need four deaths", "search_phrases": {"en": "Deity four deaths", "zh": "神祇 四次死亡"}},
                  {"claim_id": "CLM-0002", "importance": "material", "status": "supported",
                   "challenge_search": {"query_ids": ["QRY-0001"], "result": "none_found"}}]
        records = search_waves.plan_wave(ctx, 2, root=None, queries=queries, sources=sources, claims=claims,
                                         planned=seed, candidates=[])
        follows = [record for record in records if record.get("query_kind") == "follow_link"]
        self.assertEqual({record["follow_url"] for record in follows}, {
            "https://us.forums.blizzard.com/en/hearthstone/t/aberrations/1",
            "https://hearthstone.blizzard.com/en-us/news/24303864",
        })
        self.assertTrue(all(record["origin_source_ids"] == ["SRC-0001"] and record["wave"] == 2 for record in follows))
        refutations = [record for record in records if record["pass"] == "contradiction"]
        self.assertTrue(refutations)
        self.assertTrue(all(record["challenge_claim_ids"] == ["CLM-0001"] for record in refutations))
        targeted = [record for record in refutations if "Deity four deaths" in record["query"] or "神祇" in record["query"]]
        self.assertTrue({"web", "reddit", "chinese"} <= {record["executor"] for record in targeted})
        gaps = {record["executor"] for record in records if record.get("queue_reason")}
        self.assertIn("reddit", gaps, "a searched lane with no inspected source gets gap queries")
        self.assertNotIn("official", gaps)

    def test_later_wave_reads_unopened_results_before_new_queries(self) -> None:
        ctx = context(["en"])
        seed = search_waves.plan_wave(ctx, 1, root=None, queries=[], sources=[], claims=[], planned=[], candidates=[])
        reddit = [record for record in seed if record["executor"] == "reddit"][:2]
        x_lane = next(record for record in seed if record["executor"] == "x")
        queries = [executed(record, []) for record in [*reddit, x_lane]]
        thread = "https://www.reddit.com/r/BobsTavern/comments/{}/t/"
        candidates = [
            {"candidate_id": "CAN-1", "query_id": reddit[0]["query_id"], "url": thread.format("a"), "rank": 1, "decision": "opened"},
            {"candidate_id": "CAN-2", "query_id": reddit[0]["query_id"], "url": thread.format("b"), "rank": 2, "decision": "deferred"},
            {"candidate_id": "CAN-3", "query_id": reddit[1]["query_id"], "url": thread.format("c"), "rank": 1, "decision": "deferred"},
            {"candidate_id": "CAN-4", "query_id": reddit[1]["query_id"], "url": thread.format("b"), "rank": 4, "decision": "deferred"},
            {"candidate_id": "CAN-5", "query_id": reddit[0]["query_id"], "url": thread.format("d"), "rank": 3, "decision": "deferred"},
            {"candidate_id": "CAN-6", "query_id": reddit[0]["query_id"], "url": thread.format("e"), "rank": 5, "decision": "deferred"},
            {"candidate_id": "CAN-7", "query_id": reddit[0]["query_id"], "url": thread.format("f"), "rank": 6, "decision": "rejected"},
            {"candidate_id": "CAN-8", "query_id": x_lane["query_id"], "url": "https://x.com/PlayHearthstone/status/1", "rank": 1,
             "decision": "deferred"},
        ]
        sources = [inspected("SRC-0001", thread.format("a"))]
        records = search_waves.plan_wave(ctx, 2, root=None, queries=queries, sources=sources, claims=[],
                                         planned=seed, candidates=candidates)
        reads = [record for record in records if record.get("query_kind") == "read_candidate"]
        self.assertEqual([record["follow_url"] for record in reads], [thread.format(key) for key in ("b", "c", "d")])
        self.assertEqual(records[:3], reads, "reads lead the wave so a budget cut drops new queries first")
        self.assertEqual(reads[0]["read_candidate_ids"], ["CAN-2", "CAN-4"])
        self.assertTrue(all(record["executor"] == "reddit" and record["pass"] == "collection" for record in reads))
        self.assertEqual(reads[0]["executor_query"], thread.format("b"))
        self.assertEqual(search_waves.plan_wave(ctx, 2, root=None, queries=queries, sources=sources, claims=[], planned=seed,
                                                candidates=candidates, max_reads=0)[0].get("query_kind"), None)

    def test_the_planner_skips_a_host_that_refused_two_opens(self) -> None:
        ctx = context(["en"])
        seed = search_waves.plan_wave(ctx, 1, root=None, queries=[], sources=[], claims=[], planned=[], candidates=[])
        reddit = next(record for record in seed if record["executor"] == "reddit")
        official = next(record for record in seed if record["executor"] == "official")
        thread = "https://www.reddit.com/r/hearthstone/comments/{}/t/"
        refused = [
            executed({"query_id": f"QRY-09{n}", "query": thread.format(n), "follow_url": thread.format(n), "family": "reddit",
                      "query_kind": "read_candidate", "wave": 1, "executor": "reddit"}, [], status="failed")
            for n in ("x", "y")
        ]
        queries = [executed(reddit, []), executed(official, ["SRC-0001"]), *refused]
        sources = [inspected("SRC-0001", "https://hearthstone.blizzard.com/en-us/news/24302091", outbound_links=[
            "https://www.reddit.com/r/hearthstone/comments/linked/t/", "https://hearthstone.blizzard.com/en-us/news/24303864"])]
        candidates = [
            {"candidate_id": "CAN-1", "query_id": reddit["query_id"], "url": thread.format("a"), "rank": 1, "decision": "deferred"},
            {"candidate_id": "CAN-2", "query_id": official["query_id"], "url": "https://hearthstone.blizzard.com/en-us/news/24300001",
             "rank": 2, "decision": "deferred"},
        ]
        opens = search_waves.recorded_host_opens(queries, sources)
        self.assertEqual(opens["www.reddit.com"], [0, 2])
        self.assertTrue(search_waves.host_refused(opens, thread.format("a")))
        records = search_waves.plan_wave(ctx, 2, root=None, queries=queries, sources=sources, claims=[], planned=seed,
                                         candidates=candidates)
        pages = [str(record.get("follow_url")) for record in records if record.get("follow_url")]
        self.assertIn("https://hearthstone.blizzard.com/en-us/news/24300001", pages)
        self.assertIn("https://hearthstone.blizzard.com/en-us/news/24303864", pages)
        self.assertFalse([page for page in pages if "reddit.com" in page], "reads and links on a refused host are planned")
        # One page the host served lifts the skip; a caller tracking opens live passes its own counts.
        served = search_waves.plan_wave(ctx, 2, root=None, queries=queries, sources=sources, claims=[], planned=seed,
                                        candidates=candidates, host_opens={"www.reddit.com": [1, 2]})
        self.assertIn(thread.format("a"), [record.get("follow_url") for record in served])
        # The benchmark uses this heuristic, not a copy of its own.
        self.assertIs(run_recall.host_refused, search_waves.host_refused)

    def test_saturation_needs_consecutive_dry_waves_at_the_configured_threshold(self) -> None:
        state = search_waves.new_state(2, 1, 6, ["en"])
        sources = [inspected("SRC-0001", "https://hearthstone.blizzard.com/en-us/news/1")]
        waves = []
        for wave, found in ((1, ["SRC-0001"]), (2, ["SRC-0001"]), (3, [])):
            record = {"query_id": f"QRY-{wave:04d}", "family": "primary", "wave": wave, "query": f"q{wave}"}
            state["waves_planned"][str(wave)] = [record["query_id"]]
            waves.append(executed(record, found))
            search_waves.close_wave(state, wave, queries=waves, sources=sources, claims=[], evidence=[])
        self.assertEqual([item["new_source_ids"] for item in state["waves"]], [["SRC-0001"], [], []])
        self.assertEqual([item["dry"] for item in state["waves"]], [False, True, True])
        self.assertTrue(state["saturation"]["saturated"])
        self.assertEqual(search_waves.validate_state(state), [])
        state["waves"][1]["dry"] = False
        self.assertIn("dry flag disagrees", " ".join(search_waves.validate_state(state)))

    def test_pending_queries_and_new_claims_keep_a_wave_wet(self) -> None:
        state = search_waves.new_state(1, 1, 6, ["en"])
        state["waves_planned"]["1"] = ["QRY-0001", "QRY-0002"]
        queries = [executed({"query_id": "QRY-0001", "family": "primary", "wave": 1, "query": "q"}, [])]
        record = search_waves.close_wave(state, 1, queries=queries, sources=[], claims=[], evidence=[])
        self.assertEqual(record["pending_query_ids"], ["QRY-0002"])
        self.assertFalse(record["dry"])
        state = search_waves.new_state(1, 1, 6, ["en"])
        state["waves_planned"]["1"] = ["QRY-0001"]
        sources = [{"source_id": "SRC-0001", "final_url": "https://a.example/x", "access_integrity": "snippet", "lineage_id": "L"}]
        queries = [executed({"query_id": "QRY-0001", "family": "general", "wave": 1, "query": "q"}, ["SRC-0001"])]
        claims = [{"claim_id": "CLM-0001", "supporting_evidence_ids": ["EVD-0001"]}]
        evidence = [{"evidence_id": "EVD-0001", "source_id": "SRC-0001"}]
        record = search_waves.close_wave(state, 1, queries=queries, sources=sources, claims=claims, evidence=evidence)
        self.assertEqual(record["new_source_ids"], [], "a snippet is not an inspected source")
        self.assertEqual(record["new_claim_ids"], ["CLM-0001"])
        self.assertFalse(record["dry"])

    def test_cli_records_threshold_plans_closes_and_stops(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            bundle = Path(temp) / "run"
            result = run(INIT, str(bundle), "--question", "Aberrations", "--domain", "hearthstone")
            self.assertEqual(result.returncode, 0, result.stderr)
            (bundle / "plan.json").write_text(json.dumps({"query_localization": LOCALIZATION}), encoding="utf-8")
            planned = run(WAVES, "plan", str(bundle), "--threshold", "1", "--min-new", "1", "--apply")
            self.assertEqual(planned.returncode, 0, planned.stderr)
            state = json.loads((bundle / "search-waves.json").read_text(encoding="utf-8"))
            self.assertEqual(state["config"]["threshold_waves"], 1)
            again = run(WAVES, "plan", str(bundle), "--apply")
            self.assertEqual(again.returncode, 2)
            self.assertIn("already planned", again.stderr)
            tasks = run(WAVES, "tasks", str(bundle), "--wave", "1", "--executor", "chinese")
            chinese = [json.loads(line) for line in tasks.stdout.splitlines()]
            self.assertTrue(chinese and all(record["language"] == "zh" for record in chinese))
            write_jsonl(bundle / "queries.jsonl", [executed(record, []) for record in read_jsonl(bundle / "query-plan.jsonl")])
            closed = run(WAVES, "close", str(bundle), "--wave", "1")
            self.assertEqual(closed.returncode, 0, closed.stderr)
            self.assertIn("next: stop", closed.stdout)
            self.assertIn("search stopped", run(WAVES, "plan", str(bundle), "--apply").stderr)
            validation = run(SCRIPTS / "validate_research_run.py", str(bundle))
            self.assertNotIn("search-waves.json", validation.stdout)

    def test_entity_names_are_filled_from_dbf_without_overwriting(self) -> None:
        localization = {"entities": [{"entity_id": "wyrm", "dbf": 117714, "names": {"en": "Windpeak Wyrm"}}]}
        changed = search_waves.fill_entity_names(localization, ["en", "ru", "zh"], lambda dbf: {
            "names": {"en": "Other", "ru": "Ветровой змей", "zh": "乘风浮龙"},
            "name_sources": {"en": "e", "ru": "koloda", "zh": "hsjson"},
        })
        self.assertEqual(changed, ["wyrm:ru", "wyrm:zh"])
        self.assertEqual(localization["entities"][0]["names"]["en"], "Windpeak Wyrm")
        self.assertEqual(localization["entities"][0]["name_sources"], {"ru": "koloda", "zh": "hsjson"})


DECK_LOCALIZATION = {
    "topics": {"__all__": {"en": "Dragon Warrior deck guide", "ru": "гайд Воин на драконах", "zh": "炉石传说 龙战 卡组 攻略"}},
    "entities": [{"entity_id": "archetype", "names": {"en": "Dragon Warrior", "ru": "Воин на драконах"}}],
    "opponents": [{"entity_id": "opponent", "names": {"en": "Control Priest", "ru": "Контроль Жрец"}}],
}
CYRILLIC = __import__("re").compile(r"[А-Яа-яЁё]")


class PlayerTemplatesTest(unittest.TestCase):
    def plan(self, genre: str | None, depth: str = "deep") -> list[dict[str, Any]]:
        return plan_queries.build_plan(
            branches=[(None, "Dragon Warrior deck guide")], families=plan_queries.default_families(depth, genre),
            languages=["en", "ru"], entities=[], markers=["36.6.3"], year="2026", existing_queries=[], existing_ids=set(),
            coverage_enabled=False, localization=json.loads(json.dumps(DECK_LOCALIZATION)),
        )

    def test_deck_guide_plan_asks_player_questions_and_keeps_reddit_english(self) -> None:
        records = self.plan("deck_guide")
        queries = {record["query"]: record for record in records}
        for query, family in (("Dragon Warrior mulligan", "mulligan"), ("Dragon Warrior vs Control Priest", "matchup"),
                              ("Dragon Warrior deck code", "decklist"), ("Dragon Warrior list", "decklist"),
                              ("Воин на драконах муллиган", "mulligan"), ("Воин на драконах против Контроль Жрец", "matchup"),
                              ("Воин на драконах гайд колода", "archetype")):
            self.assertEqual(queries.get(query, {}).get("family"), family, query)
        reddit = [record["query"] for record in records if "site:reddit.com" in record["query"]]
        self.assertTrue(reddit)
        self.assertFalse([query for query in reddit if CYRILLIC.search(query)], "Russian query sent to an English venue")
        text = " ".join(queries)
        self.assertNotIn("developer interview", text)
        self.assertNotIn("methodology sample size", text)
        self.assertEqual(query_lane(queries["Dragon Warrior mulligan"]), "statistics")
        self.assertEqual(query_lane(queries["Воин на драконах муллиган"]), "ru_community")

    def test_background_family_stays_for_other_genres_and_off_for_meta_reports(self) -> None:
        self.assertIn("developer interview", " ".join(record["query"] for record in self.plan(None)))
        self.assertIn("developer interview", " ".join(record["query"] for record in self.plan("patch")))
        meta = self.plan("meta_report")
        self.assertNotIn("methodology sample size", " ".join(record["query"] for record in meta))
        self.assertTrue(any(record["family"] == "decklist" for record in meta))
        self.assertFalse(any(record["family"] == "mulligan" for record in meta))

    def test_wave_seed_follows_the_genre_and_reddit_lane_stays_english(self) -> None:
        ctx = search_waves.WaveContext(branches=[(None, "Dragon Warrior deck guide")], languages=["en", "ru", "zh"],
                                       localization=json.loads(json.dumps(DECK_LOCALIZATION)), markers=["36.6.3"],
                                       year="2026", coverage_enabled=False, genre="deck_guide")
        seed = search_waves.plan_wave(ctx, 1, root=None, queries=[], sources=[], claims=[], planned=[], candidates=[])
        families = {record["family"] for record in seed}
        self.assertTrue({"mulligan", "matchup", "decklist", "archetype"} <= families)
        self.assertNotIn("background", families)
        queries = [executed(record, [], status="no_results") for record in seed]
        later = search_waves.plan_wave(ctx, 2, root=None, queries=queries, sources=[], claims=[], planned=seed, candidates=[])
        for record in seed + later:
            if record["executor"] == "reddit":
                self.assertNotEqual(record["language"], "ru", record["query"])

    def test_a_query_names_at_most_one_venue(self) -> None:
        self.assertEqual(plan_queries.site_operators("site:reddit.com Dragon Warrior"), ["reddit.com"])
        with self.assertRaisesRegex(ValueError, "one site: operator"):
            plan_queries.check_query("site:us.forums.blizzard.com 36.2.1 Dark Gift site:hearthstone.blizzard.com 36.2.2")
        localization = {"topics": {"__all__": {"en": "site:x.com Dark Gift"}}, "entities": []}
        with self.assertRaisesRegex(ValueError, "one site: operator"):
            plan_queries.build_plan(branches=[(None, "Dark Gift")], families=["reddit"], languages=["en"], entities=[],
                                    markers=[], year="2026", existing_queries=[], existing_ids=set(),
                                    coverage_enabled=False, localization=localization)
        with self.assertRaisesRegex(ValueError, "one site: operator"):
            search_waves.annotate({"query_id": "QRY-1", "query": "site:nga.cn a site:bilibili.com b", "family": "localized",
                                   "language": "zh"}, 1)


class RussianCommunityTest(unittest.TestCase):
    def test_russian_venues_are_their_own_lane(self) -> None:
        for url in ("https://t.me/massamunGroup/1403", "https://t.me/s/shKOTnik",
                    "https://eu.forums.blizzard.com/ru/hearthstone/t/slug/41460",
                    "https://www.cybersport.ru/hearthstone", "https://cyber.sports.ru/games/hearthstone/"):
            self.assertEqual(source_class(url), "ru_community", url)
        self.assertEqual(source_class("https://eu.forums.blizzard.com/en/hearthstone/t/slug/1"), "official")
        self.assertEqual(source_class("https://www.youtube.com/watch?v=abc"), "youtube")
        self.assertEqual(query_lane({"family": "mulligan", "language": "ru"}), "ru_community")
        self.assertEqual(query_lane({"family": "mulligan", "language": "en"}), "statistics")

    def test_registry_lists_verified_russian_venues_outside_the_owner_set(self) -> None:
        registry = json.loads((ROOT / "references/domains/hearthstone-sources.json").read_text(encoding="utf-8"))
        russian = [entry for section in ("hosts", "creators") for entry in registry[section] if entry.get("language") == "ru"]
        self.assertTrue(8 <= len(russian) <= 15, len(russian))
        for entry in russian:
            self.assertEqual(entry.get("verified_at"), "2026-11-30", entry["id"])
            self.assertTrue(entry.get("activity"), entry["id"])
            self.assertIn("ru_community", entry["use_for"], entry["id"])
            self.assertFalse(entry.get("owner_required"), entry["id"])
            urls = entry.get("entry_urls") or entry.get("observed_urls")
            self.assertTrue(urls and all(url.startswith("https://") for url in urls), entry["id"])
        self.assertEqual(sum(bool(entry.get("owner_required")) for section in ("hosts", "creators", "communities", "chinese")
                             for entry in registry[section]), 39)

    def test_russian_lane_seeds_russian_queries_on_russian_venues(self) -> None:
        seed = search_waves.plan_wave(context(), 1, root=None, queries=[], sources=[], claims=[], planned=[], candidates=[])
        lane = [record for record in seed if record["executor"] == "ru_community"]
        self.assertTrue(lane)
        self.assertEqual({record["language"] for record in lane}, {"ru"})
        domains = {domain for record in lane for domain in record["include_domains"]}
        self.assertTrue({"t.me", "eu.forums.blizzard.com/ru/hearthstone"} <= domains)
        self.assertIn("ru_community", search_waves.READ_LANES)
        # The lane's first query goes to the Russian Hearthstone forum: a Telegram site search
        # spans every channel and in the r3 run surfaced mostly Manacost's own channel.
        self.assertEqual(lane[0]["include_domains"], ["eu.forums.blizzard.com/ru/hearthstone"])

    def test_a_site_scope_with_a_path_keeps_only_pages_under_it(self) -> None:
        from search_support import in_site_scope, site_scope

        scope = "eu.forums.blizzard.com/ru/hearthstone"
        self.assertEqual(site_scope(scope), ("eu.forums.blizzard.com", "/ru/hearthstone"))
        self.assertEqual(site_scope("www.Reddit.com"), ("reddit.com", ""))
        self.assertTrue(in_site_scope("https://eu.forums.blizzard.com/ru/hearthstone/t/slug/41460", scope))
        self.assertTrue(in_site_scope("https://eu.forums.blizzard.com/ru/hearthstone", scope))
        for outside in ("https://eu.forums.blizzard.com/en/hearthstone/t/slug/1", "https://eu.forums.blizzard.com/ru/wow/t/1",
                        "https://eu.forums.blizzard.com/ru/hearthstonex/t/1",
                        "https://eu.forums.blizzard.com.attacker.example/ru/hearthstone/t/1"):
            self.assertFalse(in_site_scope(outside, scope), outside)
        self.assertTrue(in_site_scope("https://old.reddit.com/r/hearthstone", "reddit.com"))
        for bad in ("example.com -site:x", "", "exa mple.com", "https://example.com/x"):
            with self.assertRaises(ValueError, msg=bad):
                site_scope(bad)

    def test_registry_forum_route_passes_the_reader_router(self) -> None:
        import re

        import reader_research

        registry = json.loads((ROOT / "references/domains/hearthstone-sources.json").read_text(encoding="utf-8"))
        forum = next(entry for entry in registry["hosts"] if entry["id"] == "ru-blizzard-forum")
        scope = re.search(r"site:(\S+?)\.?(?:\s|$)", forum["access"]).group(1)
        routed = reader_research.route({"query": f"site:{scope} мета Стандарта", "target_platform": "web"})
        self.assertEqual((routed["platform"], routed["site"]), ("web", "eu.forums.blizzard.com/ru/hearthstone"))

    def test_telegram_links_open_through_the_public_preview(self) -> None:
        from unittest.mock import patch

        from search_support import telegram_preview_url

        self.assertEqual(telegram_preview_url("https://t.me/manacost_ru/7944"), "https://t.me/s/manacost_ru/7944")
        self.assertEqual(telegram_preview_url("https://telegram.me/hs_top_meta"), "https://t.me/s/hs_top_meta")
        for unchanged in ("https://t.me/s/manacost_ru?before=7934", "https://t.me/joinchat/abc", "https://t.me/+abcdef",
                          "https://t.me/share/url?url=x", "https://example.org/manacost_ru/1"):
            self.assertEqual(telegram_preview_url(unchanged), unchanged)
        page = {"source_url": "https://t.me/s/manacost_ru/7944", "content": "post " * 80}
        with tempfile.TemporaryDirectory() as temp, \
                patch.object(run_recall, "direct_page", return_value=page) as direct:
            opened = run_recall.Searcher(Path(temp), backend="brave").fetch("https://t.me/manacost_ru/7944")
        direct.assert_called_once_with("https://t.me/s/manacost_ru/7944")
        self.assertEqual(opened["route"], "telegram-preview")

    def test_a_telegram_preview_page_belongs_to_its_channel(self) -> None:
        from search_support import page_identity

        gold = {"match": "host_prefix", "host": "t.me", "path_prefix": "/manacost_ru", "source_class": "ru_community"}
        self.assertTrue(validate_recall.gold_matches(gold, "https://t.me/s/manacost_ru?before=7934"))
        self.assertTrue(validate_recall.gold_matches(gold, "https://t.me/s/manacost_ru/7944"))
        self.assertTrue(validate_recall.gold_matches(gold, "https://t.me/manacost_ru/7944"))
        self.assertFalse(validate_recall.gold_matches(gold, "https://t.me/s/noobclubru?before=1"))
        self.assertEqual(page_identity("https://t.me/s/manacost_ru/7944"), page_identity("https://t.me/manacost_ru/7944"))
        self.assertNotEqual(page_identity("https://t.me/s/manacost_ru?before=1"), page_identity("https://t.me/s/manacost_ru?before=2"))

    def test_russian_case_opens_a_russian_community_page(self) -> None:
        class RussianIndex(DeepIndexSearcher):
            INDEX = {**DeepIndexSearcher.INDEX, "t.me": "https://t.me/massamunGroup/140{}",
                     "eu.forums.blizzard.com": "https://eu.forums.blizzard.com/ru/hearthstone/t/meta/4146{}"}

        case = json.loads(json.dumps(LiveRecallTest.CASE))
        case["gold_sources"] = [
            {"match": "host_prefix", "host": "t.me", "path_prefix": "/massamunGroup", "source_class": "ru_community", "why": "RU decks"},
            {"match": "host_prefix", "host": "eu.forums.blizzard.com", "path_prefix": "/ru/hearthstone/t/",
             "source_class": "ru_community", "why": "RU forum"},
            {"match": "url", "url": "https://hearthstone.blizzard.com/en-us/news/24303864", "source_class": "official", "why": "o"},
        ]
        with tempfile.TemporaryDirectory() as temp:
            live = run_recall.LiveRun(case, "waves", Path(temp), RussianIndex(), budget=36, threshold=2, min_new=1,
                                      max_waves=4, max_opens=3, names=None)
            live.run_waves()
            live.write()
            report = validate_recall.score_bundle(case, Path(temp))
        self.assertGreaterEqual(report["by_class"]["ru_community"]["found"], 1)


class CoverageMapTest(unittest.TestCase):
    def test_map_statuses_reasons_and_staleness(self) -> None:
        queries = [
            executed({"query_id": "QRY-0001", "family": "primary", "query": "a"}, ["SRC-0001"]),
            executed({"query_id": "QRY-0002", "family": "reddit", "query": "b"}, [], status="no_results"),
            {**executed({"query_id": "QRY-0003", "family": "general", "language": "zh", "query": "c"}, [], status="blocked"),
             "failure_reason": "nga.cn requires login"},
        ]
        sources = [inspected("SRC-0001", "https://hearthstone.blizzard.com/en-us/news/1")]
        document = platform_coverage.build_map(queries, sources)
        lanes = document["lanes"]
        self.assertEqual(lanes["official"]["status"], "found")
        self.assertEqual(lanes["reddit"]["status"], "searched_not_found")
        self.assertEqual(lanes["chinese"]["status"], "unavailable")
        self.assertEqual(lanes["chinese"]["reason"], "nga.cn requires login")
        self.assertEqual(lanes["podcast"]["status"], "not_searched")
        problems = platform_coverage.check_map(document, queries, sources)
        self.assertTrue(any("podcast is not_searched without a reason" in item for item in problems))
        reasoned = platform_coverage.build_map(queries, sources, document, {lane: "out of scope" for lane in ("statistics", "x", "youtube", "podcast", "ru_community", "web")})
        self.assertEqual(platform_coverage.check_map(reasoned, queries, sources), [])
        kept = platform_coverage.build_map(queries, sources, reasoned)
        self.assertEqual(kept["lanes"]["podcast"]["reason"], "out of scope", "an unchanged status keeps its reason")
        more = sources + [inspected("SRC-0002", "https://coinconcede.com/568")]
        self.assertTrue(any("lane podcast disagrees" in item for item in platform_coverage.check_map(reasoned, queries, more)))
        self.assertEqual(platform_coverage.build_map(queries, more, reasoned)["lanes"]["podcast"]["reason"], None)


class RecallScoringTest(unittest.TestCase):
    CASE = {
        "case_id": "RECALL-900", "oracle_version": "1.1", "case_type": "patch", "title": "t", "domain": "hearthstone",
        "mode": "constructed", "as_of": "2026-10-25", "prompt": "p",
        "gold_sources": [
            {"match": "url", "url": "https://hearthstone.blizzard.com/en-us/news/24301454", "source_class": "official", "why": "notes",
             "verified_at": "2026-10-25", "verified_via": "direct"},
            {"match": "url", "url": "https://hs.blizzard.cn/news/24301454/", "source_class": "chinese", "why": "cn",
             "verified_at": "2026-10-25", "verified_via": "direct"},
            {"match": "host_prefix", "host": "www.reddit.com", "path_prefix": "/r/CompetitiveHS", "source_class": "reddit", "why": "r",
             "probe_url": "https://www.reddit.com/r/CompetitiveHS/", "verified_at": "2026-10-25", "verified_via": "direct"},
        ],
    }

    def test_oracle_1_1_requires_verification_and_valid_probe(self) -> None:
        self.assertEqual(validate_recall.validate_cases([self.CASE]), [])
        broken = json.loads(json.dumps(self.CASE))
        del broken["gold_sources"][0]["verified_via"]
        broken["gold_sources"][1]["source_class"] = "community"
        broken["gold_sources"][2]["probe_url"] = "https://www.reddit.com/r/hearthstone/"
        errors = " ".join(validate_recall.validate_cases([broken]))
        self.assertIn("verified_via", errors)
        self.assertIn("source_class must be one of", errors)
        self.assertIn("probe_url must be a page inside", errors)

    def test_article_mirrors_match_but_regions_stay_distinct(self) -> None:
        gold = self.CASE["gold_sources"]
        self.assertTrue(validate_recall.gold_matches(gold[0], "https://playhearthstone.com/en-us/blog/24301454/"))
        self.assertTrue(validate_recall.gold_matches(gold[0], "https://news.blizzard.com/en-us/article/24301454/37-0-patch-notes"))
        self.assertFalse(validate_recall.gold_matches(gold[0], "https://hs.blizzard.cn/news/24301454/index.html"))
        self.assertTrue(validate_recall.gold_matches(gold[1], "https://hs.blizzard.cn/news/24301454/index.html"))

    def test_breakdown_separates_opened_and_surfaced_gold(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            bundle = Path(temp)
            write_jsonl(bundle / "sources.jsonl", [inspected("SRC-0001", "https://playhearthstone.com/en-us/blog/24301454/")])
            write_jsonl(bundle / "queries.jsonl", [])
            write_jsonl(bundle / "candidates.jsonl", [{"candidate_id": "CAN-1", "query_id": "Q", "url": "https://www.reddit.com/r/CompetitiveHS/comments/x/"}])
            report = validate_recall.score_bundle(self.CASE, bundle)
        self.assertEqual((report["gold_found"], report["gold_discovered"]), (1, 2))
        self.assertEqual(report["by_class"]["official"]["recall"], 1.0)
        self.assertEqual(report["by_class"]["reddit"], {"gold": 1, "found": 0, "discovered": 1, "recall": 0.0, "discovery_recall": 1.0})
        self.assertEqual(report["by_class"]["chinese"]["discovery_recall"], 0.0)

    def test_every_opened_source_is_counted_per_lane_not_only_gold(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            bundle = Path(temp)
            write_jsonl(bundle / "sources.jsonl", [
                inspected("SRC-0001", "https://playhearthstone.com/en-us/blog/24301454/"),
                inspected("SRC-0002", "https://t.me/s/noobclubru?before=40466"),
                inspected("SRC-0003", "https://eu.forums.blizzard.com/ru/hearthstone/t/slug/41392"),
                inspected("SRC-0004", "https://api.kolodahearthstone.com/v1/constructed/decks", source_type="dataset"),
            ])
            write_jsonl(bundle / "queries.jsonl", [])
            write_jsonl(bundle / "candidates.jsonl", [])
            report = validate_recall.score_bundle(self.CASE, bundle)
            other = validate_recall.score_bundle(dict(self.CASE, case_id="RECALL-901"), bundle)
        self.assertEqual(report["opened_by_class"], {"official": 1, "ru_community": 2, "statistics": 1})
        report["opened_by_class"]["ru_community"] = 0
        summary = run_recall.summarize({"RECALL-900": report, "RECALL-901": other}, 2)
        self.assertEqual(summary["opened_by_class"], {"official": 2, "ru_community": 2, "statistics": 2})
        self.assertEqual(summary["cases_with_opened_by_class"], {"official": 2, "ru_community": 1, "statistics": 2})
        entry = run_recall.history_entry(label="x", mode="live-search", summary=summary)
        self.assertEqual(entry["opened_by_class"]["ru_community"], 2)
        self.assertEqual(entry["cases_with_opened_by_class"]["ru_community"], 1)
        self.assertEqual(entry["cases"]["RECALL-901"]["opened_by_class"]["ru_community"], 2)


class FakeSearcher:
    """Deterministic index: a lane's domains decide what a query can surface."""

    INDEX = {
        "hearthstone.blizzard.com": "https://hearthstone.blizzard.com/en-us/news/24303864",
        "reddit.com": "https://www.reddit.com/r/BobsTavern/comments/abc/plan/",
        "hs.blizzard.cn": "https://hs.blizzard.cn/news/24303864/",
    }

    def __init__(self) -> None:
        self.calls = {"search": 0, "fetch": 0, "cache_hits": 0}

    def search(self, query: str, include_domains: list[str]) -> list[dict[str, Any]]:
        self.calls["search"] += 1
        rows = [{"source_url": url} for domain, url in self.INDEX.items() if domain in include_domains]
        return rows or [{"source_url": f"https://web.example/{abs(hash(query)) % 1000}"}]

    def fetch(self, url: str) -> dict[str, Any] | None:
        self.calls["fetch"] += 1
        links = ["https://us.forums.blizzard.com/en/hearthstone/t/hotfix/9"] if "blizzard.com" in url else []
        return {"source_url": url, "title": "page", "content": "text", "links": links}


class LiveRecallTest(unittest.TestCase):
    CASE = {
        "case_id": "RECALL-901", "title": "Aberrations", "as_of": "2026-10-05",
        "search_setup": {"topic": LOCALIZATION["topics"]["__all__"], "version_markers": ["36.6.3"], "entities": [], "depth": "deep"},
        "gold_sources": [
            {"match": "url", "url": "https://hearthstone.blizzard.com/en-us/news/24303864", "source_class": "official", "why": "o"},
            {"match": "url", "url": "https://hs.blizzard.cn/news/24303864/", "source_class": "chinese", "why": "c"},
            {"match": "url", "url": "https://us.forums.blizzard.com/en/hearthstone/t/hotfix/9", "source_class": "official", "why": "f"},
        ],
    }

    def run_planner(self, planner: str, root: Path) -> tuple[run_recall.LiveRun, dict[str, Any]]:
        live = run_recall.LiveRun(self.CASE, planner, root, FakeSearcher(), budget=80, threshold=1, min_new=1,
                                  max_waves=3, max_opens=1, names=None)
        (live.run_baseline if planner == "baseline" else live.run_waves)()
        live.write()
        return live, validate_recall.score_bundle(self.CASE, root)

    def test_waves_reach_lanes_and_linked_pages_the_baseline_misses(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            _, baseline = self.run_planner("baseline", Path(temp) / "baseline")
            live, waves = self.run_planner("waves", Path(temp) / "waves")
            self.assertEqual(baseline["gold_discovered"], 0)
            self.assertEqual(waves["gold_discovered"], 3, waves["misses"])
            self.assertGreaterEqual(len(live.state["waves"]), 2)
            self.assertEqual(search_waves.validate_state(live.state), [])
            self.assertLessEqual(live.actions, 80)

    def test_history_records_by_class_and_shows_delta(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            for value in (0.25, 0.5):
                summary = {"results": {"RECALL-901": {"status": "fail", "recall": value, "discovery_recall": value, "gold_found": 1,
                                                       "gold_discovered": 1, "gold_total": 4, "queries_total": 3}},
                           "recall": value, "discovery_recall": value, "by_class": {"official": {"discovery_recall": value}}}
                run_recall.append_history(directory, run_recall.history_entry(label=f"r{value}", mode="live-search", summary=summary,
                                                                              extra={"planner": "waves"}))
            entries = read_jsonl(directory / run_recall.HISTORY_FILE)
            self.assertEqual([entry["label"] for entry in entries], ["r0.25", "r0.5"])
            self.assertIn("commit", entries[0]["git"])
            from contextlib import redirect_stdout
            from io import StringIO

            buffer = StringIO()
            with redirect_stdout(buffer):
                run_recall.show_history(directory, 10)
            self.assertIn("+0.250 vs previous", buffer.getvalue())


class DeepIndexSearcher:
    """Each indexed lane returns the same five pages; every call is logged in order."""

    INDEX = {
        "hearthstone.blizzard.com": "https://hearthstone.blizzard.com/en-us/news/2430{}",
        "reddit.com": "https://www.reddit.com/r/hearthstone/comments/{}/t/",
        "hs.blizzard.cn": "https://hs.blizzard.cn/news/2430{}/",
        "youtube.com": "https://www.youtube.com/watch?v=v{}",
    }

    def __init__(self) -> None:
        self.calls = {"search": 0, "fetch": 0, "cache_hits": 0}
        self.log: list[tuple[str, str]] = []
        self.lock = __import__("threading").Lock()

    def search(self, query: str, include_domains: list[str]) -> list[dict[str, Any]]:
        with self.lock:
            self.log.append(("search", query))
        if not include_domains:
            return [{"source_url": f"https://web.example/{abs(hash(query)) % 1000}"}]
        from search_support import in_site_scope

        return [{"source_url": pattern.format(rank)} for pattern in self.INDEX.values()
                if any(in_site_scope(pattern.format(1), scope) for scope in include_domains) for rank in range(1, 6)]

    def fetch(self, url: str) -> dict[str, Any] | None:
        with self.lock:
            self.log.append(("fetch", url))
        return {"source_url": url, "title": "page", "content": "text", "links": []}


class ReadingPriorityTest(unittest.TestCase):
    CASE = LiveRecallTest.CASE

    def test_defaults_read_more_pages_without_raising_the_budget(self) -> None:
        args = run_recall.parse_args(["search"])
        self.assertEqual((args.max_opens, args.budget), (3, 36))

    def test_unopened_results_are_read_before_the_next_wave_queries(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            searcher = DeepIndexSearcher()
            live = run_recall.LiveRun(self.CASE, "waves", Path(temp), searcher, budget=34, threshold=2, min_new=1,
                                      max_waves=3, max_opens=2, names=None)
            live.run_waves()
        self.assertEqual(live.actions, 34)
        wave_of = {record["query_id"]: record.get("wave") for record in live.queries}
        later_searches = [record for record in live.queries if record.get("wave", 1) > 1 and not record.get("follow_url")]
        self.assertEqual(later_searches, [], "a new query ran while surfaced pages were still unread")
        opened = [source["final_url"] for source in live.sources]
        self.assertEqual(len(opened), len(set(opened)), "a page was opened twice")
        first_wave = [source for source in live.sources if source["opened_wave"] == 1]
        self.assertEqual(len(first_wave), 2 * len(search_waves.READ_LANES), "a wave reads max_opens pages per read lane")
        self.assertEqual({source_class(source["final_url"]) for source in first_wave},
                         {"official", "reddit", "chinese", "youtube"}, "every lane with results is read in its wave")
        carried = [source for source in live.sources if source["opened_wave"] == 2]
        self.assertEqual(len(carried), 4)
        reads = {record["query_id"]: record for record in live.queries if record.get("query_kind") == "read_candidate"}
        self.assertEqual(sorted(reads), sorted(source["found_by_query_ids"][0] for source in carried))
        self.assertTrue(all(wave_of[origin] == 1 for record in reads.values() for origin in record["origin_query_ids"]))

    def test_offline_run_without_cache_is_not_recorded_as_recall(self) -> None:
        from contextlib import redirect_stderr, redirect_stdout
        from io import StringIO

        with tempfile.TemporaryDirectory() as temp:
            args = run_recall.parse_args(["--directory", temp, "search", "--planner", "waves", "--offline", "--record",
                                          "--label", "empty-cache", "--out", str(Path(temp) / "out")])
            errors = StringIO()
            with redirect_stdout(StringIO()), redirect_stderr(errors):
                self.assertEqual(run_recall.live_search(args, [self.CASE]), 0)
            self.assertFalse((Path(temp) / run_recall.HISTORY_FILE).exists())
            self.assertIn("history not recorded", errors.getvalue())

    def test_first_party_statistics_are_opened_before_the_first_wave(self) -> None:
        self.assertEqual({dataset for dataset, _ in run_recall.stats_routes("constructed")},
                         {"koloda-constructed-archetypes", "koloda-constructed-decks", "koloda-hsguru-meta"})
        self.assertEqual({dataset for dataset, _ in run_recall.stats_routes("battlegrounds")},
                         {"koloda-battlegrounds-heroes", "koloda-battlegrounds-minions"})
        self.assertEqual(run_recall.stats_routes("unknown"), [])
        # Wild reads what step 0 reads for Wild (stats-bundle --mode wild), not the Standard routes.
        wild = dict(run_recall.stats_routes("wild"))
        self.assertEqual(set(wild), {f"hsguru_meta_wild_{rank}" for rank in ("diamond_4to1", "legend", "top_5k", "top_legend")})
        self.assertEqual(sorted(wild.values()), sorted(community_sources.stats_bundle_url(operation, source_id)
                                                       for operation, source_id in community_sources.STATS_BUNDLE_SETS["wild"]))
        self.assertFalse([url for url in wild.values() if "standard" in url or "/constructed/" in url])

        class StatsSearcher(DeepIndexSearcher):
            def stats(self, url: str) -> dict[str, Any] | None:
                with self.lock:
                    self.log.append(("stats", url))
                return {"source_url": url, "title": "Koloda statistics",
                        "content": '{"data": [{"deck": "https://www.hsguru.com/deck/1"}]}'}

        case = json.loads(json.dumps(self.CASE))
        case.update({"mode": "constructed", "gold_sources": case["gold_sources"] + [
            {"match": "host_prefix", "host": "api.kolodahearthstone.com", "path_prefix": "/v1/hsguru", "source_class": "statistics",
             "why": "HSGuru statistics through the Koloda API"}]})
        with tempfile.TemporaryDirectory() as temp:
            searcher = StatsSearcher()
            live = run_recall.LiveRun(case, "waves", Path(temp), searcher, budget=30, threshold=2, min_new=1,
                                      max_waves=3, max_opens=3, names=None)
            live.run_waves()
            live.write()
            report = validate_recall.score_bundle(case, Path(temp))
        self.assertEqual([kind for kind, _ in searcher.log[:3]], ["stats"] * 3, "statistics are read before any search")
        self.assertEqual(live.actions, 30)
        stats = [source for source in live.sources if source["source_type"] == "dataset"]
        self.assertEqual(len(stats), 3)
        self.assertTrue(all(source_class(source["final_url"]) == "statistics" for source in stats))
        self.assertEqual(report["by_class"]["statistics"]["found"], 1)
        self.assertFalse([record for record in live.queries if "hsguru.com" in str(record.get("follow_url"))],
                         "URLs inside a dataset are data, not links to follow")

    def test_a_failing_page_open_is_recorded_not_fatal(self) -> None:
        class FailingFetch(DeepIndexSearcher):
            def fetch(self, url: str) -> dict[str, Any] | None:
                raise RuntimeError("provider down")

        with tempfile.TemporaryDirectory() as temp:
            live = run_recall.LiveRun(self.CASE, "waves", Path(temp), FailingFetch(), budget=30, threshold=2, min_new=1,
                                      max_waves=3, max_opens=1, names=None)
            live.run_waves()
        self.assertEqual(live.sources, [])
        rejected = [candidate for candidate in live.candidates if candidate["decision"] == "rejected"]
        self.assertTrue(rejected)
        failed_reads = [record for record in live.queries if record.get("query_kind") == "read_candidate"]
        self.assertTrue(failed_reads)
        self.assertTrue(all(record["status"] == "failed" and "provider down" in record["failure_reason"] for record in failed_reads))

    def test_a_host_that_refused_two_opens_is_not_read_again(self) -> None:
        from collections import Counter
        from urllib.parse import urlsplit

        class BlockedSocial(DeepIndexSearcher):
            def fetch(self, url: str) -> dict[str, Any] | None:
                with self.lock:
                    self.log.append(("fetch", url))
                if "reddit.com" in url or "youtube.com" in url:
                    return None
                return {"source_url": url, "title": "page", "content": "text", "links": []}

        searcher = BlockedSocial()
        with tempfile.TemporaryDirectory() as temp:
            live = run_recall.LiveRun(self.CASE, "waves", Path(temp), searcher, budget=30, threshold=2, min_new=1,
                                      max_waves=3, max_opens=3, names=None)
            live.run_waves()
        attempts = Counter(urlsplit(url).hostname for kind, url in searcher.log if kind == "fetch")
        self.assertEqual((attempts["www.reddit.com"], attempts["www.youtube.com"]), (2, 2))
        self.assertEqual(live.actions, 30)
        opened = Counter(urlsplit(source["final_url"]).hostname for source in live.sources)
        self.assertEqual(opened["hs.blizzard.cn"], 5, "the saved actions read the other lanes' unread results")
        skipped = [c for c in live.candidates if c.get("decision_reason") == "host refused 2 earlier opens in this run"]
        self.assertTrue(skipped and all("reddit.com" in c["url"] or "youtube.com" in c["url"] for c in skipped))

    def test_brave_backend_reads_youtube_through_ytdlp_and_keeps_provenance(self) -> None:
        from unittest.mock import patch

        transcripts: list[str] = []

        def transcript(video: str) -> dict[str, Any]:
            transcripts.append(video)
            return {"provider": "yt-dlp", "results": [{
                "source_url": "https://www.youtube.com/watch?v=abcdefghijk", "title": "Top decks", "channel": "Creator",
                "published_at": "2026-10-22", "description": "Decks: https://example.org/list " + "notes " * 60,
                "segments": [{"start": 65.0, "text": "Rogue is the best deck"}],
                "evidence_windows": [{"start": 65.0, "text": "Rogue is the best deck"}],
                "caption_track": {"language": "en-orig", "automatic": True},
                "retrieval": {"route": "yt-dlp", "tool_version": "2026.08.19", "media_downloaded": False},
            }]}

        video = "https://www.youtube.com/watch?v=abcdefghijk"
        with tempfile.TemporaryDirectory() as temp, \
                patch.object(run_recall.shutil, "which", return_value="yt-dlp"), \
                patch.object(community_sources, "ytdlp_youtube_transcript", side_effect=transcript), \
                patch.object(run_recall, "direct_page", side_effect=AssertionError("direct HTTP used for a video")):
            searcher = run_recall.Searcher(Path(temp), backend="brave")
            page = searcher.fetch(video)
            again = searcher.fetch(video)
        self.assertEqual(transcripts, [video], "the second open is served from the cache")
        self.assertEqual(page, again)
        self.assertEqual((page["route"], page["access_integrity"]), ("yt-dlp", "transcript"))
        self.assertIn("[1:05] Rogue is the best deck", page["content"])
        self.assertEqual(page["links"], ["https://example.org/list"])

        class VideoIndex(DeepIndexSearcher):
            def fetch(self, url: str) -> dict[str, Any] | None:
                return page if "youtube.com" in url else super().fetch(url)

        with tempfile.TemporaryDirectory() as temp:
            live = run_recall.LiveRun(self.CASE, "waves", Path(temp), VideoIndex(), budget=30, threshold=2, min_new=1,
                                      max_waves=3, max_opens=3, names=None)
            live.run_waves()
            videos = [source for source in live.sources if source["retrieved_by"] == "yt-dlp"]
            self.assertTrue(videos)
            snapshot = (Path(temp) / videos[0]["snapshot_path"]).read_bytes()
        self.assertEqual(videos[0]["access_integrity"], "transcript")
        self.assertEqual(videos[0]["content_sha256"], __import__("hashlib").sha256(snapshot).hexdigest())
        self.assertTrue(all(source["retrieved_by"] for source in live.sources))

    def test_without_ytdlp_a_video_opens_over_direct_http(self) -> None:
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as temp, \
                patch.object(run_recall.shutil, "which", return_value=None), \
                patch.object(run_recall, "direct_page", return_value={"source_url": "u", "content": None}) as direct:
            page = run_recall.Searcher(Path(temp), backend="brave").fetch("https://www.youtube.com/watch?v=abcdefghijk")
        self.assertIsNone(page)
        direct.assert_called_once()
        self.assertEqual(run_recall.page_route("https://hearthstone.blizzard.com/en-us/news/1"), "direct")

    def staged_run(self, temp: str, budget: int, results: dict[str, list[tuple[str, int]]]) -> tuple[run_recall.LiveRun, list[str]]:
        """A run whose first wave already searched: query id -> lane and surfaced (url, rank)."""
        fetched: list[str] = []

        class Logging(DeepIndexSearcher):
            def fetch(self, url: str) -> dict[str, Any] | None:
                fetched.append(url)
                return {"source_url": url, "title": "page", "content": "text", "links": []}

        live = run_recall.LiveRun(self.CASE, "waves", Path(temp), Logging(), budget=budget, threshold=2, min_new=1,
                                  max_waves=3, max_opens=3, names=None)
        live.wave = 1
        for query_id, rows in results.items():
            lane = query_id.split("-")[0]
            live.queries.append({"query_id": query_id, "executor": lane, "wave": 1, "executed_at": "2026-11-30T00:00:00Z",
                                 "status": "completed", "result_source_ids": []})
            for url, rank in rows:
                live.candidates.append({"candidate_id": f"CAN-{len(live.candidates) + 1:05d}", "query_id": query_id,
                                        "url": url, "decision": "deferred", "rank": rank})
        return live, fetched

    def test_every_lane_reads_its_best_page_before_the_strongest_pages_across_lanes(self) -> None:
        official = [(f"https://hearthstone.blizzard.com/en-us/news/2430000{n}", n) for n in range(1, 5)]
        with tempfile.TemporaryDirectory() as temp:
            live, fetched = self.staged_run(temp, 7, {
                "official-1": official, "official-2": official,
                "chinese-1": [("https://hs.blizzard.cn/news/24300001/", 1), ("https://hs.blizzard.cn/news/24300002/", 2)],
                "podcast-1": [("https://coinconcede.com/a", 1), ("https://coinconcede.com/b", 2)],
                "youtube-1": [("https://www.youtube.com/watch?v=abcdefghijk", 1)],
            })
            live._open_new(1)
        self.assertEqual(fetched, [
            "https://hearthstone.blizzard.com/en-us/news/24300001", "https://hs.blizzard.cn/news/24300001/",
            "https://coinconcede.com/a", "https://www.youtube.com/watch?v=abcdefghijk",
            # Two queries agree on the official pages: they outrank single-query pages of other lanes.
            "https://hearthstone.blizzard.com/en-us/news/24300002", "https://hearthstone.blizzard.com/en-us/news/24300003",
            "https://hearthstone.blizzard.com/en-us/news/24300004",
        ])
        self.assertEqual(live.actions, 7)

    def test_mirrors_of_one_article_are_one_page_to_read(self) -> None:
        mirror = "https://news.blizzard.com/en-us/article/24294373/36-6-patch-notes"
        article = "https://hearthstone.blizzard.com/en-us/news/24294373/366-patch-notes"
        with tempfile.TemporaryDirectory() as temp:
            live, fetched = self.staged_run(temp, 2, {
                "official-1": [("https://hearthstone.blizzard.com/en-us/news/24300009/other", 1), (mirror, 4)],
                "official-2": [(article, 2)],
                "chinese-1": [("https://hs.blizzard.cn/news/24294373/index.html", 3), ("https://hs.blizzard.cn/news/24294373/", 1)],
            })
            live._open_new(1)
        self.assertEqual(fetched, [article, "https://hs.blizzard.cn/news/24294373/"],
                         "votes of both mirrors put the article first and its best-ranked mirror is opened once")
        decisions = {candidate["url"]: candidate["decision"] for candidate in live.candidates}
        self.assertEqual((decisions[mirror], decisions["https://hs.blizzard.cn/news/24294373/index.html"]), ("opened", "opened"))
        self.assertEqual(decisions["https://hearthstone.blizzard.com/en-us/news/24300009/other"], "deferred")

    def test_a_refusing_host_is_remembered_for_the_rest_of_the_run(self) -> None:
        class BlockedReddit(DeepIndexSearcher):
            def fetch(self, url: str) -> dict[str, Any] | None:
                with self.lock:
                    self.log.append(("fetch", url))
                return None if "reddit.com" in url else {"source_url": url, "title": "page", "content": "text", "links": []}

        searcher, refusals = BlockedReddit(), {}
        with tempfile.TemporaryDirectory() as temp:
            for case_id in ("first", "second"):
                live = run_recall.LiveRun(self.CASE, "waves", Path(temp) / case_id, searcher, budget=30, threshold=2,
                                          min_new=1, max_waves=3, max_opens=3, names=None, refusals=refusals)
                live.run_waves()
                attempts = [url for kind, url in searcher.log if kind == "fetch" and "reddit.com" in url]
                self.assertEqual(len(attempts), 2, f"{case_id}: reddit opens in this run")
        self.assertEqual(refusals["www.reddit.com"], [0, 2])

    def test_reading_order_prefers_pages_several_queries_surfaced_then_rank(self) -> None:
        candidates = [
            {"candidate_id": "C1", "query_id": "Q1", "url": "https://a.example/one", "rank": 1, "decision": "deferred"},
            {"candidate_id": "C2", "query_id": "Q1", "url": "https://a.example/two", "rank": 2, "decision": "deferred"},
            {"candidate_id": "C3", "query_id": "Q2", "url": "https://a.example/two/", "rank": 3, "decision": "deferred"},
            {"candidate_id": "C4", "query_id": "Q2", "url": "https://a.example/three", "rank": 1, "decision": "deferred"},
            {"candidate_id": "C5", "query_id": "Q2", "url": "https://a.example/done", "rank": 1, "decision": "opened"},
        ]
        order = search_waves.reading_order(candidates)
        self.assertEqual([[item["candidate_id"] for item in group] for group in order], [["C2", "C3"], ["C1"], ["C4"]])


class NamesAndAdaptersTest(unittest.TestCase):
    def test_hearthstonejson_supplies_chinese_and_koloda_keeps_russian(self) -> None:
        cards = {"enUS": [{"dbfId": 69550, "name": "Innervate"}], "zhCN": [{"dbfId": 69550, "name": "激活"}]}

        def transport(request: Any, timeout: float) -> tuple[int, dict[str, str], bytes]:
            locale = request.full_url.split("/")[-2]
            return 200, {}, json.dumps(cards[locale]).encode("utf-8")

        class Koloda:
            def resolve(self, dbf: int, kind: str = "auto") -> dict[str, Any]:
                return {"name_ru": "Озарение", "name_en": None, "source_url": "https://api.kolodahearthstone.com/x"}

        with tempfile.TemporaryDirectory() as temp:
            hsjson = hearthstone_names.HearthstoneJsonNames(Path(temp), transport=transport)
            result = hearthstone_names.search_names(69550, koloda=Koloda(), hsjson=hsjson)
            self.assertEqual(result["names"], {"ru": "Озарение", "en": "Innervate", "zh": "激活"})
            self.assertEqual(result["missing_languages"], [])
            self.assertTrue((Path(temp) / "zhCN.json").is_file())
            self.assertEqual(hsjson.find_dbf("innervate"), [69550])

    def test_fetch_source_keeps_outbound_links(self) -> None:
        html = '<a href="/en-us/news/2#top">x</a><a href="https://x.com/a">y</a><a href="mailto:a@b">z</a><a href="#self">s</a>'
        self.assertEqual(fetch_source.extract_links(html, "https://hearthstone.blizzard.com/en-us/news/1"),
                         ["https://hearthstone.blizzard.com/en-us/news/2", "https://x.com/a"])

    def test_tinyfish_cli_update_notice_does_not_break_parsing(self) -> None:
        from unittest.mock import patch

        completed = subprocess.CompletedProcess([], 0, stdout='{"results": []}\n{"notice": "update"}\n', stderr="")
        with patch.object(community_sources.shutil, "which", return_value="/bin/tinyfish"), \
                patch.object(community_sources.subprocess, "run", return_value=completed):
            self.assertEqual(community_sources.run_tinyfish(["search"], "search"), {"results": []})


if __name__ == "__main__":
    unittest.main()
