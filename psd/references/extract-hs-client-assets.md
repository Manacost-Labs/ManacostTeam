# Извлечение ассетов напрямую из клиента Hearthstone (`Manacost-Labs/extract-hs`)

Локально установленный клиент Hearthstone (`Data/Win/*.unity3d`) — это **самый чистый, свежий и богатый первоисточник** для обложек `PSDTeam`. С помощью [`Manacost-Labs/extract-hs`](https://github.com/Manacost-Labs/extract-hs) (на базе `UnityPy`) мы достаём то, чего вообще нет в вебе в день патча или что в вебе сжато с потерями:

- актуальные киарты сезонов и событий (`2048×2048` / `2048×1024`), включая live-киарт текущего сезона Полей сражений (`BaconLobby_Keyart_Illustration`);
- нативно прозрачные спрайты персонажей (`Talking_Heads_*`, `1024×1024`), вырезанные самими художниками Blizzard — **ноль артефактов нейросетевой вырезки**;
- широкоформатные `2:1` интерьеры таверн и локаций (`PETFX_*_EndOfGameBackground*`, `2048×1024` — почти точное совпадение с `1176×597`);
- рамки героев коллекции (`Hero_*_CM_Frame`), элементы событий, двери/порталы (`TheBox_Ring_*`), коллекционные кристаллы и эмоции Полей сражений (`Emote_*`);
- **официальные кириллические шрифты Hearthstone** (`BNT85.ttf`, `BNT85_Outline.ttf`, `Belwe.ttf`, `FranklinGothic.ttf`, `BlizzardGlobal.ttf`) прямо из `essential_base_ruru-content-0.unity3d`.

## 1. Установка и настройка `extract-hs`

```powershell
git clone https://github.com/Manacost-Labs/extract-hs.git C:\Users\zulut\Documents\extract-hs
cd C:\Users\zulut\Documents\extract-hs
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Проверка окружения через скрипт `PSDTeam`:

```powershell
python psd/scripts/hs_client_assets.py find-game
python psd/scripts/hs_client_assets.py find-extractor
```

> **Критично про версию Unity:** каждый крупный патч Hearthstone может обновлять движок Unity (например, в патче `37.2` — `6000.3.25f1`, тогда как старый `index.db` из `HearthstoneAssetStudio` может быть собран на `6000.3.11f1`). Скрипт `hs_client_assets.py` и `hsextract.py` автоматически читают живую версию из `Hearthstone_Data/globalgamemanagers`. Если на диске появились новые бандлы после сборки `index.db`, прогони быстрый `hsextract.py scan` по нужной маске (`initial_bgs*`, `initial_base_global-8411aad9-texture-3*`).

## 2. Карта бандлов клиента (`Data/Win/*.unity3d`)

| Группа бандлов | Что внутри для обложек | Примеры хитов |
| :--- | :--- | :--- |
| `initial_base_global-8411aad9-texture-*` | Главные киарты сезонов, баннеры, главы событий и спрайты `Talking_Heads_*` | `BaconLobby_Keyart_Illustration` (`2048×2048`), `Talking_Heads_YSHAARJ`, `37-2_TalkingHead_Thorim`, `Talking_Heads_NZOTH/CTHUN/YOGGSARON`, `37-2_ChapterArt_01-YShaarj`, `0_StoryBannerArt_*` |
| `initial_base_pet_*_global-content-*` | Кинематографичные `2:1` фоны таверн и локаций (`2048×1024`) без лишнего мусора на переднем плане | `PETFX_16_Nzoth_EndOfGameBackgroundNoCup`, `PETFX_10_Cthun_EndOfGameBackground`, `PETFX_12_Qonzu_EndOfGameBackground` |
| `initial_base_global-4bbced1c-texture-*` | Коробка Hearthstone, кольца порталов, логотипы дополнений, доски Потасовок | `TheBox_Table_BlackEmpire`, `TheBox_Top_BlackEmpire`, `TheBox_Ring_BlackEmpire`, `BE_Logo_Glow` |
| `initial_base_global-c9f52d29-texture-*` | Прозрачные рамки героев коллекции, 2048px стор-арты, скины героев | `Hero_02cd_CM_Frame` (`985×810` RGBA), `HRO-080_Nzoth_Prerelease_StoreImage`, `SKN37_*_CH` |
| `initial_bgs*` | Поля сражений: эмоции (`Sprite`), удары, доски, дуо-киарт, фреймы | `BaconLobby_Keyart_Duos_Illustration`, `356_RagingYshaarj_Epic_*`, `OilGuzzlerNZoth(Rare)_final`, `MG_Hero_Tuxedo_Bob_final` |
| `portpremium_base_global-*` / `cardtexture_base_*` | Отделённые слои персонажей для золотых анимаций (`*_Character*`) и полнокадровые арты карт | `HS37-*_Character*`, `SKN*_CH_Character` |
| `essential_base_ruru-content-0.unity3d` и `essential_base_global-content-0.unity3d` | **Официальные шрифты Hearthstone** (кириллица и латиница) | `BNT85.ttf` (русский Belwe!), `BNT85_Outline.ttf`, `Belwe.ttf`, `BelweNumbers.ttf`, `FranklinGothic.ttf`, `BlizzardGlobal.ttf` |

## 3. Четыре технические ловушки Unity-ассетов (и как `hs_client_assets.py` их решает)

### Ловушка 1 — Альфа-канал как VFX-маска блеска (`alpha_mode`)
В Unity-текстурах Blizzard (особенно баннеры, арты карт и `PETFX_*_EndOfGameBackground`) альфа-канал часто хранит **не прозрачность, а маску мерцания шейдера** — в ней нет полностью прозрачных пикселей (`min(alpha) > 0`). Если сохранить такой PNG как `RGBA`, картинка станет бледной и полупрозрачной.

Правило из `extract-hs/hsserver.py` (встроено в `hs_client_assets.py --alpha auto`):
- `min(alpha) == 255` → **`none`** (обычная непрозрачная картинка);
- `min(alpha) > 0` → **`mask`** (шейдерная маска → **автоматически сбрасывать альфу в чистый `RGB`!**);
- `min(alpha) == 0` → **`transparent`** (настоящая прозрачность UI/спрайтов → **сохранять `RGBA`!**).

### Ловушка 2 — Два разных типа `Talking_Heads_*`
Перед использованием спрайта обязательно посмотри его на 100% зуме по контакт-листу:
- **Жёсткий чистый силуэт** (`37-2_TalkingHead_Thorim`, `Talking_Heads_YSHAARJ`, `Talking_Heads_ZATHRAX`, `Talking_Heads_XALATATH_CONCEALED`) — можно ставить напрямую поверх любого фона и выводить в 3D pop-out.
- **Акварельная кистевая виньетка** (`Talking_Heads_NZOTH`, `Talking_Heads_CTHUN`, `Talking_Heads_YOGGSARON`) — по периметру нарисованы полупрозрачные диагональные мазки кисти. **Нельзя клеить как отдельный стикер поверх чужого фона!** Используй их внутри цветной панели/разлома с обрезкой 10–14% краёв и мягким растушёвыванием (`feather`) под тон своей панели.

### Ловушка 3 — Сплит-атласы `RGB + Alpha Mask` и 3D-UV текстуры
- Часть UI-атласов хранит слева цвет (`RGB`), а справа инвертированную чёрно-белую маску (`Bacon_AllTierGuide_TimewarpTavernTier`). Для сборки в чистый `RGBA` используй `hs_client_assets.py split-mask`.
- Текстуры 3D-мешей (например, `Timewarp_Medalion_Icon` на плоской коричневой подложке) обрезаются в игре геометрией 3D-модели и **не имеют встроенной альфы** — не пытайся вырезать их грубой заливкой по цвету, если край близок к цвету самой детали.

### Ловушка 4 — Степени двойки (POT-паддинг)
Текстуры `2048×2048` и `1024×1024` (например, `BaconLobby_Keyart_Illustration`, `Nzoth_StoreImage_2048`, `SKN37_*_CH`) часто дополнены до квадрата чёрными, белыми или синими полосами снизу/сверху. Всегда обрезай служебные поля до вёрстки.

## 4. Типовой пайплайн работы с `hs_client_assets.py`

```powershell
# 1. Найти свежие ассеты в локальном index.db или CSV от hsextract.py scan
python psd/scripts/hs_client_assets.py search --query "BaconLobby|Talking_Heads|YShaarj|EndOfGameBackground" --min-size 512 --limit 40

# 2. Извлечь найденные ассеты по имени бандла и path_id (или по маске имени) с умной альфой + контакт-листом
python psd/scripts/hs_client_assets.py extract --bundle "initial_base_global-8411aad9-texture-36.unity3d" --match "Talking_Heads|ChapterArt" --out-dir work/client-assets --contact-sheet work/client-assets/sheet.jpg

# 3. Извлечь официальные кириллические шрифты Hearthstone (BNT85.ttf, Belwe.ttf)
python psd/scripts/hs_client_assets.py extract-fonts --out-dir work/fonts

# 4. Собрать сплит-атлас RGB + инвертированная маска в чистый RGBA
python psd/scripts/hs_client_assets.py split-mask work/client-assets/Bacon_AllTierGuide_TimewarpTavernTier.png --out work/client-assets/timewarp_shield.png --quadrant top
```

## 5. Правило репозитория и прав

- **Никогда не коммить извлечённые текстуры, спрайты, шрифты и бинарные `.unity3d`/`.psd`** в Git-репозиторий `ManacostTeam-unified` — храни рабочие выгрузки только в локальной рабочей папке (`work/` или `output/` вне Git).
- Все игровые ассеты принадлежат Blizzard Entertainment и используются исключительно для редакционных обложек и иллюстраций материалов `hs-manacost.ru`.
