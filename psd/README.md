# PSDTeam — обложки Hearthstone в стиле прайма hs-manacost.ru

`PSDTeam` объединяет арт-дирекшн прайма `hs-manacost.ru` (снятый с 1 629 опубликованных обложек 2020–2023 гг.), карту слоёв актуального мастер-шаблона (`Black_Empire_shablon.psd`), поиск официальных артов/скриншотов и headless-композитинг в **PhotoCraft** (`photocraft-cli`).

## Зависимости и установка PhotoCraft

1. Установите [PhotoCraft](https://github.com/storytold/photocraft) (на Windows `C:\Program Files\PhotoCraft\photocraft-cli.exe`, на macOS `/Applications/PhotoCraft.app/Contents/MacOS/photocraft-cli`).
2. Подключите официальный навык PhotoCraft для агентов:
   ```powershell
   npx skills add midasmatterhorn/artcraft-skills --skill photocraft -g -y
   ```
3. Для продвинутого кропа, автообрезки белых полей и метрик `cover_qc.py` желателен Python с `Pillow` (и опционально `numpy`); базовый парсинг, поиск карт и мост к `photocraft-cli` работают на стандартной библиотеке Python.

## Структура модуля

- `references/cover-art-direction.md` — визуальная система прайма Манакоста: 6 жанров, 8 крючков внимания, цветовой клэш, 3D pop-out, антипаттерны.
- `references/black-empire-template.md` — полная карта 309 слоёв `Black_Empire_shablon.psd` и переключатели рубрик/классов/режимов.
- `references/photocraft-masks-and-cutouts.md` — проверенные команды PhotoCraft v0.23.1: маски, вырезка персонажей, очистка сложных фонов, бесшовный 3D-выход за рамку, экспорт без XMP-раздувания.
- `references/asset-and-screenshot-sourcing.md` — где и как искать полноразмерные арты карт (`hearthstone.wiki.gg`, `art.hearthstonejson.com`, Blizzard Press, ArtStation), рендеры русских карт и чистые скриншоты столов.
- `scripts/photocraft_bridge.py` — поиск `photocraft-cli`, инспекция слоёв PSD/PCRAFT, конвейерная вырезка (`cutout`) и сборка обложек по JSON-рецепту (`compose`).
- `scripts/asset_finder.py` — поиск карт Hearthstone (`ruRU`/`enUS`), скачивание фулл-артов с автообрезкой белых рамок (`fetch-art`) и безопасный кроп игровых скриншотов (`crop-board`).
- `scripts/cover_qc.py` — детерминированный контроль качества готовой обложки (`1176×597`, вес, отсутствие XMP-мусора, цветовой клэш, насыщенность, превью-лента).

## Быстрый старт

```powershell
# 1. Проверить PhotoCraft CLI и разобрать слои шаблона
python psd/scripts/photocraft_bridge.py find-cli
python psd/scripts/photocraft_bridge.py inspect "C:\path\to\Black_Empire_shablon.psd"

# 2. Найти карту и скачать чистый фулл-арт
python psd/scripts/asset_finder.py search "Н'Зот"
python psd/scripts/asset_finder.py fetch-art BE_017 --en-name "N'Zoth, Dream's End" --out-dir build/cover-work --trim-letterbox

# 3. Вырезать персонажа через PhotoCraft с подчисткой цвета фона на маске
python psd/scripts/photocraft_bridge.py cutout build/cover-work/BE_017_full.jpg --out build/cover-work/nzoth.png --remove-colors "#ff7744,#ff9a68,#ff8090" --fuzziness 75 --trim-alpha

# 4. Собрать обложку по рецепту и проверить качество
python psd/scripts/photocraft_bridge.py compose recipe.json --out-pcraft out/cover.pcraft --out-png out/cover.png --out-jpg out/cover.jpg
python psd/scripts/cover_qc.py out/cover.jpg --contact-preview out/cover_qc_preview.jpg
```
