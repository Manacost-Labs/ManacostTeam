# PSDTeam — обложки Hearthstone в стиле прайма hs-manacost.ru

`PSDTeam` объединяет арт-дирекшн прайма `hs-manacost.ru` (снятый с 1 629 опубликованных обложек 2020–2023 гг.), карту слоёв актуального мастер-шаблона (`Black_Empire_shablon.psd`), поиск официальных артов/скриншотов и headless-композитинг в **PhotoCraft** (`photocraft-cli`).

## Зависимости и установка PhotoCraft + `extract-hs`

1. Установите [PhotoCraft](https://github.com/storytold/photocraft) (на Windows `C:\Program Files\PhotoCraft\photocraft-cli.exe`, на macOS `/Applications/PhotoCraft.app/Contents/MacOS/photocraft-cli`).
2. Подключите официальный навык PhotoCraft для агентов:
   ```powershell
   npx skills add midasmatterhorn/artcraft-skills --skill photocraft -g -y
   ```
3. Для извлечения живых ассетов, нативных прозрачных спрайтов `Talking_Heads_*`, киартов сезонов и кириллических шрифтов (`BNT85.ttf`) прямо из установленного клиента Hearthstone подключите [`Manacost-Labs/extract-hs`](https://github.com/Manacost-Labs/extract-hs) с `UnityPy` в отдельном `.venv`.
4. Для продвинутого кропа, автообрезки полей, сборки сплит-атласов и метрик `cover_qc.py` желателен Python с `Pillow` (и опционально `numpy`); базовый парсинг, поиск карт/индекса и мост к `photocraft-cli` работают на стандартной библиотеке Python.

## Структура модуля

- `references/cover-art-direction.md` — визуальная система прайма Манакоста: 6 жанров, 8 крючков внимания, запрет подмены фирменных значков (`[354] bg`), запрет лишних рамочных карт и антипаттерны.
- `references/cover-archetypes-cookbook.md` — каталог **9 готовых однокомандных шаблонов** (прорванный пергамент с когтями/шестерёнками, крылатый V-разлом, пролом каменной стены, разлом 4 миров + портал, косой разлом VS, три боевых штандарта, часовая астролябия, доска таверны «Розыск», парящие осколки кристалла) + диегетическая сцена и лупа, а также разбор технических ловушек VFX-спрайт-листов и водяных знаков.
- `templates/01_*.template.json` … `09_*.template.json` — готовые JSON-заготовки всех 9 шаблонов с настроенным chrome-пресетом (`battlegrounds` / `vip-battlegrounds` / `standard-neutral`, значки классов, лианы Вольного) и цветовой палитрой.
- `scripts/cover_templates.py` — однокомандный сборщик всех 9 шаблонов (`list`, `init <template> --out spec.json`, `build spec.json --out-dir out/ --upscale auto`), автоматически подрезающий белые поля артов, апскейлящий низкоразрешённые 512px арты в `4×` через GPU `realesrgan-ncnn-vulkan` (`realesrgan-x4plus`), рисующий `2×` supersampled швы и запускающий PhotoCraft + `cover_qc.py`.
- `references/black-empire-template.md` — полная карта 309 слоёв `Black_Empire_shablon.psd` и переключатели рубрик/классов/режимов.
- `references/extract-hs-client-assets.md` — работа с локальным клиентом Hearthstone через `Manacost-Labs/extract-hs`: карта бандлов, автоопределение Unity, умный `alpha_mode`, сплит-атласы `RGB+Mask` и официальные кириллические шрифты.
- `references/photocraft-masks-and-cutouts.md` — проверенные команды PhotoCraft v0.23.1: маски, вырезка персонажей, очистка сложных фонов, бесшовный 3D-выход за рамку, экспорт без XMP-раздувания.
- `references/asset-and-screenshot-sourcing.md` — иерархия источников от живого клиента Hearthstone (Уровень 0) до `hearthstone.wiki.gg`, `art.hearthstonejson.com`, Blizzard Press и ArtStation.
- `scripts/hs_client_assets.py` — поиск клиента Hearthstone и `extract-hs`, поиск по `index.db` / `index.csv`, извлечение текстур/спрайтов с умной альфой, выгрузка кириллических шрифтов и сборка сплит-масок (`split-mask`).
- `scripts/photocraft_bridge.py` — поиск `photocraft-cli`, инспекция слоёв PSD/PCRAFT, конвейерная вырезка (`cutout`) и сборка обложек по JSON-рецепту (`compose`).
- `scripts/asset_finder.py` — поиск карт Hearthstone (`ruRU`/`enUS`), скачивание фулл-артов с автообрезкой белых рамок (`fetch-art`) и безопасный кроп игровых скриншотов (`crop-board`).
- `scripts/cover_qc.py` — детерминированный контроль качества готовой обложки (`1176×597`, вес, отсутствие XMP-мусора, цветовой клэш, насыщенность, превью-лента).

## Быстрый старт

```powershell
# 1. Проверить PhotoCraft CLI, клиент Hearthstone и extract-hs
python psd/scripts/photocraft_bridge.py find-cli
python psd/scripts/hs_client_assets.py find-game
python psd/scripts/hs_client_assets.py find-extractor

# 2. Найти и выгрузить живые ассеты и шрифты прямо из клиента Hearthstone
python psd/scripts/hs_client_assets.py search --query "BaconLobby|Talking_Heads|ChapterArt" --min-size 512
python psd/scripts/hs_client_assets.py extract --bundle "initial_base_global-8411aad9-texture-36.unity3d" --match "Talking_Heads|ChapterArt" --out-dir build/cover-work/client --contact-sheet build/cover-work/client_sheet.jpg
python psd/scripts/hs_client_assets.py extract-fonts --out-dir build/cover-work/fonts

# 3. Быстро собрать обложку из одного из 9 сохранённых шаблонов в 1 команду:
python psd/scripts/cover_templates.py list
python psd/scripts/cover_templates.py init diagonal-clash --out build/cover-work/spec.json
python psd/scripts/cover_templates.py build build/cover-work/spec.json --out-dir out/cover-demo --master-psd path/to/Black_Empire_shablon.psd

# Или собрать кастомный рецепт поверх Black_Empire_shablon.psd (сохраняя фирменную шапку и [354] bg!) и проверить качество:
python psd/scripts/photocraft_bridge.py compose recipe.json --out-pcraft out/cover.pcraft --out-png out/cover.png --out-jpg out/cover.jpg
python psd/scripts/cover_qc.py out/cover.jpg --genre battlegrounds --contact-preview out/cover_qc_preview.jpg
```
