---
name: psd-team
description: "Обложки статей Hearthstone и Полей сражений (1176×597) в стиле прайма hs-manacost.ru через PhotoCraft, мастер-шаблон PSD и извлечение ассетов из клиента Hearthstone (extract-hs): арт-дирекшн, маски, вырезка, порталы/разломы и 3D pop-out."
metadata:
  version: "1.2.0"
---

# PSDTeam

Создавай оригинальные и чистые редакционные обложки `1176×597` в стиле прайма `hs-manacost.ru` через headless **PhotoCraft** (`photocraft-cli` и навык `photocraft`: `npx skills add midasmatterhorn/artcraft-skills --skill photocraft`) + живые игровые ассеты из локального клиента Hearthstone через [`Manacost-Labs/extract-hs`](https://github.com/Manacost-Labs/extract-hs) поверх актуального мастер-шаблона PSD (`Black_Empire_shablon.psd`).

## Обязательные материалы перед работой

Прочитай из корня пакета:
1. [cover-art-direction.md](references/cover-art-direction.md) — 6 жанровых языков, 8 крючков внимания, неприкосновенность фирменной шапки (`[389] логотип манакост` + `[354] bg` / значки классов), запрет рамочных карт с текстом на обычных обложках, запрет «скучного фона + двух персонажей по краям» и **6-пунктовый визуальный фильтр приёмки**.
2. [black-empire-template.md](references/black-empire-template.md) — карта 309 слоёв `Black_Empire_shablon.psd` (шапка `MANACOST`/`VIP`, 11 классов + 7 рун ДК, 15 значков режимов включая `[354] bg`, флаги `[326]`, лианы Вольного, пресеты `[11] обзор лег`, `[123] лучшие карты поля`, `[200]`, `[267] косой срез`).
3. [extract-hs-client-assets.md](references/extract-hs-client-assets.md) — выгрузка живых киартов сезонов (`BaconLobby_Keyart_Illustration`), нативно прозрачных `Talking_Heads_*`, `2:1` интерьеров (`PETFX_*_EndOfGameBackground*`), рамок героев (`Hero_*_CM_Frame`), сплит-атласов `RGB+Mask` и официальных кириллических шрифтов (`BNT85.ttf`, `Belwe.ttf`) через `scripts/hs_client_assets.py`.
4. [photocraft-masks-and-cutouts.md](references/photocraft-masks-and-cutouts.md) — 4-уровневая лестница чистоты вырезки, очистка островов и деконтаминация краёв, запрет маскировать брак жирным `Outer Glow`, технология «Лупы эксперта» и экспорт без 11,6 МБ XMP.
5. [asset-and-screenshot-sourcing.md](references/asset-and-screenshot-sourcing.md) — полная иерархия источников (Уровень 0: клиент Hearthstone → Уровень 1: `hearthstone.wiki.gg` → Уровень 2: рендеры карт для рубрик обзора → Blizzard Press / ArtStation).

## Рабочий цикл

1. **Концепт и фирменный стиль Манакоста (до единого пикселя).**
   - Выбери **сильную графическую идею** без мёртвых пустот: 4-панельный диагональный разлом + живой центральный портал/медальон, порванный пергамент с выходом героя, сплит-арт с диегетическим фреймом героя, «Лупа эксперта» (`[8]`) только для рубрик обзора конкретных карт. **Никогда не делай «скучный пустой фон + два стоящих персонажа по краям» и не ставь рамочные карты с текстом на обычные обложки.**
   - **Никогда не убирай и не подменяй фирменные значки шаблона** (`[354] bg` золотая корона БГ, `[389] логотип манакост`, значки классов `[386]`).
   - Убедись, что герои и арты принадлежат именно актуальному сезону/патчу.
2. **Инспекция мастер-шаблона и клиента Hearthstone (только на чтение).**
   ```powershell
   python scripts/photocraft_bridge.py find-cli
   python scripts/photocraft_bridge.py inspect path/to/Black_Empire_shablon.psd --max-depth 2
   python scripts/hs_client_assets.py find-game
   python scripts/hs_client_assets.py find-extractor
   ```
   Никогда не перезаписывай исходный PSD.
3. **Сбор исходников (Приоритет №1 — живой клиент Hearthstone через `extract-hs`).**
   - Ищи и выгружай чистые ассеты с умным `--alpha auto` (сбрасывает шейдерную `mask`-альфу в RGB и сохраняет нативную `transparent`-альфу в RGBA) и **обязательно смотри контакт-лист глазами**:
     ```powershell
     python scripts/hs_client_assets.py search --query "BaconLobby|Talking_Heads|ChapterArt" --min-size 512
     python scripts/hs_client_assets.py extract --bundle "initial_base_global-8411aad9-texture-36.unity3d" --match "Talking_Heads|ChapterArt" --out-dir work/client --contact-sheet work/client_sheet.jpg
     python scripts/hs_client_assets.py extract-fonts --out-dir work/fonts
     ```
   - Различай `Talking_Heads_*` с **жёстким силуэтом** (`37-2_TalkingHead_Thorim`, `Talking_Heads_YSHAARJ`) и с **кистевой виньеткой** (`Talking_Heads_NZOTH/CTHUN/YOGGSARON` — обрезай 10–14% краёв и мягко растушёвывай внутри цветной панели, чтобы не было вертикальных швов!).
   - Если нужен внешний фулл-арт или вырезка: `asset_finder.py` → `photocraft_bridge.py cutout --engine auto --trim-letterbox --clean-islands --decontaminate --trim-alpha --qc-sheet work/hero_qc.jpg`.
4. **Сборка в мастер-шаблоне через PhotoCraft.**
   - Для 3D pop-out поверх `[291] рамка-империя`: дублируй слой выше `291`, **сними стили `layer.layerStyle.replace {"effects": []}`** и ограничивай маску только верхней планкой рамки (`x >= 28`, `x <= 1148`), чтобы не возникало ступеньки на вертикальном борте.
   - Собери и экспортируй с `--metadata none`:
     `python scripts/photocraft_bridge.py compose recipe.json --out-pcraft out/cover.pcraft --out-png out/cover.png --out-jpg out/cover.jpg --out-psd out/cover.psd`.
5. **Технический QC + строгая визуальная приёмка (6 вопросов).**
   - Прогони `python scripts/cover_qc.py out/cover.jpg --genre <жанр> --contact-preview out/qc_preview.jpg`.
   - **Не доверяй слепо зелёному `PASS`:** открой `out/qc_preview.jpg` и полный кадр глазами на 100% зуме и проверь все 6 вопросов из `cover-art-direction.md` (фирменная шапка `[354] bg`/`[389]`, отсутствие «скучного фона + двух персонажей», отсутствие вертикальных швов склейки, плотный свет, читаемость в `356×181`).

## Границы и терминология

- Не выдумывай карты и героев через генеративный AI вместо официального арта Hearthstone.
- Для Полей сражений на любых подписях и в брифах соблюдай терминологию Манакоста: только «тип существ», «стол», «таверна», «Поля сражений» (без «племён», «рас», «доски», «лавки»).
- Не складывай бинарные PSD, извлечённые игровые ассеты/шрифты и пользовательские обложки в Git-репозиторий.
