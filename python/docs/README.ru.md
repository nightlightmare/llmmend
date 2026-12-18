[English](https://github.com/nightlightmare/llmmend/blob/main/python/README.md) | [简体中文](https://github.com/nightlightmare/llmmend/blob/main/python/docs/README.zh-CN.md) | **Русский**

# llmmend для Python

[![PyPI](https://img.shields.io/pypi/v/llmmend)](https://pypi.org/project/llmmend/)
[![Python](https://img.shields.io/pypi/pyversions/llmmend)](https://pypi.org/project/llmmend/)
[![CI](https://github.com/nightlightmare/llmmend/actions/workflows/python.yml/badge.svg)](https://github.com/nightlightmare/llmmend/actions/workflows/python.yml)
[![license](https://img.shields.io/pypi/l/llmmend)](https://github.com/nightlightmare/llmmend/blob/main/python/LICENSE)

**Чинит то, что вернула LLM.** Извлекает и исправляет JSON из ответов модели, читает JSON, который ещё приходит потоком, достаёт теги и блоки кода, режет текст под бюджет токенов. Чистый Python, без зависимостей, с типами.

```bash
pip install llmmend
```

Python-пакет ведёт себя как [`llmmend` 0.6.0 в npm](https://github.com/nightlightmare/llmmend#readme): оба проверяются на одном корпусе испорченных ответов моделей, а оценки токенов совпадают. Нужен Python 3.11 или новее.

## Модули

| Модуль           | Что делает                                                                         |
| ---------------- | ---------------------------------------------------------------------------------- |
| `llmmend.json`   | Извлечение, исправление и проверка JSON из Ответа; неполный JSON; теги; блоки кода |
| `llmmend.sse`    | Появится в 0.1.0: SSE-потоки любого провайдера как один набор событий              |
| `llmmend.chunk`  | Оценка токенов, разбиение и обрезка текста под бюджет токенов                      |
| `llmmend.prompt` | Появится в 0.1.0: шаблоны промптов, экранирующие подставленное                     |
| `llmmend.cost`   | Появится в 0.1.0: стоимость вызова по usage                                        |
| `llmmend.retry`  | Появится в 0.1.0: какие ошибки провайдера стоит повторять                          |

Импортируйте из модуля (`from llmmend.json import extract_json`); все имена доступны и из `llmmend`, который загружает модуль только при первом обращении к его имени. Не пишите `from llmmend import json`: это закроет `json` из стандартной библиотеки.

## `llmmend.json`

Несколько слов, которые встречаются ниже:

- **Ответ** (Reply): весь текст, который вернула модель, со всем, что окружает JSON.
- **Кандидат** (Candidate): объект или массив, найденный в Ответе. Голая строка или число Кандидатом не бывает.
- **Issue**: запись об одном исправлении или пропуске, сделанном, чтобы получить значение.

### `extract_json`

```pycon
>>> from llmmend.json import extract_json
>>> res = extract_json('Here you go: {"city": "Paris", "temp": 21,}')
>>> if res.ok:
...     print(res.value, [issue.code for issue in res.issues])
... else:
...     print(res.error)
{'city': 'Paris', 'temp': 21} ['stripped_wrapper', 'trailing_comma']

```

`extract_json(text, *, model=None, pick="last", repair="full", expect="any", coerce=False)` находит JSON в Ответе, исправляет его и, если задан `model`, проверяет. На плохом вводе никогда не бросает исключений. Опции те же, что у [`extractJson`](https://github.com/nightlightmare/llmmend/blob/main/docs/api.ru.md#extractjson), в snake_case, а вместо `schema` используется `model` (см. ниже).

Результат — один из трёх неизменяемых dataclass:

- `JsonOk(ok=True, value, repaired, issues, raw)`: `repaired` истинно, если исправлено что-то кроме отбрасывания окружающего текста; `raw` — текст Кандидата.
- `JsonSchemaMismatch(ok=False, error="schema_mismatch", issues, schema_issues, value)`: JSON разобран, но модель его отвергла.
- `JsonFailure(ok=False, error, issues, at)`, где `error` — одно из `not_found`, `unparseable`, `truncated`, `max_depth`; для `unparseable` и `truncated` в `at` место, где разбор остановился.

```pycon
>>> reply = 'Format: {"x": 0}. Answer: {"x": 1, "y": [1, 2'
>>> extract_json(reply).value
{'x': 1, 'y': [1, 2]}
>>> extract_json(reply, repair="syntax")
JsonFailure(ok=False, error='truncated', issues=(), at=45)

```

Обрезанный объект или массив после последнего полного Кандидата и есть настоящий ответ; более ранний Кандидат вместо него не возвращается. Вложенность глубже 512 уровней даёт `max_depth`, каким бы ни был ваш предел рекурсии.

### Проверка через `model=`

`model` — модель Pydantic, `TypeAdapter` из Pydantic или любой вызываемый объект, который принимает разобранное значение и возвращает проверенное. llmmend вызывает `model.model_validate(value)`, `model.validate_python(value)` или `model(value)`, поэтому не зависит ни от одной библиотеки валидации. `value` в результате имеет выходной тип модели.

Валидатор отвергает значение, бросая `ValueError` или `TypeError` (`ValidationError` из Pydantic — это `ValueError`). Отказ превращается в `schema_mismatch`, а `schema_issues` берутся из `errors()` Pydantic или из `SchemaMismatch`; любое другое исключение пробрасывается. Самописный валидатор бросает `SchemaMismatch`, чтобы указать, где проблема:

```pycon
>>> from llmmend.json import SchemaIssue, SchemaMismatch
>>> def user(value):
...     if not isinstance(value.get("age"), int):
...         raise SchemaMismatch([SchemaIssue(message="expected an integer", path=("age",))])
...     return value
>>> res = extract_json('{"name": "Ada", "age": "36"}', model=user)
>>> res.error, res.schema_issues
('schema_mismatch', (SchemaIssue(message='expected an integer', path=('age',)),))
>>> res = extract_json('{"name": "Ada", "age": "36"}', model=user, coerce=True)
>>> res.value, res.issues
({'name': 'Ada', 'age': 36}, (Issue(code='coerced', at=None, detail=None, closed=None, path=('age',), from_type='string', to_type='number'),))

```

С `coerce=True` llmmend пробует типичные промахи моделей (`"42"` ↔ `42`, `"true"` ↔ `true`, `"null"` → `None`) по путям, которые назвал валидатор, и оставляет изменение, только если проблема по этому пути исчезла. Pydantic в обычном нестрогом режиме и так принимает `"42"` для `int`, поэтому `coerce` важнее всего со строгими моделями и самописными валидаторами.

С Pydantic:

```python
from pydantic import BaseModel, TypeAdapter
from llmmend.json import extract_json


class City(BaseModel):
    name: str
    temp: int


res = extract_json(reply, model=City)  # res.value is a City
cities = extract_json(reply, model=TypeAdapter(list[City]))  # res.value is a list[City]
```

### `aextract_json`

```pycon
>>> import asyncio
>>> from llmmend.json import aextract_json
>>> async def not_admin(value):
...     if value["user"] == "admin":
...         raise ValueError("reserved name")
...     return value
>>> asyncio.run(aextract_json('{"user": "ada"}', model=not_admin)).value
{'user': 'ada'}

```

То же, что `extract_json`, для валидаторов, возвращающих awaitable (и любых других). Остальные функции при таком валидаторе бросают `LlmmendError` с кодом `async_schema` и не оставляют корутину неожиданной.

### `extract_json_or_raise`

```pycon
>>> from llmmend.json import LlmmendJsonError, extract_json_or_raise
>>> try:
...     extract_json_or_raise('Sure!\n\n{\n  "a": 1,\n  "b": x\n}')
... except LlmmendJsonError as error:
...     print(error.code, error.at, error.line, error.column)
...     print(error)
unparseable 26 5 8
Cannot extract JSON: unparseable at line 5, column 8
…⏎{⏎  "a": 1,⏎  "b": x⏎}
                     ^

```

Возвращает значение или бросает `LlmmendJsonError` (это ещё и `ValueError`), чей `code` равен `error` результата, с `issues` и, для `schema_mismatch`, `schema_issues`. `at`, `line` и `column` (с 1) показывают, где остановился разбор, или равны `None`.

### `extract_all_json`

```pycon
>>> from llmmend.json import extract_all_json
>>> extract_all_json('First {"a": 1}, then [2, 3] and {"b": 2}')
[{'a': 1}, [2, 3], {'b': 2}]

```

Все Кандидаты Ответа по порядку. Принимает те же опции, кроме `pick`; с `model` возвращаются только прошедшие проверку значения.

### `repair_json`

```pycon
>>> from llmmend.json import repair_json
>>> repaired = repair_json("{'a': NaN, b: None, // note\n}")
>>> repaired.json
'{"a":null,"b":null}'
>>> [issue.code for issue in repaired.issues]
['single_quotes', 'non_finite_number', 'unquoted_key', 'python_literal', 'comment_removed', 'trailing_comma']

```

Исправляет текст JSON и возвращает `RepairedJson(json, issues)`. Весь текст должен быть одним значением: для Ответа с текстом вокруг используйте `extract_json`. Бросает `LlmmendJsonError`, если текст не удаётся исправить. `json` — корректный JSON с тем же значением, что возвращает TypeScript-пакет, напечатанный средствами Python (`1.0` остаётся `1.0`).

### `parse_partial_json`

```pycon
>>> from llmmend.json import parse_partial_json
>>> parse_partial_json('{"title": "Hel')
PartialJson(value={'title': 'Hel'}, complete=False)
>>> parse_partial_json('{"title": "Hello", "count": 4')
PartialJson(value={'title': 'Hello'}, complete=False)
>>> parse_partial_json('{"title": "Hello", "count": 42}')
PartialJson(value={'title': 'Hello', 'count': 42}, complete=True)

```

Читает JSON, который ещё приходит, для интерфейсов, показывающих результат по мере поступления; правила — в [`parsePartialJson`](https://github.com/nightlightmare/llmmend/blob/main/docs/api.ru.md#parsepartialjson). `value` равно `None`, пока не начался объект или массив. Исключений не бросает.

### `extract_tag` и `extract_all_tags`

```pycon
>>> from llmmend.json import extract_all_tags, extract_tag
>>> reply = 'Format: <answer>X</answer>\n<answer lang="en">Paris</answer>'
>>> res = extract_tag(reply, "answer")
>>> res.value, dict(res.attributes)
('Paris', {'lang': 'en'})
>>> extract_tag("<answer>First, heat the oven", "answer")
TagTruncated(ok=False, error='truncated', partial='First, heat the oven')
>>> [t.value for t in extract_all_tags("<step>Read</step> <step>Fix</step>", "step")]
['Read', 'Fix']

```

`extract_tag(text, name, *, pick="last")` возвращает `TagOk(ok=True, value, attributes, issues)`, `TagTruncated(ok=False, error="truncated", partial)` или `TagNotFound(ok=False, error="not_found")`; `attributes` — отображение только для чтения. `extract_all_tags(text, name=None)` возвращает список `Tag(name, value, attributes, start, end)`. Правила те же, что у [`extractTag`](https://github.com/nightlightmare/llmmend/blob/main/docs/api.ru.md#extracttag).

### `extract_code_blocks`

````pycon
>>> from llmmend.json import extract_code_blocks
>>> reply = 'Install:\n```bash\npip install llmmend\n```\nThen:\n```python title="app.py"\nextract_json(reply)\n```'
>>> [block.lang for block in extract_code_blocks(reply)]
['bash', 'python']
>>> extract_code_blocks(reply, lang="py")[0].code
'extract_json(reply)'

````

Возвращает список `CodeBlock(lang, info, code, start, end, complete)`; см. [`extractCodeBlocks`](https://github.com/nightlightmare/llmmend/blob/main/docs/api.ru.md#extractcodeblocks).

### Issues

`Issue(code, at, detail, closed, path, from_type, to_type)` — один неизменяемый dataclass; каждый код заполняет поля из [таблицы Issues](https://github.com/nightlightmare/llmmend/blob/main/docs/api.ru.md#issues), где `from` и `to` переименованы в `from_type` и `to_type`.

## `llmmend.chunk`

Режет текст под бюджет токенов: для эмбеддингов и поиска (RAG) или для контекстного окна.

### `chunk_text`

```pycon
>>> from llmmend.chunk import chunk_text
>>> text = "One two three. Four five six.\n\nSeven eight nine. Ten eleven twelve."
>>> [chunk.text for chunk in chunk_text(text, max_tokens=10)]
['One two three. Four five six.\n\n', 'Seven eight nine. Ten eleven twelve.']
>>> doc = "# Guide\n\nWhat it does.\n\n## Install\n\nRun the installer, then restart.\n"
>>> chunks = chunk_text(doc, max_tokens=500, overlap=50, mode="markdown")
>>> [(c.index, c.start, c.end, c.tokens) for c in chunks]
[(0, 0, 69, 19)]

```

`chunk_text(text, *, max_tokens, overlap=0, count_tokens=None, tokenizer="o200k", separators=None, mode="text")` делит текст на чанки не больше `max_tokens` токенов и возвращает список `Chunk(text, start, end, tokens, index, oversized, headings)` — неизменяемых dataclass. Правила те же, что у [`chunkText`](https://github.com/nightlightmare/llmmend/blob/main/docs/api.ru.md#chunktext).

| Опция          | По умолчанию      | Что значит                                                                                          |
| -------------- | ----------------- | --------------------------------------------------------------------------------------------------- |
| `max_tokens`   | (обязательна)     | Бюджет на один чанк.                                                                                |
| `overlap`      | `0`               | Сколько токенов повторить с конца предыдущего чанка.                                                |
| `count_tokens` | `estimate_tokens` | Функция, считающая настоящим токенизатором, для точного бюджета; `tokenizer` тогда не используется. |
| `tokenizer`    | `"o200k"`         | Какой токенизатор имитирует `estimate_tokens`: `"o200k"` (OpenAI), `"claude"` или `"gemini"`.       |
| `separators`   | см. ниже          | Строки или скомпилированные шаблоны `re`, от крупных к мелким; `""` режет между кластерами графем.  |
| `mode`         | `"text"`          | `"markdown"` начинает чанки с заголовков и не режет блоки кода и таблицы, если они влезают.         |

Разделители по умолчанию: абзацы (`\n\n`), строки, предложения (`.`, `!`, `?`, `…` перед пробельным символом или `。！？`), слова, затем кластеры графем. В режиме `markdown` первыми идут заголовки (от `#` до `####`). Шаблон из `separators` ищется во всём тексте (`pattern.search(text, pos)`), поэтому ретроспективная проверка видит то, что стоит перед разрезаемым куском; разрез ставится сразу после каждого совпадения.

Гарантии:

- `chunk.text == text[chunk.start:chunk.end]`, а `tokens` равно `count_tokens(chunk.text)`.
- `tokens <= max_tokens`, если только чанк не `oversized`: ни один разделитель не смог разрезать его мельче (с разделителями по умолчанию это один кластер графем).
- Чанки идут по порядку и без пропусков; без перекрытия каждый начинается там, где кончился предыдущий, и склейка чанков даёт исходный текст. С перекрытием чанк начинается внутри предыдущего, у разделителя, дающего самое длинное перекрытие в пределах и `overlap`, и `max_tokens`.
- Кластер графем (эмодзи с модификаторами, буква с диакритикой) никогда не разрезается.

### Пути заголовков

```pycon
>>> doc = "# Install\n\nPick your system.\n\n## Linux\n\nRun the script."
>>> for chunk in chunk_text(doc, max_tokens=8, mode="markdown"):
...     print(" › ".join(chunk.headings), "|", repr(chunk.text))
Install | '# Install\n\nPick your system.\n\n'
Install › Linux | '## Linux\n\nRun the script.'

```

В режиме `markdown` у каждого чанка есть `headings`, кортеж: заголовки, действующие там, где начинается его собственный текст, от внешнего к внутреннему (Перекрытие в его начале не в счёт). В режиме `text` `headings` равно `None`. Учитываются ATX-заголовки всех уровней и setext-заголовки; заголовки внутри блоков кода — нет. Убираются только маркеры. Чтобы дать эту подсказку модели эмбеддингов, поставьте путь перед текстом чанка; см. [пути заголовков](https://github.com/nightlightmare/llmmend/blob/main/docs/api.ru.md#пути-заголовков).

### `chunk_documents`

```pycon
>>> from llmmend.chunk import chunk_documents
>>> pages = [
...     {"text": "First page.", "metadata": {"source": "guide.pdf", "page": 1}},
...     {"text": "Second page.", "metadata": {"source": "guide.pdf", "page": 2}},
... ]
>>> [(c.doc, c.index, c.metadata["page"]) for c in chunk_documents(pages, max_tokens=500)]
[(0, 0, 1), (1, 0, 2)]

```

`chunk_documents(docs, *, max_tokens, ...)` принимает опции `chunk_text` и любой итерируемый объект из словарей `ChunkDocument` (`{"text": ..., "metadata": ...}`, `metadata` необязательна) и возвращает все их чанки как `DocumentChunk`: это `Chunk` с `doc`, позицией документа, и `metadata`, переданными как есть (`None`, если у документа её не было) и типизированными по входу. `index` считается внутри каждого документа, и чанки никогда не перекрываются между документами.

### `estimate_tokens` и пресеты

```pycon
>>> from llmmend.chunk import estimate_tokens
>>> estimate_tokens("Hello, world!")
3
>>> estimate_tokens("Hello, world!", tokenizer="claude")
5

```

`estimate_tokens(text, *, tokenizer="o200k")` оценивает число токенов без словаря, по видам символов в тексте, для `o200k_base` от OpenAI (`"o200k"`), Claude (`"claude"`) или Gemini (`"gemini"`). Он даёт ровно те же числа, что TypeScript-функция `estimateTokens` (сгенерированный файл сверки проверяет каждый пресет на всём калибровочном корпусе), так что её измеренная точность верна и здесь. Оценка минус настоящее число:

| Текст        | `o200k` против `o200k_base` | `gemini` против Gemini 3.8 Flash | `claude` против Claude Opus 5.5 |
| ------------ | --------------------------- | -------------------------------- | ------------------------------- |
| Английский   | +2 %                        | −1 %                             | +3 %                            |
| Русский      | +4 %                        | −1 %                             | +1 %                            |
| Китайский    | +1 %                        | +1 %                             | +2 %                            |
| Японский     | −11 %                       | +1 %                             | +1 %                            |
| Корейский    | −5 %                        | 0 %                              | 0 %                             |
| Код          | −2 %                        | −2 %                             | −1 %                            |
| Чат с эмодзи | −5 %                        | −6 %                             | −9 %                            |

Каждый пресет укладывается в ±15 % на любом окне в 1000 символов калибровочного корпуса. Для точного счёта передайте `count_tokens`, например с `tiktoken`:

```python
import tiktoken
from llmmend.chunk import chunk_text

enc = tiktoken.get_encoding("o200k_base")
chunks = chunk_text(text, max_tokens=500, count_tokens=lambda t: len(enc.encode(t)))
```

### `truncate_to_tokens`

```pycon
>>> from llmmend.chunk import truncate_to_tokens
>>> truncate_to_tokens("A title far too long for the card it has to fit on", 8, ellipsis="…")
'A title far too long for the …'
>>> truncate_to_tokens("The quick brown fox jumps over the lazy dog", 5, cut="middle", ellipsis=" … ")
'The quick … lazy dog'

```

`truncate_to_tokens(text, max_tokens, /, *, cut="end", ellipsis="", count_tokens=None, tokenizer="o200k")` укорачивает текст до `max_tokens` токенов, не разрезая кластеры графем. `cut` (`from` в TypeScript) говорит, где резать: `"end"` оставляет начало, `"start"` — конец, `"middle"` — и то и другое. `ellipsis` отмечает место разреза и входит в бюджет; если не влезает даже он, результат — `""`.

### Кластеры графем: Unicode 17.0

Кластеры графем берутся из собственной реализации правил Unicode (UAX #29) с таблицами Unicode 17.0.0 — той же версии, что в Node 24 и в `unicodedata` Python 3.15. Поэтому чанки и разрезы одинаковы на любой версии Python и совпадают с TypeScript, какая бы версия Unicode ни была у вашего Python. Новая версия Unicode приходит с релизом llmmend, о котором сказано в журнале изменений.

## Правила, особые для Python

- **Позиции считаются в кодовых точках.** Каждый `at`, `start` и `end` (в том числе у чанков) — индекс в строке Python, так что `text[start:end]` и есть фрагмент; TypeScript-пакет считает единицы UTF-16. `line` и `column` в обоих одинаковы. С `pick="largest"` Кандидаты сравниваются по кодовым точкам, поэтому два Кандидата, чьи размеры отличаются меньше, чем на число эмодзи в них, могут быть выбраны по-разному.
- **Результаты — неизменяемые dataclass**, их поля хранят кортежи; функции, возвращающие несколько значений, возвращают списки. Разобранный JSON — это `dict` и `list`, а непроверенное значение имеет тип `Any`, как у `json.loads`. `to_wire(result)` даёт JSON, который выдаёт TypeScript-пакет (ключи в camelCase, значения по умолчанию опущены).
- **Сужение типов.** mypy сужает `if res.ok:`; pyright — нет, поэтому с pyright пишите `if res.ok is True:` или `match`:

```python
from llmmend.json import JsonFailure, JsonOk, JsonSchemaMismatch, extract_json

match extract_json(reply):
    case JsonOk(value=value):
        use(value)
    case JsonSchemaMismatch(schema_issues=issues):
        ask_again(issues)
    case JsonFailure(error=error):
        log(error)
```

- **Асинхронные валидаторы.** mypy выводит тип результата `aextract_json` из асинхронного валидатора, чей параметр аннотирован как `object`; с `Any` он откатывается к `Any`. pyright выводит тип в обоих случаях.
- **Числа** читаются так же, как в `json.loads`: целые остаются точными `int`, остальные — `float`.
- **Ошибки**: `LlmmendError` (с `code`) и `LlmmendJsonError`, который ещё и `ValueError`. Неверное использование, например `model`, который не модель и не вызываемый объект, бросает `TypeError`.

## Лицензия

[MIT](https://github.com/nightlightmare/llmmend/blob/main/python/LICENSE)
