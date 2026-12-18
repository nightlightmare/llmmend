[English](https://github.com/nightlightmare/llmmend/blob/main/python/README.md) | **简体中文** | [Русский](https://github.com/nightlightmare/llmmend/blob/main/python/docs/README.ru.md)

# llmmend（Python 版）

[![PyPI](https://img.shields.io/pypi/v/llmmend)](https://pypi.org/project/llmmend/)
[![Python](https://img.shields.io/pypi/pyversions/llmmend)](https://pypi.org/project/llmmend/)
[![CI](https://github.com/nightlightmare/llmmend/actions/workflows/python.yml/badge.svg)](https://github.com/nightlightmare/llmmend/actions/workflows/python.yml)
[![license](https://img.shields.io/pypi/l/llmmend)](https://github.com/nightlightmare/llmmend/blob/main/python/LICENSE)

**修好 LLM 返回的内容。** 从模型回复中提取并修复 JSON，读取仍在流式到达的 JSON，取出标签和代码块。纯 Python，零依赖，带类型。

```bash
pip install llmmend
```

Python 包的行为与 [npm 上的 `llmmend` 0.6.0](https://github.com/nightlightmare/llmmend#readme) 一致：两者用同一套损坏的模型回复语料测试。需要 Python 3.11 或更高版本。

## 模块

| 模块             | 用途                                                       |
| ---------------- | ---------------------------------------------------------- |
| `llmmend.json`   | 从回复中提取、修复并校验 JSON；不完整的 JSON；标签；代码块 |
| `llmmend.sse`    | 0.1.0 中提供：把任意提供商的 SSE 流转换为同一组事件        |
| `llmmend.chunk`  | 0.1.0 中提供：按 token 切分文本                            |
| `llmmend.prompt` | 0.1.0 中提供：会转义插入内容的提示词模板                   |
| `llmmend.cost`   | 0.1.0 中提供：根据用量计算一次调用的费用                   |
| `llmmend.retry`  | 0.1.0 中提供：判断哪些提供商错误值得重试                   |

从模块导入（`from llmmend.json import extract_json`）；所有名称也可以从 `llmmend` 导入，它只在首次用到某个名称时才加载对应模块。不要写 `from llmmend import json`：这会遮蔽标准库的 `json`。

## `llmmend.json`

下文用到的几个词：

- **Reply**（回复）：模型返回的完整文本，包括 JSON 周围的所有内容。
- **Candidate**（候选）：在回复中找到的对象或数组。单独的字符串或数字不会成为候选。
- **Issue**：llmmend 为得到结果而修复或跳过的一处内容的记录。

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

`extract_json(text, *, model=None, pick="last", repair="full", expect="any", coerce=False)` 在回复中找到 JSON，修复它，并在给出 `model` 时进行校验。遇到错误输入从不抛出异常。选项与 [`extractJson`](https://github.com/nightlightmare/llmmend/blob/main/docs/api.zh-CN.md#extractjson) 相同，改为 snake_case，并用 `model` 代替 `schema`（见下文）。

结果是以下三个不可变 dataclass 之一：

- `JsonOk(ok=True, value, repaired, issues, raw)`：除去掉外围文本之外还修复了其他内容时，`repaired` 为真；`raw` 是候选的原文。
- `JsonSchemaMismatch(ok=False, error="schema_mismatch", issues, schema_issues, value)`：JSON 解析成功，但被 model 拒绝。
- `JsonFailure(ok=False, error, issues, at)`，`error` 为 `not_found`、`unparseable`、`truncated`、`max_depth` 之一；对于 `unparseable` 和 `truncated`，`at` 是解析失败的位置。

```pycon
>>> reply = 'Format: {"x": 0}. Answer: {"x": 1, "y": [1, 2'
>>> extract_json(reply).value
{'x': 1, 'y': [1, 2]}
>>> extract_json(reply, repair="syntax")
JsonFailure(ok=False, error='truncated', issues=(), at=45)

```

最后一个完整候选之后被截断的对象或数组才是真正的答案，不会改为返回更早的候选。嵌套超过 512 层会得到 `max_depth`，与你的递归上限无关。

### 用 `model=` 校验

`model` 可以是 Pydantic 模型、Pydantic 的 `TypeAdapter`，或任何接收解析后的值并返回校验后值的可调用对象。llmmend 调用 `model.model_validate(value)`、`model.validate_python(value)` 或 `model(value)`，因此不依赖任何校验库。结果中的 `value` 具有 model 的输出类型。

校验器通过抛出 `ValueError` 或 `TypeError` 来拒绝一个值（Pydantic 的 `ValidationError` 就是 `ValueError`）。拒绝会变成 `schema_mismatch`，`schema_issues` 取自 Pydantic 的 `errors()` 或 `SchemaMismatch`；其他任何异常都会原样抛出。手写的校验器可以抛出 `SchemaMismatch` 来指出问题所在：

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

使用 `coerce=True` 时，会在校验器指出的路径上尝试模型常见的类型失误（`"42"` ↔ `42`、`"true"` ↔ `true`、`"null"` → `None`），只有该路径上的问题消失时才保留修改。Pydantic 默认的宽松模式本来就接受 `"42"` 作为 `int`，所以 `coerce` 主要用于严格模式的模型和手写校验器。

配合 Pydantic：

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

与 `extract_json` 相同，用于返回 awaitable 的校验器（也接受其他校验器）。其他函数遇到这样的校验器时抛出代码为 `async_schema` 的 `LlmmendError`，并且不会留下未被 await 的协程。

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

返回值，或抛出 `LlmmendJsonError`（它同时也是 `ValueError`）：其 `code` 即结果的 `error`，并带有 `issues`，在 `schema_mismatch` 时还有 `schema_issues`。`at`、`line` 和 `column`（从 1 开始）指出解析失败的位置，没有时为 `None`。

### `extract_all_json`

```pycon
>>> from llmmend.json import extract_all_json
>>> extract_all_json('First {"a": 1}, then [2, 3] and {"b": 2}')
[{'a': 1}, [2, 3], {'b': 2}]

```

按顺序返回回复中的所有候选。接受除 `pick` 之外的相同选项；给出 `model` 时只返回通过校验的值。

### `repair_json`

```pycon
>>> from llmmend.json import repair_json
>>> repaired = repair_json("{'a': NaN, b: None, // note\n}")
>>> repaired.json
'{"a":null,"b":null}'
>>> [issue.code for issue in repaired.issues]
['single_quotes', 'non_finite_number', 'unquoted_key', 'python_literal', 'comment_removed', 'trailing_comma']

```

修复 JSON 文本，返回 `RepairedJson(json, issues)`。整个文本必须是一个值：带有外围文本的回复请使用 `extract_json`。无法修复时抛出 `LlmmendJsonError`。`json` 是合法的 JSON，其值与 TypeScript 包返回的相同，由 Python 输出（`1.0` 仍为 `1.0`）。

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

读取仍在到达的 JSON，用于渐进式界面；规则见 [`parsePartialJson`](https://github.com/nightlightmare/llmmend/blob/main/docs/api.zh-CN.md#parsepartialjson)。在对象或数组开始之前，`value` 为 `None`。从不抛出异常。

### `extract_tag` 和 `extract_all_tags`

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

`extract_tag(text, name, *, pick="last")` 返回 `TagOk(ok=True, value, attributes, issues)`、`TagTruncated(ok=False, error="truncated", partial)` 或 `TagNotFound(ok=False, error="not_found")`；`attributes` 是只读映射。`extract_all_tags(text, name=None)` 返回 `Tag(name, value, attributes, start, end)` 的列表。规则与 [`extractTag`](https://github.com/nightlightmare/llmmend/blob/main/docs/api.zh-CN.md#extracttag) 相同。

### `extract_code_blocks`

````pycon
>>> from llmmend.json import extract_code_blocks
>>> reply = 'Install:\n```bash\npip install llmmend\n```\nThen:\n```python title="app.py"\nextract_json(reply)\n```'
>>> [block.lang for block in extract_code_blocks(reply)]
['bash', 'python']
>>> extract_code_blocks(reply, lang="py")[0].code
'extract_json(reply)'

````

返回 `CodeBlock(lang, info, code, start, end, complete)` 的列表；见 [`extractCodeBlocks`](https://github.com/nightlightmare/llmmend/blob/main/docs/api.zh-CN.md#extractcodeblocks)。

### Issues

`Issue(code, at, detail, closed, path, from_type, to_type)` 是一个不可变 dataclass；每种代码填写 [Issues 表](https://github.com/nightlightmare/llmmend/blob/main/docs/api.zh-CN.md#issues) 中列出的字段，其中 `from` 和 `to` 改名为 `from_type` 和 `to_type`。

## Python 特有的规则

- **位置按码点计数。** 每个 `at`、`start` 和 `end` 都是 Python 字符串的索引，因此 `text[start:end]` 就是对应片段；TypeScript 包按 UTF-16 单元计数。两者的 `line` 和 `column` 相同。使用 `pick="largest"` 时按码点比较候选，因此两个大小之差小于其中 emoji 数量的候选可能会选得不同。
- **结果是不可变 dataclass**，字段保存元组；返回多个结果的函数返回列表。解析出的 JSON 是 `dict` 和 `list`，未校验的值类型为 `Any`，与 `json.loads` 一致。`to_wire(result)` 给出 TypeScript 包产生的 JSON（camelCase 键，省略默认值）。
- **类型收窄。** mypy 会收窄 `if res.ok:`；pyright 不会，所以使用 pyright 时请写 `if res.ok is True:` 或 `match`：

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

- **异步校验器。** 当异步校验器的参数注解为 `object` 时，mypy 能推断出 `aextract_json` 的结果类型；注解为 `Any` 时则退回 `Any`。pyright 两种情况都能推断。
- **数字** 的读取方式与 `json.loads` 相同：整数保持为精确的 `int`，其他数字为 `float`。
- **错误**：`LlmmendError`（带 `code`）和 `LlmmendJsonError`，后者同时也是 `ValueError`。误用（例如 `model` 既不是模型也不可调用）会抛出 `TypeError`。

## 许可证

[MIT](https://github.com/nightlightmare/llmmend/blob/main/python/LICENSE)
