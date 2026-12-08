---
name: psd-team
description: "Обложки статей Hearthstone и Полей сражений (1176×597) в стиле прайма hs-manacost.ru через PhotoCraft, мастер-шаблон PSD и клиент Hearthstone (extract-hs): 12 шаблонов (`cover_templates.py`, включая криволинейные цепи `anchor-chains`, однострочную шапку под любой из 11 классов и автодостройку неба `headroom_ratio`), декодер колод (`decode-deck`), рисованные ассеты Blizzard (`frame-kit`) и строгий аудит качества, оригинальной гаммы, подписей, композиции и целостности (`cover_qc.py` + 10-пунктовая визуальная приёмка)."
metadata:
  version: "1.9.0"
---

# PSDTeam

Создавай оригинальные, резкие и цельные редакционные обложки `1176×597` в стиле прайма `hs-manacost.ru` через headless **PhotoCraft** (`photocraft-cli` и навык `photocraft`: `npx skills add midasmatterhorn/artcraft-skills --skill photocraft`) + живые игровые ассеты из локального клиента Hearthstone через [`Manacost-Labs/extract-hs`](https://github.com/Manacost-Labs/extract-hs) поверх актуального мастер-шаблона PSD (`Black_Empire_shablon.psd`).

## Обязательные материалы перед работой

Прочитай из корня пакета:
1. [cover-art-direction.md](references/cover-art-direction.md) — 6 жанровых языков, 8 крючков внимания, неприкосновенность фирменной шапки (`[389] логотип манакост` / `[391] VIP` + `[354] bg` / значки классов), полный каталог антипаттернов и **10-пунктовый арт-директорский фильтр приёмки** (качество, гамма, композиция, целостность, актуальность).
2. [cover-archetypes-cookbook.md](references/cover-archetypes-cookbook.md) — **каталог 12 однокомандных шаблонов (`scripts/cover_templates.py` + `templates/*.template.json`)** — включая **`12_anchor_chains`** (криволинейные якорные цепи/S-дуги Blizzard + 3 полноростовых героя + мягкие `Screen`-искры), однострочную шапку 11 классов (`"chrome": {"class": "warrior", "vip": false, "wild": false}`), автодостройку неба (`headroom_ratio`) и протокол авторских уникальных обложек.
3. [black-empire-template.md](references/black-empire-template.md) — карта 309 слоёв `Black_Empire_shablon.psd` (шапка `MANACOST`/`VIP`, 11 классов + 7 рун ДК, 15 значков режимов включая `[354] bg`, флаги `[326]`, лианы Вольного, пресеты `[11]`, `[123]`, `[200]`, `[267]`).
4. [extract-hs-client-assets.md](references/extract-hs-client-assets.md) — выгрузка живых киартов текущего сезона (`BaconLobby_Keyart_Illustration` `2048×2048`), нативно прозрачных `Talking_Heads_*`, `2:1` интерьеров (`PETFX_*_EndOfGameBackground*`), лент `RewardBanners`, пергамента, шестерёнок, рамок героев и официальных кириллических шрифтов (`BNT85.ttf`, `Belwe.ttf`) через `scripts/hs_client_assets.py`.
5. [photocraft-masks-and-cutouts.md](references/photocraft-masks-and-cutouts.md) — правило «сначала бесшовный живописный `painterly`-бленд, и только при чистом силуэте — студийная вырезка», чистка островов и остатков фона (полки/бочки), запрет `Outer Glow` поверх брака, «Лупа эксперта» и экспорт `4:4:4` без 11,6 МБ XMP.
6. [asset-and-screenshot-sourcing.md](references/asset-and-screenshot-sourcing.md) — иерархия источников (Уровень 0: живой клиент Hearthstone → Уровень 1: `hearthstone.wiki.gg` с `compute_art_similarity` и **списком водяных знаков художников** → Уровень 2: рендеры карт только для рубрик обзора → Blizzard Press / ArtStation) и выбор живописного GPU-апскейлера `4x_NMKD-Superscale-SP_178000_G`.

## Пять обязательных столпов проверки (до сдачи обложки!)

Ни одна обложка не считается готовой, пока не пройдены **все 5 столпов** (и машинными проверками `cover_qc.py`, и визуально глазами на **100% зуме**):

1. **Качество и резкость исходников:**
   - Главные герои (`center`, `hero`, `portal`, крупные фланги) — нативные студийные арты `>= 1000 px` (минимум `800 px`) единого класса чёткости. Не смешивай размытый `512px` рядом с нативным `3000px` без апскейла!
   - Если нужен апскейл (`< 920 px`), используй строго живописную модель `4x_NMKD-Superscale-SP_178000_G` (`--upscale auto`), а не «пластиковый» `realesrgan-x4plus`.
   - Итоговый JPEG — строго `1176×597`, полный цвет **`4:4:4` (`subsampling=0`, `quality=95`)**, `0 B` XMP (`--metadata none`), без POT-полос и без водяных знаков (`ALEXHORLEYART.COM`, `HORLEY`, `HIVE`, `CAROLINE GARIBA`, `DAN SCOTT`).
2. **Оригинальная гамма художника (Закон нулевой вуали):**
   - Исходный арт проходит с `contrast=1.0`, `color=1.0`; нижняя тень `[283]` — не выше `opacity: 0.08`, сцена шаблона всегда строго **под** `[283]`.
   - Все VFX/искры/блики — строго `"blend": "Screen"` (валидатор `validate_recipe` жёстко запрещает ошибочный ключ `blendMode`).
   - Сверяй `gamma_audit` в `cover_qc.py --spec`: ноль молочной вуали (`milky_veil_detected`), ноль просадки насыщенности (`gamma_saturation_drop`), ноль затемнения героев (`gamma_darkening_drift`) и ноль перенасыщения (`gamma_oversaturation`).
3. **Композиция, плотность и динамика кадра:**
   - Кадр работает плотно от края до края — **ноль пустых размытых пустот (`dead_space_ratio < 45%`)**, никаких мелких кружочков или сжатых плашек посреди 65% пустого размытого фона.
   - **Никаких двойных внутренних рамок** (`gold_frame: false`, `dragon_corners: false`) внутри сезонной рамки `[291] рамка-империя`.
   - Фирменная шапка (`[389] логотип манакост` или `[391] VIP` + `[354] bg` для БГ) неприкосновенна и **никогда не перекрывает глаза и лица героев** (лица строго ниже `y = 185`).
   - Живая динамика и выразительность: для обзоров меты (`11_speech_hero`) — энергичный многоперсонажный киарт текущего сезона, а не скучный статичный портрет.
4. **Целостность картины, стыков, эпохи стиля и типографики на 100% зуме:**
   - Единый стиль металла, света и художественной эпохи: не смешивай комиксную обводку 2013 года (`Southsea Captain`) рядом с современной живописью 2025–2026 годов; используй цельнометаллические митрированные рамки `2×`, криволинейные цепи Blizzard (`_render_curved_ribbon` с тёмной канавкой-тенью, чтобы стык двух артов не просвечивал сквозь звенья) и **ровно один** отцентрированный орнамент на Т-стыке (`_stamp_ornament` автоматически срезает пыльную альфу `>= 40`; запрещено сажать круглую заклёпку под щит-самоцвет!).
   - Для искр и углей запрещены плоские прямоугольные чёрточки `ImageDraw.line` — используй только мягкие радиальные `2×` `Screen`-угли (`_render_soft_embers`) или вырезанные ячейки Blizzard VFX (`slice-vfx`).
   - Никаких рваных нейровырезок, кусков фоновых полок/бочек, обрубленных по воздуху рук/крыльев или двойного «призрачного» наложения двух лиц/рей/фаерболов на шве (при нехватке неба над головой центрального героя используй встроенный `headroom_ratio` / `headroom_px` в слоте вместо повторения того же арта вторым слоем!).
   - На лентах `RewardBanners` (`06`) текст строго по центру центральной бархатной полосы (выше нижних завитков) с **единым согласованным кеглем** по всем трём лентам; в баблах `Speech_Bubbles_*` (`11`) текст строго по центру светлого овала без касания чёрного контура.
5. **Актуальность сезона, живой пул и авторская уникальность:**
   - Для Полей сражений перед выбором карт обязательно сверяй живой пул (`asset_finder.py search "*" --bg-pool-only --race <ТИП>`) и актуальные композиции (`community_sources.py stats-bundle --mode battlegrounds`).
   - Для Стандарта и Вольного сначала доставай живой лист колоды (`community_sources.py stats-bundle --mode standard|wild`) и декодируй дек-код одной командой `python scripts/asset_finder.py decode-deck "<AAEC...>"` — никогда не ставь на обложку карты из прошлогодних версий архетипа!
   - Киарт лобби — строго `BaconLobby_Keyart_Illustration` текущего патча (никогда не ставь киарты и выбывшие карты прошлых сезонов).
   - **Режим авторской уникальной обложки:** не клонируй один и тот же 5-панельный шаблон на все колоды подряд. Подбирай тематический реквизит из клиента Hearthstone (`07br_CIP_Chains` для пиратов/побега, рунический зодиак для комбо/времени, рваный пергамент для зверей) и используй полноростовые криволинейные композиции (`anchor-chains`, `torn-parchment`, `cutout-diorama`).

## Рабочий цикл (с обязательной самопроверкой и автодоработкой)

1. **Инспекция окружения (только на чтение):**
   ```powershell
   python scripts/photocraft_bridge.py find-cli
   python scripts/hs_client_assets.py find-game
   python scripts/hs_client_assets.py find-extractor
   ```
   Никогда не перезаписывай исходный `Black_Empire_shablon.psd`.
2. **Подбор и верификация исходников:**
   - Для колод Стандарта/Вольного: `python scripts/asset_finder.py decode-deck "<AAEC...>"` → выбери 3–5 ключевых карт одной современной художественной эпохи.
   - Приоритет №1 — локальный клиент (`hs_client_assets.py search` / `extract --alpha auto --contact-sheet` / `extract-fonts` / `split-mask`).
   - Для карт с `hearthstone.wiki.gg`: `asset_finder.py search --bg-pool-only` → `asset_finder.py fetch-art <CARD_ID> --en-name "<Name>" --trim-letterbox` (с автопроверкой сходства `compute_art_similarity` против эталона `512x/<CARD_ID>.jpg`).
   - Для VFX-спрайт-листов (`FX_lightning_*`, `RLKFX_*`) всегда вырезай **одну** ячейку (`photocraft_bridge.py slice-vfx`), никогда не клей сетку целиком.
   - Перед сборкой проверь выбранные арты глазами на наличие водяных знаков/подписей по углам (в том числе монограмм художников вроде `CAP_107`) и пропиши `crop_bottom`/`crop_right`.
3. **Однокомандная сборка по 12 шаблонам (или кастомный рецепт PhotoCraft):**
   ```powershell
   python scripts/cover_templates.py list
   python scripts/cover_templates.py init anchor-chains --out work/spec.json
   python scripts/cover_templates.py check work/spec.json
   python scripts/cover_templates.py build work/spec.json --out-dir out/my-cover --master-psd path/to/Black_Empire_shablon.psd
   ```
   **Предполётная проверка `check` (секунды, без PhotoCraft)** запускай после каждой правки спеки, до сборки. `build` сам вызывает её и останавливается на любом `fail`. Она ловит то, на чём сборка падает, что молча игнорирует или что `cover_qc.py` видит только после долгого рендера: незаполненные `PATH_TO_*`/`OPTIONAL_*` и отсутствующие файлы (`placeholder_path`, `missing_source_file`), пропущенные обязательные слоты (`missing_required_slot`), опечатки и устаревшие имена опций и слотов (`unknown_option_key`, `unknown_slot_key`), неизвестные класс, режим или ключ шапки (`unknown_chrome_class`, `unknown_chrome_mode`, `unknown_chrome_key`), предсказанную шапку (`predicted_bg_crown_on_ladder`, `predicted_missing_bg_crown`, `predicted_missing_brand_header`), тень `[283]` выше `0.08` (`zero_veil_shadow`) и аудит исходников из `cover_qc.py` (разрешение, водяные знаки, старый киарт, подмена гаммы). `--strict` делает предупреждения блокирующими.
   Пути в спеке можно писать через `${PSD_COVER_BANK}` (банк артов) и `${PSD_MASTER_PSD}` (мастер-PSD). Значения берутся из переменных окружения, а без них — из путей по умолчанию на этой машине.
   Готовую обложку, которую стоит сохранить как эталон, клади в банк: `sources ... --lock ... --write` фиксирует SHA-256 исходников и команды их восстановления, а `regress` после правок кода пересобирает эталоны и показывает карту отличий (`*_diff.jpg`).
   Доступны **12 шаблонов**: `torn-parchment`, `winged-v`, `shattered-breach`, `quad-portal`, `diagonal-clash`, `triptych-banners`, `arcane-astrolabe`, `tavern-wanted`, `prism-shards`, `cutout-diorama`, `speech-hero`, **`anchor-chains`**. Шапка задаётся декларативно: `chrome.mode` (`battlegrounds` / `vip-battlegrounds` / `standard-neutral`) или `chrome.class` (любой из 11 классов + `"vip": true/false` + `"wild": true/false`).
4. **Автоматический технический гейт (`cover_qc.py`):**
   `cover_templates.py build` автоматически запускает `cover_qc.py` с `--pcraft`, `--spec` и `--contact-preview` (3-панельный лист: полный кадр `1176×597`, карточка ленты `356×181` и `1.45×` лупа шапки с пунктирной линией безопасного зазора `y=190`). Для кастомных рецептов запускай вручную:
   ```powershell
   python scripts/cover_qc.py out/cover.jpg --genre <жанр> --pcraft out/cover.pcraft --spec work/spec.json --contact-preview out/cover_qc_preview.jpg
   ```
   Разбери **каждый** `FAIL` и `WARN` (`vfx_normal_blend`, `missing_brand_header`, `missing_bg_crown`, `unexpected_bg_crown_on_ladder`, `chroma_subsampling_420`, `blurry_cover_detail`, `excessive_empty_void`, `milky_veil_detected`, `gamma_saturation_drop`, `gamma_darkening_drift`, `gamma_override_tamper`, `double_inner_frame`, `potential_watermark_uncropped`, `possible_corner_signature`, `stale_season_keyart`, `mixed_res_blur_contrast`, `low_res_center_art`).
5. **Обязательный визуальный аудит глазами на 100% зуме + цикл исправления:**
   - **Никогда не доверяй слепо зелёному `PASS` и не сдавай обложку не глядя!**
   - Открой **итоговый `cover.jpg` и `cover_qc_preview.jpg`** (полный кадр + карточка `356×181` + лупа шапки), пройди все **10 вопросов** из [cover-art-direction.md](references/cover-art-direction.md).
   - Если виден хоть один дефект (съехавший текст, обрезанный персонаж, пустота, мутность, следы фона на вырезке, смещённая гамма, скучная поза, чужой сезон, перекрытое короной лицо) — **исправь спеку/код и пересобери до визуального просмотра исправленного кадра**, не оправдывая дефект в ответе пользователю.

## Границы и терминология

- Не выдумывай карты и героев через генеративный AI вместо официального арта Hearthstone.
- Для Полей сражений на любых подписях, лентах и в брифах соблюдай терминологию Манакоста: только «тип существ», «стол», «таверна», «Поля сражений» (без «племён», «рас», «доски», «лавки»).
- Не складывай бинарные PSD, извлечённые игровые ассеты/шрифты и пользовательские обложки в Git-репозиторий.
