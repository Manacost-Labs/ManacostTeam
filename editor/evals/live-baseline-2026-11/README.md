# Живой baseline качества текстов (T0.1, 2026-11)

Замер «до/после» плана `REMEDIATION_PLAN_2026-11-30` на 10 реальных материалах
владельца. Модель вызывается не через платный API, а агентами T3 по подписке:
harness пишет промпт в файл, агент-модель пишет ответ в соседний файл
(`RUNNER.md`). Повторный замер T0.4 и A/B моделей T4.4 используют тот же набор.

В Git лежат только harness, документация, `manifest.json` (id, жанр, путь,
sha256 входа — без текстов) и `TABLE_TEMPLATE.md`. Тексты, промпты, ответы и
оценки лежат в игнорируемом `build/live-baseline-2026-11/`.

## Что измеряется и почему

Этап — **переплавка шлюза** (`POST /v1/editor/edit`, `mode=переплавка`):
`Service.Edit` → `rewrite` → план (`buildOutlinePrompt`, ответ — JSON) →
проза (`buildRewritePrompt`). Причины выбора:

1. Промпт целиком собирает код: system и user — ровно те сообщения, что шлюз
   отправил бы провайдеру. Harness вызывает настоящий `Service.Edit` с
   настоящим анализатором (Python-сайдкар того же worktree); заменена только
   модель.
2. Мало вызовов: 2 на текст (план и проза), 3 — если план не разобран как JSON
   или не принят `/outline/validate` (повтор плана — константа кода
   `outlineAttempts = 2`).
3. Этап затрагивают исправления плана: T1.1 (контракт утверждений в промпте),
   T1.2 (честное `not_performed`), T4.3 (промпт и лучший кандидат), T2.1/T2.2
   (гейты в `validate`).
4. Один harness для «до» и «после»: `render_harness_test.go` подключается к
   пакету `internal/editor` через `go test -overlay` и не создаёт файлов в
   измеряемом worktree; Python запускается с `PYTHONDONTWRITEBYTECODE=1`.

Нативный этап `draft` (`publication_run.py`, T4.1) этим набором **не
измеряется**: это агентная задача (JSON с путями к sources/handoff, которые
агент читает сам), ей нужен полный каталог запуска с принятым handoff и
`article_plan`, а таких реальных запусков два (`bg-top-minions`, `season15`).
Приёмку T4.1 («на 3 входах concrete_share растёт») нужно мерить отдельным
расширением.

## Ограничения

- **Одна попытка.** `--max-attempts 1` (в проде `EDITOR_MAX_ATTEMPTS` = 3).
  Повторы по нарушениям затвора не измеряются. «До» при отказе затвора
  возвращает исходник, «после» — лучший кандидат без фактических нарушений.
  Score оценивает текст модели после детерминированной пост-обработки, а
  вердикт затвора хранит отдельно.
- **Агент вместо API.** Нет temperature (код «после» задаёт 0,7 для прозы
  переплавки, T4.2), системный контекст агента отличается от чистого API.
  Изоляция обеспечивается `RUNNER.md`: один промпт, один ответ, без
  репозитория и чужих ответов.
- **Проверка фактов моделью (`Reviewer`) не выполняется**: на ней прогон
  останавливается (`status.json`: `stop=reviewer_not_run`). Детерминированный
  затвор `/validate` записан из настоящего ответа анализатора.
- Без `source_snapshots`. `claims` передаются только двум текстам с принятым
  handoff (`bg-tierlist-top-minions`, `bg-season15-overview`) вместе с
  `current_patch` их запуска.
- Профиль и редакционный режим выбраны по жанру в `manifest.json`. Для
  `game-guide` скелет состоит из одного обязательного раздела «Что делать».
- Четыре входа — тексты автора или владельца, шесть — черновики прошлых
  запусков. Для текстов автора переплавка тяжелее обычной правки владельца.

## Входы

`manifest.json`: 10 текстов, `root=unified` →
`C:/Users/zulut/Documents/ManacostTeam-unified` (переопределяется
`prepare --root unified=<путь>`). `prepare` проверяет sha256 каждого входа и
handoff, копирует текст в `_inputs/<id>/source.md` и собирает
`_inputs/<id>/request.json` (тело запроса шлюза).

## Команды (PowerShell)

```powershell
$env:PYTHONUTF8 = '1'; $env:PYTHONIOENCODING = 'utf-8'
$py  = 'C:\Users\zulut\Documents\ManacostTeam-unified\editor\.venv\Scripts\python.exe'
$go  = 'C:\Users\zulut\Documents\ManacostTeam-unified\build\toolchains\go\bin\go.exe'
$lb  = 'C:\Users\zulut\Documents\mct-wt\eval\editor\evals\live-baseline-2026-11\live_baseline.py'
$out = 'C:\Users\zulut\Documents\mct-wt\eval\build\live-baseline-2026-11'

# 1. Входы (уже выполнено для run before)
& $py $lb --out $out prepare

# 2. Рендер следующего промпта каждого текста кодом измеряемого worktree.
#    Повторять после каждой порции ответов, пока все тексты не станут complete.
& $py $lb --out $out render --run before --system-worktree C:\Users\zulut\Documents\mct-wt\before --model 'claude-sonnet-5-5 (агент T3 по подписке)' --go $go
& $py $lb --out $out render --run after  --system-worktree <checkout финального кода> --model 'claude-sonnet-5-5 (агент T3 по подписке)' --go $go
& $py $lb --out $out status --run after

# 3. Оценка. Все сравниваемые run оценивать одним и тем же эталоном
#    (код с text_metrics, обычно финальный checkout).
& $py $lb --out $out score --run before --reference-worktree <checkout финального кода>
& $py $lb --out $out score --run after  --reference-worktree <checkout финального кода>
& $py $lb --out $out compare --runs before after

# 4. Набор для слепой оценки владельцем (evals/blind_review.js)
& $py $lb --out $out blind --a before --b after
```

Цикл рендера: `render` → агенты отвечают на все `NN-*.prompt.md` без
`answer.md` → снова `render`. Обычно три вызова `render` на run: план, проза,
завершение. Один агент — один промпт, свежий контекст на каждый вызов:
история диалога, если нужна, уже есть в промпте.

T4.4: тот же финальный worktree и `--run after-gemini-4-neon --model '<метка>'`
(и при необходимости `after-opus-5-5`), затем `compare --runs before after
after-gemini-4-neon ...` и `blind --a after --b after-gemini-4-neon`.

Оценки ставит только владелец:

```powershell
node C:\Users\zulut\Documents\mct-wt\eval\editor\evals\blind_review.js rate $out\blind-before-vs-after --reviewer <имя>
node C:\Users\zulut\Documents\mct-wt\eval\editor\evals\blind_review.js import $out\blind-before-vs-after\ratings.json --key <перенесённый key.json> --out $out\blind-before-vs-after\human
```

`key.json` перенесите из каталога пар до передачи набора владельцу.

## Пост-обработка и метрики (`score`)

Своим кодом измеряемого worktree, как в пайплайне после модели:

1. `stripFence` шлюза (внутри harness) → `/validate` (настоящий вызов шлюза,
   записан в `gateway/NN-validate.json`).
2. Публикуемый текст — `text_autofix.text` из ответа `/validate`, если он есть
   (автозамена английских названий, только код «после»), иначе кандидат.
3. Типографика `editorteam.typography.typograph` (Typograf) того же worktree.
   Результат — `final.md`; статус шага — в `score.json`.

Эталонным кодом (`--reference-worktree`, один для всех run):

- метрики T0.3 `text_metrics.measure` на `final.md` и на исходнике:
  `latin_tokens`, `en_card_names`, `concrete_share`, `hedge_density`
  (на 1000 слов), `report_leak`;
- `validate()` на паре «исходник → final.md» с тем же телом запроса, что
  отправил шлюз, — сравнимое число нарушений.

Нарушения группируются в `factual` (всё, кроме формы и гейтов текста:
`protected_lost` — числа и отрицания, `FACTUAL_SEMANTIC_DRIFT`,
`CERTAINTY_DRIFT`, `CLAIM_COVERAGE_LOST`, `STALE_EVIDENCE`,
`claim_contract_drift` и прочие), `form` (префиксы и виды `formViolation` из
`rewrite.go` плюс `text_shrunk`) и `text_gate` (`latin_in_body`,
`report_leak`, `concrete_share_low`). Полный перечень видов — в
`score.json` → `own_gate.kinds` / `reference_gate.kinds`.

## Структура `build/live-baseline-2026-11/`

```
_inputs/<id>/source.md, request.json; _inputs/inputs.lock.json
<run>/run.json                    модель, коммит, worktree, журнал рендеров
<run>/render.log, analyzer.log
<run>/<id>/request.json           тело запроса шлюза
<run>/<id>/NN-<этап>.prompt.md    промпт для агента (RUNNER.md)
<run>/<id>/NN-<этап>.messages.json  те же сообщения в JSON (для API-повтора)
<run>/<id>/NN-<этап>.answer.md    ответ агента-модели
<run>/<id>/status.json            этап, sha256 промптов и ответов, время ответов
<run>/<id>/gateway/*.json         обмены шлюза с анализатором
<run>/<id>/final.md, score.json   опубликованный текст и оценка
<run>/scores.json, scores.md
compare-<runs>.md|json; blind-<a>-vs-<b>/ (pairs.md, ratings.template.json, key.json)
```

Уже записанный промпт не перезаписывается: если новый рендер даёт другой
текст (изменился код, анализатор или ответ предыдущего шага), `render`
сообщает об ошибке — начните новый run. `run.json` фиксирует коммит и модель;
смена коммита или метки модели внутри run — ошибка.

## Проверка harness

```powershell
cd C:\Users\zulut\Documents\mct-wt\eval\editor
& $py -m pytest evals\live-baseline-2026-11\test_live_baseline.py -q
node --test evals\tests\pairs.test.js
```
