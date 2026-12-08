# Переносимые Team skills

[`registry.json`](registry.json) — каталог навыков, их версий, команд-владельцев и исходников. `teams/<имя>/SKILL.md` задаёт переносимый процесс. Ресурсы берутся из путей `source` и упаковываются по путям `destination`. Правьте исходники, не архивы.

| Статус | Где проверить |
| --- | --- |
| Подготовлено | Поле `release_version` в реестре и [манифест выпуска](../release/team-skills/) |
| Собрано локально | `python tools/build_team_skills.py` создаёт архивы в `build/team-skills/<release_version>/` |
| Опубликовано | [GitHub Releases](https://github.com/Manacost-Labs/ManacostTeam/releases) и ассеты соответствующего тега |
| Установлено | Метаданные навыка по фактически вызываемому пути, а не версия текущего checkout |

Команды сборки, правила неизменяемости и импорт описаны в [TEAM_STANDARD](../docs/TEAM_STANDARD.md) и [INSTALL](../docs/INSTALL.md).
