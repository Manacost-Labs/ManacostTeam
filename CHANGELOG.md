# Changelog

Все заметные изменения монорепозитория документируются в этом файле. Изменения внутри отдельного модуля могут вести собственные release notes; здесь фиксируются миграции, общая структура и межмодульные решения.

Формат основан на принципах Keep a Changelog. Даты указаны в формате `YYYY-MM-DD`.

## [Unreleased]

## [1.20.55] — 2026-12-15

- SirusTeam использует единую партнёрскую ссылку во всех рекламных материалах. Подготовлены пакеты 1.20.55: sirus-team 1.0.1.

## [1.20.54] — 2026-12-15

- Добавлен SirusTeam 1.0.0 для рекламных постов и обложек Sirus из локальных ассетов с экспортом в PSD, PNG и JPG.

## [1.20.53] — 2026-12-15

- PSDTeam включает воспроизводимые квадратные макеты гайда и мета-отчёта VS с экспортом PSD, JPG и миниатюры. Подготовлены пакеты 1.20.53: psd-team 1.12.0.

## [1.20.52] — 2026-12-15

- PSDTeam сохраняет стиль квадратных обложек ВК и Boosty, типографику HSDisplay и флаг Vicious Syndicate под VIP. Подготовлены пакеты 1.20.52: psd-team 1.11.0.

## [1.20.51] — 2026-12-15

- PSDTeam выбирает сюжет обложки по ключевым картам колоды, проверяет взаимодействие персонажей и сохраняет компактный PSD для последующих правок. Подготовлены пакеты 1.20.51: psd-team 1.10.0.

## [1.20.50] — 2026-12-08

- `psd`: порог тени `[283]` в `cover_qc.py` приведён к Закону нулевой вуали (0.15 → 0.08); каталог слотов стал единственным источником для `check` (убран мнимый слот `speech_bubble` у `speech-hero`, добавлены `vfx_shockwave` и `ribbon`, переопределения `frame-kit` не считаются опечатками); пути спек поддерживают `${PSD_COVER_BANK}` и `${PSD_MASTER_PSD}`; новые команды `sources` (lock исходников с SHA-256 и командами восстановления) и `regress` (пересборка эталонов и карта отличий, `--accept`); 12 переносимых эталонных спек и lock в `psd/examples/`. `tools`: `bump_team.py` меняет версию навыка, `release_version`, `SKILL.md`, `skill.yaml` и CHANGELOG одной командой. Подготовлены пакеты 1.20.50: psd-team 1.9.0.

## [1.20.49] — 2026-12-08

- `psd`: добавлена предполётная проверка спеки обложки `cover_templates.py check <spec> [--strict]` (`psd-team` `1.8.0`). За секунды и без PhotoCraft она находит незаполненные `PATH_TO_*`/`OPTIONAL_*` и отсутствующие файлы, пропущенные обязательные слоты, опечатки и устаревшие имена опций и слотов, которые сборка раньше молча игнорировала (`bokeh_count`, `breach_color`), неизвестные класс, режим и ключи шапки, предсказывает видимость шапки по слоям (`[354]` корона БГ на гайде по колоде, отсутствие `[389]`/`[391]`), проверяет тень `[283]` по Закону нулевой вуали и добавляет аудит исходников `cover_qc.inspect_spec_sources`. `build` запускает проверку перед подготовкой слоёв и останавливается на любом `fail` (`--skip-check` отключает). Добавлены тесты в `tests/test_psd_team.py`, обновлены `teams/psd-team/SKILL.md`, `psd/README.md` и `psd/templates/TEMPLATES_CATALOG.md`. Подготовлены пакеты 1.20.49: psd-team 1.8.0.

## [1.20.48] — 2026-12-08

- `psd`: приведены к единому стандарту `1.7.1` все 12 сохранённых стартовых шаблонов в `psd/templates/` (`01`…`12`): снижен `chrome.shadow_opacity` с `0.22` до `0.08` в `01`, `02`, `03`, `05`, `08`, `09`, исправлены устаревшие имена опций (`bokeh_count` → `motes` в `01`, `seam_color/left_color/right_color` → `slash_color/left_seam_color/right_seam_color` в `02`, `breach_color/left_color/right_color` → `breach_glow_color/left_seam_color/right_seam_color` в `03`), добавлена сводная шпаргалка быстрого воссоздания всех 12 шаблонов `psd/templates/TEMPLATES_CATALOG.md` и регрессионный тест инвариантов всех 12 заготовок в `tests/test_psd_team.py`. Подготовлены пакеты 1.20.48: psd-team 1.7.1.

## [1.20.47] — 2026-12-08

- `repo` — короткий README и карта владельцев в CONTEXT. Убраны устаревшие номера пакетов из общих инструкций. Отдельно описаны подготовленный выпуск, опубликованные архивы и установленный навык.
- `editor` — синхронизация WordPress-черновика теперь сверяет снимок под блокировкой строки и отменяет запись при параллельной правке. Журнал хеширует точные байты UTF-8 HTML, включая CRLF.
- `deploy` — допуск 151 требует успешных ожидаемых проверок для точного push. Маркер `[skip deploy 151]` отключает только автодеплой этого push.
- `studio` — Studio и серверный API используют общую подготовку запросов. Допуск исследования и снимков источников остаётся только у серверного редактирования.
- `editor` — тест ревью читает точные байты черновика на Windows. Форматирование гейта механик БГ приведено к Ruff без изменения правил. Подготовлены пакеты `editor-team` 1.24.1 и `manacost-publish` 1.20.1.

## [1.20.46] — 2026-12-08

- `psd` / `skills`: крупный апгрейд `psd-team` до `1.7.0` и выравнивание команды. В `psd/scripts/cover_templates.py` добавлены: 12-й однокомандный шаблон `anchor-chains` (`psd/templates/12_anchor_chains.template.json` — 3 полноростовых героя + криволинейные S-дуги якорных цепей/лент Blizzard в `2×` supersampling через `_render_curved_ribbon` + мягкие `2×` радиальные `Screen`-искры `_render_soft_embers`), декларативная шапка всех 11 классов (`CLASS_CHROME_MAP`: `"chrome": {"class": "warrior", "vip": false, "wild": false}` с автоскрытием короны БГ и чужих флагов) и встроенная гладкая автодостройка верхнего неба `_extend_headroom_smooth` (`headroom_ratio`/`headroom_px` в любом слоте без вертикальных полос и двоения). В `psd/scripts/asset_finder.py` добавлен декодер актуальных дек-кодов `decode-deck` (`AAEC...`/`AAEBA...` → формат, герой и карты с RU/EN именами и URL артов). В `psd/scripts/cover_qc.py` добавлены: откалиброванный пиксельный детектор угловых подписей/логотипов художников `detect_corner_signature` (`possible_corner_signature`), проверка `unexpected_bg_crown_on_ladder` (корона БГ `[354]` на ладдерных гайдах) и пунктирный ориентир безопасной линии глаз `y=190` на `1.45×` лупе `cover_qc_preview.jpg`. Обновлены `teams/psd-team/SKILL.md`, `psd/README.md`, `psd/AGENTS.md`, `psd/references/*`, добавлен шаг обложки `/psd-team` в `skills/research-to-publication/SKILL.md`, синхронизированы все 13 версий навыков в `docs/TEAM_STANDARD.md` и добавлены unit-тесты всех новых возможностей в `tests/test_psd_team.py`. Подготовлены пакеты 1.20.46: psd-team 1.7.0.

## [1.20.45] — 2026-12-07

- `psd`: исправлены два бага стыковки и центрирования в `psd/scripts/cover_templates.py` (`psd-team` `1.6.1`): в `_stamp_ornament` добавлена автоматическая обрезка случайного альфа-пыльного поля (`alpha >= 40`), чтобы асимметричные спрайты самоцветов (например `gem_amber.png`) всегда садились строго по геометрическому центру; в `_prepare_winged_v` горизонтальные балки флангов выровнены ровно в точки Т-стыков `(376, 304)` и `(800, 304)` (вместо смещённых `(420, 322)` / `(756, 322)`) и убрано двойное наложение круглой заклёпки `rivet_steel` под щитовидный самоцвет `gem_*`. Добавлен регрессионный unit-тест центрирования в `tests/test_psd_team.py`. Подготовлены пакеты 1.20.45: psd-team 1.6.1.

## [1.20.44] — 2026-12-07

- `psd`: крупное усиление контроля качества, гаммы, композиции и целостности в `psd-team` `1.6.0`. В `psd/scripts/cover_qc.py` добавлены: stdlib-детектор субдискретизации JPEG `read_jpeg_subsampling` (`chroma_subsampling_420` против чёткого `4:4:4`), метрики резкости `sharpness_score` (`blurry_cover_detail`) и пустых размытых зон `dead_space_ratio` (`excessive_empty_void`), прямой аудит оригинальной гаммы против исходных артов `gamma_audit` (`milky_veil_detected`, `gamma_saturation_drop`, `gamma_oversaturation`, `gamma_darkening_drift`, `gamma_override_tamper`, `heavy_bottom_veil`), проверки целостности шапки и теней в `.pcraft` (`missing_brand_header`, `missing_bg_crown`, `heavy_shadow_layer_283`, `vfx_normal_blend` включая `sparks`), аудит спецификации на двойные внутренние рамки (`double_inner_frame`), необрезанные водяные знаки художников (`potential_watermark_uncropped`), старые сезонные киарты (`stale_season_keyart`), смешанное разрешение (`mixed_res_blur_contrast`) и обновлённый 3-панельный контрольный лист `save_contact_preview` (полный кадр + карточка `356×181` + `1.45×` лупа зоны шапки/короны). Капитально прокачаны `teams/psd-team/SKILL.md`, `teams/psd-team/agents/openai.yaml`, `psd/README.md`, `psd/AGENTS.md` и все руководства в `psd/references/` (`cover-art-direction.md` с 10-пунктовым фильтром приёмки, `cover-archetypes-cookbook.md`, `photocraft-masks-and-cutouts.md`, `asset-and-screenshot-sourcing.md`), актуализирован `TEMPLATE_CATALOG` в `cover_templates.py`, добавлены unit-тесты всех новых проверок в `tests/test_psd_team.py`. Подготовлены пакеты 1.20.44: psd-team 1.6.0.

## [1.20.43] — 2026-12-07

- `psd`: обновлён `psd-team` до `1.5.4` — в стартовой заготовке `psd/templates/11_speech_hero.template.json` по умолчанию включён фирменный VIP-значок сверху (`chrome.mode: "vip-battlegrounds"`, слой `[391]` + корона БГ `[354]` из `Black_Empire_shablon.psd`) под флагманские VIP-обзоры меты и тир-листы героев. Подготовлены пакеты 1.20.43: psd-team 1.5.4.

## [1.20.42] — 2026-12-07

- `psd`: обновлён `psd-team` до `1.5.3` — исправлена типографика на лентах Blizzard в `06_triptych_banners` и закреплён киарт строго актуального сезона в `11_speech_hero`. В `psd/scripts/cover_templates.py` добавлен автозамер центральной бархатной области свитка (`_measure_ribbon_velvet_box`, отсекает свисающие боковые завитки `RewardBanners` ниже `0.68h`, чтобы буквы не сползали на нижнюю золотую кромку) и единый выровненный кегль шрифта по всем трём лентам (`_fit_ribbon_font_size` + `font_size` в `_render_ribbon_banner`, без скачков размера между короткими и длинными названиями). Стартовая заготовка `psd/templates/11_speech_hero.template.json` и `psd/references/cover-archetypes-cookbook.md` переведены на официальный `2048×2048` киарт текущего 15-го сезона (`BaconLobby_Keyart_Illustration`, патч 37.2 «Искажённая империя») вместо старого киарта Дуэтов. Расширены unit-тесты в `tests/test_psd_team.py`. Подготовлены пакеты 1.20.42: psd-team 1.5.3.

## [1.20.41] — 2026-12-07

- `psd`: обновлён `psd-team` до `1.5.2` — переосмыслены с нуля композиции `06_triptych_banners`, `07_arcane_astrolabe` и `11_speech_hero` в `psd/scripts/cover_templates.py` и `psd/templates/` по обратной связи владельца (устранены пустые фоновые поля вокруг мелких плашек/кружков и статичная подача). В `06_triptych_banners` внедрён полнокадровый 3-секционный Колизей с объёмной тенью центрального отсека, наклонными золотыми колоннами и движком подлинных рисованных королевских лент-свитков Blizzard (`_render_ribbon_banner` под `RewardBanners`: `ribbon_violet`/`ribbon_crimson`/`ribbon_blue`) с резной кириллицей `BNT85.ttf` или самоцветами. В `07_arcane_astrolabe` мелкие боковые кружочки на пустом фоне заменены на два полнокадровых орбитальных крыла с концентрическими золотыми дугами и компасными делениями Ульдуара, объёмными бронзовыми шестерёнками и укрупнённым центральным хроно-ядром (`r = 188`, `ring_zodiac`). В `11_speech_hero` добавлены динамичный угол бабла (`speech_angle: -2.2°`), краевые `Screen`-искры (`Tpl_SpeechHero_Sparks`) и полнокадровый экшн-пресет стартовой заготовки `11_speech_hero.template.json`. Обновлены `psd/references/cover-archetypes-cookbook.md` и unit-тесты в `tests/test_psd_team.py`. Подготовлены пакеты 1.20.41: psd-team 1.5.2.

## [1.20.40] — 2026-12-07

- `psd`: обновлён `psd-team` до `1.5.1` — капитальная архитектурная переработка 5 шаблонов (`04_quad_portal`, `06_triptych_banners`, `07_arcane_astrolabe`, `10_cutout_diorama`, `11_speech_hero`) в `psd/scripts/cover_templates.py` и `psd/templates/`. Добавлен движок цельнометаллических митрированных рамок и колец Blizzard в `2×` supersampling (`_offset_polygon_inward`, `_tile_texture_to`, `_draw_masked_metal_poly`, `_draw_masked_metal_ring` с текстурами `tex_gold_metal`/`tex_bronze_metal`/`tex_obsidian_metal` и снятием полосатости), устранивший торчащие крест-накрест перехлёсты балок в `06_triptych_banners`, несочетаемые каменные/деревянные ободки и 12 жёлтых кнопок в `07_arcane_astrolabe`, а также мутный зелёный туман и звёздочки-стикеры в `04_quad_portal`. В `10_cutout_diorama` и `11_speech_hero` по умолчанию включён бесшовный живописный режим (`blend_mode: "painterly"`, гладкий кубический `_feather_edges`, поддержка чистых прозрачных спрайтов через `_has_transparency`), отключены двойные внутренние рамки внутри `[291] рамка-империя` (`dragon_corners: false`, `gold_frame: false`), а бабл реплики `_render_speech_bubble` переведён на широкую прайм-пропорцию `1.7:1` с автоматическим замером внутреннего светлого овала для точного центрирования текста на всех вариантах `Speech_Bubbles_*`. Расширены unit-тесты в `tests/test_psd_team.py`, обновлены `psd/references/cover-archetypes-cookbook.md` и заготовки `psd/templates/`. Подготовлены пакеты 1.20.40: psd-team 1.5.1.

## [1.20.39] — 2026-12-07

- `psd`: расширен `psd-team` до `1.5.0` — внедрён **движок рисованных рамок и орнаментов Blizzard (`frame-kit`)** и добавлены **2 новых шаблона прайма `hs-manacost.ru`** (всего **11 готовых однокомандных шаблонов** в `psd/scripts/cover_templates.py` и `psd/templates/`). Все плоские векторные разделители, рамки штандартов, круглые кольца портала/астролябии, заклёпки, ромбики-самоцветы, сургучные печати и грани кристаллов в шаблонах `02`, `03`, `04`, `06`, `07`, `08`, `09` переведены на настоящие текстурированные балки и спрайты из клиента Hearthstone и `[291] рамка-империя` (`_resolve_frame_kit`, `_draw_textured_beam`, `_draw_textured_polyline`, `_stamp_circular_ring`, `_stamp_ornament`, `_pick_gem_key` — `Hero_01bk_CM_Frame_gold`, `ICC_Frame`, `BaconBoardFrame3d`, `DeckTray_CardBars_Diamond`, `InGameMessage_Frame`, `TheBox_Ring_BlackEmpire`, `Hero_Power_Frame_BaconQuests`, `TheBox_Ring`, `SetRotation_TheClock_RuneRing`, `CoinB_D`, `DiamondGreenGem`/`OrangeGem`/`HeartGem`, `TypeRibbons1` с корректным оффлайн-фоллбэком для тестов). Добавлены шаблоны `10_cutout_diorama` (3D-сцена вырезанных персонажей без панельных рамок с автокешированием вырезки `_ensure_cutout_rgba`, защитой от невырезанных прямоугольных фонов и золотыми драконьими углами — для гайдов по типу существ вроде «Как играть драконами») и `11_speech_hero` (ведущий герой/Боб + нативные `Talking_Heads_*` + подлинный игровой бабл `Speech_Bubbles_*` с автоподбором кириллического шрифта `BNT85.ttf` и золотой рамкой с самоцветами — для тир-листов героев и обзоров меты). Обновлены `teams/psd-team/SKILL.md`, `psd/references/cover-archetypes-cookbook.md`, `tests/test_psd_team.py` и `tests/test_team_packages.py`. Подготовлены пакеты 1.20.39: psd-team 1.5.0.

## [1.20.38] — 2026-12-07

- `psd`: доведён до ума пайплайн гаммы, VFX-слоёв, верификации артов и актуальности живой меты в `psd-team` `1.4.2`. В `psd/scripts/cover_templates.py` исправлен баг с ключом `blendMode` → `"blend": "Screen"` на VFX/искорках/пылинках всех шаблонов (`01`, `05`–`09`), выровнено положение сцены под `[283] тень нижняя` (`shadow_opacity=0.08`), удалены молочные оверлеи поверх героев (дымка `haze` в `06_triptych_banners`, белый стеклянный `sheen` в `09_prism_shards`, `Screen 58%` засвет `Tpl_Center_Aura` в `01_torn_parchment`, широкий `atmo`-блюр в `05_diagonal_clash`), добавлено `flat_core`-ядро радиальной маски в `01_torn_parchment`, а опциональные VFX-спрайты в `02_winged_v` и `03_shattered_breach` переведены на отдельный `Screen`-слой с мягким размытием всех четырёх краёв (убирает резкие прямоугольные границы спрайтов). В `psd/scripts/photocraft_bridge.py` (`validate_recipe`) добавлен жёсткий запрет на `blendMode`/`blend_mode` в `layer.setProps`. В `psd/scripts/asset_finder.py` добавлены фильтр живого пула Полей сражений (`--bg-pool-only`, `--race`) и визуальная верификация кандидатов с `hearthstone.wiki.gg` (`compute_art_similarity` против эталона `512x/<card_id>.jpg`, отсекает чужие карты по похожему имени). В `psd/scripts/cover_qc.py` добавлены флаги `--pcraft` (проверяет, что ни один VFX-слой не застрял в `Normal`) и `--spec` (аудит нативного разрешения геройских слотов), автоматически вызываемые из `cover_templates.py build`. Обновлены `teams/psd-team/SKILL.md`, `psd/references/cover-art-direction.md`, `psd/references/asset-and-screenshot-sourcing.md` и unit-тесты в `tests/test_psd_team.py`. Подготовлены пакеты 1.20.38: psd-team 1.4.2.

## [1.20.37] — 2026-12-07

- `psd`: исправлена точность гаммы и резкость артов в `psd-team` `1.4.1`. В `psd/scripts/cover_templates.py` убран принудительный переконтраст/перенасыщение (`default_contrast=1.0`, `default_color=1.0` вместо `1.14–1.20`), снижена нижняя тень `[283]` с `0.42` до `0.22`, сняты коричневый multiply-оттенок поверх портретов в `08_tavern_wanted` и цветная вуаль в `06_triptych_banners`. В `psd/scripts/asset_finder.py` (`query_wiki_full_art`) добавлен обход страниц `Battlegrounds/<Card>` и `<Card>` (`prop=images`), чтобы автоматически находить нативные `1024–4677 px` студийные фулл-арты на `hearthstone.wiki.gg` (включая переиспользованные фулл-арты). В `psd/scripts/photocraft_bridge.py` добавлены автовыбор живописной NCNN-модели `4x_NMKD-Superscale-SP_178000_G` (`pick_default_upscale_model`, сохраняет фактуру кисти без пластикового замыливания `realesrgan-x4plus`) и экспорт веб-JPEG из lossless PNG с полным цветом `4:4:4` (`subsampling=0`, `quality=95`, `0 B` XMP). Добавлены регрессионные тесты в `tests/test_psd_team.py`. Подготовлены пакеты 1.20.37: psd-team 1.4.1.

## [1.20.36] — 2026-12-06

- `psd`: расширен `psd-team` до `1.4.0` — добавлен однокомандный сборщик **9 сохранённых переиспользуемых шаблонов обложек** (`psd/scripts/cover_templates.py`: `list`, `init`, `build` с `--upscale auto|always|off`, `--upscale-cache`, `--dry-run`, `--no-psd`, `--no-qc`, автоподрезкой белых полей артов без зависимости от numpy, `2×` supersampling швов и пресетами фирменной шапки `battlegrounds`/`vip-battlegrounds`/`standard-neutral`, значков классов и лиан Вольного), встроенный GPU-апскейлер `realesrgan-ncnn-vulkan` (`photocraft_bridge.py upscale` с кешированием `4×` `realesrgan-x4plus` для низкоразрешённых 512px артов карт) и 9 JSON-заготовок в `psd/templates/` (включены в переносимый ZIP-пакет `psd-team` через `teams/registry.json`): `01_torn_parchment`, `02_winged_v`, `03_shattered_breach`, `04_quad_portal`, `05_diagonal_clash`, `06_triptych_banners`, `07_arcane_astrolabe`, `08_tavern_wanted`, `09_prism_shards`. Обновлены `psd/references/cover-archetypes-cookbook.md`, `psd/README.md`, `teams/psd-team/SKILL.md`, офлайн-тесты всех 9 шаблонов и апскейлера в `tests/test_psd_team.py` и проверка распакованного архива в `tests/test_team_packages.py`. Подготовлены пакеты 1.20.36: psd-team 1.4.0.

## [1.20.35] — 2026-12-06

- `psd`: прокачан `psd-team` до `1.3.0` — добавлен каталог 6 не повторяющихся композиционных архетипов (`psd/references/cover-archetypes-cookbook.md`: прорванный пергамент с волокнистой кромкой и когтевыми прорезами, крылатый V-разлом, пролом каменной стены, разлом 4 миров + портал, единая кинематографичная сцена, лупа для рубрик обзора карт) с разбором ловушек VFX-спрайт-листов, верхних зазоров под шапкой, `2×` supersampling швов и водяных знаков художников на Wiki. В `psd/scripts/photocraft_bridge.py` добавлены две новые CLI-команды: `torn-parchment` (процедурный генератор фирменного прорванного пергамента прайма Манакоста с многооктавной волокнистой кромкой, белой бумажной бахромой, падающей внутрь тенью, антикварными сепия-шестерёнками и органическими когтевыми разрывами поверх `AdventureDungeonCrawl_Paper` из клиента Hearthstone) и `slice-vfx` (нарезка одной ячейки из VFX-спрайт-листов Blizzard с тинтом и `--luma-alpha`, чтобы сетки искр больше не накладывались плиткой). Расширены unit-тесты в `tests/test_psd_team.py` и проверка распакованного ZIP в `tests/test_team_packages.py`. Подготовлены пакеты 1.20.35: psd-team 1.3.0.

## [1.20.34] — 2026-12-06

- `psd`: расширен `psd-team` до `1.2.0` интеграцией с [`Manacost-Labs/extract-hs`](https://github.com/Manacost-Labs/extract-hs) для прямого извлечения живых ассетов из клиента Hearthstone и жёсткими правками бренд-дирекшна от владельца. Добавлены `psd/references/extract-hs-client-assets.md` (карта бандлов `Data/Win/*.unity3d`, автоопределение версии Unity из `globalgamemanagers`, правило `alpha_mode` для шейдерных `mask`-каналов vs прозрачных UI/спрайтов, различие жёстких и кистевых `Talking_Heads_*`, сплит-атласы `RGB+Mask`, извлечение официальных кириллических шрифтов `BNT85.ttf`/`Belwe.ttf`) и stdlib-CLI `psd/scripts/hs_client_assets.py` (`find-game`, `find-extractor` с проверкой свежести `index.db`, офлайн `search` по SQLite `index.db` и CSV от `hsextract.py scan`, `extract` с умным `--alpha auto` и контакт-листом, `extract-fonts`, `split-mask`). В `cover-art-direction.md`, `asset-and-screenshot-sourcing.md` и `SKILL.md` закреплены: неприкосновенность фирменной шапки и золотой короны БГ (`[354] bg`), запрет ставить рамочные карты с мелким текстом на обычные обложки (кроме рубрик «Обзор лег» с лупой `[8]` и `[123]`), запрет шаблона «скучный фон + два стоящих персонажа по краям» и приоритет живого клиента Hearthstone как Уровня 0 поиска ассетов. Добавлены офлайн unit-тесты в `tests/test_psd_team.py` и проверка распакованного ZIP в `tests/test_team_packages.py`. Подготовлены пакеты 1.20.34: psd-team 1.2.0.

## [1.20.33] — 2026-12-06

- `psd`: усилен `psd-team` до `1.1.0` по разбору реальных ошибок первой итерации обложки 15-го сезона Полей сражений. В `photocraft-masks-and-cutouts.md` и `cover-art-direction.md` добавлены 4-уровневая лестница чистоты вырезки (приоритет полнокадрового киарта + маски лупы/среза и нативных RGBA-рендеров карт над классическим `removeBackground`), строгий запрет на «два стикера поверх мыльного скриншота», запрет маскировать кривой контур жирным `Outer Glow`, запрет старых карт прошлых лет на обложках новых сезонов, 6-пунктовый фильтр визуальной приёмки поверх `cover_qc.py` и точная геометрия фирменной лупы `[8]` в `Black_Empire_shablon.psd`. В `photocraft_bridge.py` добавлены `clean_cutout_alpha` (отсечение оторванных островов фона и деконтаминация цветной бахромы края), `save_cutout_qc_sheet` (2-панельный контрольный лист «графит + маджента»), `--engine auto|rembg|photocraft` и генератор прозрачных вееров карт `build-card-fan` с оптическим зумом под линзу; в `asset_finder.py` добавлены точные URL рендеров БГ `bgs/latest/ruRU/512x/`. Подготовлены пакеты 1.20.33: psd-team 1.1.0.

## [1.20.32] — 2026-12-06

- `psd`: добавлено восьмое направление **PSDTeam** (`psd/` + переносимый навык `psd-team` `1.0.0`, `/psd-team`, `$psd-team`) для создания редакционных обложек Hearthstone и Полей сражений (`1176×597`) в стиле прайма `hs-manacost.ru` через headless **PhotoCraft** (`photocraft-cli` + навык `photocraft`) поверх актуального мастер-шаблона PSD (`Black_Empire_shablon.psd`). Включает руководства по арт-дирекшну (по анализу 1 629 обложек 2020–2023), карту 309 слоёв `Black_Empire_shablon.psd`, проверенные рецепты масок/вырезки персонажей/бесшовного 3D pop-out без XMP-раздувания (`--metadata none`), пайплайн поиска официальных фулл-артов и гигиены скриншотов (`hearthstone.wiki.gg` → `art.hearthstonejson.com` → Blizzard Press/ArtStation) и 3 CLI-инструмента (`photocraft_bridge.py`, `asset_finder.py`, `cover_qc.py`) с unit-тестами. Подготовлены пакеты 1.20.32: psd-team 1.0.0.

## [1.20.31] — 2026-12-06

- `editor`: углублённое исследование всех 8 342 статей `hs-manacost.ru` встроено в `article-titles` `1.1.0`: добавлен [deep-archive-study.md](teams/article-titles/references/deep-archive-study.md) (VIP log-odds до 85,8×, эволюция 209 выпусков Vicious Syndicate, сдвиг от format-first 87,4% к hook-first 65,9%, 512 живых редакторских правок URL→H1, «золотое сечение 68+68» для подзаголовков, персонификация героями и 8 фаз цикла дополнения). В `prime-examples.json` добавлены 6 примеров жанра `card_reveal`, 18 реальных пар правок URL→H1, 8 фаз цикла дополнения и 2 новых антипаттерна (`bureaucratic_oznakomtes`, `dry_card_reveal`). В `title_check.py` добавлены жанр `card_reveal`, ловля канцелярского «Ознакомьтесь», метрики `lead_style` и баланса `s1_chars`/`s2_chars`, рычаг `hero_personification` и CLI-команды `--rewrites` / `--phases` / `--phase`. Подготовлены пакеты 1.20.31: article-titles 1.1.0.

## [1.20.30] — 2026-12-06

- `editor`: добавлен переносимый навык `article-titles` (`1.0.0`, `/article-titles`, `$article-titles`, команда `EditorTeam`) для подбора и аудита заголовков (H1), подзаголовков карточек (лидов), SEO-заголовков и подзаголовков разделов (H2/H3) в стиле прайма `hs-manacost.ru` по данным 8 342 опубликованных статей (2014–2026, включая 620 флагманских VIP-материалов). Включает руководство прайма (`references/prime-playbook.md`), банк из 81 проверенного реального примера и 8 антипаттернов (`references/prime-examples.json`) и офлайн-чекер `scripts/title_check.py` (8 рычагов привлечения, анти-тавтология H1∩Подзаголовок, канцелярит/копипаст, длина H1/подзаголовка, ширина SEO-заголовка IndexPilot, честность оценок, нормы `СТИЛЬ.md` и терминология БГ, ранжирование пакета кандидатов). Подготовлены пакеты 1.20.30: article-titles 1.0.0.

## [1.20.29] — 2026-12-04

- `editor`: новая изолированная стадия `reader_review` (после `literary_review`, до export): читатель-игрок отвечает на семь вопросов с точными цитатами, `issue`/`unverified` блокируют export; старые run загружаются и проходят новую стадию.
- `editor`: `bg_mechanics_gate` ловит «лавку», «раскачку таверны», тире в прозе, перечисления «от X до Y» и утверждения о механике сверх текста карты (`bg.unverified_mechanic`, с досье).
- `editor`: `wp_draft_sync pull|diff|push` — заливка черновика WordPress только из export `publish.py`, с защитой правок владельца и запретом смены статуса.
- Пакеты 1.20.29: editor-team 1.24.0, manacost-publish 1.20.0.

## [1.20.28] — 2026-12-03

- `research`: добавлен бесплатный прямой веб-поиск по YouTube (`youtube_web_search`, `route=web`, основной маршрут в `auto` без `YOUTUBE_API_KEY`) через нативные серверные фильтры дат YouTube (`sp=EgIIAg==/Aw==/BA==/BQ==`) и `ytInitialData`; исправлен `ytdlp_youtube_search` (переведён с невалидной схемы `ytsearchdate` на URL поиска с `--flat-playlist --playlist-end`), сохранены фолбэки `youtube-rss-search` и `TranscriptAPI`. Подготовлены пакеты 1.20.28: research-team 1.14.2, manacost-publish 1.19.2.

## [1.20.27] — 2026-12-03

- `research`: поиск роликов на YouTube получил фильтрацию по дате (`--timeframe day|week|month|year|all`) и бесплатные маршруты с точными датами публикации — YouTube Data API v3 (`YOUTUBE_API_KEY`), локальный `yt-dlp` (`ytsearchdate`, добавлен в `research/Dockerfile`) и бесплатный RSS-поиск по 23+ проверенным HS-каналам (`youtube-rss-search`). Добавлен прямой поиск по публичным русским Telegram-каналам (`telegram-search`, `t.me/s/<channel>?q=`); все маршруты открыты через `source_gateway.py`.
- `studio`: в `/api/research` и веб-интерфейс добавлены передача `timeframe` в YouTube, провайдер `Telegram (RU)` и режим дочитывания топ-источников (`deep_read`: полные веб-страницы через `tinyfish-fetch`, комментарии Reddit через `reddit-comments`, субтитры YouTube через `youtube-ytdlp-transcript`/`youtube-transcript`) плюс обновлённый промпт связного разбора.
- `editor`: в план переплавки (`Outline`) и промпт шлюза добавлены сквозная идея (`main_thesis`), логические мостики между разделами (`bridge`) и блок «Связность и переходы»; повторная попытка после гейта (`retryPromptFor`) просит точечно чинить нарушения вместо переписывания статьи с нуля. В `voice_packet` нативного `publication_run` добавлен `section_flow` и ориентир сквозной связности. Подготовлены пакеты 1.20.27: editor-team 1.23.1, research-team 1.14.1, manacost-publish 1.19.1.

## [1.20.26] — 2026-12-03

- `svg`: добавлен переносимый навык `guide-infographics` (`1.0.0`, `/guide-infographics`, команда `SVGTeam`) для чистых редакционных SVG-инфографик к гайдам Hearthstone без пергамента (ширина `920px`, 11 классовых палитр, 4 шаблона — `mulligan`, `columns`, `combos`, `matchups`, автономные `data:` URI арты, иконки классов и кристаллы маны, встроенный валидатор `--validate`). Подготовлены пакеты 1.20.26.

## [1.20.25] — 2026-11-30

План исправлений поиска, редактуры и генерации текста (REMEDIATION_PLAN_2026-11-30).

- `editor`: модель-редактор получает условия, исключения, причины, примеры и цену решения утверждений; источники, URL, площадки и выборки в промпт не попадают ни в `/edit`, ни в `/v2/edit` (общий фильтр `claimfilter`). Ложная «пройденная» проверка дрейфа утверждений заменена явной пометкой `claim_contract: not_performed`.
- `editor`: детерминированные гейты текста: метрики `text_metrics` (латиница, английские названия карт, конкретность, оговорки, служебный язык), `latin_in_body` с автозаменой названий карт и механик только там, где падеж определяется надёжно (pymorphy3), и `report_leak` для служебного языка отчёта в теле статьи; пороги конкретности откалиброваны по одобренным текстам.
- `editor`: переплавка хранит лучший вариант и при исчерпании попыток возвращает его вместо исходника, если среди нарушений нет фактических и он прошёл проверку фактов; отдельные `EDITOR_TEMPERATURE_EDIT`/`EDITOR_TEMPERATURE_REWRITE`; Compose без `EDITOR_MODEL` не стартует; шлюз публикует текст после автозамены.
- `editor`, `manacost-publish`: указание автору черновика в позитивной форме (ситуация → действие → причина → цена → исключение), запреты на выдумку одним блоком.
- `editor`: корпус голоса v2 (гайд владельца по Раза ОнД) и семь одобренных BG-статей в `corpus-bg`; профили Полей сражений берут образцы только из одобренного `corpus-bg`, оба корпуса попадают в Docker-образ.
- `research`: чтение найденного раньше новых запросов, игроцкие шаблоны запросов (decklist, mulligan, matchup, archetype), статистика Koloda как класс statistics, русская линия сообщества (15 проверенных площадок), уровни источников владельца core/extended, адаптер Brave Search, бесплатное чтение YouTube через yt-dlp, Telegram через `t.me/s`; заметки автора в свободной форме через `author_notes.py`. Recall (Brave, бюджет 36): открыто 0,307 → 0,613, статистика 0,214 → 0,714.
- `repo`: Editor CI и Portable Team skills снова зелёные (ruff format, E2E с проверками владельца у критика, UTF-8 на Windows) и блокируют Deploy 151; CHANGELOG и README приведены к `release_version`.
- Подготовлены пакеты 1.20.25: editor-team 1.23.0, research-team 1.14.0, manacost-publish 1.19.0.

## [1.20.24] — 2026-11-18

- `editor`: `bg_sim` принимает `--keyword` (фиксированное бонусное свойство Пузырькового стрелка игрока) и `--buff ATK HP` (заклинание таверны на существо до боя; Перерождение возвращает базовые характеристики) — расчёт Стрелка по каждому свойству и Пророчицы с Бананом в меню или Флагом Альянса тем же проверенным движком. Подготовлены пакеты 1.20.24: editor-team 1.22.0, manacost-publish 1.18.0.

## [1.20.23] — 2026-11-18

- `editor`, `manacost-publish`: блокер «воды» до и при сдаче черновика (`plan_density_diagnostics`): раздел плана без подтверждённых фактов и карточек опыта, полный вес записи без вердикта или двух фактов, разделов больше, чем фактов, объём сверх 220 слов на единицу фактуры, пустой заголовок, зацикленный текст (доля уникальных слов в окне 100 слов ниже 0,40; у 348 человеческих текстов корпуса минимум 0,70) и длинный раздел без решений и фактов. Корпусный детектор ИИ-штампов `owner.slop_frequency` (только `review`): словарь `slop_frequencies_ru.json` строит `slop_calibrate` с контролем «люди против людей» и по человеческим BG-текстам той же темы, пересчёт `owner-eval --update-slop`; на 45 BG-гайдах людей и 6 эталонах 0 срабатываний. `reviewer-eval --mode pairwise`: слепое сравнение двух версий с эталоном в обоих порядках, метрики различения и устойчивости к перестановке; живой прогон — 30 вызовов `claude -p`. Заготовка `editor/tools/style_benchmark.py` (корпус и смета write-like-me без вызовов модели). Подготовлены пакеты 1.20.23: editor-team 1.21.0, manacost-publish 1.17.0.

## [1.20.22] — 2026-11-18

- `editor`, `manacost-publish`: детерминированный `ladder_mechanics_gate` для гайдов Стандарта и Вольного по данным HearthstoneJSON: стоимость «Карта (N)» и «N-мановая карта», статы «Карта N/M», `Боевой клич`/`Предсмертный хрип` у карты без свойства, легендарка «x2», дек-коды (чтение, размер, формат против текста, копии легендарок, карты мулигана вне списка); двусмысленные формы — предупреждения, на 89 опубликованных гайдах корпуса 0 ошибок. `research`: квитанции скачивания на `--stage final` (critical/material claim требует источник с `retrieved_by` и `http_status` 2xx или проверенным снимком API), `fetch_source.py --file` пишет `access_integrity: local_import`, `search_summary` не подкрепляет такие claims, не-механические `HIGH` требуют двух `lineage_id`, `invented_source_count` в бенчмарке считается, а не равен 0. `translate`: QA принимает падежные формы терминов глоссария (`inflected_terms`). `job`: восстановлены `references/card-names.md` и `references/meta-api.md`, шкала «Достоверность» оценивает отсутствие проверяемой конкретики, а не гладкость текста. Подготовлены пакеты 1.20.22: editor-team 1.20.0, manacost-publish 1.16.0, research-team 1.13.0, translate-team 1.2.3, job-team 1.0.2.

## [1.20.21] — 2026-11-18

- `editor`, `manacost-publish`: `validate_factual` больше не блокирует статью без ссылок (требование владельца): происхождение хранится в отзыве, а при любой ссылке в теле прежняя точная проверка URL сохраняется (паритет в Go). ID шорткодов одобряются текстом карты из evidence required claim (`source_context.card_id` в цитате снимка, тип по профилю: `hs_bg` для Полей сражений); атрибуты шорткодов (`[su_panel]`) и календарные даты не считаются числовыми фактами, версии патча — один токен. Подготовлены пакеты 1.20.21: editor-team 1.19.0, manacost-publish 1.15.0.

## [1.20.20] — 2026-11-18

- `editor`: `stats_insights` строит детерминированные контрасты по `api.kolodahearthstone.com/v1` (ловушки толпы, только ранний темп, точки роста с поправкой на выживаемость, разрывы рангов и топ-1%) с предупреждением о несвежем срезе; `research`: `community_sources.py stats-bundle` сохраняет канонический набор таблиц режима с SHA-256 для `sources.json`. «Шаг 0» исследования Hearthstone (Manacost MCP, затем таблицы API, потом Scrape.do) закреплён в AGENTS.md и скиллах мета-отчётов.
- `editor`: первичный черновик получает компактный `voice_packet` (тезис, подсказки голоса, контрасты статистики, живые отрывки) вместо чеклистов — около 1300 слов инструкций вместо ~3400 для тир-листа; полный набор проверок остаётся на `deletion_pass`, ревью и repair. Подкоманда `thesis-card`, поля плана `meta_thesis` и `entry_weights` (full/brief/grouped), явный блок `grouped` в критерии `uniform_entry_structure`; `confidence_quote` для medium не нужна при найденном условии или точном числе (паритет в Go). Подготовлены пакеты 1.20.20: editor-team 1.18.0, manacost-publish 1.14.0, research-team 1.12.0.
- `editor`: живой язык автора по замечаниям редактора. Тир-листы Полей сражений больше не штрафуются за единую карточку «**Карта** — …» (`battlegrounds-tierlist` вне `owner.paragraph_starts`, карточный зачин с официальным именем не считается bold-spam). Новые маркеры `ai-essay-bridge`, `directive-hedge`, `tautology-mechanic`; пересказ связки 2–3 карт с их токенами; проверки `owner.pronoun_mix`, `owner.heading_style`, `owner.guide_preposition`, `owner.wild_capitalization`, `owner.premature_card_alias`; гейт `bg.archetype_cherez` («Элементали через Живого азерита»); 6 правил терминологии. На прежней версии тир-листа 1-х дропов аудит находит 15 дефектов вместо 1.
- `editor`: жанры `bg_tierlist` и `bg_guide` в плане статьи (роли разделов тир-листа, форма опыта `verdict`: когда брать, когда не брать, ход продажи, опущенная слабая альтернатива), рубрика `owner_checks` 10+4 и 10+3, жанровые подсказки автору и позиция игрока на стадиях research/draft; паритет в Go; `research` принимает карточки `verdict`.
- `editor`: нормы вёрстки Манакоста в СТИЛЬ.md и стандарте (заголовки, жирные режим и предмет во вступлении, `[su_panel]` перед ссылками, галереи не больше 3 карт в ряд), раздел 5.1 «Рейтинги и тир-листы Полей сражений» и чеклист «Живое чтение глазами игрока»; `publication_bundle verify` проверяет вёрстку (`bundle.banned_panel_noise`, `bundle.panel_order`, `bundle.gallery_columns`, `bundle.intro_bold_missing`). `article-seo`: «гайд по» в заголовках и ответах, проверки `title_not_truncated_or_vague`, `guide_preposition`, `related_colloquial`.
- `editor`: досье карт Полей сражений с токенами (`bg_dossier`), симулятор боёв 1-го хода (`bg_sim`), детерминированный гейт механик (`bg_mechanics_gate`), профиль `battlegrounds-tierlist` и проверка связки публикации (`publication_bundle`). Подготовлены пакеты 1.20.19: editor-team 1.17.0, manacost-publish 1.13.0, research-team 1.11.12, article-seo 1.1.0.

## [1.20.18] — 2026-11-17

- `editor`: `editor-team reviewer-eval` меряет рецензента-модель (рубрика `owner_checks`) на размеченных отклонениях владельца: слепой прогон через `claude -p` по подписке с кэшем, поймано (soft/strict), ложные тревоги на эталонах, стабильность и различение отклонённых и хороших текстов. `owner-eval` и `reviewer-eval` принимают `--baseline`; новое правило принимается только без ухудшения этих метрик (editor/CONTRIBUTING.md). Первый прогон на статье об APM: soft 14 из 15, strict 6 из 15, но 49 issue на 7 хороших текстах и 6,93 issue на отклонённой версии против 7,0 на эталоне — рубрика в нынешнем виде не отличает возвращённый текст от принятого.
- `editor-team`: ядро SKILL.md сокращено с 2078 до 1050 слов; правила обзоров Полей сражений, гайдов по колоде и контракты runner/проверок источников вынесены в `references/genre-battlegrounds.md`, `references/genre-deck-guide.md`, `references/pipeline-contracts.md` без изменения смысла. Подготовлены пакеты 1.20.18: editor-team 1.16.0.

## [1.20.17] — 2026-11-16

- Новый skill `article-seo` (EditorTeam, `/article-seo`): SEO к статье для метабокса IndexPilot — заголовок до 580 px с ключом в начале, описание 120–155 символов, главный и до 4 похожих запросов, краткий ответ 40–60 слов, до 10 вопросов с шорткодами карт, тип материала, alt картинок и список правок по анализу (ключ в первом абзаце, разделы гайда, ссылки). `scripts/seo_check.py` повторяет стеммер, игровые синонимы, ширину заголовка и транслитерацию слага плагина; сверено с PHP-классами IndexPilot. Подготовлены пакеты 1.20.17: article-seo 1.0.0.

## [1.20.16] — 2026-11-10

- Гайды по колодам по образцу эталона владельца (гайд о Раза Охотнике на демонов): `research` собирает пакет опыта игрока в шести формах совета (порог, порядок действий, запрет, запасной план, ловушка, совет по уровню) из анкеты автора, расшифровок и реплеев, с проверкой происхождения; первое лицо разрешено только для ответов автора; без опыта handoff сообщает, что раздел мастерства писать не из чего.
- `editor`: шаблон гайда по колоде, жанр `deck_guide` в плане статьи (раздел «как работает колода» сразу после вступления, раздел мастерства только с порогом или порядком действий), три новые строки рубрики рецензента (условие и причина у совета, порог или порядок в разделе мастерства, термин после объяснения), проверка однообразных начал абзацев с пустыми записями; `owner-eval` работает на наборе хороших текстов без `labels.json`. Проверки измеряют исполнение контракта, а не одобрение владельца; живой прогон на модели не выполнялся.
- Подготовлены пакеты 1.20.16: editor-team 1.15.16, research-team 1.11.11, manacost-publish 1.12.14.

## [1.20.15] — 2026-11-10

- Цикл по отклонениям владельца (статья об APM-механизмах, 9 ноября): `editor-team owner-eval` измеряет, какие реальные претензии ловит аудит; в аудит Полей сражений добавлены пересказ текста карты и силы героя по предложению, слово-паразит, повтор совета между разделами и запрещённое владельцем слово (`audit --author-context`). После черновика обязателен проход на вычёркивание (`deletion_pass`), литературный отзыв даёт вердикт с цитатой по десяти категориям отклонений; паритет в Go. На наборе из 15 отклонений детерминированно ловится 1 полностью и 2 частично, 12 остаются рецензенту: проверки измеряют исполнение контракта, а не одобрение владельца.
- `research`: у утверждений-советов обязателен `claim_kind` (`mechanic`, `observation`, `opinion`) с проверкой происхождения; причина для наблюдения редактору не передаётся; для обзоров стратегий обязательны решения сильных игроков с таймкодом или цитатой, иначе handoff сообщает, что блок советов писать не из чего.
- Подготовлены пакеты 1.20.15: editor-team 1.15.15, research-team 1.11.10, manacost-publish 1.12.13.

## [1.20.14] — 2026-11-09

- `editor`: план объяснения с вопросами, вкладом разделов и предпосылками; полная проверка блоков статьи и связей в native и обычной редактуре Go/Python. Нельзя подтвердить всю статью цитатой только из вступления; намеренные повторы сохраняются по функции. Общие fixtures проверяют одинаковый разбор Markdown/HTML. Пакеты editor-team 1.15.14, research-team 1.11.9, manacost-publish 1.12.12, выпуск 1.20.14.

## [1.20.13] — 2026-11-09

- `editor`: сохранённое задание статьи с требованиями владельца и выбранными отрывками старых гайдов; перенос при исправлении и продолжении, проверка каждого пункта и примера, сброс устаревших отзывов при новом замечании. Автор получает короткое задание вместо полного каталога проверок; meta-report поддерживает тот же контекст. Пакеты editor-team 1.15.13, research-team 1.11.8, manacost-publish 1.12.11, выпуск 1.20.13.

## [1.20.12] — 2026-11-09

- Требования владельца к статьям закреплены в общем стандарте, EditorTeam, ResearchTeam и Manacost Publish: полезная глубина без очевидностей и пересказа карт, простой язык, подтверждённые причины советов и реалистичные схемы.
- Native writer и literary reviewer получают задания по пользе абзацев, жанру, схемам и сохранению замечаний между версиями; fact reviewer проверяет основания расстановки и согласованность подписей. Журнал editorial-decisions.md ведёт и передаёт агент, не helper.
- Из BG-шаблонов убраны обязательные истории со стримов, шпаргалка, одинаковые начала и формула заголовка. BG meta-report 0.2.0: check больше не требует истории и явно возвращает publication_ready=false; формальная диагностика не является одобрением статьи.
- Подготовлены пакеты 1.20.12: editor-team 1.15.12, research-team 1.11.7, manacost-publish 1.12.10. Новые инструкции и регрессии не заменяют содержательную проверку будущих статей.

## [1.20.11] — 2026-11-09

- `editor`: из инструкций агентов удалены обязательные этапы с фиксированной моделью и привязка к серверным путям и командам; выбор навыков и проверок опирается на текущую рабочую копию.

## [1.20.10] — 2026-11-05

- `editor`: подбор одобренных примеров по редакторской функции; сохранение правок из native publication в pending capture; продолжение исследования из черновика с неизменяемыми источниками и повторными независимыми проверками.

## [1.20.9] — 2026-11-05

- `editor`: шаблон обзора стратегии Полей сражений `references/battlegrounds-strategy-template.md` в пакете EditorTeam — подготовка (тексты карт из MCP, источник оценки), каркас статьи с образцами из гайда о мурлоках, подописание, анонсы для Telegram/VK и excerpt, проверка перед сдачей и список того, чего не делать. Пакет editor-team 1.15.9, выпуск 1.20.9.

## [1.20.8] — 2026-11-05

- `editor`: раздел 5 стандарта практического обзора — оформление BG-обзоров по образцам hs-manacost.ru 2024–2026: формула заголовка (оценка только с данными), вступление с предмета и абзац-обещание, «существо» вместо «боец», блок «Совет:» и шпаргалка без новых фактов, эффекты карт по проверенному тексту, формат анонса для Telegram/VK и excerpt. В профиль `battlegrounds-article` добавлена проверка `terminology.minion-fighter`. Пакеты editor-team 1.15.8, research-team 1.11.5, manacost-publish 1.12.7, выпуск 1.20.8.

## [1.20.7] — 2026-11-05

- `editor`: стандарт практического обзора закрепляет концепт обзора стратегии Полей сражений (решения партии вместо пересказа существ, расстановка, честные финальные столы) и вычитку живости после правок рецензентов: внутренняя кухня, висящие ссылки, цепочки страховок, канцелярит, двусмысленность, порядок терминов, однообразный каркас абзацев. Пакеты editor-team 1.15.7, research-team 1.11.4, manacost-publish 1.12.6, выпуск 1.20.7.

## [1.20.6] — 2026-11-05

- `editor`: согласованы общий профиль Manacost 0.3.0, голос, native author/prose и eval-инструкции: живые глаголы, осмысленные ремарки, сдержанная ирония, разнообразная композиция. Архивные частоты больше не задают обязательное начало и длину абзаца. Фактологические ограничения сохраняются; task_context для обновлённого профиля получают заново через resolver.

## [1.20.5] — 2026-11-05

- `editor`: композиция и авторская интонация по анализу пяти выбранных гайдов Koloda: замысел, развитие мысли, цена решения, осмысленные повторы и завершение исходного вопроса. Приёмы подключены к native author/prose, candidate-промпту и литературной диагностике; платные оригиналы остаются приватными.

## [1.20.4] — 2026-11-05

- `research/editor`: исполняемый адресный поиск по вопросам читателя с прежними адаптерами, bounded queue, журналом попыток и discovery-only кандидатами; площадки сохраняются в followups и дедупликации. Native research использует цикл до генерации. Author/prose и литературная диагностика усилены под точный, связный и выразительный русский без пустых рамок, выдуманного опыта и квот метафор.

## [1.20.3] — 2026-11-05

- `editor`: сквозной native author task с opt-in языковыми примерами; canonical Node-helper поставляется и в Python wheel, и в skill-пакетах. Приватный capture draft/AI/final с явным типом источника и проверкой хешей; readiness-gate отдельно отмечает технические проверки и отсутствующий human замер.
- `editor`: банк языковых правок (10 записанных кандидатов без выдуманного human approval), подбор подтверждённых примеров в eval-provider, защита holdout и hash одобрения. 14 синтетических регрессий русского языка, контекстная редактура candidate-промпта и A/B-конфигурация для существующего blind review/Potato. Качество реальных статей пока не измерено.
- `research`: opt-in BGE reranker для сохранённого JSON Scrape.do, отдельное ML-окружение, закреплённые веса, сохранение исходных позиций/URL и discovery-only; реальный offline smoke и контрактные тесты. Production-поиск и skill-пакеты не переключались.
- `repo`: PNG-логотип ManacostTeam, созданный встроенным imagegen; добавлен в README и назначен иконкой проекта в T3.
- `editor`: Potato 2.14.0 — необязательный локальный интерфейс слепого A/B-review; экспорт без ключа вариантов, импорт оценок с reviewer/evidence/временем из журнала и прежним `blind_review.js`. Сервер только loopback, модельные подсказки отключены; реальные человеческие оценки не подменяются синтетическими тестами.

## [1.20.2] — 2026-11-05

- `repo`: согласован поэтапный план production-подготовки существующих интеграций двух сайтов; критерии качества, staging и отката — в `docs/PRODUCTION_READINESS.md`.
- EditorTeam 1.15.2: новая неизменяемая упаковка карточного снимка от 2 ноября; прежние манифесты сохранены.
- Автообновление карт сохраняет candidate artifact вместо push в main; snapshot включается только в проверенный выпуск с повышением версии.
- Добавлен регрессионный сценарий обновления asset с сохранением истории выпусков.

## [1.20.1] — 2026-10-29

- `repo`: добавлены руководство разработчика `CONTRIBUTING.md`, указатель `docs/README.md` и полная карта каталогов. Указаны канонические исходники, адаптеры навыков, сборки и потребители общих контрактов.
- `repo`: `tools/check.py` запускает существующие проверки выбранной области из любого каталога; `--list` и `--dry-run` помогают выбрать команды. Зависимости остаются модульными, существующие пути и release-артефакты сохранены.
- `repo`: тест параллельного импорта funmeta учитывает канонический путь временного каталога на macOS; проверяемая защита журнала сохранена.

## [1.20.0] — 2026-10-27

- EditorTeam 1.15.0: critic получает до двух повторов после ответа не по схеме (`EDITOR_CRITIC_RETRIES`), каждый с последним ответом и полным списком ошибок. Правка запятой, тире или кавычек внутри сильного фрагмента не считается его потерей.
- Отклонённая правка по-прежнему возвращает исходник; однозначная корректура из кандидата приходит отдельно в `proofread_salvage`. Без находки Hunspell или LanguageTool в этом месте переносятся только ё, кавычки и тире по решениям `typography.yaml` (для корпуса: без ё, прямые кавычки, длинное тире, диапазон через дефис); публикационного допуска это не даёт.
- Совет с условием проверяется во всех предложениях с его картой (`condition_repeats`). Ответ, обрезанный по лимиту токенов, — ошибка; сроки анализаторов растут с длиной текста; LanguageTool передаёт точный отмеченный фрагмент. Вход critic короче: diff выравнивается по строкам, однотипные предупреждения сводятся.
- В golden-эталоны `audit` добавлены диагностические поля 1.18.0. Живой прогон с моделью и `blind_review.js gate` после изменений не выполнялись; улучшение текста не заявляется. Подробности: docs/EDITOR_WEAKNESS_FIXES_2026-10-27.md.

## [1.19.0] — 2026-10-25

- EditorTeam 1.14.0: пары «черновик → эталон» владельца, слепое A/B-сравнение с рубрикой «интересно / механично» и протокол «поправка → кейс»; детектор пересказа текста карт, голых упоминаний и плотности инсайта с порогами по корпусу. Метрика качества появится только после реальных пар владельца.
- ResearchTeam 1.11.0: recall-бенчмарк на 37 кейсов с разбивкой по классам источников и историей, поиск волнами (en/ru/zh, переход по ссылкам, опровержения) с критерием насыщения, обязательная карта покрытия; тип записи insight и блок «Неочевидное» в editor-ready с проверкой валидатором. Очередь расшифровок хранит команду списком аргументов.
- Manacost Publish 1.12.0 получает обновлённые общие контракты editor и research.
- Release-архивы навыков больше не коммитятся: сборка пишет их в игнорируемый `build/team-skills/<версия>/`, в Git остаётся манифест (`index.json` с `download_base`, `SHA256SUMS`), архивы публикуются ассетами GitHub Release через `tools/publish_team_skills.py` с проверкой SHA256. Установщик берёт локальную сборку, `--archives DIR` или ассет релиза и понятно останавливается, если ассет недоступен.
- Архивы 27 прежних выпусков (1.0.0–1.18.0, 499 файлов) перенесены в GitHub Releases `v<версия>` со сверкой SHA256 и удалены из рабочего дерева; история Git не переписывалась.

## [1.18.0] — 2026-10-23

- EditorTeam 1.13.0: общий Go-контракт 26 практик, 5 проверок логики и 7 сохранения во всех редакторских маршрутах, включая unchanged; отдельная проверка исходных ошибок и доказательное исправление по полным источникам.
- Снимки источников привязаны к точным SHA256, reviewer сообщает snapshot-доступ. Проверка предоставленных материалов не объявляется проверкой всех внешних фактов. Отрицательная оценка голоса и нерешённые смысловые замечания несовместимы с accept.
- Изменения голоса и сильных фрагментов требуют точных пар цитат с пользой и риском. Частотные рекомендации словаря не являются механическими запретами лексики. Инструментальные audit/analyze/validate-edit явно отделены от публикационного допуска.
- Manacost Publish 1.11.0: повторная проверка действующего контракта при export; сохранённые v1/v2 receipts не обходят текущие требования. История остаётся читаемой, новый допуск требует текущего run и независимых reviews.
- ResearchTeam 1.10.4 получает обновлённые общие редакционные контракты. Прежние release-архивы сохранены. Тесты валидаторов не являются доказательством улучшения каждой статьи.

## [1.17.0] — 2026-10-22

- EditorTeam 1.12.0: полный каталог 26 контекстных практик, проверки источников, логики и сохранения авторского голоса; новый CLI и обязательные отзывы native v3/Go critic.
- Manacost Publish 1.10.0: проверка полного покрытия, точных цитат и source_checks при submit/export; v1/v2 receipts совместимы.
- Убрано автоматическое отклонение по числу шаблонных фраз и повторённым процентам. 404/UTM не определяют авторство, DOI не проверяется выдуманной контрольной суммой.
- ResearchTeam 1.10.3 получает обновлённый общий публикационный контракт и справочник практик. Прежние архивы не изменены. Тесты протокола не считаются доказательством улучшения прозы.

## [1.10.2] — 2026-10-19

- Пересобран неизменяемый пакет EditorTeam после автоматического обновления русского справочника карт: 150 новых названий. Архивы 1.10.1 сохранены.
- Go-адаптер Markdownlint принимает молчаливый успешный ответ и отклоняет nonzero exit без диагностик, включая пустой JSON.
- Сохранены результаты повторного живого сравнения, независимых рецензий, research→guide и разбора восьми архивных гайдов; общий выигрыш качества не заявляется.

## [1.10.1] — 2026-10-19

- EditorTeam: точные референты и условия вместо необязательных замен; обычные подарки не подменяются Темными дарами. Markdownlint получает корректно сериализованный файл без модельного исправления MD047.
- ResearchTeam: уточнения наследуют приоритет; дедупликация и повторное планирование сохраняют связи со всеми вопросами, разделами и источниками.
- Manacost Publish: next передаёт вопросы, советы и их evidence по главам с сохранением условий, ограничений и контрдоказательств. Старый handoff v1 и независимые фактические проверки сохранены.

## [1.8.0] — 2026-10-15

- EditorTeam 1.8.0 и Manacost Publish 1.2.0: независимый аудит исходных фактов и прозы по frozen corpus. Хеши исходников, точные цитаты, внешние snapshots и capture receipts проверяются; модельный отзыв не подтверждает human gold или текущую истинность статьи. Неподтверждённые тезисы образуют адресную очередь поиска.
- Проверены 12 полных приватных материалов: 38 выбранных утверждений (12 supported, 3 contradicted, 23 unverified) и 43 литературных замечания, включая проблемы извлечения. Исходники, pending-аннотации и holdout сохранены; процент улучшения не заявляется.
- Редакторский postflight замечает смену направления/строгости порога при тех же числах и расширение превосходства с архетипа на класс в совпадающей формулировке. Инструкция независимого reviewer дополнена проверкой области сравнения, причинности и модальности.
- Ночные проверки сохраняют явный NOT RUN без ключа. Неполные/пустые прогоны завершаются с ошибкой; пропавшие кейсы остаются в знаменателе, хороший исходник при отказе шлюза не считается удачной правкой. [Контракт и ограничения](docs/QUALITY_AUDIT.md).

## [1.7.2] — 2026-10-15

- Оформлен выпуск ManacostTeam на GitHub: девять переносимых навыков, combined plugin, контрольные суммы и WordPress-плагин 1.0.0. Страница загрузок обновлена с 1.0.1 на актуальные версии; ранее собранные архивы сохранены без изменений.
- EditorTeam применяет проверку фактов с учётом исходника во всех редакторских маршрутах; ResearchTeam и Manacost Publish передают проверяемые источники и отзывы. Подробности, совместимость и границы проверки — [заметка о выпуске](docs/releases/1.7.2.md).
- Установщик явно читает метаданные и Compose в UTF-8: установка навыков работает в Windows с системной кодировкой cp1251. Регрессионный тест проверяет установку при отключённом UTF-8 mode; проверка симлинков отдельно сообщает об отсутствии прав на их создание.

## Ранние изменения до 1.7.2 (без номера выпуска)

- `editor/teams` (Team skills 1.4.0): новый `$manacost-publish` ведёт материал от полных MCP-источников до файла через независимые фактологический и литературный отзывы в native Codex. Stdlib runner сохраняет версии, хеши и состояние, допускает две правки статьи и один recheck ошибочного отчёта; экспорт требует обеих проверок. Корпус из 12 материалов остаётся кандидатным до человеческой разметки. Portable package включает весь runtime; план и команды — `docs/PUBLICATION_QUICKSTART.md` и `docs/PUBLICATION_IMPLEMENTATION_PLAN.md`.

- `editor/research` (Team skills 1.3.0): контракт проверенных утверждений и вопросов игрока, режим `reconstruct`, отдельный фактологический review и необязательная проверяющая модель; CLI decision coverage и очередь пробелов. Добавлены приватный импорт полных материалов Manacost MCP, подготовка слепого benchmark, Promptfoo edit/reconstruct и необязательные адаптеры Trafilatura/LangExtract/Sentence Transformers с экспортом для DSPy/RAGChecker. Реальные человеческие оценки и Council остаются следующими экспериментами. Контракт и команды — `docs/EDITORIAL_PIPELINE_V3.md`.
- `translate`: добавлен Docker-подготовщик материалов для Codex без локальной LLM: терминологические выгрузки, контекст, стили, сегментный diff, translation memory и механический QA.
- `skills`: добавлен `wow-hearthstone-translator` для двухпроходного перевода игровых материалов.
- `editor` (EditorTeam 1.2.0): типографика через Typograf (`editor-team typography`: тире и неразрывные пробелы, кавычки прямые по `СТИЛЬ.md`, названия карт и разметка защищены, результат проверяется), необязательные подсказки опечаток SAGE (`editor-team spelling-hints`, веса не скачиваются без `--download`) и второй читающий аудитор ru-text 2.9.3 (`editor-team ru-audit`, агент `.claude/agents/ru-auditor.md` только с Read/Grep/Glob). Подробности — `editor/.claude/skills/hs-edit/references/external-checks.md`.

## Ранние изменения до 1.0 (без номера выпуска)

### Added

- EditorTeam: единая source-aware проверка фактов для старых `/edit`/AG-UI и `/v2/edit`, включая все глубины правки и `EDITOR_REVIEW_MODEL`. Go fact reviewer подтверждает сохранение уверенности и дословные confidence quotes для medium/low, как Python. Critic отклоняет accept при оценках сохранения фактов/смысла ниже 8 и не допускает неизвестную severity. Запросы и JSON/SSE-контракты старых клиентов сохранены; выпуск Team skills 1.7.2 (EditorTeam 1.7.2, ResearchTeam 1.3.1, Manacost Publish 1.1.1).

- Повторная проверка всех модулей: исправлен lint EditorTeam, UTF-8 вывод resolver/установщика и чтение subprocess в Windows-тестах, метаданные ZIP WordPress закреплены независимо от ОС. API завершает соединение с ограниченным дочитыванием, чтобы HTTP 503/413 не терялись при сбросе TCP. Выпуск Team skills 1.7.1 (EditorTeam 1.7.1, TranslateTeam 1.2.1); старые архивы сохранены. Результаты и ограничения — `docs/AUDIT_2026-10-14.md`.

- Граница фактов ResearchTeam → EditorTeam: snapshot и хеш источника, проверка цитаты, актуальный semantic audit с хешами записей; примеры глав привязаны к проверенным claims. Обязательная проверка новых утверждений во всём тексте отклоняет неподтверждённые редакторские добавления и возвращает исходник. Контракт и миграция: `docs/FACTUAL_BOUNDARY.md`; выпуск Team skills 1.7.0 (EditorTeam 1.7.0, ResearchTeam 1.3.0, Manacost Publish 1.1.0).

- Установщик релизных навыков для Codex/Claude/Agent Skills, серверного Compose и WordPress-плагина. Единый API с токеном, выбором игры и контекстом Манакоста; WordPress показывает результаты для ручного применения. Платные вызовы по умолчанию отключены.

- Манакост — основной редакционный профиль всех шести игр; общий голос и оформление отделены от игровых терминов. Общие жанры, изолированные проверки/словари и переносимые EditorTeam 1.6.0 / TranslateTeam 1.2.0 (выпуск 1.6.0).

- Общий `task_context` для редакторских CLI/HTTP и Go `/v2/edit`, переводческих `/prepare` и `/memory/approve` для Hearthstone/WoW. Старые запросы сохраняют defaults и формат ответа.
- Изоляция переводческих словарей по игре, продукту и сборке, памяти — дополнительно по профилю, языкам и хешу словаря. Старые данные не перемещаются.
- Переносимые EditorTeam 1.5.0 и TranslateTeam 1.1.0 с общим stdlib runtime; выпуск Team skills 1.5.0 сохраняет прежние архивы. Контракт: `docs/TASK_CONTEXT.md`.

- Добавлен каталог общих skills: monorepo gate, packaging, research-to-publication, SVG regression, freshness audit и release/migration.
- В редакторский workflow добавлен обязательный вопрос о WordPress-шорткодах до редактуры, если пользователь не выбрал режим сам.
- `hearthstone-replay` импортирован в `XMLTeam/` с полной Git-историей; метаданные npm-пакета переведены на monorepo remote.
- Добавлен `xml-replay-analysis`: chat-workflow для извлечения из `.hsreplay.xml` анонимизированных фактов для гайдов — муллигана, ключевых эпизодов и вероятных архетипов.

### Planned

- Отдельно разобрать и исправить базовую синтаксическую ошибку в `svg`.
- Воспроизвести и классифицировать падающие benchmark-тесты `research`.
- Определить, нужен ли общий CI для независимых модулей и какие проверки в него входят.

## [2026-09-12] — создание монорепозитория

### Added

- Создан публичный репозиторий `Manacost-Labs/ManacostTeam`.
- Добавлены корневые `README.md`, `CONTEXT.md`, `CHANGELOG.md` и `AGENTS.md`.
- Добавлен модуль `job/` с пакетами оценки вакансий и отбора игровых авторов.

### Changed

- `EditorTeam` импортирован в `editor/` с сохранением Git-истории.
- `ResearchTeam` импортирован в `research/` с сохранением Git-истории.
- `SVGTeam` импортирован в `svg/` с сохранением Git-истории.

### Migration notes

- Локальные незакоммиченные изменения прежнего `SVGTeam` не вошли в `main` и сохранены в исходной рабочей папке.
- Существующие ошибки импортированных модулей не исправлялись в рамках структурной миграции.
