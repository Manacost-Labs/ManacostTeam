# Автодеплой на сервер 151

Пуш в `main`, затрагивающий `editor/`, `research/`, `translate/`, `studio/`,
`server/`, `shared/`, `games/`, `profiles/`, `deploy/151/` или сам workflow
`deploy-151.yml`, обновляет compose-проект `editorteam` на сервере 151 после
проверок. Ручной запуск — `workflow_dispatch` в Actions (только с ветки `main`).

Чтобы опубликовать изменения без автодеплоя, добавьте `[skip deploy 151]`
в сообщение **последнего коммита, который попадёт в `main`** (при merge или
squash — в сообщение итогового коммита). На таком push пропускаются оба job
Deploy 151. Остальные workflows работают по своим фильтрам. Не используйте
`[skip ci]`: этот маркер действует и на остальные проверки.

## Состав

| Файл | Назначение |
|---|---|
| `.github/workflows/deploy-151.yml` | gate по CI коммита, затем деплой на self-hosted раннере `manacost-151` |
| `deploy/151/wait_for_ci.py` | проверяет диапазон push, вычисляет ожидаемые workflow и ждёт их успеха |
| `deploy/151/deploy.sh <sha>` | обновление рабочей копии, сборка, запуск, проверка, откат |
| `deploy/151/compose.studio.yml` | третий оверлей: `studio`, `translator`, `research` |
| `deploy/151/editorteam-docker.service` | шаблон systemd-юнита с тремя compose-файлами |
| `deploy/151/nginx-studio.hearthpulse.net.conf` | vhost `studio.hearthpulse.net` → `127.0.0.1:8796` |

Стек: `docker compose -p editorteam --env-file /srv/editorteam/server.env
-f editor/docker-compose.yml -f /srv/editorteam/compose.server.yml
-f deploy/151/compose.studio.yml`. Относительные пути в оверлее считаются от
`editor/` (каталога первого файла).

## Как работает пайплайн

1. **CI gate** (GitHub-hosted, `ubuntu-latest`). Берёт список изменённых
   файлов из `git diff <before> <GITHUB_SHA>` по всему push, а не только по
   последнему коммиту. Если `before` отсутствует, нулевой или недоступен в Git,
   gate блокирует деплой. Studio CI, Research CI, Translate CI, Editor CI и
   Portable Team skills ожидаются по своим `on.push` в точной версии workflow
   на `GITHUB_SHA`. Для пяти CI поддерживаются буквальные имена веток,
   точные пути и префиксы `dir/**`. Новый синтаксис фильтра нужно сначала
   поддержать в gate. Для push более чем из 1 000 коммитов фильтры путей
   не исключают проверки. Gate проверяет полный локальный diff и не пытается
   угадать серверное усечение списка путей или таймаут GitHub. Если отсюда
   следует ожидание run, которого GitHub не создал, деплой блокируется.

   Пустой ответ API не подтверждает ожидаемые проверки. Gate ждёт отсутствующие
   и незавершённые run до 45 минут. Требуется `completed/success`; в том числе
   `skipped`, `neutral` и `cancelled` не проходят. Проверяются workflow-файл,
   `push` в `main`, точный SHA и границы push из check suite. Run, созданный
   раньше исходного запуска Deploy 151, не засчитывается, даже если его
   недавно перезапустили. Повторная попытка подходящего run учитывается.
   API не передаёт общего ID push для этих workflow. Если временная граница
   отсекает нужный run, несколько разных run подходят одному workflow или
   найден другой push-run Deploy 151 с тем же или более поздним временем
   для этого SHA, gate не считает это успехом. Остальные workflows деплой
   не блокируют.

   При обычном ручном запуске gate берёт диапазон из последнего **push-run
   Deploy 151** для точного SHA выбранного `main` (включая run с маркером).
   Если такого push-run нет, gate блокирует деплой. У `workflow_dispatch`
   нет исходного `before`, и отсутствие CI не означает, что он не требовался.
   Явный флаг `skip_ci_gate` доступен только для аварийного ручного запуска
   из `main` и отключает проверку CI.

   Справка GitHub: [фильтры и diff](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#git-diff-comparisons),
   [workflow runs](https://docs.github.com/en/rest/actions/workflow-runs#list-workflow-runs-for-a-repository),
   [check suite](https://docs.github.com/en/rest/checks/suites#get-a-check-suite),
   [ручной запуск](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_dispatch).
2. **Деплой** (self-hosted `[self-hosted, manacost-151]`). Раннер делает
   sparse-checkout `deploy/151` и запускает `deploy.sh "$GITHUB_SHA"`. Скрипт
   работает над `/srv/projects/web/ManacostTeam`:
   - `flock` на `/run/lock/editorteam-deploy.lock` (плюс `concurrency:
     deploy-151` в Actions);
   - свободное место на разделе Docker: меньше 6 ГБ — `docker builder prune
     --filter until=72h` и `docker image prune -f`; всё ещё мало — выход до
     любых изменений;
   - рабочая копия с правками отслеживаемых файлов — остановка; иначе
     `git fetch origin` и `git checkout --detach <sha>`;
   - выбор состава: базовые сервисы editor + adapter всегда; `translator` — если
     в ревизии есть `compose.studio.yml`; `research` — если есть
     `/run/editorteam/research.env` с `SOURCE_GATEWAY_TOKEN`; `studio` — если
     есть `/srv/editorteam/studio.env` и три секрета в `/run/editorteam/studio/`.
     Пропущенное — предупреждение в логе, редактор обновляется всё равно;
   - `compose build` (старые контейнеры продолжают работать), затем `compose
     up -d` — пересоздаются только изменившиеся сервисы, простой gateway —
     секунды. `--remove-orphans` не используется, чтобы не задеть сервисы,
     временно выключенные из состава;
   - здоровье с ретраями до 300 с: `127.0.0.1:8740/health` (gateway),
     `127.0.0.1:8795/health` (adapter), `127.0.0.1:8796/health` (studio),
     healthcheck контейнеров `translator` и `research`;
   - провал любого шага после checkout — откат: checkout прежнего коммита,
     сборка, `up -d`, проверка здоровья. Код 1 — откат удался, код 2 — нет
     (нужно вмешательство). Если в прежней ревизии нет оверлея студии,
     контейнеры `studio/translator/research` удаляются;
   - уборка: `docker image prune -f` (только висячие образы), build cache
     старше 72 ч, вывод `df -h /`.

Сухой прогон (изменяющие команды печатаются, а не выполняются):

```bash
DRY_RUN=1 bash deploy/151/deploy.sh <sha>
```

Переопределения для тестов: `MANACOST_WORKDIR`, `EDITORTEAM_SERVER_DIR`,
`EDITORTEAM_SECRETS_DIR`, `MIN_FREE_GB`, `HEALTH_TIMEOUT` (см. шапку скрипта).

## Разовая настройка сервера

Пусть раннер работает от пользователя `gha-manacost` (подставьте своего).

1. **Раннер.** В репозитории Settings → Actions → Runners → New self-hosted
   runner; регистрация с метками `self-hosted,manacost-151`:
   ```bash
   ./config.sh --url https://github.com/Manacost-Labs/ManacostTeam --token <TOKEN> \
     --name manacost-151 --labels manacost-151 --unattended
   sudo ./svc.sh install gha-manacost && sudo ./svc.sh start
   ```
2. **Docker.** `sudo usermod -aG docker gha-manacost` и перезапуск сервиса
   раннера. Членство в группе `docker` равносильно root — раннер должен быть
   привязан только к этому репозиторию (не к организации).
3. **Рабочая копия.** Пользователь раннера должен писать в
   `/srv/projects/web/ManacostTeam` (git fetch/checkout):
   ```bash
   sudo chown -R gha-manacost: /srv/projects/web/ManacostTeam
   # либо общая группа: chgrp -R + chmod -R g+rwX + git config core.sharedRepository group
   ```
   Если владелец другой, добавьте `git config --global --add safe.directory
   /srv/projects/web/ManacostTeam` для пользователя раннера. Репозиторий
   публичный, `git fetch origin` по HTTPS ключей не требует. После первого
   автодеплоя копия стоит в detached HEAD на задеплоенном коммите — ручной
   `git pull` больше не нужен; правки в ней блокируют деплой.
4. **Чтение конфигурации.** Compose читает `env_file` на стороне клиента, то
   есть от пользователя раннера. Нужно чтение `/srv/editorteam/server.env`,
   `/srv/editorteam/compose.server.yml`, `/srv/editorteam/studio.env`,
   `/run/editorteam/research.env` и проход по `/run/editorteam/studio/`
   (секреты внутри монтируются демоном, скрипт лишь проверяет их наличие).
   Удобно: группа `editorteam`, файлы `0640 root:editorteam`, каталоги
   `0750`, `usermod -aG editorteam gha-manacost`.
5. **Студия — несекретные значения** в `/srv/editorteam/studio.env`:
   ```dotenv
   STUDIO_PUBLIC_URL=https://studio.hearthpulse.net
   OIDC_ISSUER=https://...
   OIDC_CLIENT_ID=...
   STUDIO_ALLOWED_SUBS=sub1,sub2
   LLM_MODEL=...
   CARD_CATALOG_FILE=...   # путь внутри образа studio
   ```
   Адреса внутренних сервисов и пути `*_FILE` задаёт сам оверлей.
6. **Студия — секреты** (tmpfs, готовит `prepare-secrets.sh`):
   `/run/editorteam/studio/oidc_client_secret`, `session_secret`,
   `source_gateway_token`. Монтируются read-only в `/run/secrets/studio/`.
7. **Research** — `/run/editorteam/research.env`:
   `SOURCE_GATEWAY_TOKEN=` (то же значение, что в `source_gateway_token`
   студии) и ключи провайдеров `REDDITAPIS_KEY`, `GETXAPI_KEY`,
   `TRANSCRIPTAPI_TOKEN`, `SCRAPE_DO_API_TOKEN`, `TINYFISH_API_KEY`. Кэш
   research лежит в tmpfs `/tmp` контейнера и при перезапуске сбрасывается.
   Translator хранит данные в томе `editorteam_translator-data`; необязательные
   `TRANSLATOR_ALLOWED_DOMAINS`/`TRANSLATOR_MAX_SOURCE_CHARS` — в `server.env`.
   `EDITOR_MODEL` обязателен именно в `server.env`: `editor/docker-compose.yml`
   подставляет его при разборе и без него останавливается с ошибкой
   (значение в `compose.server.yml` эту подстановку не заменяет). Деплой без
   него проваливается на выборе состава и откатывается до перезапуска сервисов.
   Температуры `EDITOR_TEMPERATURE_EDIT`/`EDITOR_TEMPERATURE_REWRITE`
   необязательны (0.2/0.7).
8. **Юнит.** Когда п. 5–7 готовы, замените юнит шаблоном (сохранив свой
   `ExecStartPre` подготовки секретов):
   ```bash
   sudo cp /etc/systemd/system/editorteam-docker.service{,.bak}
   sudo cp deploy/151/editorteam-docker.service /etc/systemd/system/
   sudo systemctl daemon-reload
   ```
   Перезапускать юнит не обязательно — следующий деплой поднимет студию сам.
9. **nginx + TLS** для `studio.hearthpulse.net` (DNS A/AAAA уже на 151):
   ```bash
   # 1) сначала только первый (HTTP) server{} и map из примера
   sudo cp deploy/151/nginx-studio.hearthpulse.net.conf /etc/nginx/sites-available/studio.hearthpulse.net
   #    временно закомментировать server{} на 443, затем:
   sudo ln -s ../sites-available/studio.hearthpulse.net /etc/nginx/sites-enabled/
   sudo nginx -t && sudo systemctl reload nginx
   sudo certbot certonly --webroot -w /var/www/letsencrypt -d studio.hearthpulse.net
   # 2) вернуть блок 443
   sudo nginx -t && sudo systemctl reload nginx
   ```
   Продление: `certbot renew` уже идёт по webroot; добавьте
   `--deploy-hook "systemctl reload nginx"`, если его нет.

## Безопасность self-hosted раннера

Репозиторий публичный, а раннер `manacost-151` состоит в группе `docker`
(равносильно root на сервере). PR из форка может изменить workflow в своей
ветке и попросить `runs-on: [self-hosted, manacost-151]`, поэтому чужой код
не должен запускаться без ручного одобрения.

Состояние на 2026-11-30:

- [x] Settings → Actions → General → «Approval for running fork pull request
  workflows from contributors» = **Require approval for all external
  contributors** (`approval_policy: all_external_contributors`; было
  `first_time_contributors`). Проверка:
  `gh api repos/Manacost-Labs/ManacostTeam/actions/permissions/fork-pr-contributor-approval`.
- [x] `GITHUB_TOKEN` по умолчанию только на чтение
  (`default_workflow_permissions: read`), Actions не одобряют PR.
- [ ] Ограничить раннер одним workflow. У раннера уровня репозитория нет
  списка разрешённых workflow; это умеет только группа раннеров организации
  (нужен org admin):
  1. Organization → Settings → Actions → Runner groups → New group
     `deploy-151`: Repository access — только `ManacostTeam`; «Allow public
     repositories» включить; Workflow access — «Selected workflows»:
     `Manacost-Labs/ManacostTeam/.github/workflows/deploy-151.yml@refs/heads/main`.
  2. На сервере удалить регистрацию в репозитории и зарегистрировать раннер в
     организации с группой:
     ```bash
     sudo ./svc.sh stop && ./config.sh remove --token <REMOVE_TOKEN>
     ./config.sh --url https://github.com/Manacost-Labs --token <ORG_TOKEN> \
       --runnergroup deploy-151 --name manacost-151 --labels manacost-151 --unattended
     sudo ./svc.sh start
     ```
  3. Проверка: `gh api orgs/Manacost-Labs/actions/runner-groups` (нужен scope
     `admin:org`) показывает `restricted_to_workflows: true` и один workflow;
     ручной запуск Deploy 151 проходит, а тестовый workflow другой ветки с
     `runs-on: [self-hosted, manacost-151]` остаётся в очереди.
- [ ] Не включать для раннера другие workflow и не добавлять метку
  `manacost-151` в другие репозитории.

## Откат вручную

```bash
cd /srv/projects/web/ManacostTeam
git log --oneline -5                     # найти рабочий коммит
cp deploy/151/deploy.sh /tmp/deploy-151.sh   # скрипт не должен меняться под собой при checkout
sudo -u gha-manacost bash /tmp/deploy-151.sh <good-sha>
```

`deploy.sh` сам проверит место, соберёт, поднимет и проверит здоровье. Если
скрипт недоступен, вручную:

```bash
git checkout --detach <good-sha>
docker compose -p editorteam --env-file /srv/editorteam/server.env \
  -f editor/docker-compose.yml -f /srv/editorteam/compose.server.yml \
  -f deploy/151/compose.studio.yml up -d --build
curl -fsS 127.0.0.1:8740/health && curl -fsS 127.0.0.1:8795/health
```

Чтобы временно остановить автодеплой: Actions → Deploy 151 → Disable
workflow, либо остановить сервис раннера.
