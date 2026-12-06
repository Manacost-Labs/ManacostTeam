---
name: psd-team
description: "Обложки статей Hearthstone и Полей сражений (1176×597) в стиле прайма hs-manacost.ru через PhotoCraft и мастер-шаблон PSD: арт-дирекшн, поиск фулл-артов и скриншотов, вырезка, маски и 3D pop-out."
metadata:
  version: "1.0.0"
---

# PSDTeam

Создавай выразительные редакционные обложки `1176×597` в стиле прайма `hs-manacost.ru` через headless **PhotoCraft** (`photocraft-cli` и установленный навык `photocraft`: `npx skills add midasmatterhorn/artcraft-skills --skill photocraft`) поверх актуального мастер-шаблона PSD (например, `Black_Empire_shablon.psd`).

## Обязательные материалы перед работой

Прочитай из корня пакета:
1. [cover-art-direction.md](references/cover-art-direction.md) — 6 жанровых визуальных языков, 8 крючков внимания (Warm-vs-Cool Clash, селективный 3D pop-out, диегетический UI, правило «ноль текста на гайдах») и антипаттерны.
2. [black-empire-template.md](references/black-empire-template.md) — карта 309 слоёв `Black_Empire_shablon.psd` (шапка `MANACOST`/`VIP`, 11 классов + 7 рун ДК, 15 значков режимов включая `bg`, флаги, лианы Вольного, пресеты рубрик).
3. [photocraft-masks-and-cutouts.md](references/photocraft-masks-and-cutouts.md) — проверенные команды PhotoCraft v0.23.1 для вырезки персонажей, масок, защиты глаз, градиентных масок, бесшовного 3D-выхода за рамку и экспорта без 11,6 МБ XMP-мусора.
4. [asset-and-screenshot-sourcing.md](references/asset-and-screenshot-sourcing.md) — иерархия поиска официальных фулл-артов (`hearthstone.wiki.gg` → `art.hearthstonejson.com` → Blizzard Press / ArtStation) и гигиена игровых скриншотов.

## Рабочий цикл

1. **Бриф по статье.** Определи жанр (`deck_guide`, `battlegrounds`, `meta_report`, `deck_collection`, `patch_balance`, `news_events`), VIP/обычный статус, нужный подвесной медальон и 2–3 реальных героя/карты **строго из самой статьи** с противоположной температурой света (холодный против тёплого).
2. **Инспекция мастер-шаблона (только на чтение).**
   ```powershell
   python scripts/photocraft_bridge.py find-cli
   python scripts/photocraft_bridge.py inspect path/to/Black_Empire_shablon.psd --max-depth 2
   ```
   Никогда не перезаписывай исходный PSD.
3. **Сбор официальных ассетов и чистых скриншотов.**
   - Найди ID и английские названия карт: `python scripts/asset_finder.py search "<карта>"`.
   - Скачай полноразмерный арт (Wiki `*_full.jpg` приоритетнее; для `orig/*.png` обязательно обрежь белые поля): `python scripts/asset_finder.py fetch-art <ID> --en-name "<EN>" --out-dir work --trim-letterbox`.
   - Подготовь чистый скриншот стола без вебки, чата Twitch и трекеров: `python scripts/asset_finder.py crop-board shot.webp --out work/board.png`.
4. **Вырезка и маски в PhotoCraft.**
   - Базовая или 2-шаговая вырезка с защитой глаз и чёрной заливкой маски (`edit.fill` `"black"`, никогда не `edit.clear`):
     `python scripts/photocraft_bridge.py cutout work/art.jpg --out work/hero.png --remove-colors "#hex1,#hex2" --protect-rect x,y,w,h --trim-alpha`.
   - Для разворота персонажа лицом внутрь кадра используй `--flip-h` ровно один раз (связанная маска отражается вместе с пикселями).
5. **Сборка в мастер-шаблоне и селективный 3D pop-out.**
   - Собери JSON-рецепт (`template` + `steps`): выключи старые активные группы шаблона, включи нужный герб/медальон/ленту, положи стол ниже `тень нижняя`, добавь `Multiply`-затемнение краёв и `Screen`-свечения двух температур, посади героев ниже `рамка-империя` с `Drop Shadow` + `Outer Glow`.
   - Для 3D-выхода верхушки героя поверх внутренней грани рамки дублируй слой выше `рамка-империя` (но ниже `рамка-империя-центр` и герба), сними с дубликата эффекты (`layer.layerStyle.replace {"effects": []}` — иначе появится шов тени!) и открой маской только верхнюю полоску `y=4..46`.
   - Выполни сборку с `--metadata none` на плоских экспортах:
     `python scripts/photocraft_bridge.py compose recipe.json --out-pcraft out/cover.pcraft --out-png out/cover.png --out-jpg out/cover.jpg --out-psd out/cover.psd`.
6. **Контроль качества и визуальная приёмка.**
   - Прогони `python scripts/cover_qc.py out/cover.jpg --genre <жанр> --contact-preview out/qc_preview.jpg`.
   - **Обязательно посмотри итоговый файл и миниатюру `356×181` глазами.** Если видны куски чата, грязный край вырезки, шов маски или тесный центр — поправь рецепт и пересобери до чистого результата.

## Границы и терминология

- Не выдумывай карты и героев через генеративный AI вместо официального арта Hearthstone.
- Для Полей сражений на любых подписях и в брифах соблюдай терминологию Манакоста: только «тип существ», «стол», «таверна», «Поля сражений» (без «племён», «рас», «доски», «лавки»).
- Не складывай бинарные PSD и пользовательские обложки в Git-репозиторий.
