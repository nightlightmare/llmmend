### Raw reply (exactly as the model returned it)

```text
Sure! Here is the data:

### Result
```json
{"name": "Ada", "tags": ["`x`", "y",],}
```
Hope this helps.
```

### Options passed to extractJson

```json
{
  "pick": "first",
  "repair": "full",
  "expect": "object"
}
```

### What llmmend returned

```json
{
  "ok": false,
  "error": "unparseable",
  "issues": []
}
```

### Expected value

```json
{"name": "Ada", "tags": ["`x`", "y"]}
```

### Model

qwen2.5:3b

### llmmend version

0.7.0

### Playground link (optional)

_No response_

### Consent

- [X] I removed anything private. The reply may be added to the public test fixtures under the MIT license.
