# Messages in the Providers' own shapes, recognised by their fields; no neutral message type

`llmmend/messages` takes a conversation as the caller already holds it, in the shape the Provider's API takes (Anthropic Messages, OpenAI Chat Completions and compatible APIs, OpenAI Responses input items, Gemini `contents`, or the AI SDK's `ModelMessage`), and returns the caller's own objects: `trimHistory<M extends object>(messages: readonly M[], …)` gives back `M[]`. A small table of field checks per shape tells a system message, a turn start, a tool call, a tool result and a Responses `reasoning` item apart (`tool_calls[].id`, `tool_use` / `tool_result`, `functionCall` / `functionResponse`, `*_call` / `*_call_output` with `call_id`, `tool-call` / `tool-result`). There is no `Message` type in the package, and nothing converts between shapes: the AI SDK and LiteLLM do that.

This is surprising next to `llmmend/sse`, which does normalise every Provider into one event model (ADR 0001). The difference is direction: streams are read and thrown away, so a neutral model costs the caller nothing, while a history is sent back to the same Provider on the next request, byte-identical where it matters (thinking signatures, Gemini thought signatures, encrypted reasoning). A neutral type would force a round trip of conversion on every request and lose exactly those fields.

## Considered Options

- **A neutral `Message` type with converters**: rejected, it is the conversion the maintainer ruled out (#22), and lossy.
- **Accessor callbacks** (`getRole`, `getToolCalls`, `getToolResults`): rejected as the default, it hands every caller the hard part; the generic `countMessage` hook is the only callback.
- **A generic rule over any `*_id` field**: rejected, ids of messages, files and responses would look like tool calls. Recognising a new Provider shape is a minor release.

## Amendments

- **Slice 01 (`estimateMessageTokens`)**: the table needed three additions the design left open, each found while writing the per-shape fixtures. An AI SDK tool message is `role: 'tool'` like a Chat Completions one, so the Chat result (`tool_call_id`) applies only when the message holds no `tool-result` part. Ollama's native API sends images as `images: [base64…]`, counted as media per entry rather than as text. The AI SDK's tool-output media parts (`media`, `image-data`, `file-data`, `image-url`, `file-url`) and media nested inside tool results (Responses `input_image` in a `function_call_output`) count as media, not as their base64. Spec §2.3 and §2.4 say so.
