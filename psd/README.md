# PSDTeam — обложки Hearthstone в стиле прайма hs-manacost.ru

`PSDTeam` объединяет арт-дирекшн прайма `hs-manacost.ru` (снятый с 1 629 опубликованных обложек 2020–2023 гг.), карту слоёв актуального мастер-шаблона (`Black_Empire_shablon.psd`), **12 однокомандных шаблонов** с рисованными ассетами Blizzard (`frame-kit`, включая криволинейные цепи `anchor-chains` и однострочную шапку под любой из 11 классов), декодер дек-кодов (`decode-deck`), поиск верифицированных HD-артов и строгий детерминированный гейт качества, оригинальной гаммы, подписей, резкости и композиции (`cover_qc.py`).

## Зависимости и установка PhotoCraft + `extract-hs`

1. Установите [PhotoCraft](https://github.com/storytold/photocraft) (на Windows `C:\Program Files\PhotoCraft\photocraft-cli.exe`, на macOS `/Applications/PhotoCraft.app/Contents/MacOS/photocraft-cli`).
2. Подключите официальный навык PhotoCraft для агентов:
   ```powershell
   npx skills add midasmatterhorn/artcraft-skills --skill photocraft -g -y
   ```
3. Для извлечения живых киартов текущего сезона (`BaconLobby_Keyart_Illustration`), прозрачных `Talking_Heads_*`, королевских лент `RewardBanners`, баблов `Speech_Bubbles_*`, рунических колец и кириллических шрифтов (`BNT85.ttf`) прямо из установленного клиента Hearthstone подключите [`Manacost-Labs/extract-hs`](https://github.com/Manacost-Labs/extract-hs) с `UnityPy` в отдельном `.venv`.
4. Для полного анализа `cover_qc.py` (гамма, резкость, плотность кадра, 3-панельный контрольный лист), кропа и сплит-атласов нужен Python с `Pillow` и `numpy`; базовый парсинг, поиск карт и мост к `photocraft-cli` работают на stdlib.

## Структура модуля

- `references/cover-art-direction.md` — визуальная система прайма Манакоста: 6 жанров, 8 крючков внимания, неприкосновенность шапки (`[389]`/`[391] VIP` + `[354] bg`), полный каталог антипаттернов и **10-пунктовый арт-директорский фильтр приёмки** (качество, гамма, композиция, целостность, актуальность).
- `references/cover-archetypes-cookbook.md` — каталог **12 готовых однокомандных шаблонов** (`01_torn_parchment` … `12_anchor_chains`) с движком рисованных ассетов Blizzard (`frame-kit`), `2×` митрированными рамками, криволинейными цепями/лентами (`_render_curved_ribbon`), мягкими `Screen`-углями (`_render_soft_embers`), лентами `RewardBanners`, широкими баблами `Speech_Bubbles_*` и автодостройкой неба (`headroom_ratio`).
- `templates/01_*.template.json` … `12_*.template.json` — готовые JSON-заготовки всех 12 шаблонов с декларативными chrome-пресетами (`battlegrounds`, `vip-battlegrounds`, `standard-neutral`, либо `"class": "<любой из 11 классов>"` + `"vip"` + `"wild"`) и оригинальной гаммой (`shadow_opacity: 0.08`).
- `scripts/cover_templates.py` — однокомандный сборщик всех 12 шаблонов (`list`, `init <template> --out spec.json`, `check spec.json` — предполётная проверка спеки без PhotoCraft, `sources` — lock исходников с SHA-256, `regress` — визуальная регрессия эталонов из `psd/examples/`, `build spec.json --out-dir out/ --upscale auto`), автоматически подрезающий белые поля артов, достраивающий небо (`headroom_ratio`/`headroom_px`), центрирующий орнаменты с обрезкой альфа-пыли, апскейлящий редкие `< 920 px` арты через живописный `4x_NMKD-Superscale-SP_178000_G` и запускающий PhotoCraft + `cover_qc.py`.
- `references/black-empire-template.md` — полная карта 309 слоёв `Black_Empire_shablon.psd` и переключатели рубрик/классов/режимов.
- `references/extract-hs-client-assets.md` — работа с локальным клиентом Hearthstone через `Manacost-Labs/extract-hs`: карта бандлов, автоопределение Unity, умный `alpha_mode`, сплит-атласы `RGB+Mask` и официальные кириллические шрифты.
- `references/photocraft-masks-and-cutouts.md` — проверенные команды PhotoCraft v0.23.1: правило `painterly`-first vs студийная вырезка, чистка остатков фона, 3D pop-out без швов и экспорт JPEG `4:4:4` без XMP.
- `references/asset-and-screenshot-sourcing.md` — иерархия источников (Уровень 0 клиент → `hearthstone.wiki.gg` с `compute_art_similarity` и реестром водяных знаков → рендеры карт → Blizzard Press / ArtStation).
- `scripts/hs_client_assets.py` — поиск клиента Hearthstone и `extract-hs`, поиск по `index.db` / `index.csv`, извлечение текстур/спрайтов с умной альфой, выгрузка шрифтов и `split-mask`.
- `scripts/photocraft_bridge.py` — поиск `photocraft-cli`, инспекция слоёв PSD/PCRAFT, `validate_recipe` (запрет `blendMode`), `4x_NMKD-Superscale-SP_178000_G` апскейл, экспорт JPEG `4:4:4` (`subsampling=0`, `0 B` XMP) и конвейерная сборка (`compose`).
- `scripts/asset_finder.py` — поиск карт Hearthstone с фильтром живого пула БГ (`--bg-pool-only`, `--race`), декодер актуальных дек-кодов Стандарта/Вольного (`decode-deck`), скачивание HD фулл-артов с визуальной верификацией `compute_art_similarity` (`fetch-art`) и кроп скриншотов (`crop-board`).
- `scripts/cover_qc.py` — детерминированный гейт качества, оригинальной гаммы, резкости и композиции (`1176×597`, `0 B` XMP, `4:4:4` chroma, `sharpness_score`, `dead_space_ratio`, `gamma_audit` против исходников, `Screen`-VFX и целостность шапки в `.pcraft` включая `unexpected_bg_crown_on_ladder`, пиксельный детектор угловых подписей `possible_corner_signature` + реестр водяных знаков/двойных рамок/старых сезонов в `--spec`, 3-панельный `cover_qc_preview.jpg` с пунктирной линией `y=190`).

## Быстрый старт

```powershell
# 1. Проверить PhotoCraft CLI, клиент Hearthstone и extract-hs
python psd/scripts/photocraft_bridge.py find-cli
python psd/scripts/hs_client_assets.py find-game
python psd/scripts/hs_client_assets.py find-extractor

# 2. Найти и выгрузить живые ассеты и шрифты прямо из клиента Hearthstone
python psd/scripts/hs_client_assets.py search --query "BaconLobby|Talking_Heads|RewardBanners|Speech_Bubbles" --min-size 512
python psd/scripts/hs_client_assets.py extract-fonts --out-dir build/cover-work/fonts

# 3. Разобрать дек-код колоды или собрать обложку по одному из 12 шаблонов в 1 команду:
python psd/scripts/asset_finder.py decode-deck "AAEC..."
python psd/scripts/cover_templates.py list
python psd/scripts/cover_templates.py init anchor-chains --out build/cover-work/spec.json
python psd/scripts/cover_templates.py check build/cover-work/spec.json
python psd/scripts/cover_templates.py build build/cover-work/spec.json --out-dir out/cover-demo --master-psd path/to/Black_Empire_shablon.psd

# 4. Ручной запуск полного аудита (качество + гамма + композиция + 3-панельный превью-лист):
python psd/scripts/cover_qc.py out/cover.jpg --genre battlegrounds --pcraft out/cover.pcraft --spec build/cover-work/spec.json --contact-preview out/cover_qc_preview.jpg
```
