# Гейты текста: калибровка

Метрики — `python -m editorteam.text_metrics статья.md --json`, гейты —
`editorteam.text_gates`, вызов — один раз в `server.validate()`. Словари:
`config/text_metrics.yaml` и раздел `latin` в `config/terminology.yaml`.
Английские названия карт — снимок HearthstoneJSON enUS/ruRU
`src/editorteam/card_names_en_ru.json` (latest от 2026-11-03: 9670 названий с
одним русским вариантом, 21 неоднозначное). Пересборка:
`python -m editorteam.text_metrics --update-names --download` (кеш
`~/.cache/manacost/hearthstonejson` или `HEARTHSTONEJSON_CACHE`, общий с ResearchTeam).

## Латиница (`latin_in_body`)

Тело статьи — текст без фронтматтера, кода, HTML, ссылок Markdown целиком,
шорткодов с содержимым, URL, доменов, почты, кодов колод и иноязычных цитат
(строка или кавычки без кириллицы, от четырёх латинских слов, из них два
служебных английских слова или половина капслоком).

До проверки заменяются однозначные английские названия карт (только с
заглавной), ключевые слова и типы существ с однозначным числом. Механика или
тип перед английским служебным словом не заменяется: «Dark Gifts of Dalaran» —
название сезона. Не нарушение: белый список, одно латинское слово после «от»
(ник автора колоды), буква тира перед русским словом («S-тир»), латиница
внутри официальных русских названий («Бог металла E.T.C.»).

| Текст | Латиница до | После замены | Заменено | Вне белого списка до → после |
| --- | ---: | ---: | ---: | --- |
| `meta-report-battlegrounds-36.4-edited.md` | 350 | 122 | 146 | 322 → 94 (в 3,4 раза) |
| гайды/ (49) | — | — | 0 | нарушение в 3 текстах: латинская «c» вместо предлога «с» ×3 |
| corpus-bg/guides (45) | — | — | 0 | нарушение в 3 текстах: «c» ×2, опечатка «Exoida» ×1 |

Цель плана — сокращение в 5 раз — автозаменой не достигается. Остаток в
мета-отчёте (94 слова) — то, что нельзя заменить без догадки:

- жаргон и кальки: shop-buff, S-tier, utility, scam, combo, payoff, economy,
  lineup, strategy, comp, guide, hand-buff, 3-on-3 — около 30;
- сокращённые имена карт и героев: Reno, Brann, Mama, Balinda, Titus, Silas,
  Leeroy, Lobster, Refiner, Champion, Bellringer — около 25;
- служебный язык отчёта (его же ловит `report_leak`): TOP_50_PERCENT,
  survivorship bias, endpoint, API, RES-…, Claim/Evidence/Source,
  current-patch-only — около 20;
- формы без однозначного числа и сокращения механик: Naga, Venom, Spell(s),
  Magnetics, Golden;
- название сезона Dark Gifts of Dalaran (русского названия в снимке нет).

Все они остаются нарушением `latin_in_body`: такой текст не проходит проверку,
пока автор или переплавка их не перепишет.
