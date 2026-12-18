// Exact token counts from Claude (Anthropic's count_tokens on Bedrock, through the AWS CLI login),
// Gemini (countTokens, GEMINI_API_KEY) and OpenAI (responses/input_tokens, OPENAI_API_KEY); keys
// from the environment or .env. All three are free. Each logs in on its first call, so a script
// that counts with one Provider needs only that one's credentials.
import { execFile, spawn } from 'node:child_process'
import { existsSync } from 'node:fs'
import { mkdtemp, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const root = new URL('../', import.meta.url)
if (existsSync(new URL('.env', root))) process.loadEnvFile(new URL('.env', root))

export const GEMINI_MODEL = 'gemini-3.8-flash'
export const CLAUDE_MODEL = 'anthropic.claude-opus-5-5'
// An o200k_base model, the tokenizer the `o200k` preset imitates.
export const OPENAI_MODEL = 'gpt-5-mini'

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

/** Retries rate limits and server errors, which a few thousand calls in a row run into. */
async function retrying(call) {
  for (let attempt = 0; ; attempt++) {
    try {
      return await call()
    } catch (error) {
      if (!error.retry || attempt >= 6) throw error
      await sleep(1000 * 2 ** attempt)
    }
  }
}

/** An error with the HTTP `status`; rate limits and server errors are retried. */
function failure(message, status) {
  const error = new Error(message)
  error.status = status
  error.retry = status === 429 || status >= 500
  return error
}

/** POSTs `body` as JSON and returns the reply's JSON, throwing `failure` on an HTTP error. */
async function postJson(name, url, headers, body) {
  return retrying(async () => {
    const res = await fetch(url, {
      method: 'POST',
      headers: { 'content-type': 'application/json', ...headers },
      body: JSON.stringify(body),
    })
    const text = await res.text()
    if (!res.ok) throw failure(`${name}: HTTP ${res.status} ${text.slice(0, 300)}`, res.status)
    return JSON.parse(text)
  })
}

/** Gemini's `countTokens` for a request body (`contents` or `generateContentRequest`). */
export async function countGemini(body) {
  const json = await postJson(
    'Gemini',
    `https://generativelanguage.googleapis.com/v1beta/models/${GEMINI_MODEL}:countTokens`,
    { 'x-goog-api-key': process.env.GEMINI_API_KEY },
    body,
  )
  return json.totalTokens
}

/** OpenAI's `responses/input_tokens` for a Responses request body. */
export async function countOpenAI(body) {
  const json = await postJson(
    'OpenAI',
    'https://api.openai.com/v1/responses/input_tokens',
    { authorization: `Bearer ${process.env.OPENAI_API_KEY}` },
    body,
  )
  return json.input_tokens
}

const run = (cmd, args) =>
  new Promise((resolve, reject) =>
    execFile(cmd, args, { encoding: 'utf8' }, (error, stdout) =>
      error ? reject(error) : resolve(stdout),
    ),
  )

let curlConfig
/** A 0600 curl config file with the AWS CLI's credentials, which never go on the command line. */
function bedrockConfig() {
  curlConfig ??= (async () => {
    const credentials = JSON.parse(
      await run('aws', ['configure', 'export-credentials', '--format', 'process']),
    )
    const configDir = await mkdtemp(join(tmpdir(), 'llmmend-count-'))
    const config = join(configDir, 'curl.config')
    const lines = [`user = "${credentials.AccessKeyId}:${credentials.SecretAccessKey}"`]
    if (credentials.SessionToken)
      lines.push(`header = "x-amz-security-token: ${credentials.SessionToken}"`)
    await writeFile(config, lines.join('\n') + '\n', { mode: 0o600 })
    process.on('exit', () => rm(configDir, { recursive: true, force: true }))
    return config
  })()
  return curlConfig
}

/** Claude's `count_tokens` on Bedrock for a Messages request body (`model` is filled in). */
export async function countClaude(body) {
  const config = await bedrockConfig()
  const region = process.env.AWS_REGION ?? 'us-east-1'
  return retrying(async () => {
    const out = await new Promise((resolve, reject) => {
      const child = spawn('curl', [
        '-s',
        '-m',
        '120',
        '-w',
        '\n%{http_code}',
        '-K',
        config,
        `https://bedrock-mantle.${region}.api.aws/anthropic/v1/messages/count_tokens`,
        '--aws-sigv4',
        `aws:amz:${region}:bedrock-mantle`,
        '-H',
        'content-type: application/json',
        '-H',
        'anthropic-version: 2023-06-01',
        '--data-binary',
        '@-',
      ])
      let stdout = ''
      child.stdout.on('data', (d) => (stdout += d))
      child.on('error', reject)
      child.on('close', () => resolve(stdout))
      child.stdin.end(JSON.stringify({ ...body, model: CLAUDE_MODEL }))
    })
    const newline = out.lastIndexOf('\n')
    const status = Number(out.slice(newline + 1))
    const json = JSON.parse(out.slice(0, newline) || '{}')
    if (json.input_tokens === undefined)
      throw failure(`Claude: HTTP ${status} ${out.slice(0, 300)}`, status)
    return json.input_tokens
  })
}

const claudeRaw = (text) => countClaude({ messages: [{ role: 'user', content: text }] })
const geminiRaw = (text) => countGemini({ contents: [{ role: 'user', parts: [{ text }] }] })

// The message framing costs a few tokens: measure it once on a one-token text and take it off.
let claudeFraming
let geminiFraming

/** Claude's token count for `text`, without the message framing. */
export const claude = async (text) =>
  (await claudeRaw(text)) - (await (claudeFraming ??= claudeRaw('a').then((n) => n - 1)))
/** Gemini's token count for `text`, without the message framing. */
export const gemini = async (text) =>
  (await geminiRaw(text)) - (await (geminiFraming ??= geminiRaw('a').then((n) => n - 1)))

/** Runs `task` over `items`, `limit` at a time, keeping the order. */
export async function pool(items, limit, task) {
  const out = Array.from({ length: items.length })
  let next = 0
  const worker = async () => {
    while (next < items.length) {
      const i = next++
      out[i] = await task(items[i], i)
    }
  }
  await Promise.all(Array.from({ length: limit }, worker))
  return out
}
