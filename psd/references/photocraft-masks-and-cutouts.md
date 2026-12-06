# Работа в PhotoCraft: маски, вырезка персонажей и 3D-композитинг

Инструкция проверена напрямую на **PhotoCraft v0.23.1** (`photocraft-cli`, 1 009 команд движка) с реальным мастер-шаблоном `Black_Empire_shablon.psd` и полноразмерными артами Hearthstone.

## 1. Подключение PhotoCraft и навыка `photocraft`

- **Установка официального навыка PhotoCraft:**
  ```powershell
  npx skills add midasmatterhorn/artcraft-skills --skill photocraft -g -y
  ```
- **Поиск CLI-бинарника (`scripts/photocraft_bridge.py find-cli`):**
  - Windows: `C:\Program Files\PhotoCraft\photocraft-cli.exe` (или `PHOTOCRAFT_CLI` / `PATH`).
  - macOS: `/Applications/PhotoCraft.app/Contents/MacOS/photocraft-cli`.
  - Всегда предпочитай headless CLI (`photocraft-cli info|run|convert|batch`) или MCP (`photocraft-cli mcp`), а не клики по GUI вслепую.

## 2. Вырезка персонажей (Cutouts): от сырого арта к чистому PNG

В PhotoCraft v0.23.1 нет нейросетевого `Select Subject` — используется классический алгоритм сегментации + guided-filter matting (`layer.removeBackground`, `select.subject`, `select.refineEdge`). При правильной подготовке он даёт студийную вырезку на 80%+ фулл-артов Hearthstone.

### Правило №1 — убери белые/пустые поля ДО вырезки!
Официальные файлы `art.hearthstonejson.com/v1/orig/<ID>.png` (`512×512`) часто имеют **белые вертикальные поля по бокам**. Если подать такой файл в `layer.removeBackground` без обрезки, классический `Select Subject` примет за «объект» весь внутренний прямоугольник картинки вместо персонажа!
- **Решение:** всегда обрезай белые/прозрачные рамки заранее (`python scripts/asset_finder.py fetch-art ... --trim-letterbox` или `python scripts/photocraft_bridge.py cutout ... --trim-letterbox`) либо бери некадрированные фулл-арты `*_full.jpg` с `hearthstone.wiki.gg` (`1500–4000 px`).

### Вариант А — 1-шаговая вырезка (контрастный фон)
Отлично работает на артах с чётким отделением силуэта от фона (проверено на `Balinda Stonehearth`, `Mantid Queen`, `Earthsong Shaman`, `Tichondrius`, обрезанном `Surging Sanctifier`):
```powershell
photocraft-cli run hero_input.png \
  --cmd layer.removeBackground --params '{"refine":true}' \
  --metadata none --out hero_cutout.png
```

### Вариант Б — 2-шаговая вырезка с очисткой «островков» фона на маске
Когда между щупальцами, крыльями или оружием остаются куски яркого фона (например, оранжево-розовая лава между щупальцами Н'Зота), чисти их **прямо в маске слоя**:
```powershell
photocraft-cli run nzoth_input.png \
  --cmd layer.removeBackground --params '{"refine":true}' \
  --cmd select.colorRange --params '{"select":"sampledColors","colors":["#ff7744","#ff9a68","#ff8090","#e86478"],"fuzziness":76,"sampleAllLayers":false}' \
  --cmd select.rect --params '{"x":346,"y":264,"width":148,"height":242,"mode":"subtract","ellipse":true}' \
  --cmd select.modify.expand --params '{"radius":2}' \
  --cmd select.modify.feather --params '{"radius":1.8}' \
  --cmd edit.fill --params '{"contents":"black","opacity":100,"target":"mask"}' \
  --cmd select.deselect --params '{}' \
  --metadata none --out nzoth_cutout.png
```
**Две критические тонкости, проверенные на практике:**
1. **Защищай глаза и мелкие детали тем же цветом:** вычитай их область из выделения через `select.rect {"mode": "subtract", "ellipse": true}` до заливки маски (иначе у Н'Зота вырежутся огненные глаза!).
2. **Заливай маску чёрным через `edit.fill`, а НЕ `edit.clear`:** `edit.fill {"contents": "black", "opacity": 100, "target": "mask"}` гарантированно прячет выделенную область; `edit.clear` зависит от фонового цвета палитры и может оставить фон видимым.

### Вариант В — ручная и точная доводка (`select.refineEdge`, `select.quick`, `select.magicWand`)
- Для мягких краёв меха/огня/магии и снятия цветового ореола фона:
  `select.refineEdge {"radius": 4, "smartRadius": true, "smooth": 8, "feather": 1.2, "shiftEdge": -12, "decontaminate": true, "output": "layerMask"}`.
- Для локальных замкнутых карманов фона: `select.magicWand {"x": px, "y": px, "tolerance": 34, "contiguous": true}` → `select.modify.feather {"radius": 1.2}` → `edit.fill {"contents": "black", "target": "mask"}`.
- Если фон по цвету и текстуре полностью сливается с персонажем (сложный «каша-арт»): возьми прозрачный PNG-рендер из Blizzard Press Center / ArtStation либо прогони предварительную нейросетевую сегментацию (`rembg` / `bria-rmbg` / `BiRefNet`) и импортируй готовый альфа-PNG через `file.placeEmbedded`.

## 3. Работа с масками и трансформациями в PhotoCraft

| Задача | Точная команда PhotoCraft v0.23.1 |
| :--- | :--- |
| Добавить белую/чёрную маску слоя | `layer.layerMask.revealAll {}` / `layer.layerMask.hideAll {}` |
| Маска по текущему выделению | `layer.layerMask.revealSelection {}` / `layer.layerMask.hideSelection {}` |
| Превратить альфу PNG в редактируемую маску | `layer.layerMask.fromTransparency {}` |
| Настроить плотность и растушёвку маски | `layer.layerMask.edit {"density": 100, "feather": 6}` |
| Мягкое градиентное вливание края (скриншот/дым/ноги героя) | `paint.gradient {"from": [x1, y1], "to": [x2, y2], "style": "linear", "colors": ["#000000", "#ffffff"], "target": "mask"}` |
| Перенести/скопировать маску на другой слой | `layer.layerMask.moveTo {"layer": id, "to": target_id, "copy": true, "replace": true}` |
| Обтравочная маска (цветокор только на 1 слой ниже) | `layer.createClippingMask {}` или `"clipToPrevious": true` в `layer.newAdjustmentLayer.*` |
| Отразить персонажа по горизонтали | `edit.transform.flipHorizontal {}` — **вызывай ОДИН раз!** Связанная маска отражается автоматически вместе с пикселями; повторный вызов с `"target": "mask"` вернёт маску назад! |

## 4. Свет, интеграция и бесшовный 3D-выход за рамку

1. **Посадка персонажа на фон (чтобы не выглядел «наклейкой»):**
   - Под героем — мягкий градиент затемнения `gradient.fill.create` (`mode: "multiply"`) у края холста + цветной радиальный свет `gradient.fill.create` (`mode: "screen"`, цвет в тон магии героя: фиолетовый `#a855f7`, янтарный `#ff9f2e`, циановый `#38bdf8`).
   - На самом герое — `layer.layerStyle.dropShadow` (`opacity: 80, distance: 14, size: 24, blend: "multiply"`) + мягкий контровой ореол `layer.layerStyle.outerGlow` (`opacity: 50–58, size: 22–24, blend: "screen"`).
2. **Селективный 3D Frame Pop-Out (без тёмного шва на маске!):**
   - Основной слой `Hero_Left` кладётся **НИЖЕ** `[291] рамка-империя` (и **ВЫШЕ** `[283] тень нижняя`): так внешние и нижние границы обложки идеально ровно обрезаются рамкой.
   - Для 3D-выхода дублируй героя (`layer.duplicate`), подними дубликат **ВЫШЕ** `[291] рамка-империя` (но строго **НИЖЕ** `[308] рамка-империя-центр` и `[389] логотип манакост`).
   - **Обязательно сними эффекты с дубликата:** `layer.layerStyle.replace {"effects": []}` (тень и свечение уже есть на нижнем слое; если оставить их на дубликате, граница прямоугольной маски даст заметную тёмную полосу поперёк персонажа!).
   - Открой на дубликате только верхнюю зону перекрытия внутренней грани рамки: `select.rect {"x": x, "y": 4, "width": w, "height": 42, "feather": 2}` → `layer.layerMask.revealSelection {}` → `select.deselect {}`.

## 5. Пайплайн сохранения и верификации

1. Сохраняй рабочий файл в **`.pcraft`** (родной формат PhotoCraft без потерь, все слои/маски/стили редактируются мгновенно).
2. Для передачи в Photoshop делай `photocraft-cli convert cover.pcraft cover.psd` (учитывай: PhotoCraft v0.23.1 — alpha, сложные PSD стоит переоткрывать и проверять через `photocraft-cli info`).
3. Для сайта и соцсетей экспортируй с **`--metadata none`**:
   ```powershell
   photocraft-cli convert cover.pcraft cover.png --metadata none
   photocraft-cli convert cover.pcraft cover.jpg --quality 92 --metadata none
   ```
4. Проверяй итог через `python scripts/cover_qc.py cover.jpg --contact-preview cover_qc.jpg` и **обязательно смотри глазами** оба масштаба (`1176×597` и миниатюру ленты `356×181`).
