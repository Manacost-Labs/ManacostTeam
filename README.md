# ManacostTeam

<img src="docs/assets/manacost-team-logo.png" alt="Логотип ManacostTeam" width="112">

Инструменты Manacost Labs для исследования, подготовки и оформления материалов о Hearthstone. Один Git-репозиторий, отдельные модули со своими зависимостями и проверками.

## Быстрый старт

- **Реклама Sirus** — `/sirus-team <ссылка на новость>` для поста и обложки или `$sirus-team только PSD <тема>`. [SirusTeam](teams/sirus-team/SKILL.md) использует локальные ассеты, собирает квадрат без рамки и сохраняет слои в PSD.

- **Подготовить статью в Codex** — вызовите `$manacost-publish` с темой или ссылкой. Отдельный API модели не нужен. [Запуск публикационного процесса](docs/PUBLICATION_QUICKSTART.md).
- **Запустить специализированный сценарий** — [мета-отчёт ладдера](skills/meta-report/SKILL.md), [мета-отчёт Полей сражений](skills/bg-meta-report/SKILL.md), [фан-колоды](skills/funmeta/SKILL.md), [гайд по герою](skills/battlegrounds-hero-guides/SKILL.md).
- **Установить навыки или сервер** — [Codex, Claude, серверный API и WordPress](docs/INSTALL.md). Для редакторских инструментов в браузере есть отдельная [Studio](studio/README.md).
- **Изменить код** — прочитайте [AGENTS.md](AGENTS.md) и [CONTRIBUTING.md](CONTRIBUTING.md). Команда `python tools/check.py --list` показывает области проверок. Устанавливайте зависимости только нужного модуля.

```bash
git clone https://github.com/Manacost-Labs/ManacostTeam.git
cd ManacostTeam
python tools/check.py --list
```

## Как модели редактируют тексты о Hearthstone

В [Manacost Editor Benchmark 2.0](docs/benchmarks/meb-2.0/README.md) пять моделей выполнили по 112 заданий. В отчёте есть разбивка по типам правок и проверка того, как поиск названий карт влияет на результаты.

[![Сравнение Manacost 12B v4c, Opus 5.5 и трёх моделей GPT по общему баллу, доле пройденных заданий и текстам без клише](docs/benchmarks/meb-2.0/results.svg)](docs/benchmarks/meb-2.0/README.md)

## Структура

```text
Данные      research/ + XMLTeam/       источники, доказательства, реплеи
Материал    editor/ + translate/      текст, проверка, термины и перевод
Оформление  svg/ + psd/               инфографика и редакционные обложки
Работа      marketing/ + job/         кампании и найм
Интерфейсы  studio/ + server/         браузерные инструменты и серверный API
Доставка    deploy/ + integrations/   развёртывание и интеграции
```

[Карта владельцев кода и контрактов](CONTEXT.md) объясняет, где менять каждый этап и как модули обмениваются результатами. [Указатель документации](docs/README.md) отделяет действующие контракты от планов и исторических проверок.

В Windows канонический checkout — `C:\Users\zulut\Documents\ManacostTeam-unified`. Соседний `ManacostTeam` хранит старые рабочие копии и материалы. Его независимые Git-репозитории не нужны для работы основного проекта.

## Навыки и версии

- **Исходники** — [`teams/`](teams/) хранит переносимые точки входа и единый [реестр](teams/registry.json). [`skills/`](skills/) хранит локальные сценарии, а адаптеры Codex и Claude направляют к каноническим инструкциям.
- **Подготовлено** — `release_version` в реестре указывает манифест в [`release/team-skills/`](release/team-skills/). Архивы собираются в `build/team-skills/` и не коммитятся.
- **Опубликовано** — [выпуски GitHub](https://github.com/Manacost-Labs/ManacostTeam/releases). Новый манифест в Git сам по себе не публикует архивы.
- **Установлено** — версия в фактически используемой копии навыка. Сборка или обновление исходников не заменяет установку. [Порядок установки и проверки](docs/INSTALL.md).

Поведение меняется по [стандарту команд](docs/TEAM_STANDARD.md), а изменения отражаются в [CHANGELOG](CHANGELOG.md). Секреты задаются в окружении нужного процесса, список настроек приведён в [`.env.example`](.env.example). Не все модули автоматически читают корневой `.env`.
