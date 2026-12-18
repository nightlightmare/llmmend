---
'llmmend': minor
---

New module `llmmend/messages`, first export `estimateMessageTokens(message, { tokenizer?, countTokens?, mediaTokens? })`: the estimated tokens one chat message takes, read in the Provider's own shape (Anthropic, OpenAI Chat Completions and compatible APIs including Ollama's native API, OpenAI Responses input items, Gemini `contents`, the AI SDK's `ModelMessage`). Text and reasoning count as text, tool arguments and structured results as their JSON, ids, signatures and other metadata are skipped, and each image, audio or file part counts a constant per tokenizer (765, 1568, 1120) instead of its bytes. The per-message overhead (3 tokens, plus 3 per tool call or result) is provisional until measured.
