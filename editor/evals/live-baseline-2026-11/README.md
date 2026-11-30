# Живой baseline качества текстов (T0.1, 2026-11)

Замер «до/после» плана `REMEDIATION_PLAN_2026-11-30` на 10 реальных материалах
владельца. Модель вызывается не через платный API, а агентами T3 по подписке:
harness пишет промпт в файл, агент-модель пишет ответ в соседний файл
(`RUNNER.md`). Повторный замер T0.4 и A/B моделей T4.4 используют тот же набор.

В Git лежат только harness, документация, `manifest.json` (id, жанр, путь,
sha256 входа — без текстов), `draft_manifest.json` (то же для замера T4.1) и
`TABLE_TEMPLATE.md`. Тексты, промпты, ответы и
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
`article_plan`. Его меряет соседний `draft_measure.py` — раздел
«Черновик нативного запуска (T4.1)» ниже.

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

`manifest.json`: 10 текстов, `root=unified` → `../../..` относительно каталога
manifest, то есть корень checkout, где лежит `build/` со входами (основной
рабочий каталог `<unified>`). Из другого worktree корень задаётся
`$env:LIVE_BASELINE_ROOT_UNIFIED = '<unified>'` или `prepare --root unified=<путь>`
(флаг важнее переменной). Прежний формат с абсолютным путём в `roots` читается
как раньше. `prepare` проверяет sha256 каждого входа и
handoff, копирует текст в `_inputs/<id>/source.md` и собирает
`_inputs/<id>/request.json` (тело запроса шлюза).

## Команды (PowerShell)

```powershell
$env:PYTHONUTF8 = '1'; $env:PYTHONIOENCODING = 'utf-8'
$py  = '<unified>\editor\.venv\Scripts\python.exe'
$go  = '<unified>\build\toolchains\go\bin\go.exe'
$lb  = '<worktree>\editor\evals\live-baseline-2026-11\live_baseline.py'
$out = '<worktree>\build\live-baseline-2026-11'
$env:LIVE_BASELINE_ROOT_UNIFIED = '<unified>'   # входы из build/ основного checkout

# 1. Входы (уже выполнено для run before)
& $py $lb --out $out prepare

# 2. Рендер следующего промпта каждого текста кодом измеряемого worktree.
#    Повторять после каждой порции ответов, пока все тексты не станут complete.
& $py $lb --out $out render --run before --system-worktree <checkout базового кода> --model 'claude-sonnet-5-5 (агент T3 по подписке)' --go $go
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
node <worktree>\editor\evals\blind_review.js rate $out\blind-before-vs-after --reviewer <имя>
node <worktree>\editor\evals\blind_review.js import $out\blind-before-vs-after\ratings.json --key <перенесённый key.json> --out $out\blind-before-vs-after\human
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

## Черновик нативного запуска (T4.1)

Приёмка T4.1: «на 3 входах `concrete_share` растёт, `report_leak` = 0,
нарушения фактов не растут». Этап — первичный `draft` нативного
`publication_run`: задание, которое автор получает от `publish.py next RUN`
после принятого research.

**Входы** (`draft_manifest.json`, только пути и sha256): три реальных
запуска с принятым handoff, `article_plan` и review contract v4 —
`bg-tierlist-top-minions` и `bg-season15-overview` (те же запуски и handoff,
что у одноимённых входов T0.1) и `bg-tier1-first-drop`
(`bg-tier1-2026-11-18d`, тир-лист 1-го уровня таверны; среди 10 входов T0.1
нет третьего текста с нативным запуском). Все три — Поля сражений.

**prepare** собирает в `_draft_inputs/<id>/run/` копию запуска на стадии
draft: принятые `sources` и `research` (handoff), последний пакет
`author_context` и `stats-insights.json`, если он был. Исходный запуск только
читается. Рядом — `original-draft.md`, первый черновик реального запуска
(строка «черновик запуска» в таблицах).

**render** вызывает кодом измеряемого worktree `publication_run.next_task` и
`thesis_card` на этой копии (`score_worker.py`, операция `draft_task`) и пишет
`<run>/<id>/01-draft.prompt.md`: постоянная обёртка `SYSTEM`
(`draft_measure.py`) + JSON задания + карточка тезиса. Обе копии кода
читают один и тот же каталог, поэтому пути `inputs` совпадают. Сухая сверка:
задание «до» для `bg-tier1-first-drop` совпало с реальным `next-draft.json`
запуска от 19.11 во всех ключах, кроме путей `inputs`; задания «до» и «после»
различаются только ключом `instructions`.

**score** — эталонным кодом (`--reference-worktree`, один для всех run;
`compare` проверяет это) на ответе агента и на `original-draft.md`:

- метрики T0.3 `text_metrics.measure` (как в `score` переплавки);
- `submit` — проверки `publication_run.submit(stage="draft")`: пустой текст,
  `validate_plan_evidence`, `plan_density_diagnostics` с текстом, запретные
  слова владельца `literal_errors`;
- `факт.` — жёсткие проверки `publication_review.validate_factual`, не
  зависящие от отчёта рецензента: арифметика «счёт/процент», URL вне
  одобренных evidence, новые числа и ID карт вне текста обязательных claims и
  патча. Это то, что заблокирует fact_review при любом отчёте;
- `механика` — ошибки `bg_mechanics_gate` (без досье) для профилей БГ;
- `гейты` — `text_gates.run` с профилем запуска; `подсказки` — число
  `entity_hints` (не ошибки).

**compare** пишет сводку, таблицы по входам, виды нарушений, ключи задания,
которые различаются между run, и вердикт приёмки (первый run → последний):
рост `concrete_share` на каждом входе, `report_leak` (метрика T0.3) = 0 на
каждом входе, сумма `факт.` не растёт. Ошибки механики показаны рядом.

Ограничения: один ответ на вход (разброс модели не измерен); три входа одного
жанра; у черновиков БГ `concrete_share` уже около 0,93–0,95, рост мал на фоне
шума; агент читает `inputs` сам, как в нативном запуске, поэтому объём
прочитанного может различаться; промпт `bg-tier1-first-drop` около 450 КБ.

```powershell
$dm = '<worktree>\editor\evals\live-baseline-2026-11\draft_measure.py'
$out = '<worktree>\build\live-baseline-2026-11'
& $py $dm --out $out prepare
& $py $dm --out $out render --run draft-before --system-worktree <checkout базового кода> --model 'claude-sonnet-5-5 (агент T3 по подписке)'
& $py $dm --out $out render --run draft-after  --system-worktree <checkout финального кода> --model 'claude-sonnet-5-5 (агент T3 по подписке)'
# агенты по RUNNER.md: 01-draft.prompt.md → 01-draft.answer.md
& $py $dm --out $out status --run draft-after
& $py $dm --out $out score --run draft-before --reference-worktree <checkout финального кода>
& $py $dm --out $out score --run draft-after  --reference-worktree <checkout финального кода>
& $py $dm --out $out compare --runs draft-before draft-after
```

Структура: `_draft_inputs/<id>/run/` (копия запуска), `original-draft.md`,
`inputs.lock.json`; `<run>/run.json`; `<run>/<id>/01-draft.prompt.md`,
`01-draft.task.json`, `01-draft.thesis-card.txt`, `status.json`,
`01-draft.answer.md`, `score.json`; `<run>/scores.json|md`;
`compare-<runs>.md|json`.

## Проверка harness

```powershell
cd <worktree>\editor
& $py -m pytest evals\live-baseline-2026-11\test_live_baseline.py evals\live-baseline-2026-11\test_draft_measure.py -q
node --test evals\tests\pairs.test.js
```
