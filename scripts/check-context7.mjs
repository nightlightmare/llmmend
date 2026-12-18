// Keeps context7.json correct (docs/design/promo.md Q30): it parses, every `folders` entry exists,
// the lengths stay within the limits Context7's owners page documents, and every module a rule
// names still exists: `llmmend/<name>` as a subpath in package.json `exports`, `llmmend.<name>`
// as a module under python/src/llmmend/. No network: the schema itself is not fetched.
//
//   node scripts/check-context7.mjs          this repo
//   node scripts/check-context7.mjs <dir>    another checkout (the tests use temp copies)
import { existsSync, readFileSync, statSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const LIMITS = { projectTitle: 100, description: 500, rules: 50, rule: 255 }

const root = resolve(process.argv[2] ?? fileURLToPath(new URL('../', import.meta.url)))

function check() {
  let config
  try {
    config = JSON.parse(readFileSync(join(root, 'context7.json'), 'utf8'))
  } catch (error) {
    return [`context7.json: ${error.message}`]
  }
  if (typeof config !== 'object' || config === null || Array.isArray(config))
    return ['context7.json: not a JSON object']

  const problems = []
  const strings = (key) => {
    const value = config[key] ?? []
    if (Array.isArray(value) && value.every((item) => typeof item === 'string')) return value
    problems.push(`context7.json: ${key} must be an array of strings`)
    return []
  }
  for (const key of ['projectTitle', 'description']) {
    const value = config[key]
    if (typeof value !== 'string') problems.push(`context7.json: ${key} must be a string`)
    else if (value.length > LIMITS[key])
      problems.push(`context7.json: ${key} has ${value.length} characters, at most ${LIMITS[key]}`)
  }

  for (const folder of strings('folders')) {
    const path = join(root, folder)
    if (!existsSync(path) || !statSync(path).isDirectory())
      problems.push(`context7.json: folder ${folder} does not exist`)
  }

  const rules = strings('rules')
  if (rules.length > LIMITS.rules)
    problems.push(`context7.json: ${rules.length} rules, at most ${LIMITS.rules}`)

  const { exports = {} } = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8'))
  const python = join(root, 'python/src/llmmend')
  const pythonModule = (name) =>
    existsSync(join(python, name, '__init__.py')) || existsSync(join(python, `${name}.py`))

  rules.forEach((rule, i) => {
    const where = `context7.json: rules[${i}]`
    if (rule.length > LIMITS.rule)
      problems.push(`${where}: rule has ${rule.length} characters, at most ${LIMITS.rule}`)
    for (const [, name] of rule.matchAll(/\bllmmend\/([a-z][\w-]*)/g)) {
      if (!(`./${name}` in exports))
        problems.push(`${where}: llmmend/${name} is not an export in package.json`)
    }
    for (const [, name] of rule.matchAll(/\bllmmend\.([a-z_]\w*)/g)) {
      if (!pythonModule(name))
        problems.push(`${where}: llmmend.${name} is not a module under python/src/llmmend/`)
    }
  })
  return problems
}

const problems = check()
if (problems.length) {
  for (const problem of problems) console.error(problem)
  process.exit(1)
}
console.log('context7.json ok')
