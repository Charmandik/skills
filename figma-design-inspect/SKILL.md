---
name: figma-design-inspect
description: "Use for Figma links: save pages, inspect exact properties."
version: 1.0.0
license: MIT
platforms: [linux, macos]
tags: [figma, design, rest-api, storage]
---

# Figma Design Inspect

Скачивает узел Figma через REST API один раз, сохраняет сырой JSON в постоянное хранилище заметок профиля и дальше разбирает свойства из файла. Точные размеры, отступы и типографика берутся из JSON, а не из пикселей PNG.

## When to Use

- Пользователь упомянул Figma, макет, дизайн или прислал ссылку `figma.com/design/...` / `/file/...` — даже без явной просьбы.
- Нужны размеры, координаты, Auto Layout, padding/gap, типографика, fills, strokes, эффекты, радиусы, constraints, компоненты и варианты.
- Если пользователь просто прислал ссылку: скачай или возьми сохранённый файл и кратко покажи, что это за узел, его размеры и основные дочерние экраны; не останавливайся с вопросом «что делать?».
- Документы не из Figma (wiki, SSO-страницы) — через подходящий навык доступа к документации, если он есть; Figma-ссылки — всегда сначала этот навык.

## Prerequisites

- `FIGMA_TOKEN` в окружении или `export FIGMA_TOKEN=...` в `~/.zshrc` / `~/.bashrc` / `~/.profile`, scope `file_content:read`. Скрипт сам читает env, затем rc-файлы. Токен никогда не печатать и не пересылать в чат.
- Если токена нет, скрипт завершается и печатает пошаговую инструкцию, как его получить (Figma → Settings → Security → Personal access tokens, scope File content: read). Передай эти шаги пользователю.
- Python 3, только стандартная библиотека. MCP, Dev Mode и платные API не нужны.
- Только бесплатный REST: Variables API требует Enterprise, но разрешённые значения цветов/стилей и ссылки `boundVariables` доступны в JSON узла.

## How to Run

Запускай скрипт навыка в shell, передавая исходную ссылку:

```bash
python3 "<skill_dir>/scripts/figma_get.py" '<figma-url>'
```

`<skill_dir>` — каталог этого навыка (рядом с `SKILL.md` лежит `scripts/figma_get.py`).

Скрипт печатает `STATUS=existing` или `STATUS=downloaded`, `JSON=...`, `FILE_KEY=...`, `NODE_ID=...`, `BYTES=...`.

При `existing` HTTP-запроса не было. `--refresh` передавай только по явной просьбе пользователя перекачать макет или если сохранённый файл реально повреждён.

## Procedure

1. **Сначала проверь сохранённый файл, потом сеть.** Постоянный путь:
   `<notes_dir>/figma/<file_key>__<node-id-из-URL>.json`
   `<notes_dir>` — постоянный каталог заметок профиля: по умолчанию `~/notes`, переопределяется переменной `FIGMA_NOTES_DIR`.
   Для ссылки `https://www.figma.com/design/AbCdEf123456/Home?node-id=123-456` файл называется `AbCdEf123456__123-456.json`. Наличие непустого файла — файл уже сохранён; не делай дополнительный HTTP, чтобы «проверить».
   Критерий завершения: скрипт вернул путь и `STATUS`, файл существует и непустой.
2. **Парсинг из диска.** В URL `node-id=A-B` соответствует API-узлу `A:B`. Форма ответа с node-id:
   `data["nodes"]["A:B"]["document"]` — корневой узел, дальше `children`. Без node-id скрипт качает весь файл в `<key>__file.json`, корень в `data["document"]`.
   Если корень — `CANVAS`/`SECTION`, один запрос уже содержит все вложенные экраны, спецификации и слои; не запрашивай экраны по отдельности.
   Критерий завершения: JSON успешно разобран, целевой узел найден.
3. **Разбор свойств через Python.** Не выводи 78-мегабайтный JSON в контекст: запускай Python в shell и печатай только отфильтрованные узлы и сводки. Основные поля:
   - геометрия: `absoluteBoundingBox`, `absoluteRenderBounds`, `relativeTransform`, `constraints`;
   - Auto Layout: `layoutMode`, `primaryAxisAlignItems`, `counterAxisAlignItems`, `padding*`, `itemSpacing`, `layoutWrap`, `layoutSizing*`;
   - визуал: `fills`, `strokes`, `strokeWeight`, `strokeAlign`, `effects`, `opacity`, `cornerRadius`, `rectangleCornerRadii`, `clipsContent`;
   - текст: `characters`, `style` (`fontFamily`, `fontStyle`, `fontSize`, `lineHeightPx`, `letterSpacing`, alignment), `characterStyleOverrides`;
   - компоненты: `componentId`, `componentProperties`, `overrides`, а у definitions — `variantProperties`;
   - переменные: `boundVariables`, а также `fills[*].boundVariables` и аналогичные вложенные привязки;
   - видимость: `visible: false` у скрытых слоёв.
   Отсутствующее поле не додумывай: перечисли, что реально есть в JSON, либо явно скажи, что поле не задано.
4. **Ответ.** Называй узел по имени и id, указывай точные значения и единицы (px). Если это страница, сначала дай краткую структуру (число секций/фреймов, имена ключевых), затем детали запрошенного экрана. Критерий завершения: свойства подтверждены полями JSON, а не оценкой по скриншоту.
5. **Повторные вопросы по тому же макету** решай из того же сохранённого JSON, без новых HTTP-запросов.

## Pitfalls

- Лимит Figma считает HTTP-запросы, а не экраны и слои. Ссылка на CANVAS может вернуть 30+ экранов и десятки тысяч узлов одним запросом; повторные запросы тратят квоту.
- Не используй `--refresh` автоматически: он перезаписывает сохранённый файл и расходует лимит.
- Каталог заметок `figma` — постоянное хранилище, а не временный cache/scratch; сохранённые JSON не удалять.
- В имени файла — форма node-id из URL с дефисом; в API-запросе и в `data["nodes"]` — с двоеточием. Дочерние id инстансов могут содержать `;` и суффиксы, поэтому ищи узлы рекурсивным обходом, а не по предположению о формате id.
- `boundVariables` содержит только id привязок, не имена и не определения переменных. Разрешённые значения при этом лежат в `fills`, `style` и других полях узла.
- Не подменяй свойства измерениями PNG: PNG годится только для визуального контекста.
- Токен не выводить в stdout, stderr, логи или ответы. При HTTP 401/403 проверить наличие токена и scope, не печатая его значение.

## Verification

- Скрипт вернул `STATUS=existing` для уже скачанной ссылки и не сделал HTTP-запрос.
- `JSON` указывает на `<file_key>__<node-id>.json` в постоянном хранилище `figma`.
- Целевой узел из `NODE_ID` существует в JSON, а приведённые в ответе значения взяты из его полей.
