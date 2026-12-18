[English](https://github.com/nightlightmare/llmmend/blob/main/python/README.md) | **简体中文** | [Русский](https://github.com/nightlightmare/llmmend/blob/main/python/docs/README.ru.md)

# llmmend（Python 版）

[![PyPI](https://img.shields.io/pypi/v/llmmend)](https://pypi.org/project/llmmend/)
[![Python](https://img.shields.io/pypi/pyversions/llmmend)](https://pypi.org/project/llmmend/)
[![CI](https://github.com/nightlightmare/llmmend/actions/workflows/python.yml/badge.svg)](https://github.com/nightlightmare/llmmend/actions/workflows/python.yml)
[![license](https://img.shields.io/pypi/l/llmmend)](https://github.com/nightlightmare/llmmend/blob/main/python/LICENSE)

**修好 LLM 返回的内容。** 从模型回复中提取并修复 JSON，读取仍在流式到达的 JSON，取出标签和代码块，把任意提供商的流读成同一组事件，按 token 预算切分文本。纯 Python，零依赖，带类型。

```bash
pip install llmmend
```

Python 包的行为与 [npm 上的 `llmmend` 0.6.0](https://github.com/nightlightmare/llmmend#readme) 一致：两者用同一套损坏的模型回复语料测试，token 估算值也完全相同。需要 Python 3.11 或更高版本。

## 模块

| 模块             | 用途                                                       |
| ---------------- | ---------------------------------------------------------- |
| `llmmend.json`   | 从回复中提取、修复并校验 JSON；不完整的 JSON；标签；代码块 |
| `llmmend.sse`    | 把任意提供商的 SSE 流转换为同一组事件；发送 SSE            |
| `llmmend.chunk`  | 按 token 估算、切分和截断文本                              |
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

## `llmmend.sse`

把任意提供商的 server-sent events（SSE）流读成同一组事件，收集它，在 JSON 和工具调用流式到达时读取它们，并把 SSE 发回浏览器。每个函数都有一个以 `a` 开头的异步孪生函数（`stream_llm` 和 `astream_llm`）；两者运行同一套代码，因此产生相同的事件。异步孪生函数可在任何事件循环（asyncio、trio、anyio）中运行；只有 `aserve_sse(keep_alive=...)` 需要 asyncio。

### 数据源

| 数据源                            | 同步函数                                              | 异步函数                      |
| --------------------------------- | ----------------------------------------------------- | ----------------------------- |
| 可迭代对象                        | `Iterable[bytes \| str]`                              | `AsyncIterable[bytes \| str]` |
| httpx                             | `client.stream(...)` 的响应                           | `client.stream(...)` 的响应   |
| requests                          | `requests.post(..., stream=True)`                     |                               |
| aiohttp                           |                                                       | `session.post(...)` 的响应    |
| Anthropic 和 OpenAI SDK（原始流） | `client.with_streaming_response.<method>.create(...)` | 异步客户端上的同一调用        |

状态码不是 2xx 的响应会在任何事件之前抛出 `LlmmendHttpError`，带有 `status`、`headers`（名称为小写）和 `body`。llmmend 从不关闭响应：由打开它的 `with` 块关闭。同步函数收到异步数据源（或反过来）时会抛出 `TypeError`，并给出孪生函数的名称。SDK 解析后的事件对象（不带 `with_streaming_response` 的 `stream=True`）不是数据源：它们的字段与线上格式不同。

### `stream_llm`

```python
import os

import httpx
from llmmend.sse import stream_llm

body = {
    "model": "claude-opus-5-5",
    "max_tokens": 1024,
    "stream": True,
    "messages": [{"role": "user", "content": "Write a haiku about the sea."}],
}
headers = {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"}

with httpx.Client() as client:
    with client.stream(
        "POST", "https://api.anthropic.com/v1/messages", json=body, headers=headers
    ) as res:
        for ev in stream_llm(res):
            if ev.type == "text":
                print(ev.text, end="")
            elif ev.type == "tool_call_start":
                print("\ncalling", ev.name)
            elif ev.type == "tool_call_delta":
                print(ev.args_delta, end="")
            elif ev.type == "done":
                print("\nstop:", ev.stop_reason)
            # 次要版本可能会新增事件类型
```

使用 httpx 的异步客户端：

```python
from llmmend.sse import astream_llm

async with httpx.AsyncClient() as client:
    async with client.stream(
        "POST", "https://api.anthropic.com/v1/messages", json=body, headers=headers
    ) as res:
        async for ev in astream_llm(res):
            if ev.type == "text":
                print(ev.text, end="")
```

离线时任何由数据块组成的可迭代对象都可以；数据块可以在任何位置结束，甚至在一个 UTF-8 字符中间：

```pycon
>>> from llmmend.sse import stream_llm
>>> chunks = [
...     b'data: {"choices":[{"delta":{"content":"Hel"}}]}\n\ndata: {"choices":[{"del',
...     b'ta":{"content":"lo"},"finish_reason":"stop"}]}\n\n',
...     b"data: [DONE]\n\n",
... ]
>>> for ev in stream_llm(chunks):
...     print(ev)
TextEvent(type='text', index=0, text='Hel')
TextEvent(type='text', index=0, text='lo')
DoneEvent(type='done', stop_reason='end', raw_stop_reason='stop', response_id=None)

```

`stream_llm(source, *, provider="auto")` 产生 LLM 事件。`provider` 可以是 `"auto"`（从流中检测格式）、`"anthropic"`、`"openai"`（Chat Completions，也适用于 OpenRouter、Groq、Ollama、vLLM、LM Studio）、`"openai-responses"`、`"gemini"` 或自定义适配器；每种读取什么，见 [`streamLlm`](https://github.com/nightlightmare/llmmend/blob/main/docs/api.zh-CN.md#streamllm)。未知名称会抛出代码为 `unknown_provider` 的 `LlmmendError`。

事件是不可变 dataclass，以 `type` 区分：

| `type`                | 类                        | 字段                                                                                           |
| --------------------- | ------------------------- | ---------------------------------------------------------------------------------------------- |
| `text`                | `TextEvent`               | `index`, `text`                                                                                |
| `reasoning`           | `ReasoningEvent`          | `index`, `text`, `redacted`                                                                    |
| `reasoning_signature` | `ReasoningSignatureEvent` | `index`, `signature`, `item_id`                                                                |
| `tool_call_start`     | `ToolCallStartEvent`      | `index`, `id`, `name`, `custom`, `item_id`                                                     |
| `tool_call_delta`     | `ToolCallDeltaEvent`      | `index`, `args_delta`                                                                          |
| `usage`               | `UsageEvent`              | `input_tokens`, `output_tokens`, `cache_read_tokens`, `cache_write_tokens`, `reasoning_tokens` |
| `done`                | `DoneEvent`               | `stop_reason`, `raw_stop_reason`, `response_id`                                                |
| `error`               | `ErrorEvent`              | `message`, `raw`                                                                               |
| `other`               | `OtherEvent`              | `raw`（一个 `SSEEvent`）                                                                       |

每个字段的含义以及各提供商的停止原因（`end`、`max_tokens`、`tool_use`、`stop_sequence`、`refused`、`paused`、`error`、`unknown`）见 [LLM 事件](https://github.com/nightlightmare/llmmend/blob/main/docs/api.zh-CN.md#llm-事件)。`done` 恰好到达一次，并且总是最后一个。流中途的提供商错误以 `error` 到达，随后是 `stop_reason="error"` 的 `done`；不会抛出异常。

> **OpenAI 用量：** 在请求中传入 `"stream_options": {"include_usage": True}`，否则 OpenAI 根本不会发送 token 用量。

### `stream_text`、`collect_text` 和工具调用

```pycon
>>> from llmmend.sse import collect_text, stream_text
>>> list(stream_text(chunks))
['Hel', 'lo']
>>> collect_text(chunks)
CollectedText(text='Hello', stop_reason='end', usage=None, response_id=None, tool_calls=())

```

`stream_text(source, *, provider="auto")` 只产生文本。`collect_text(source, *, provider="auto", tools=None, coerce=False)` 读取整个流，返回 `CollectedText(text, stop_reason, usage, response_id, tool_calls)`；`usage` 是提供商发送的最后一个 `LlmUsage`。`acollect_text` 是它的异步孪生函数。

每个工具调用都会经过语法修复，并按块的顺序放入 `tool_calls`：

```pycon
>>> calls = [
...     b'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"id":"call_1","function":{"name":"weather","arguments":"{\\"city\\": \\"Par"}}]}}]}\n\n',
...     b'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"function":{"arguments":"is\\",}"}}]},"finish_reason":"tool_calls"}]}\n\n',
...     b"data: [DONE]\n\n",
... ]
>>> res = collect_text(calls)
>>> res.stop_reason
'tool_use'
>>> call = res.tool_calls[0]
>>> call.ok, call.name, call.args, [issue.code for issue in call.issues]
(True, 'weather', {'city': 'Paris'}, ['trailing_comma'])

```

`tools` 把每个工具名映射到一个模型，与 `extract_json` 的 `model=` 接受的相同；`coerce` 重试模型拒绝的值，也与那里相同。使用 Pydantic：

```python
import httpx
from pydantic import BaseModel
from llmmend.sse import collect_text


class Weather(BaseModel):
    city: str
    days: int = 1


with httpx.Client() as client:
    with client.stream("POST", URL, json=body, headers=headers) as response:
        result = collect_text(response, tools={"get_weather": Weather})

for call in result.tool_calls:
    if call.ok is False:
        print(call.name, call.error)  # 作为出错的 tool result 发回
    elif call.custom is False and isinstance(call.args, Weather):
        print(call.args.city, call.args.days)
```

可用的调用是 `ToolCallOk(ok=True, index, id, name, custom=False, args, issues)`；OpenAI Responses 自定义工具的调用是 `CustomToolCallOk(ok=True, custom=True, ..., input)`，带有其自由格式文本。无法使用的调用是 `ToolCallFailed(ok=False, index, id, name, custom, error, args_text, issues, schema_issues)`，`error` 是 `truncated`（从不补全：执行半个调用不安全）、`unparseable`、`max_depth`、`schema_mismatch` 和 `unknown_tool`（给了 `tools` 但其中没有该名称）之一；见[工具调用](https://github.com/nightlightmare/llmmend/blob/main/docs/api.zh-CN.md#工具调用)。异步校验的模型需要 `acollect_text`；`collect_text` 会抛出代码为 `async_schema` 的 `LlmmendError`。

### `stream_json`

```pycon
>>> from llmmend.sse import stream_json
>>> json_chunks = [
...     b'data: {"choices":[{"delta":{"content":"{\\"items\\": [1,"}}]}\n\n',
...     b'data: {"choices":[{"delta":{"content":" 2]}"},"finish_reason":"stop"}]}\n\n',
...     b"data: [DONE]\n\n",
... ]
>>> for item in stream_json(json_chunks):
...     if item.done:
...         print(item.result.value, item.stop_reason)
...     else:
...         print(item.partial)
{'items': [1]}
{'items': [1, 2]}
{'items': [1, 2]} end

```

`stream_json(source, *, provider="auto", model=None, pick="last", repair="full", expect="any", coerce=False)` 每当文本中 JSON 的部分值发生变化时产生 `StreamJsonPartial(done=False, partial, complete)`，最后产生一个 `StreamJsonDone(done=True, partial, complete, result, text, stop_reason, raw_stop_reason, usage, error)`，其中 `result` 是用相同选项对整个回复运行 `extract_json` 的结果。每段文本只扫描一次，因此长回复以线性时间流式处理。见 [`streamJson`](https://github.com/nightlightmare/llmmend/blob/main/docs/api.zh-CN.md#streamjson)。

### `stream_tool_calls`

```pycon
>>> from llmmend.sse import stream_tool_calls
>>> for item in stream_tool_calls(calls):
...     if item.done:
...         print(item.stop_reason, item.tool_calls[0].ok)
...     elif item.type == "tool_call":
...         print(item.name, item.partial)
weather {'city': 'Par'}
weather {'city': 'Paris'}
tool_use True

```

`stream_tool_calls(source, *, provider="auto", tools=None, coerce=False)` 适用于在模型编写调用时就渲染它的界面：每段文本产生 `ToolCallTextItem(type="text", text)`，每当调用的部分参数变化时产生 `ToolCallPartialItem(type="tool_call", index, id, name, custom, partial)`，最后产生一个 `ToolCallsDone(done=True, ...)`，包含 `collect_text` 返回的全部内容。

### `parse_sse`

```pycon
>>> from llmmend.sse import parse_sse
>>> list(parse_sse([b"event: ping\ndata: {}\n\nid: 7\ndata: a\n", b"data: b\n\n"]))
[SSEEvent(event='ping', data='{}', id=None, retry=None), SSEEvent(event='message', data='a\nb', id='7', retry=None)]

```

`parse_sse(source)` 和 `aparse_sse(source)` 只接受可迭代对象，并按 [SSE 规范](https://html.spec.whatwg.org/multipage/server-sent-events.html#event-stream-interpretation) 的读法产生 `SSEEvent(event, data, id, retry)`；`retry` 仍以毫秒为单位。见 [`parseSSE`](https://github.com/nightlightmare/llmmend/blob/main/docs/api.zh-CN.md#parsesse)。

### 自定义适配器

```pycon
>>> import json
>>> from llmmend.sse import DoneEvent, TextEvent
>>> class MyProvider:
...     """A Provider that sends {"t": "..."} pieces and {"end": true} at the end."""
...
...     name = "my-provider"
...
...     def create(self):
...         def map_event(event):
...             data = json.loads(event.data)
...             if data.get("end"):
...                 return [DoneEvent(stop_reason="end")]
...             return [TextEvent(index=0, text=data["t"])] if data.get("t") else []
...
...         return map_event
>>> collect_text([b'data: {"t": "Hi"}\n\ndata: {"end": true}\n\n'], provider=MyProvider()).text
'Hi'

```

适配器有一个 `name` 和一个 `create()`：后者每个流运行一次，返回一个把每个 `SSEEvent` 转换为 LLM 事件列表的函数；把每个流的状态保存在它的闭包中。`stream_llm` 在此之上提供保证：在 `done` 之后停止，在 `error` 之后补上 `done`，流在没有 `done` 时结束也会补上 `done`。

### 发送 SSE

```pycon
>>> from llmmend.sse import SSEMessage, encode_sse, serve_sse
>>> encode_sse(TextEvent(index=0, text="Hi"))
b'data: {"type":"text","index":0,"text":"Hi"}\n\n'
>>> b"".join(serve_sse(["plain text", SSEMessage(data={"a": 1}, event="note", id="7")]))
b'data: plain text\n\nevent: note\nid: 7\ndata: {"a":1}\n\n'

```

`serve_sse(source)` 和 `aserve_sse(source, *, keep_alive=None)` 把各项转换为 SSE 字节，每项一次 `encode_sse(item)`：`str` 原样发送，llmmend 的 dataclass 以其 `to_wire` JSON（即 TypeScript 包发送的 JSON）发送，Pydantic 模型以其 JSON 发送，其他任何值经过 `json.dumps`；`SSEMessage(data, event=None, id=None, retry=None)` 设置其他字段。发送时带上 `SSE_HEADERS`（`content-type: text/event-stream`、`cache-control: no-cache`、`x-accel-buffering: no`）。每个框架都能流式发送字节迭代器。在生成器内部打开对上游的请求，这样客户端离开时就会关闭它。

FastAPI 或 Starlette：

```python
import httpx
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from llmmend.sse import SSE_HEADERS, astream_llm, aserve_sse

app = FastAPI()


@app.post("/chat")
async def chat() -> StreamingResponse:
    async def events():
        async with httpx.AsyncClient() as client:
            async with client.stream("POST", URL, json=body, headers=headers) as res:
                async for chunk in aserve_sse(astream_llm(res), keep_alive=15):
                    yield chunk

    return StreamingResponse(events(), headers=SSE_HEADERS)
```

Flask：

```python
import httpx
from flask import Flask, Response
from llmmend.sse import SSE_HEADERS, serve_sse, stream_llm

app = Flask(__name__)


@app.post("/chat")
def chat() -> Response:
    def events():
        with httpx.Client() as client:
            with client.stream("POST", URL, json=body, headers=headers) as res:
                yield from serve_sse(stream_llm(res))

    return Response(events(), headers=SSE_HEADERS)
```

Django：

```python
import httpx
from django.http import StreamingHttpResponse
from llmmend.sse import SSE_HEADERS, aserve_sse, astream_llm


async def chat(request):
    async def events():
        async with httpx.AsyncClient() as client:
            async with client.stream("POST", URL, json=body, headers=headers) as res:
                async for chunk in aserve_sse(astream_llm(res)):
                    yield chunk

    return StreamingHttpResponse(events(), headers=SSE_HEADERS)
```

aiohttp：

```python
from aiohttp import ClientSession, web
from llmmend.sse import SSE_HEADERS, aserve_sse, astream_llm


async def chat(request: web.Request) -> web.StreamResponse:
    out = web.StreamResponse(headers=SSE_HEADERS)
    await out.prepare(request)
    async with ClientSession() as session:
        async with session.post(URL, json=body, headers=headers) as res:
            async for chunk in aserve_sse(astream_llm(res)):
                await out.write(chunk)
    await out.write_eof()
    return out
```

`keep_alive` 是秒数：在这么长时间内没有任何项时，`aserve_sse` 发送一行 `:` 注释，让代理保持连接。它需要 asyncio；`serve_sse` 没有这个选项，因为同步生成器在等待数据源时无法发送任何内容。

### 取消与清理

没有 `signal` 选项。要停止，退出循环或取消任务（`asyncio.timeout`、任务组）；llmmend 从不捕获 `CancelledError`。每个 llmmend 生成器在结束、失败或被关闭时都会关闭它所读取的迭代器。从同步 `for` 中 `break` 会立即关闭生成器；从 `async for` 中 `break` 会把异步生成器留给事件循环，因此在需要及时清理的地方请自行关闭它：

```python
import contextlib

async with contextlib.aclosing(astream_llm(res)) as events:
    async for ev in events:
        if ev.type == "text" and "STOP" in ev.text:
            break  # 源在这里关闭，而不是稍后
```

## `llmmend.chunk`

按 token 预算切分文本，用于嵌入与检索（RAG）或上下文窗口。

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

`chunk_text(text, *, max_tokens, overlap=0, count_tokens=None, tokenizer="o200k", separators=None, mode="text")` 把文本切成每块最多 `max_tokens` 个 token 的块，返回 `Chunk(text, start, end, tokens, index, oversized, headings)` 的列表，均为不可变 dataclass。规则与 [`chunkText`](https://github.com/nightlightmare/llmmend/blob/main/docs/api.zh-CN.md#chunktext) 相同。

| 选项           | 默认值            | 含义                                                                            |
| -------------- | ----------------- | ------------------------------------------------------------------------------- |
| `max_tokens`   | （必填）          | 每块的预算。                                                                    |
| `overlap`      | `0`               | 从上一块末尾重复的 token 数。                                                   |
| `count_tokens` | `estimate_tokens` | 用真实分词器计数的函数，用于精确预算；此时忽略 `tokenizer`。                    |
| `tokenizer`    | `"o200k"`         | `estimate_tokens` 模仿的分词器：`"o200k"`（OpenAI）、`"claude"` 或 `"gemini"`。 |
| `separators`   | 见下文            | 字符串或编译好的 `re` 模式，从粗到细；`""` 在字素簇之间切分。                   |
| `mode`         | `"text"`          | `"markdown"` 让块从标题开始，并在代码块和表格放得下时保持完整。                 |

默认分隔符：段落（`\n\n`）、行、句子（`.`、`!`、`?`、`…` 后跟空白，或 `。！？`）、单词，最后是字素簇。在 `markdown` 模式下，标题（`#` 到 `####`）排在最前。`separators` 中的模式在整个文本中搜索（`pattern.search(text, pos)`），因此后行断言能看到被切分片段之前的内容；每个匹配之后立即切分。

保证：

- `chunk.text == text[chunk.start:chunk.end]`，并且 `tokens` 等于 `count_tokens(chunk.text)`。
- `tokens <= max_tokens`，除非该块是 `oversized`：没有分隔符能把它切得更小（使用默认分隔符时，就是单个字素簇）。
- 块按顺序排列且没有空隙；不重叠时每块都从上一块结束处开始，把块拼接起来就能还原原文。有重叠时，块从上一块内部开始，位于在 `overlap` 和 `max_tokens` 两个限制内能给出最长重叠的分隔符处。
- 字素簇（带修饰符的 emoji、带变音符号的字母）永远不会被切开。

### 标题路径

```pycon
>>> doc = "# Install\n\nPick your system.\n\n## Linux\n\nRun the script."
>>> for chunk in chunk_text(doc, max_tokens=8, mode="markdown"):
...     print(" › ".join(chunk.headings), "|", repr(chunk.text))
Install | '# Install\n\nPick your system.\n\n'
Install › Linux | '## Linux\n\nRun the script.'

```

在 `markdown` 模式下，每个块都有 `headings`，一个元组：在其自身文本开始处生效的标题，从外到内（块开头的重叠部分不算）。在 `text` 模式下 `headings` 为 `None`。各级 ATX 标题和 setext 标题都计入；代码块中的标题不计入。只去掉标记符号。要把这一上下文交给嵌入模型，请把路径放在块文本之前；见[标题路径](https://github.com/nightlightmare/llmmend/blob/main/docs/api.zh-CN.md#标题路径)。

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

`chunk_documents(docs, *, max_tokens, ...)` 接受 `chunk_text` 的选项和任意由 `ChunkDocument` 字典（`{"text": ..., "metadata": ...}`，`metadata` 可选）组成的可迭代对象，并以 `DocumentChunk` 返回它们的所有块：即带有 `doc`（文档位置）和 `metadata` 的 `Chunk`；`metadata` 原样传递（文档没有时为 `None`），类型由输入推断。`index` 在每个文档内计数，块永远不会跨文档重叠。

### `estimate_tokens` 和预设

```pycon
>>> from llmmend.chunk import estimate_tokens
>>> estimate_tokens("Hello, world!")
3
>>> estimate_tokens("Hello, world!", tokenizer="claude")
5

```

`estimate_tokens(text, *, tokenizer="o200k")` 无需词表，根据文本中字符的种类估算 token 数，可对应 OpenAI 的 `o200k_base`（`"o200k"`）、Claude（`"claude"`）或 Gemini（`"gemini"`）。它给出的数字与 TypeScript 的 `estimateTokens` 完全相同（一个生成的对照文件在整个校准语料上检查每个预设），因此其实测精度在这里同样成立。估算值减去真实值：

| 文本         | `o200k` 对比 `o200k_base` | `gemini` 对比 Gemini 3.8 Flash | `claude` 对比 Claude Opus 5.5 |
| ------------ | ------------------------- | ------------------------------ | ----------------------------- |
| 英文         | +2 %                      | −1 %                           | +3 %                          |
| 俄文         | +4 %                      | −1 %                           | +1 %                          |
| 中文         | +1 %                      | +1 %                           | +2 %                          |
| 日文         | −11 %                     | +1 %                           | +1 %                          |
| 韩文         | −5 %                      | 0 %                            | 0 %                           |
| 代码         | −2 %                      | −2 %                           | −1 %                          |
| 带表情的聊天 | −5 %                      | −6 %                           | −9 %                          |

在校准语料的每个 1000 字符窗口上，每个预设的误差都在 ±15 % 以内。需要精确计数时，请传入 `count_tokens`，例如使用 `tiktoken`：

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

`truncate_to_tokens(text, max_tokens, /, *, cut="end", ellipsis="", count_tokens=None, tokenizer="o200k")` 把文本缩短到最多 `max_tokens` 个 token，且不切开字素簇。`cut`（TypeScript 中的 `from`）指定从哪里切：`"end"` 保留开头，`"start"` 保留结尾，`"middle"` 两头都保留。`ellipsis` 标记切开的位置，并计入预算；如果连它都放不下，结果为 `""`。

### 字素簇：Unicode 17.0

字素簇来自 llmmend 自己实现的 Unicode 规则（UAX #29），使用 Unicode 17.0.0 的数据表：与 Node 24 以及 Python 3.15 的 `unicodedata` 版本相同。因此无论你的 Python 带的是哪个 Unicode 版本，在任何 Python 版本上切出的块和切点都一样，并且与 TypeScript 一致。更新的 Unicode 版本会随 llmmend 的某个版本发布，并在更新日志中注明。

## Python 特有的规则

- **位置按码点计数。** 每个 `at`、`start` 和 `end`（包括块的）都是 Python 字符串的索引，因此 `text[start:end]` 就是对应片段；TypeScript 包按 UTF-16 单元计数。两者的 `line` 和 `column` 相同。使用 `pick="largest"` 时按码点比较候选，因此两个大小之差小于其中 emoji 数量的候选可能会选得不同。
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
- **错误**：`LlmmendError`（带 `code`）；`LlmmendJsonError`，同时也是 `ValueError`；以及用于响应不是 2xx 的流的 `LlmmendHttpError`（代码 `http_error`）。误用（例如 `model` 既不是模型也不可调用）会抛出 `TypeError`。

## 许可证

[MIT](https://github.com/nightlightmare/llmmend/blob/main/python/LICENSE)
