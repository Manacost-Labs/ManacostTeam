---
name: psd-team
description: "Обложки статей Hearthstone и Полей сражений (1176×597) в стиле прайма hs-manacost.ru через PhotoCraft, мастер-шаблон PSD и клиент Hearthstone (extract-hs): 9 готовых однокомандных шаблонов (`cover_templates.py`), маски, вырезка, порталы/разломы и 3D pop-out."
metadata:
  version: "1.4.2"
---

# PSDTeam

Создавай оригинальные и чистые редакционные обложки `1176×597` в стиле прайма `hs-manacost.ru` через headless **PhotoCraft** (`photocraft-cli` и навык `photocraft`: `npx skills add midasmatterhorn/artcraft-skills --skill photocraft`) + живые игровые ассеты из локального клиента Hearthstone через [`Manacost-Labs/extract-hs`](https://github.com/Manacost-Labs/extract-hs) поверх актуального мастер-шаблона PSD (`Black_Empire_shablon.psd`).

## Обязательные материалы перед работой

Прочитай из корня пакета:
1. [cover-art-direction.md](references/cover-art-direction.md) — 6 жанровых языков, 8 крючков внимания, неприкосновенность фирменной шапки (`[389] логотип манакост` + `[354] bg` / значки классов), запрет рамочных карт с текстом на обычных обложках, запрет «скучного фона + двух персонажей по краям» и **6-пунктовый визуальный фильтр приёмки**.
2. [cover-archetypes-cookbook.md](references/cover-archetypes-cookbook.md) — **каталог 9 однокомандных шаблонов (`scripts/cover_templates.py` + `templates/*.template.json`)** и 2 специальных сценарных форматов (Прорванный пергамент с когтями/шестерёнками, Крылатый V-разлом, Пролом каменной стены, Разлом 4 миров + портал, Косой разлом VS, Три боевых штандарта, Часовая астролябия, Доска таверны «Розыск», Парящие осколки кристалла, Единая диегетическая сцена, Лупа эксперта) с правилом анти-повтора и разбором технических ловушек VFX-спрайт-листов и водяных знаков.
3. [black-empire-template.md](references/black-empire-template.md) — карта 309 слоёв `Black_Empire_shablon.psd` (шапка `MANACOST`/`VIP`, 11 классов + 7 рун ДК, 15 значков режимов включая `[354] bg`, флаги `[326]`, лианы Вольного, пресеты `[11] обзор лег`, `[123] лучшие карты поля`, `[200]`, `[267] косой срез`).
4. [extract-hs-client-assets.md](references/extract-hs-client-assets.md) — выгрузка живых киартов сезонов (`BaconLobby_Keyart_Illustration`), нативно прозрачных `Talking_Heads_*`, `2:1` интерьеров (`PETFX_*_EndOfGameBackground*`), пергамента (`AdventureDungeonCrawl_Paper`), шестерёнок, рамок героев (`Hero_*_CM_Frame`), сплит-атласов `RGB+Mask` и официальных кириллических шрифтов (`BNT85.ttf`, `Belwe.ttf`) через `scripts/hs_client_assets.py`.
5. [photocraft-masks-and-cutouts.md](references/photocraft-masks-and-cutouts.md) — 4-уровневая лестница чистоты вырезки, очистка островов и деконтаминация краёв, запрет маскировать брак жирным `Outer Glow`, технология «Лупы эксперта» и экспорт без 11,6 МБ XMP.
6. [asset-and-screenshot-sourcing.md](references/asset-and-screenshot-sourcing.md) — полная иерархия источников (Уровень 0: клиент Hearthstone → Уровень 1: `hearthstone.wiki.gg` с проверкой водяных знаков → Уровень 2: рендеры карт для рубрик обзора → Blizzard Press / ArtStation).

## Рабочий цикл

1. **Выбор свежего архетипа и фирменный стиль Манакоста (до единого пикселя).**
   - Выбери один из **6 архетипов** в `cover-archetypes-cookbook.md` строго под механику стратегии/статьи (не повторяй панельную нарезку на всех материалах подряд — чередуй прорванный пергамент, единую сцену, крылатый V-разлом, пролом, портал).
   - **Никогда не убирай и не подменяй фирменные значки шаблона** (`[354] bg` золотая корона БГ, `[389] логотип манакост`, значки классов `[386]`) и **не ставь рамочные карты с текстом на обычные обложки**.
   - Убедись, что герои и арты принадлежат актуальному сезону/патчу и не содержат водяных знаков художников (`ALEXHORLEYART.COM`, `HIVE` и т.п.). Для обложек **Полей сражений** перед выбором карт обязательно сверяй живой пул (`python scripts/asset_finder.py search "*" --bg-pool-only --race <ТИП>`) и актуальные меты сезона (`community_sources.py stats-bundle --mode battlegrounds`) — **никогда не ставь выбывшие/ротированные карты прошлых сезонов ради высокого разрешения**.
2. **Инспекция мастер-шаблона и клиента Hearthstone (только на чтение).**
   ```powershell
   python scripts/photocraft_bridge.py find-cli
   python scripts/photocraft_bridge.py inspect path/to/Black_Empire_shablon.psd --max-depth 2
   python scripts/hs_client_assets.py find-game
   python scripts/hs_client_assets.py find-extractor
   ```
   Никогда не перезаписывай исходный PSD.
3. **Сбор исходников и процедурная подготовка слоёв.**
   - Приоритет №1 — клиент Hearthstone (`hs_client_assets.py search` / `extract --alpha auto --contact-sheet` / `extract-fonts` / `split-mask`).
   - Для **Архетипа 1 («Прорванный пергамент»)** сгенерируй органическую волокнистую маску разрыва с белой бахромой, тенью, шестерёнками и (при необходимости) когтевыми прорезами:
     ```powershell
     python scripts/photocraft_bridge.py torn-parchment --parchment work/Parchment_DungeonCrawl.png --gear work/Gear_Bronze_A.png --claw-rips --glow-color "#38bdf8" --out work/torn_parchment.png
     ```
   - **Для VFX-спрайт-листов из клиента** (`FX_lightning_purple.png`, `RLKFX_TheScourge_Token_Cracks.png` и др.) обязательно вырезай **одну** ячейку (никогда не клей сетку целиком!):
     ```powershell
     python scripts/photocraft_bridge.py slice-vfx work/FX_lightning_purple.png --cols 3 --rows 2 --col 0 --row 0 --tint "#46d2ff" --out work/arc_0.png
     ```
   - Если нужен внешний фулл-арт или вырезка: `asset_finder.py` → `photocraft_bridge.py cutout --engine auto --trim-letterbox --clean-islands --decontaminate --trim-alpha --qc-sheet work/hero_qc.jpg`.
4. **Быстрая однокомандная сборка по 9 сохранённым шаблонам (или кастомный рецепт PhotoCraft).**
   - Посмотреть все 9 готовых шаблонов и их слоты:
     ```powershell
     python scripts/cover_templates.py list
     python scripts/cover_templates.py init torn-parchment --out work/spec.json
     python scripts/cover_templates.py build work/spec.json --out-dir out/my-cover --master-psd path/to/Black_Empire_shablon.psd
     ```
     Доступны 9 шаблонов: `torn-parchment`, `winged-v`, `shattered-breach`, `quad-portal`, `diagonal-clash`, `triptych-banners`, `arcane-astrolabe`, `tavern-wanted`, `prism-shards`. Приоритет №1 для артов — **нативные студийные `1024–4677 px` исходники** с `hearthstone.wiki.gg` (`asset_finder.py fetch-art` обходит страницы `Battlegrounds/<Card>` + `<Card>` и автоматически проверяет каждого кандидата через `compute_art_similarity` против эталона `512x/<card_id>.jpg`, отсекая чужие карты по похожему имени), а для фонов — нативные `2048px` текстуры из клиента Hearthstone (`TheBox_Table`, `PETFX_*_EndOfGameBackground`). Все 9 шаблонов сохраняют **оригинальную гамму художника без вуалей (`contrast=1.0`, `color=1.0`, без дымки/бликов/засветов поверх персонажей, `[283] opacity=0.08`)**, ставят VFX-слои строго в `"blend": "Screen"` (валидатор `validate_recipe` жёстко запрещает ошибочный ключ `blendMode`), для редких `512px`-карт используют живописную GPU-модель `4x_NMKD-Superscale-SP_178000_G`, и экспортируют чёткий JPEG `4:4:4` (`subsampling=0`) без XMP.
   - Для кастомной композиции и 3D pop-out поверх `[291] рамка-империя`: дублируй слой выше `291`, **сними стили `layer.layerStyle.replace {"effects": []}`** и ограничивай маску только верхней планкой рамки (`x >= 28`, `x <= 1148`), затем экспортируй с `--metadata none`:
     `python scripts/photocraft_bridge.py compose recipe.json --out-pcraft out/cover.pcraft --out-png out/cover.png --out-jpg out/cover.jpg --out-psd out/cover.psd`.
5. **Технический QC + строгая визуальная приёмка (6 вопросов).**
   - `cover_templates.py build` автоматически прогоняет `cover_qc.py` с `--pcraft` и `--spec`: проверяет `1176×597`, ноль XMP, все VFX-слои на режим `Screen` (ни одного `Normal`!) и разрешение каждого геройского слота (предупреждает, если в центре остался `< 800 px`). Для кастомных сборок запускай вручную:
     `python scripts/cover_qc.py out/cover.jpg --genre <жанр> --pcraft out/cover.pcraft --spec work/spec.json --contact-preview out/qc_preview.jpg`.
   - **Не доверяй слепо зелёному `PASS`:** открой `out/qc_preview.jpg` и полный кадр глазами на 100% зуме и проверь все 6 вопросов из `cover-art-direction.md`.

## Границы и терминология

- Не выдумывай карты и героев через генеративный AI вместо официального арта Hearthstone.
- Для Полей сражений на любых подписях и в брифах соблюдай терминологию Манакоста: только «тип существ», «стол», «таверна», «Поля сражений» (без «племён», «рас», «доски», «лавки»).
- Не складывай бинарные PSD, извлечённые игровые ассеты/шрифты и пользовательские обложки в Git-репозиторий.
