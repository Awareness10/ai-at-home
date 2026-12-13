// The logic of the guard plugin, without opencode: see index.js for what it is for.
import { spawn } from 'node:child_process'
import fs from 'node:fs'
import path from 'node:path'

const EDITS = new Set(['edit', 'write', 'patch'])

/** For every command: git never waits for an editor, a pager or a password. `git rebase -i` fails with a hint,
 * because with a silent editor it would succeed and change nothing. */
export const ENV = {
  GIT_EDITOR: 'true', GIT_PAGER: 'cat', PAGER: 'cat', GIT_TERMINAL_PROMPT: '0',
  GIT_SEQUENCE_EDITOR: "sh -c 'echo no editor here: set GIT_SEQUENCE_EDITOR to a command that edits the list >&2; exit 1'",
}

/** Follows one session: is the model changing the project, or only running commands? */
export class Progress {
  constructor({ stall = 8, root = '/' } = {}) {
    Object.assign(this, { stall, root, edited: false, checks: 0 })
    this.fresh()
  }

  fresh() {
    this.commands = 0
    this.outputs = new Map()
    this.passed = new Set()
  }

  /** Takes a finished tool call, returns a reminder for the model or undefined. */
  after({ tool, input = {}, output = '', exit, ok }) {
    if (EDITS.has(tool)) {
      const file = path.resolve(this.root, input.path ?? '.')
      if (ok && (file + path.sep).startsWith(path.join(this.root, path.sep))) {
        this.edited = true
        this.fresh()
      }
      return
    }
    if (tool !== 'shell' || !ok) return
    const command = input.command ?? ''
    if (exit === 0 && this.inRoot(command)) this.passed.add(plain(command))
    if (!this.stall || /^\s*git\s/.test(command)) return

    this.commands++
    // run times differ between otherwise equal outputs
    const key = output.replace(/\d+(\.\d+)? ?m?s\b/g, '').trim()
    const seen = (this.outputs.get(key) ?? 0) + 1
    this.outputs.set(key, seen)
    if (key && seen % 3 === 0)
      return `[guard] The same output ${seen} times since your last edit. Another variant will not tell you more. Change the code, print a value you have not seen yet, or finish if everything asked is done.`
    if (this.commands % this.stall === 0)
      return `[guard] ${this.commands} commands since your last edit. ` + (this.edited
        ? 'If every point of the request is done and the tests pass, finish now with your summary: no extra checks, no speed-ups nobody asked for. If something is wrong, fix that one thing.'
        : "If you are fixing or building something: make the smallest edit for ONE of the problems now, then run the project's tests. If you only have a question to answer: answer it now.")
  }

  inRoot(command) {
    const folders = [...command.matchAll(/(?:^|[;&|(\n])\s*cd\s+["']?([^"'\s;&|]+)/g)].map((match) => path.resolve(this.root, match[1]))
    return folders.every((folder) => folder === path.resolve(this.root))
  }

  /** Did the model itself run this check successfully after its last edit? */
  verified(check) {
    return [...this.passed].some((command) => command === plain(check)
      || (command.startsWith(plain(check) + ' ') && command.slice(plain(check).length + 1).split(' ').every((word) => word.startsWith('-'))))
  }
}

/** The last command of a line, without redirections. A pipe hides the exit code, so it stays and matches nothing. */
const plain = (command) => command.split(/&&|;|\n/).at(-1).replace(/\s*\d?>(&\d|\s*\S+)/g, '').replace(/\bpython3\b/, 'python').trim()

const read = (dir, name) => {
  try { return fs.readFileSync(path.join(dir, name), 'utf8') } catch { return undefined }
}
const list = (dir, name) => {
  try { return fs.readdirSync(path.join(dir, name)) } catch { return [] }
}

/** The command that checks this project: "Check: `...`" in its AGENTS.md, or what its files suggest. */
export function findCheck(dir) {
  const named = read(dir, 'AGENTS.md')?.match(/^[-*\s]*check:\s*`([^`]+)`/im)
  if (named) return named[1]
  const makefile = read(dir, 'Makefile')
  for (const target of ['check', 'test']) if (new RegExp(`^${target}\\s*:(?!=)`, 'm').test(makefile ?? '')) return `make ${target}`
  try {
    const script = JSON.parse(read(dir, 'package.json')).scripts.test
    if (script && !script.includes('no test specified')) return 'npm test'
  } catch { /* no package.json, or no scripts in it */ }
  if (read(dir, 'Cargo.toml')) return 'cargo test -q'
  for (const folder of ['tests', 'test', '.']) {
    const tests = list(dir, folder).filter((name) => /^test.*\.py$/.test(name))
    if (!tests.length) continue
    const pytest = tests.some((name) => /^\s*(import|from) pytest/m.test(read(dir, path.join(folder, name)) ?? ''))
    return pytest ? 'python3 -m pytest -q' : 'python3 -m unittest'
  }
}

/** Runs the check: {state: 'passed' | 'failed' | 'timeout' | 'missing', output?}. */
export function runCheck(command, cwd, seconds) {
  return new Promise((done) => {
    // its own process group, so a timeout also ends what the tests started
    const child = spawn('bash', ['-c', command], {
      cwd, detached: true, stdio: ['ignore', 'pipe', 'pipe'], env: { ...process.env, ...ENV, CI: '1' }, // CI=1: no watch mode
    })
    let output = '', late = false
    const add = (data) => { output = (output + data).slice(-3000) }
    child.stdout.on('data', add)
    child.stderr.on('data', add)
    const stop = () => { try { process.kill(-child.pid, 'SIGKILL') } catch { /* already gone */ } }
    const timer = setTimeout(() => { late = true; stop() }, seconds * 1000)
    child.on('error', () => { clearTimeout(timer); done({ state: 'missing' }) })
    child.on('exit', (code) => {
      clearTimeout(timer)
      stop() // anything left in the background would keep the pipes open
      setTimeout(() => {
        if (late) done({ state: 'timeout' })
        else if (code === 0) done({ state: 'passed' })
        else if (code === 127) done({ state: 'missing' })
        else done({ state: 'failed', output: output.trim() })
      }, 50)
    })
  })
}
