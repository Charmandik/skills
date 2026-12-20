---
name: jira-task
description: "Use for Jira tasks: inspect issue, comments, search, comment."
version: 1.0.0
license: MIT
platforms: [linux, macos]
tags: [jira, issue-tracker, rest-api, tasks]
---

# Jira Task

Читает и комментирует задачи Jira через REST API: детали задачи, комментарии, поиск задач (по умолчанию — назначенные на меня), добавление комментария. Поддерживает Jira Cloud и Jira Server/Data Center.

## When to Use

- Пользователь упомянул Jira, задачу/тикет, фичу или баг и прислал ключ (`PROJ-123`) или ссылку `.../browse/PROJ-123`.
- Нужно посмотреть описание, статус, исполнителя, вложения, ссылки и комментарии задачи.
- Нужно найти свои задачи или задачи по JQL.
- Нужно оставить комментарий в задаче.
- Если пользователь просто прислал ссылку: сделай `show` и кратко перескажи суть, статус, требования и обсуждение.

## Prerequisites

- `JIRA_API_TOKEN` в окружении или `export JIRA_API_TOKEN=...` в `~/.zshrc` / `~/.bashrc` / `~/.profile`. Скрипт сам читает env, затем rc-файлы. Токен никогда не печатать и не пересылать в чат.
- `JIRA_URL` — базовый URL инстанса (например `https://company.atlassian.net` или `https://jira.company.com/jira`). Для ссылки на задачу хост берётся из неё, для ключа `PROJ-123` нужен `JIRA_URL`.
- Jira Cloud: ещё нужен `JIRA_EMAIL` (email аккаунта) — авторизация Basic `email:api_token`, API v3, body в ADF (скрипт конвертирует текст в ADF сам).
- Jira Server/Data Center: personal access token работает как `Authorization: Bearer`, API v2. `JIRA_EMAIL` не нужен; если задан — используется Basic.
- Если токена нет, скрипт завершается и печатает подробную инструкцию, как его получить. Передай эти шаги пользователю.

## How to Run

```bash
python3 "<skill_dir>/scripts/jira.py" <command> ...
```

`<skill_dir>` — каталог этого навыка (рядом с `SKILL.md` лежит `scripts/jira.py`).

### Команды

```bash
# Детали задачи + комментарии (ключ или полный URL)
python3 "<skill_dir>/scripts/jira.py" show PROJ-123
python3 "<skill_dir>/scripts/jira.py" show 'https://company.atlassian.net/browse/PROJ-123'

# Мои незакрытые задачи (или свой JQL)
python3 "<skill_dir>/scripts/jira.py" list
python3 "<skill_dir>/scripts/jira.py" list --jql 'project = PROJ AND status = "In Progress"' --limit 20

# Добавить комментарий
python3 "<skill_dir>/scripts/jira.py" comment PROJ-123 "Текст комментария"
```

## Procedure

1. Определи задачу: ключ `PROJ-123` или URL. Для URL хост и контекстный путь (например `/jira`) берутся из ссылки.
2. Запусти скрипт. Токен и заголовки авторизации скрипт берёт сам; не выводи токен.
3. По `show` отвечай по данным API: ключ, summary, тип, статус, приоритет, assignee, reporter, метки, компоненты, описание, вложения/связи, комментарии (автор, дата, текст).
4. По `comment` подтверди, что комментарий создан (id/ссылка из ответа API).
5. Отсутствующие поля не додумывай. При 401/403/404 сообщи код и причину (невалидный токен, нет доступа, задача не найдена), не печатая токен.

## Pitfalls

- Jira Cloud API v3 требует body в ADF; для комментариев скрипт оборачивает текст в ADF. Server/DC API v2 принимает plain text.
- Для Cloud нужен именно API token (не пароль) и `JIRA_EMAIL`; для Server/DC — personal access token.
- Контекстный путь self-hosted Jira (`/jira`) входит в `JIRA_URL` или берётся из URL задачи; не отбрасывай его.
- Ссылки на вложения могут требовать авторизации в браузере; не пытайся скачать их без токена.
- Токен не выводить в stdout, stderr, логи или ответы.

## Verification

- `show` печатает ключ, summary, статус, описание и комментарии задачи.
- `list` печатает ключи, статусы, приоритеты и summary найденных задач.
- `comment` печатает id созданного комментария.
- При отсутствии `JIRA_API_TOKEN` скрипт печатает инструкцию по получению токена.
