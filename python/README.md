**English** | [简体中文](https://github.com/nightlightmare/llmmend/blob/main/python/docs/README.zh-CN.md) | [Русский](https://github.com/nightlightmare/llmmend/blob/main/python/docs/README.ru.md)

# llmmend for Python

[![PyPI](https://img.shields.io/pypi/v/llmmend)](https://pypi.org/project/llmmend/)
[![Python](https://img.shields.io/pypi/pyversions/llmmend)](https://pypi.org/project/llmmend/)
[![CI](https://github.com/nightlightmare/llmmend/actions/workflows/python.yml/badge.svg)](https://github.com/nightlightmare/llmmend/actions/workflows/python.yml)
[![license](https://img.shields.io/pypi/l/llmmend)](https://github.com/nightlightmare/llmmend/blob/main/python/LICENSE)

**Fix what your LLM returns.** Extract and repair JSON from model replies, read JSON that is still streaming in, pull out tags and code blocks. Pure Python, zero dependencies, typed.

```bash
pip install llmmend
```

The Python package behaves like [`llmmend` 0.6.0 on npm](https://github.com/nightlightmare/llmmend#readme): both are tested against the same corpus of broken model replies. It needs Python 3.11 or newer.

## Modules

| Module           | What it does                                                                    |
| ---------------- | ------------------------------------------------------------------------------- |
| `llmmend.json`   | Extract, repair and validate JSON from a Reply; partial JSON; tags; code blocks |
| `llmmend.sse`    | Coming in 0.1.0: SSE streams from any provider as one set of events             |
| `llmmend.chunk`  | Coming in 0.1.0: token-aware text chunking                                      |
| `llmmend.prompt` | Coming in 0.1.0: prompt templates that escape what you put in them              |
| `llmmend.cost`   | Coming in 0.1.0: the cost of a call from its usage                              |
| `llmmend.retry`  | Coming in 0.1.0: which provider errors are worth retrying                       |

Import from the module (`from llmmend.json import extract_json`); every name is also available from `llmmend`, which loads a module only when one of its names is used. Don't write `from llmmend import json`: it would hide the standard library's `json`.

## `llmmend.json`

A few words used below:

- **Reply**: the full text a model returned, with whatever surrounds the JSON.
- **Candidate**: an object or array found in a Reply. A bare string or number is never a Candidate.
- **Issue**: a record of one thing llmmend fixed or skipped to get the value.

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

`extract_json(text, *, model=None, pick="last", repair="full", expect="any", coerce=False)` finds the JSON in a Reply, repairs it and, given a `model`, validates it. It never raises on bad input. The options are those of [`extractJson`](https://github.com/nightlightmare/llmmend/blob/main/docs/api.md#extractjson), in snake_case, and `model` takes the place of `schema` (see below).

The result is one of three frozen dataclasses:

- `JsonOk(ok=True, value, repaired, issues, raw)`: `repaired` is true when anything beyond stripping the surrounding text was fixed; `raw` is the Candidate's text.
- `JsonSchemaMismatch(ok=False, error="schema_mismatch", issues, schema_issues, value)`: the JSON parsed but the model rejected it.
- `JsonFailure(ok=False, error, issues, at)` with `error` one of `not_found`, `unparseable`, `truncated`, `max_depth`; for `unparseable` and `truncated`, `at` is where parsing failed.

```pycon
>>> reply = 'Format: {"x": 0}. Answer: {"x": 1, "y": [1, 2'
>>> extract_json(reply).value
{'x': 1, 'y': [1, 2]}
>>> extract_json(reply, repair="syntax")
JsonFailure(ok=False, error='truncated', issues=(), at=45)

```

A cut-off object or array after the last complete Candidate is the real answer, never an earlier Candidate. Nesting deeper than 512 levels gives `max_depth`, whatever your recursion limit.

### Validating with `model=`

`model` is a Pydantic model, a Pydantic `TypeAdapter`, or any callable that takes the parsed value and returns the validated one. llmmend calls `model.model_validate(value)`, `model.validate_python(value)` or `model(value)`, so it depends on no validation library. The result's `value` has the model's output type.

A validator rejects a value by raising `ValueError` or `TypeError` (Pydantic's `ValidationError` is a `ValueError`). The rejection becomes `schema_mismatch`, with `schema_issues` taken from Pydantic's `errors()` or from `SchemaMismatch`; any other exception propagates. A hand-written validator raises `SchemaMismatch` to say where the problem is:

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

With `coerce=True`, the type slips models make (`"42"` ↔ `42`, `"true"` ↔ `true`, `"null"` → `None`) are tried at the paths the validator names, and a change stays only if the issue at that path goes away. Pydantic in its default lax mode already accepts `"42"` for an `int`, so `coerce` matters most with strict models and hand-written validators.

With Pydantic:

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

The same as `extract_json`, for validators that return an awaitable (and any other). The other functions raise `LlmmendError` with code `async_schema` when a validator returns one, without leaving a coroutine un-awaited.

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

Returns the value or raises `LlmmendJsonError` (also a `ValueError`), whose `code` is the `error` of the result, with `issues` and, for `schema_mismatch`, `schema_issues`. `at`, `line` and `column` (from 1) say where parsing failed, or are `None`.

### `extract_all_json`

```pycon
>>> from llmmend.json import extract_all_json
>>> extract_all_json('First {"a": 1}, then [2, 3] and {"b": 2}')
[{'a': 1}, [2, 3], {'b': 2}]

```

Every Candidate in the Reply, in order. It takes the same options except `pick`; with a `model`, only the values that pass it are returned.

### `repair_json`

```pycon
>>> from llmmend.json import repair_json
>>> repaired = repair_json("{'a': NaN, b: None, // note\n}")
>>> repaired.json
'{"a":null,"b":null}'
>>> [issue.code for issue in repaired.issues]
['single_quotes', 'non_finite_number', 'unquoted_key', 'python_literal', 'comment_removed', 'trailing_comma']

```

Repairs JSON text and returns `RepairedJson(json, issues)`. The whole text must be one value: use `extract_json` for a Reply with text around it. Raises `LlmmendJsonError` when the text cannot be repaired. `json` is valid JSON with the same value as the TypeScript package returns, printed by Python (`1.0` stays `1.0`).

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

Reads JSON that is still arriving, for progressive UIs; see [`parsePartialJson`](https://github.com/nightlightmare/llmmend/blob/main/docs/api.md#parsepartialjson) for the rules. `value` is `None` until an object or array starts. It never raises.

### `extract_tag` and `extract_all_tags`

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

`extract_tag(text, name, *, pick="last")` returns `TagOk(ok=True, value, attributes, issues)`, `TagTruncated(ok=False, error="truncated", partial)` or `TagNotFound(ok=False, error="not_found")`; `attributes` is a read-only mapping. `extract_all_tags(text, name=None)` returns a list of `Tag(name, value, attributes, start, end)`. The rules are those of [`extractTag`](https://github.com/nightlightmare/llmmend/blob/main/docs/api.md#extracttag).

### `extract_code_blocks`

````pycon
>>> from llmmend.json import extract_code_blocks
>>> reply = 'Install:\n```bash\npip install llmmend\n```\nThen:\n```python title="app.py"\nextract_json(reply)\n```'
>>> [block.lang for block in extract_code_blocks(reply)]
['bash', 'python']
>>> extract_code_blocks(reply, lang="py")[0].code
'extract_json(reply)'

````

Returns a list of `CodeBlock(lang, info, code, start, end, complete)`; see [`extractCodeBlocks`](https://github.com/nightlightmare/llmmend/blob/main/docs/api.md#extractcodeblocks).

### Issues

`Issue(code, at, detail, closed, path, from_type, to_type)` is one frozen dataclass; each code fills the fields listed in the [Issues table](https://github.com/nightlightmare/llmmend/blob/main/docs/api.md#issues), with `from` and `to` renamed `from_type` and `to_type`.

## Python-specific rules

- **Offsets are code points.** Every `at`, `start` and `end` indexes the Python string, so `text[start:end]` is the span; the TypeScript package counts UTF-16 units. `line` and `column` are the same in both. With `pick="largest"`, Candidates are compared by code points, so two whose sizes differ by less than their number of emoji may be picked differently.
- **Results are frozen dataclasses** whose fields hold tuples; functions that return several things return lists. Parsed JSON is `dict` and `list`, and an unvalidated value is typed `Any`, as `json.loads` returns. `to_wire(result)` gives the JSON the TypeScript package produces (camelCase keys, defaults left out).
- **Narrowing.** mypy narrows `if res.ok:`; pyright does not, so with pyright write `if res.ok is True:` or `match`:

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

- **Async validators.** mypy infers the result type of `aextract_json` from an async validator whose parameter is annotated `object`; with `Any` it falls back to `Any`. pyright infers it either way.
- **Numbers** are read as `json.loads` reads them: integers stay exact `int`s, other numbers are `float`s.
- **Errors**: `LlmmendError` (with `code`) and `LlmmendJsonError`, which is also a `ValueError`. Misuse, such as a `model` that is neither a model nor callable, raises `TypeError`.

## License

[MIT](https://github.com/nightlightmare/llmmend/blob/main/python/LICENSE)
