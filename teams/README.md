# Переносимые Team skills

Тринадцать entrypoints для восьми подразделений перечислены в [registry.json](registry.json). Их вспомогательные ресурсы собираются из канонических исходников модулей; не редактируйте готовые архивы и не копируйте vendor-specific workflow вручную.

[Стандарт, команды, импорт и проверки](../docs/TEAM_STANDARD.md). Номер подготовленного выпуска — поле `release_version` в [registry.json](registry.json); манифест лежит в `release/team-skills/<release_version>/`, а `python tools/build_team_skills.py` сохраняет архивы в `build/team-skills/<release_version>/`. Последний опубликованный выпуск указан в корневом README и в GitHub Releases; публикация GitHub Release выполняется отдельно.
