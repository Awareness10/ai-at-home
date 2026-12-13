// The plugin in the real opencode, with a fake model that follows a script.
import test from 'node:test'
import assert from 'node:assert/strict'
import { spawn, spawnSync } from 'node:child_process'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'

const here = import.meta.dirname
const skip = spawnSync('opencode', ['--version']).status !== 0 && 'opencode is not installed'

async function run(files, steps, options = {}) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'guard-oc-')), work = path.join(dir, 'work')
  for (const [name, text] of Object.entries({ ...files, '.gitignore': '' })) {
    fs.mkdirSync(path.dirname(path.join(work, name)), { recursive: true })
    fs.writeFileSync(path.join(work, name), text)
  }
  spawnSync('git', ['init', '-q'], { cwd: work })
  fs.writeFileSync(path.join(dir, 'steps.json'), JSON.stringify(steps))
  const server = spawn('node', [path.join(here, '../fake-model.mjs'), path.join(dir, 'steps.json'), path.join(dir, 'log')])
  const port = await new Promise((done) => server.stdout.once('data', (d) => done(String(d).trim())))
  // its own config folder: nothing from the user's setup takes part
  const config = {
    model: 'fake/m', plugins: [{ package: path.dirname(here), options }],
    provider: { fake: { npm: '@ai-sdk/openai-compatible', options: { baseURL: `http://127.0.0.1:${port}/v1`, apiKey: 'x' }, models: { m: { tool_call: true } } } },
  }
  fs.writeFileSync(path.join(dir, 'opencode.json'), JSON.stringify(config))
  const env = { ...process.env, OPENCODE_CONFIG: path.join(dir, 'opencode.json') }
  delete env.GIT_EDITOR
  for (const name of ['CONFIG', 'DATA', 'STATE', 'CACHE']) {
    env[`XDG_${name}_HOME`] = path.join(dir, name)
    fs.mkdirSync(env[`XDG_${name}_HOME`])
  }
  const child = spawn('opencode', ['run', '--standalone', '--auto', '--format', 'json', 'go'], { cwd: work, env, stdio: ['ignore', 'pipe', 'pipe'] })
  let err = ''
  child.stderr.on('data', (d) => (err += d)); child.stdout.resume()
  const code = await new Promise((done) => child.on('close', done))
  server.kill()
  assert.equal(code, 0, err)
  const requests = fs.readFileSync(path.join(dir, 'log'), 'utf8').trim().split('\n').map(JSON.parse).filter((r) => !r.title)
  return { requests, last: JSON.stringify(requests.at(-1).messages), work }
}
const write = (file, content) => ({ tool: 'write', input: { path: file, content } })
const sh = (command) => ({ tool: 'shell', input: { command } })

test('sends a failing check back until it passes', { skip }, async () => {
  const { requests, last } = await run({ Makefile: 'check:\n\tgrep -q good a.txt\n' },
    [write('a.txt', 'bad'), { text: 'done' }, write('a.txt', 'good'), { text: 'fixed' }])
  assert.equal(requests.length, 4)
  assert.match(last, /make check/)
})

test('gives up after the maximum number of checks', { skip }, async () => {
  const { requests } = await run({ Makefile: 'check:\n\tfalse\n' }, [write('a.txt', 'bad'), { text: 'done' }], { checks: 2 })
  assert.equal(requests.length, 4) // the edit, the first stop, two more tries
})

test('leaves a session without edits alone', { skip }, async () => {
  const { requests } = await run({ Makefile: 'check:\n\tfalse\n' }, [sh('echo hi'), { text: 'answer' }])
  assert.equal(requests.length, 2)
})

test('puts the reminder in the result the model reads', { skip }, async () => {
  const { last } = await run({}, [sh('echo 1'), sh('echo 2'), { text: 'answer' }], { stall: 2 })
  assert.match(last, /\[guard\] 2 commands/)
})

test('commands never wait for an editor, a pager or a password', { skip }, async () => {
  const { last } = await run({}, [sh('echo "$GIT_EDITOR/$GIT_PAGER/$GIT_TERMINAL_PROMPT"'), { text: 'answer' }])
  assert.match(last, /true\/cat\/0/)
})

test('an interactive rebase fails loudly instead of doing nothing', { skip }, async () => {
  const { last } = await run({}, [sh('git -c user.name=a -c user.email=a@b commit -q --allow-empty -m a; git rebase -i --root'), { text: 'answer' }])
  assert.match(last, /no editor here/)
})

test('a check that never ends is tried once, not at every stop', { skip }, async () => {
  const { requests, work } = await run({ Makefile: 'check:\n\techo x >> ../ran; sleep 60\n' },
    [write('a.txt', '1'), { text: 'done' }], { seconds: 0.5 })
  assert.equal(requests.length, 3) // the edit, the first stop, and the answer to the note about it
  assert.match(JSON.stringify(requests.at(-1).messages), /did not finish/)
  assert.equal(fs.readFileSync(path.join(work, '../ran'), 'utf8'), 'x\n')
})
