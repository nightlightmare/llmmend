### Raw stream (exactly as the server sent it)

```text
data: {"id":"c1","object":"chat.completion.chunk","created":1,"model":"m","choices":[{"index":0,"delta":{"role":"assistant","content":"### Hi"},"finish_reason":null}]}

data: {"id":"c1","object":"chat.completion.chunk","created":1,"model":"m","choices":[{"index":0,"delta":{"content":" ```there```"},"finish_reason":"stop"}]}

data: [DONE]

```

### Server

LM Studio

### The provider option used

openai

### What llmmend returned

```text
stop: end (stop)
text: 2
```

### Expected result

_No response_

### llmmend version

0.7.0

### Playground link (optional)

https://nightlightmare.github.io/llmmend/sse/#s=abc

### Consent

- [X] I removed anything private. The stream may be added to the public test fixtures under the MIT license.
