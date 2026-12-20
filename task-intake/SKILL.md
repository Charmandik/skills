---
name: task-intake
description: "Single entry point for a task: gather context and move it through the workflow."
version: 1.1.0
license: MIT
platforms: [linux, macos]
tags: [task, workflow, orchestrator, jira, figma, gitlab]
---

# Task Intake — оркестратор задачи

Единый навык на весь цикл работы над задачей: intake → контекст (Jira, Figma, GitLab) → реализация → MR → ревью → CI → мердж. Пользователь запускает только этот навык и говорит, что делать дальше; профильные навыки (`jira-task`, `figma-design-inspect`, `gitlab-mr`) он не вызывает вручную — оркестратор сам дёргает их скрипты и хранит состояние в файле задачи.

## When to Use

- Старт фичи/бага: ключ или ссылка Jira, вставленное описание, ссылки Figma/GitLab.
- Продолжение уже начатой задачи: «продолжай», «дальше», «что там по ревью», «проверь пайплайн», «создай MR», «смерджи» — без повторного пересказа контекста.
- Есть готовая фактура (MR URL, ссылка Figma, описание задачи) без предыдущего состояния — подхвати её и начни с соответствующего этапа.
- Пользователь просто прислал ссылку/описание — не спрашивай «что делать?», собери контекст и дай сводку.

## Prerequisites

- Профильные навыки лежат рядом в каталоге навыков `<skills_dir>`:
  - `<skills_dir>/jira-task/scripts/jira.py`
  - `<skills_dir>/figma-design-inspect/scripts/figma_get.py`
  - `<skills_dir>/gitlab-mr/scripts/gitlab_mr.py`
- Токены (`JIRA_API_TOKEN`, `FIGMA_TOKEN`, `GITLAB_TOKEN`) и инструкции по их получению — внутри профильных навыков. Оркестратор токены не хранит и не печатает; если токена нет, профильный скрипт сам печатает инструкцию — передай её пользователю.
- Python 3, только стандартная библиотека.

## State file

Состояние задачи хранится в `<notes_dir>/tasks/<task-key>.md` (по умолчанию `~/notes/tasks`, переопределяется `TASK_NOTES_DIR`). `<task-key>` — ключ задачи (`ANDR-122769`, `PROJ-123`), либо идентификатор из MR/URL.

- **В начале любого запуска сначала прочитай файл состояния**, если он есть. Не собирай заново то, что уже сохранено.
- После каждого этапа обновляй `stage:` и добавляй новые факты, не теряя старые.
- Шаблон:

```markdown
# <task-key>: <summary>
stage: intake
source: <url или "pasted text">
task:
  title: <...>
  status: <...>
figma:
  - <url>
jira:
  - <url>
gitlab:
  - <url>
mr: <url или ->
branch: <branch или ->
pipeline: <id/status или ->
notes: <краткие факты: DoD, ограничения, решения>
```

Этапы по порядку: `intake` → `context` → `implementation` → `mr` → `review` → `ci` → `merge` → `done`.

## How to Run

```bash
# классификация ссылок из текста задачи
python3 "<skill_dir>/scripts/collect_links.py" 'текст задачи'
python3 "<skill_dir>/scripts/collect_links.py" @/path/to/task.txt

# профильные скрипты (вызывает оркестратор, не пользователь)
python3 "<skills_dir>/jira-task/scripts/jira.py" show PROJ-123
python3 "<skills_dir>/figma-design-inspect/scripts/figma_get.py" '<figma-url>'
python3 "<skills_dir>/gitlab-mr/scripts/gitlab_mr.py" show '<mr-url>'
python3 "<skills_dir>/gitlab-mr/scripts/gitlab_mr.py" comments '<mr-url>'
python3 "<skills_dir>/gitlab-mr/scripts/gitlab_mr.py" approvals '<mr-url>'
python3 "<skills_dir>/gitlab-mr/scripts/gitlab_mr.py" pipelines '<mr-url>'
python3 "<skills_dir>/gitlab-mr/scripts/gitlab_mr.py" jobs <project> <pipeline_id>
python3 "<skills_dir>/gitlab-mr/scripts/gitlab_mr.py" log <project> <job_id> --tail 200
python3 "<skills_dir>/gitlab-mr/scripts/gitlab_mr.py" create <project> --source <br> --target <br> --title "<...>" --description "<...>" [--draft]
python3 "<skills_dir>/gitlab-mr/scripts/gitlab_mr.py" comment '<mr-url>' "текст"
python3 "<skills_dir>/gitlab-mr/scripts/gitlab_mr.py" merge '<mr-url>' [--remove-source-branch]
```

## Procedure по этапам

1. **intake** — получить текст задачи и ссылки.
   - Jira ключ/URL → `jira-task show`, взять summary, description, комментарии.
   - Текст вставлен → использовать как есть.
   - Другой трекер (YouTrack и т.п.) без адаптера → если не получилось получить описание, попроси вставить текст; ссылку сохрани в state.
   - Прогони `collect_links.py` по description + комментариям, разложи ссылки по state (`figma`, `jira`, `gitlab`, ...).
2. **context** — собрать контекст по ссылкам (каждый URL один раз):
   - `figma` → `figma_get.py` (кэш переиспользуется), затем разбор JSON: имя/id узла, размеры, ключевые экраны/ограничения. Не выводить большой JSON целиком.
   - `jira` (другая задача) → `jira-task show`.
   - `gitlab_mr` → `gitlab-mr show` + `comments` (при необходимости `approvals`, `pipelines`).
   - `gitlab_issue`, `gitlab`, `github`, `other` → сохранить как ссылки; `gitlab_issue` пока не поддержан API.
   - Выдай пользователю единую сводку: суть задачи и требования, дизайн-контекст, git-контекст, открытые вопросы. `stage: context`.
3. **implementation** — код пишет агент/пользователь (оркестратор только фиксирует ветку и решения в state). Если в окружении есть профильные навыки сборки/проверки — используй их.
4. **mr** — убедись, что ветка запушена (сам навык git push не делает), затем `gitlab-mr create`; сохрани `mr` URL и `stage: mr`.
5. **review** — по MR: `comments` + `approvals`; перескажи, что просят исправить и что уже resolved/approved. Если пользователь просит ответить — `comment`. `stage: review`.
6. **ci** — `pipelines <mr-url>`, взять последний пайплайн; `jobs <project> <pipeline_id>`; для упавших — `log <project> <job_id> --tail 200` и краткий разбор причины. `stage: ci`.
7. **merge** — проверить апрувы и зелёный пайплайн; если есть блокеры (красный CI, неразрешённые треды, не хватает апрувов) — сообщить и не мерджить без явного согласия пользователя. Иначе `merge <mr-url>` (при необходимости `--remove-source-branch`). `stage: merge` / `done`.
8. **done** — короткий итог: что сделано, ссылки на задачу/MR/пайплайн.

## Продвижение по процессу

- «продолжай» / «дальше» → прочитай state и выполни следующий этап после текущего `stage`.
- Пользователь называет этап («создай MR», «глянь ревью», «упал пайплайн на джобе X», «смерджи») → перейди сразу к нему, используя сохранённую фактуру; при необходимости обнови state.
- Дал только MR URL → создай state с `mr:` и начни с `review`.
- Дал только Figma-ссылку → начни с `context` для неё.
- Не заставляй пользователя пересказывать контекст и не проси его запускать `jira-task`/`figma-design-inspect`/`gitlab-mr` — это делаешь ты.

## Pitfalls

- Не дублируй API-код в оркестраторе — вызывай скрипты профильных навыков.
- Figma JSON может быть большим: не выводи его в контекст целиком, печатай только сводки; повторный `figma_get.py` для сохранённого узла HTTP не тратит.
- Ссылки с `&` и `?` передавай в кавычках.
- Токены не выводить в stdout, stderr, логи или ответы.
- `gitlab-mr` не пушит ветки и не создаёт их; `create`/`merge` работают только через API.
- Если профильный скрипт вернул 401/403/404 — сообщи причину (токен/scope/доступ), не обходи ограничения.

## Verification

- В state-файле после каждого запуска актуальный `stage` и факты (ссылки, MR, ветка, пайплайн).
- Для каждого `figma`/`jira`/`gitlab_mr` контекст получен профильным скриптом либо явно указана причина, почему нет.
- Команды «продолжай» и «сделай этап X» работают из сохранённого состояния без повторного сбора контекста.
- Итоговые ответы содержат факты из API/JSON, а не догадки.
