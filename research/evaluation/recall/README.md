# Search Recall Benchmark

The release benchmark under `../benchmark` proves that a finished bundle is traceable. This benchmark asks a different question: did the search look where a competent researcher had to look? Recall against a gold set is measurable; "everything was found" is not, so the benchmark measures recall per source class and the coverage map records where a run did not look.

## Files

- `cases.jsonl`: Hearthstone cases, oracle version `1.1`, across meta reports, deck guides, Battlegrounds, Arena, patches, news and esports. Each gold source is an exact page (canonical URL, optional `aliases`) or a venue (host and path prefix with a `probe_url` inside it), with a `why`, a `source_class` and the date and route it was opened (`verified_at`, `verified_via`: `direct`, `tinyfish` or `browser`). Blizzard articles match across `hearthstone.blizzard.com`, `playhearthstone.com` and `news.blizzard.com` by article id; the Chinese mirror on `hs.blizzard.cn` is a separate `chinese` gold.
- Source classes: `official`, `statistics`, `reddit`, `x`, `youtube`, `chinese`, `podcast`, `ru_community`, `web` (from `deep-research/scripts/source_classes.py`). `ru_community` covers Telegram, the Russian Blizzard forum and Russian media; RECALL-038 and RECALL-039 hold Russian community gold opened on 2026-11-30. A Telegram venue matches its channel's public preview: `t.me/s/<channel>…` is the venue `t.me/<channel>`.
- `results.jsonl`: links from cases to local research bundles. Bundles under `work/` are not tracked, so bundle scoring runs locally; CI validates only the case definitions.
- `history.jsonl`: every recorded run with its label, mode, planner, git commit, overall and per-class recall, and per-case results.

## One command

```text
python3 ../../deep-research/scripts/run_recall.py score --record LABEL         # linked bundles
python3 ../../deep-research/scripts/run_recall.py search --planner both --record --label LABEL
python3 ../../deep-research/scripts/run_recall.py history
python3 ../../deep-research/scripts/run_recall.py check-gold
```

`score` reports recall and discovery recall per case and per source class. `search` runs a live discovery search for every case with `search_setup` (topic phrases in en/ru/zh, version markers, entity DBF ids): the `baseline` planner executes the previous en/ru `plan_queries.py` matrix verbatim in plan order; the `waves` planner runs `search_waves.py` waves with one executor per source class, en/ru/zh queries and localized card names, link following from opened pages, a refutation pass and the saturation stop. The `waves` planner reads before it searches again: a wave opens its results best page of every lane first, then the strongest unread pages across lanes (most agreeing queries, then rank), up to `--max-opens` (default 3) pages per read lane on average; mirrors of one Blizzard article are one page; results an earlier wave left unread are opened before the next wave's queries; a host that refused two opens and served none is not read again in the run (the rule is `search_waves.host_refused`, the one the planner applies to its read and link passes; the benchmark hands the planner its live open counts). Before its first wave it reads the first-party statistics of the case mode from the free Koloda API, as step 0 of every Hearthstone run does, at one budget action each: the registry's `koloda-*` routes for `constructed`, `battlegrounds` and `arena`, and for `wild` the `stats-bundle --mode wild` set (`hsguru_meta_wild_*`), not the Standard routes; URLs inside those datasets are not followed. Both use the TinyFish adapter in `community_sources.py` or, with `--search-backend brave` (or `DEEP_RESEARCH_SEARCH_BACKEND=brave`), Brave Search (`BRAVE_SEARCH_API_KEY`) with pages opened over free direct HTTP as `fetch_source.py` opens them, Telegram channels and posts opened as their public preview `t.me/s/<channel>[/<post>]` (the `t.me/<channel>` page without `/s/` is almost empty), and YouTube videos read through a local `yt-dlp` when it is on PATH (description and spoken captions, no media; the route was enabled by the orchestrator's decision and works only when `yt-dlp` is installed; Reddit and X have no free route and stay unread), the same budget (search queries plus page opens, default 36 as in the recorded runs) and a shared response cache under `build/recall/cache`, so repeated runs compare planners on identical results; `--offline` uses the cache only; a run in which no search returned a response (an empty cache, a missing key) or any search request failed is not written to `history.jsonl`, and a 401/403 from the search provider stops the run at once (exit 3); with `--planner both` nothing is written until both planners finished, so a stopped waves run leaves no baseline entry behind. Recorded runs carry `search_backend` and `provider_requests` (paid search requests including retries), and `opened_by_class` with `cases_with_opened_by_class`: every opened source per lane, gold or not, and in how many cases the lane opened anything (per case under `cases.*.opened_by_class`); compare only runs measured on the same backend. Live recall is discovery-level: `discovery_recall` counts gold that surfaced in results, `recall` counts gold the run opened. Neither replaces a researched bundle's inspected recall. `check-gold` re-opens every gold URL or probe directly, with TinyFish for bot-protected pages.

## Acceptance status (Brave, budget 36, 30.11.2026)

Live-search runs of the `waves` planner recorded in `history.jsonl` on the Brave backend. "13 cases" are the original cases; "15 cases" add the Russian community cases RECALL-038 and RECALL-039. Opened recall counts gold the run opened; discovery counts gold that surfaced in results. Paid requests are new Brave requests of that run; cached answers cost nothing.

| Run (label) | Commit | Cases | Discovery / opened, 15 cases | Discovery / opened, 13 cases | Statistics opened | `ru_community` gold opened | Lanes with ≥1 opened `ru_community` source | Paid requests |
|---|---|---|---|---|---|---|---|---|
| baseline (`baseline-2026-11-30-brave`) | f3cb926 (dirty) | 13 | — | 0.747 / 0.307 | 3/14 | — | — | 328 |
| T3.1 (`T3.1-brave`) | 4c558cd (dirty) | 13 | — | 0.747 / 0.400 | 5/14 | — | — | 0 |
| T3.2 (`T3.2-brave`) | 4b029e7 (dirty) | 13 | — | 0.747 / 0.400 | 5/14 | — | — | 9 |
| final (`final-2026-11-30-brave`) | 701651e | 15 | 0.768 / 0.390 | 0.813 / 0.413 | 10/14 | 0/6 | not counted | 33 |
| final-r2 (`final-2026-11-30-brave-r2`) | 3ca05a3 | 15 | 0.768 / 0.415 | 0.813 / 0.427 | 10/14 | 1/6 | not counted | 0 |
| final-r3 (`final-2026-11-30-brave-r3`) | 8da7337 | 15 | 0.768 / 0.585 | 0.813 / 0.613 | 10/14 | 1/6 | 12 of 15 cases (rescored) | 0 |
| final-r4 (`final-2026-11-30-brave-r4`) | dd2e173 | 15 | 0.793 / 0.610 | 0.813 / 0.613 | 10/14 | 3/6 | 13 of 15 cases | 15 |

final-r4 was measured once at commit dd2e173 with an uncommitted tree (15 new Brave requests) and recorded from an identical rerun on the clean commit, served from the cache (0 requests). Rescored with the r4 validator, the r3 bundles give 0.780 / 0.598 on 15 cases and `ru_community` 2/6. Of the two Russian gold r4 adds over r3, one comes from matching a Telegram preview page to its channel (RECALL-039, `manacost_ru`, already opened in r3) and one from the forum query leading the lane (RECALL-038).

- **T3.1** (opened ≥ 0.6 at the same budget, discovery ≥ 0.75): reached on the 13 original cases from r3 on (0.613 / 0.813), with the free reading routes and lane-first reading of T3.1b; T3.1 alone gave 0.400. On 15 cases r3 fell short (0.585): the Russian cases opened 1 of 6 Russian gold, because a Telegram preview page did not count as its channel's venue and RECALL-038's forum query was cut by the wave limit. r4 reaches it on 15 cases as well (0.610 / 0.793).
- **T3.2** (player query families; recall not worse than T3.1): reached; the plan tests cover matchup and mulligan queries and no Russian query on Reddit, and recall stayed at 0.400 / 0.747.
- **T3.3** (Russian gold cases; at least one opened Russian source per typical case): partly reached. RECALL-038 and RECALL-039 carry six Russian gold; r4 opened 3 of them and opened at least one `ru_community` source in 13 of 15 cases (19 sources, 17 of them Russian forum topics; in r3 8 of 19 were Manacost's own channel and 9 other or off-topic Telegram channels). RECALL-011 and RECALL-022 opened none: their lane's only query was the Russian deck query across all Russian venues, and it returned nothing. The registry's Telegram channels (massamunGroup, Hearthstone_Akula_HS, shKOTnik) did not surface through a `site:t.me` search; they can be read only directly (`t.me/s/<channel>?q=`), which is not part of the benchmark.
- **T3.4** (core/extended tiers): in place; an orchestrator decision on the owner's instruction, not measured here.
- **T3.5** (statistics opened ≥ 0.6 against 0.21): reached, 10/14 = 0.714 from the first final run on.

Limits: Reddit and X are not read without the paid providers (`reddit.com/robots.txt` disallows every path to automated agents, `publish.twitter.com/robots.txt` disallows `/oembed`), so Reddit 0/16 and X 0/3 stay unopened by design; pages are opened only where `robots.txt` and a login-free route allow it. YouTube is read through the free `yt-dlp` route, enabled by the orchestrator's decision; it works only when `yt-dlp` is installed. Live recall is discovery-level and does not replace a researched bundle's inspected recall.

The structural validator remains available:

```text
python3 ../../deep-research/scripts/validate_recall.py . --stage plan
python3 ../../deep-research/scripts/validate_recall.py . --stage score --json
```

A scored case passes when recall against its gold set is at least 0.9 and no source was admitted as snippet-only. Cases without a linked bundle are `not_run` and do not fail the gate unless `--require-all` is given.

Each case can also be run as a model trial: `model_trial.py start DIR --case RECALL-006 --host codex --model NAME` prepares the bundle and task, and `model_trial.py score DIR` scores it against this gold set together with the other gates.

## Adding cases

Gold sets are defined from the domain, not copied from a bundle: patch notes and developer posts that governed the question on the as-of date, the first-party statistics routes, the community venue for the mode, and the Chinese and podcast venues where they carry the topic. Add a gold source only after opening it; a page found only as a search snippet, or one behind a login or a bot check (NGA threads, HSGuru pages), is not verified and does not go in. Venue gold for X and YouTube is deliberate: both return a page for any path, so an exact post or video cannot be verified by opening it.
