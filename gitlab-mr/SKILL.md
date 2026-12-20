---
name: gitlab-mr
description: "Use for GitLab merge requests: inspect, comment, pipelines, approve state, create, merge."
version: 1.0.0
license: MIT
platforms: [linux, macos]
tags: [gitlab, merge-requests, rest-api, review]
---

# GitLab Merge Requests

Работает с merge request'ами GitLab через REST API v4: список MR, детали MR, комментарии/обсуждения, добавление комментария и создание MR. Поддерживает gitlab.com и self-hosted GitLab.

## When to Use

- Пользователь упомянул GitLab, MR, merge request, ссылку `gitlab.com/.../-/merge_requests/...` или прислал такую ссылку.
- Нужно посмотреть список MR, детали конкретного MR, комментарии/обсуждения к нему.
- Нужно оставить комментарий в MR или создать MR из ветки `source` в `target`.
- Если пользователь просто прислал ссылку на MR: сделай `show` и `comments` из сохранённого/полученного ответа API и кратко перескажи состояние, ветки, описание и обсуждение.

## Prerequisites

- `GITLAB_TOKEN` в окружении или `export GITLAB_TOKEN=...` в `~/.zshrc` / `~/.bashrc` / `~/.profile`. Скрипт сам читает env, затем rc-файлы. Токен никогда не печатать и не пересылать в чат.
- Scope: `api` (создание MR и комментариев; чтение тоже работает), `read_api` достаточно только для чтения.
- Self-hosted GitLab: задай `GITLAB_URL=https://<host>` в окружении или rc-файле. По умолчанию `https://gitlab.com`. Если в аргументе передана полная ссылка GitLab, хост берётся из неё.
- Python 3, только стандартная библиотека.
- Если токена нет, скрипт завершается и печатает подробную инструкцию, как его получить. Передай эти шаги пользователю.

## How to Run

Запускай скрипт навыка в shell:

```bash
python3 "<skill_dir>/scripts/gitlab_mr.py" <command> ...
```

`<skill_dir>` — каталог этого навыка (рядом с `SKILL.md` лежит `scripts/gitlab_mr.py`).

Проект можно указывать как `group/project` (включая вложенные группы `group/sub/project`), как полный URL проекта или как URL MR. Для `show`/`comments`/`comment` можно передать полный URL MR вместо пары проект + iid.

### Команды

```bash
# Список MR (state: opened, merged, closed, all)
python3 "<skill_dir>/scripts/gitlab_mr.py" list <project> --state opened

# Детали MR
python3 "<skill_dir>/scripts/gitlab_mr.py" show <project> <iid>
python3 "<skill_dir>/scripts/gitlab_mr.py" show 'https://gitlab.com/group/project/-/merge_requests/123'

# Комментарии/обсуждения MR
python3 "<skill_dir>/scripts/gitlab_mr.py" comments <project> <iid>

# Добавить комментарий
python3 "<skill_dir>/scripts/gitlab_mr.py" comment <project> <iid> "Текст комментария"

# Создать MR (source должен быть уже запушен в GitLab)
python3 "<skill_dir>/scripts/gitlab_mr.py" create <project> \
  --source feature/foo --target main --title "Add foo" --description "Описание" --draft

# Пайплайны MR, джобы пайплайна и хвост лога упавшего джоба
python3 "<skill_dir>/scripts/gitlab_mr.py" pipelines <project> <iid>
python3 "<skill_dir>/scripts/gitlab_mr.py" jobs <project> <pipeline_id>
python3 "<skill_dir>/scripts/gitlab_mr.py" log <project> <job_id> --tail 200

# Апрувы и мердж MR
python3 "<skill_dir>/scripts/gitlab_mr.py" approvals <project> <iid>
python3 "<skill_dir>/scripts/gitlab_mr.py" merge <project> <iid> [--sha SHA] [--remove-source-branch]
```

Для `show`/`comments`/`comment`/`pipelines`/`approvals`/`merge` вместо пары `<project> <iid>` можно передать полный URL MR. Для `jobs`/`log` `<project>` может быть путём проекта или URL.

## Procedure

1. Определи команду и проект. Если есть ссылка на MR — передавай её аргументом вместо ручного разбора хоста и пути.
2. Запусти скрипт. Токен и хосты скрипт берёт сам; не выводи токен.
3. Для `show` и `comments` отвечай по данным API: state, draft, author, source/target branch, web_url, description, комментарии с автором/временем/файлом и строкой (если есть), статусом resolved (если есть).
4. Для `comment` и `create` подтверди результат: iid созданного MR и `web_url`, либо id созданного комментария.
5. Отсутствующие поля не додумывай. Если API вернул 401/403/404 — сообщи код и что он значит (невалидный токен/нехватка scope/нет доступа или объекта), не печатая токен.

## Pitfalls

- Скрипт не делает `git push` и не создаёт ветки: `create` и `merge` вызывают только GitLab API, source-ветка должна существовать в проекте.
- Для создания MR, комментариев и мерджа нужен scope `api`; с `read_api` создание/мердж вернут 403.
- `merge` не игнорирует правила проекта: при неразрешённых обсуждениях, нехватке апрувов или красном пайплайне GitLab вернёт ошибку 405/406 — покажи её пользователю, не обходи.
- Ссылка на MR может содержать `?` и `#` — скрипт парсит путь и iid, но передавай URL в кавычках.
- Путь проекта в API URL-кодируется (`group%2Fproject`); не собирай API-запросы вручную.
- Токен не выводить в stdout, stderr, логи или ответы. Скрипт печатает только ответы API и сообщения об ошибках без заголовков авторизации.

## Verification

- `list` печатает MR с iid, state, ветками, автором, title и web_url.
- `show` печатает детали запрошенного MR, `comments` — несистемные комментарии/обсуждения.
- `comment` печатает id созданного комментария, `create` — iid и web_url созданного MR.
- `pipelines` печатает пайплайны MR, `jobs` — джобы, `log` — хвост лога; `approvals` — статус апрувов, `merge` — результат мерджа.
- При отсутствии `GITLAB_TOKEN` скрипт печатает инструкцию по получению токена.
