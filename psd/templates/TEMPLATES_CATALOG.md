# Сохранённые шаблоны обложек PSDTeam (12 готовых пресетов)

Все 12 шаблонов сохранены в этой папке (`01_*.template.json` … `12_*.template.json`) и воссоздаются одной командой через `scripts/cover_templates.py`:

```powershell
# 1. Скопировать заготовку любого из 12 шаблонов
python scripts/cover_templates.py init <template_id> --out work/spec.json

# 2. Заполнить пути к HD-артам (и при необходимости chrome.class / vip / wild / headroom_ratio)
#    и проверить спеку за секунды: опечатки опций/слотов, пустые OPTIONAL_*, шапка, разрешение артов
python scripts/cover_templates.py check work/spec.json
# 3. Собрать JPG (4:4:4, 0 B XMP), PNG, .pcraft, .psd + авто-аудит cover_qc.py и 3-панельный превью-лист
python scripts/cover_templates.py build work/spec.json --out-dir out/my-cover --master-psd path/to/Black_Empire_shablon.psd
```

## Матрица всех 12 шаблонов

| № | `template_id` | Файл заготовки | Слоты (обязательные + опциональные) | Лучше всего подходит для |
| :-: | :--- | :--- | :--- | :--- |
| 01 | `torn-parchment` | `01_torn_parchment.template.json` | `bg`, `center`, `left`, `right`, `parchment?`, `gear?` | Звери (Голдринн), прорывные архетипы, патчи без панельных линий |
| 02 | `winged-v` | `02_winged_v.template.json` | `center`, `top_left`, `bottom_left`, `top_right`, `bottom_right`, `center_sky?`, `vfx_left?`, `vfx_right?` | Стратегии вокруг флагмана + 4 карты синергии (Драконы, Мехи, Элементали) |
| 03 | `shattered-breach` | `03_shattered_breach.template.json` | `center`, `top_left`, `bottom_left`, `top_right`, `bottom_right`, `center_bottom_wave?` | Спам стола, Нежить, Демоны, орда токенов |
| 04 | `quad-portal` | `04_quad_portal.template.json` | `portal`, `top_left`, `bottom_left`, `top_right`, `bottom_right` | Обзоры сезона, 4 Древних Бога, мульти-типовые стратегии |
| 05 | `diagonal-clash` | `05_diagonal_clash.template.json` | `left`, `right`, `left_secondary?`, `right_secondary?`, `vfx_clash?`, `vfx_shockwave?` | Дуэты, VS-противостояния, нерфы против бафов |
| 06 | `triptych-banners` | `06_triptych_banners.template.json` | `center`, `left`, `right` (`options.labels` для лент `RewardBanners`) | Топ-3 стратегии патча, 3 лучших героя, Тир-1 меты |
| 07 | `arcane-astrolabe` | `07_arcane_astrolabe.template.json` | `center`, `left`, `right`, `gear?`, `gear_inner?` | Комбо-движки, Мехи, эффекты конца хода, аномалии, Искажение времени |
| 08 | `tavern-wanted` | `08_tavern_wanted.template.json` | `center`, `left`, `right`, `parchment?`, `bg?` | Кого понерфят, имбы патча, гайды по героям, розыск |
| 09 | `prism-shards` | `09_prism_shards.template.json` | `center`, `top_left`, `bottom_left`, `top_right`, `bottom_right`, `bg?` | Наги и заклинания, Аберрации, Зверинец, магические колоды |
| 10 | `cutout-diorama` | `10_cutout_diorama.template.json` | `left`, `center`, `right`, `bg?`, `back_left?`, `front_right?` | Гайды по типу существ и ансамбли героев без панелей (`painterly`-бленд) |
| 11 | `speech-hero` | `11_speech_hero.template.json` | `hero`, `bg?`, `flank_left?`, `flank_right?` (бабл берётся из `frame-kit`, текст — `options.speech_text`) | VIP-обзоры меты, тир-листы героев БГ с актуальным киартом и баблом Blizzard |
| 12 | `anchor-chains` | `12_anchor_chains.template.json` | `center`, `left`, `right`, `chain_iron?` (или `ribbon?`) | Уникальные гайды по колодам Стандарта/Вольного (Пират Воин, Разбойник, ДК) — 3 полноростовых героя и криволинейные цепи Blizzard |

## Быстрое переключение шапки (`chrome`)

- **Поля сражений (открытая):** `"chrome": {"mode": "battlegrounds", "shadow_opacity": 0.08}`
- **Поля сражений (VIP):** `"chrome": {"mode": "vip-battlegrounds", "shadow_opacity": 0.08}`
- **Стандарт / любой из 11 классов:** `"chrome": {"class": "warrior", "vip": false, "wild": false, "shadow_opacity": 0.08}`
  (`warrior`, `paladin`, `mage`, `priest`, `dk`, `dh`, `druid`, `shaman`, `hunter`, `warlock`, `rogue` — работают и русские названия; для ДК можно добавить `"dk_rune": 376..382`)
- **Вольный режим:** добавь `"wild": true` (включает `[307] Лианы вольного режима`).
- **Пути:** `${PSD_COVER_BANK}/...` и `${PSD_MASTER_PSD}` раскрываются из переменных окружения или путей по умолчанию.
- **Если голова центрального героя попадает под значок класса/корону:** добавь в слот `"headroom_ratio": 0.12` (или `"headroom_px": 245`).
