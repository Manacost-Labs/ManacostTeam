# Банк эталонных обложек PSDTeam

Здесь хранятся рецепты 12 утверждённых обложек, по одной на шаблон. Бинарные арты в Git не попадают. Они лежат в локальном банке `${PSD_COVER_BANK}`, по умолчанию `~/Documents/ManacostTeam/output/cover-templates`.

- `specs/*.filled.json` — переносимые спеки. Пути записаны через `${PSD_COVER_BANK}` и `${PSD_MASTER_PSD}`. На другой машине задайте переменные окружения с этими именами.
- `sources.lock.json` — SHA-256 и размер каждого исходника, где он используется, и команда для его восстановления: `asset_finder.py fetch-art <ID>` для карт или `hs_client_assets.py search/extract` для ассетов клиента.
- Эталонные рендеры для `regress` лежат в банке: `${PSD_COVER_BANK}/baselines/<NN_шаблон>.jpg`.

Это не пакет навыка: папка `psd/examples` не входит в `psd-team.zip`.

```powershell
# Все ли исходники на месте и не подменены
python psd/scripts/cover_templates.py sources --lock psd/examples/sources.lock.json

# После правки общего кода шаблонов: пересобрать все 12 и сравнить с эталонами (~25 с на шаблон)
python psd/scripts/cover_templates.py regress psd/examples/specs/*.json --out-dir build/cover-regress

# Изменение задумано и проверено глазами по *_diff.jpg и свежему рендеру: принять новые эталоны
python psd/scripts/cover_templates.py regress psd/examples/specs/06_triptych_banners.filled.json --out-dir build/cover-regress --accept

# Добавили или заменили исходник: перезаписать lock
python psd/scripts/cover_templates.py sources psd/examples/specs/*.json --lock psd/examples/sources.lock.json --write
```

Сборка детерминирована: на одной машине повторный рендер совпадает с предыдущим до пикселя. Поэтому `regress` по умолчанию строгий (`--max-mean 0.5`, `--max-changed 0.002`, `--max-tile 3`). Проверка по худшему тайлу 1/72 кадра ловит даже локальный сдвиг одной буквы на ленте.
