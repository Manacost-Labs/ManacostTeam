---
name: psd-team
description: "Обложки статей Hearthstone и Полей сражений (1176×597) в стиле прайма hs-manacost.ru через PhotoCraft и мастер-шаблон PSD: арт-дирекшн, поиск фулл-артов и скриншотов, вырезка, маски и 3D pop-out."
metadata:
  version: "1.1.0"
---

# PSDTeam

Создавай оригинальные и чистые редакционные обложки `1176×597` в стиле прайма `hs-manacost.ru` через headless **PhotoCraft** (`photocraft-cli` и установленный навык `photocraft`: `npx skills add midasmatterhorn/artcraft-skills --skill photocraft`) поверх актуального мастер-шаблона PSD (например, `Black_Empire_shablon.psd`).

## Обязательные материалы перед работой

Прочитай из корня пакета:
1. [cover-art-direction.md](references/cover-art-direction.md) — 6 жанровых языков, 8 крючков внимания, жёсткие антипаттерны (запрет «стикеров поверх мыльного скриншота» и старых карт в новом сезоне) и **6-пунктовый визуальный фильтр приёмки**.
2. [black-empire-template.md](references/black-empire-template.md) — карта 309 слоёв `Black_Empire_shablon.psd` (шапка `MANACOST`/`VIP`, 11 классов + 7 рун ДК, 15 значков режимов включая `bg`, флаги, лианы Вольного, пресеты `[11] обзор лег` с лупой, `[123] лучшие карты поля`, `[200]`, `[267]`).
3. [photocraft-masks-and-cutouts.md](references/photocraft-masks-and-cutouts.md) — 4-уровневая лестница чистоты вырезки, ограничения классического `removeBackground` в PhotoCraft v0.23.1, очистка островов и деконтаминация краёв, запрет маскировать кривые края жирным `Outer Glow`, точная технология «Лупы эксперта» и экспорт без 11,6 МБ XMP.
4. [asset-and-screenshot-sourcing.md](references/asset-and-screenshot-sourcing.md) — поиск прозрачных русских рендеров (`bgs/latest/ruRU/512x/` и медиа статьи), киартов сезона (`hearthstone.wiki.gg` с описательным `User-Agent`), фулл-артов и гигиена скриншотов.

## Рабочий цикл

1. **Концепт и попадание в сезон (до единого пикселя).**
   - Выбери **сюжетный приём** под жанр (лупа над веером реальных карт новинок, тавернная скатерть с картами и эмоциями, единый киарт нового героя сезона + диегетический UI, досье нерфа) — **не скатывайся по умолчанию в «два стикера по краям + мыльный зум скриншота»**.
   - Убедись, что главные герои и карты **принадлежат именно актуальному сезону/патчу и самой статье** (не ставь старую карту прошлых лет на обложку новинок нового сезона).
2. **Инспекция мастер-шаблона (только на чтение).**
   ```powershell
   python scripts/photocraft_bridge.py find-cli
   python scripts/photocraft_bridge.py inspect path/to/Black_Empire_shablon.psd --max-depth 2
   ```
   Никогда не перезаписывай исходный PSD.
3. **Сбор исходников по лестнице чистоты (Уровень 0 → Уровень 1 → Уровень 2).**
   - Приоритет №1 (Уровень 0): цельный полнокадровый киарт сезона (`1500–4000 px`) + готовые прозрачные русские рендеры карт (`asset_finder.py search` → `render_bgs_ru_png` / медиа статьи / `fetch-art`) — ноль риска кривой вырезки.
   - Для веера карт под лупу `[8]`: `python scripts/photocraft_bridge.py build-card-fan fan_spec.json --out work/fan_outer.png --out-lens work/fan_inner.png --scale-mult 1.04`.
   - Если реально нужна вырезка персонажа из арта:
     `python scripts/photocraft_bridge.py cutout work/art.jpg --out work/hero.png --engine auto --trim-letterbox --clean-islands --decontaminate --trim-alpha --qc-sheet work/hero_qc.jpg`
     и **обязательно проверь `hero_qc.jpg` глазами на 100% зуме до вставки в PSD!** Если край рваный или обрублен — отбракуй и смени исходник/концепт; **никогда не прячь брак под жирным `Outer Glow`**.
4. **Сборка в мастер-шаблоне через PhotoCraft.**
   - Для лупы `[8]` в `Black_Empire_shablon.psd`: точная маска линзы `{"x": 369, "y": 79, "width": 470, "height": 470, "ellipse": true, "feather": 1}`, внешний веер в приглушённой тени (`Gradient Overlay` + `Drop Shadow`, без жирного ореола), внутри линзы — `Lens_Backdrop` + полноцветный увеличенный `1.04×` веер + лёгкий блик стекла, поверх — `[8] лупа` и `[10] микротень`.
   - Для 3D pop-out поверх `[291] рамка-империя`: дублируй слой выше `291` (ниже `308`/`389`), **сними стили `layer.layerStyle.replace {"effects": []}`** и открой маской только верхний выход.
   - Собери и экспортируй с `--metadata none`:
     `python scripts/photocraft_bridge.py compose recipe.json --out-pcraft out/cover.pcraft --out-png out/cover.png --out-jpg out/cover.jpg --out-psd out/cover.psd`.
5. **Технический QC + строгая визуальная приёмка (6 вопросов).**
   - Прогони `python scripts/cover_qc.py out/cover.jpg --genre <жанр> --contact-preview out/qc_preview.jpg`.
   - **Не доверяй слепо зелёному `PASS`:** открой `out/qc_preview.jpg` глазами и проверь все 6 вопросов из `cover-art-direction.md` (попадание в сезон, идея, чистота краёв, единый свет, чистая зона под гербом/короной, читаемость в `356×181`).

## Границы и терминология

- Не выдумывай карты и героев через генеративный AI вместо официального арта Hearthstone.
- Для Полей сражений на любых подписях и в брифах соблюдай терминологию Манакоста: только «тип существ», «стол», «таверна», «Поля сражений» (без «племён», «рас», «доски», «лавки»).
- Не складывай бинарные PSD и пользовательские обложки в Git-репозиторий.
