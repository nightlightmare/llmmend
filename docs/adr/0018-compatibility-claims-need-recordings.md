# A server is named as compatible only when a recorded stream backs it

`llmmend/sse` reads OpenAI-compatible Chat Completions streams. The README and `docs/api.md` named Ollama, vLLM and LM Studio among the compatible APIs, but only Ollama had recorded fixtures. From now on, the docs name a server (local or hosted) as working only when `test/fixtures/sse/<server>/` holds at least one stream recorded from it (`synthetic: false` in the meta file) that the test suites parse. A synthetic fixture written from a server's source or docs (`synthetic: true`, with a `source` link) may cover what is hard to trigger, such as a mid-stream error, but it cannot back the claim on its own. Until a recording exists, the docs name the server with "(from its source; not yet recorded)".

Servers that run free and unattended in GitHub Actions (Ollama, the llama.cpp server) are also replayed weekly by `drift.yml`. Others (vLLM, LM Studio) are re-recorded by hand before a release, like the Anthropic cases.

A compatibility list is what users of local models check first. A wrong entry fails at their first request, in public.

## Considered Options

- **Keeping the list as it was**: rejected, it claimed vLLM and LM Studio without evidence.
- **Synthetic fixtures from the docs only**: rejected. vLLM and LM Studio do not document a full stream, and LM Studio documents neither its reasoning field nor usage in streams.
- **Running every server in CI**: rejected for LM Studio (installing it means running a third-party `curl … | bash` on each run) and for vLLM (it needs a GPU or a slow CPU build).
