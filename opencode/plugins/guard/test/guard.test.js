import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { Progress, findCheck, runCheck } from '../guard.js'

const folder = (files) => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'guard-'))
  for (const [name, text] of Object.entries(files)) {
    fs.mkdirSync(path.dirname(path.join(dir, name)), { recursive: true })
    fs.writeFileSync(path.join(dir, name), text)
  }
  return dir
}
const shell = (p, command, output, exit = 0) => p.after({ tool: 'shell', input: { command }, output, exit, ok: true })
const edit = (p, file = 'a.py') => p.after({ tool: 'edit', input: { path: file }, ok: true })

test('reminds after 8 commands without an edit, then every 8', () => {
  const p = new Progress({ stall: 8 })
  const said = Array.from({ length: 16 }, (_, i) => Boolean(shell(p, `c${i}`, `out ${i}`)))
  assert.deepEqual(said.flatMap((s, i) => (s ? [i + 1] : [])), [8, 16])
})

test('an edit starts the count again, a failed edit does not', () => {
  const p = new Progress({ stall: 3 })
  shell(p, 'a', '1'); shell(p, 'b', '2'); edit(p)
  assert.equal(shell(p, 'c', '3'), undefined)
  assert.equal(shell(p, 'd', '4'), undefined)
  p.after({ tool: 'edit', input: { path: 'a.py' }, ok: false })
  assert.match(shell(p, 'e', '5'), /edit/)
})

test('a script written outside the project is not an edit of the project', () => {
  const p = new Progress({ stall: 2, root: '/work' })
  shell(p, 'a', '1')
  edit(p, '/tmp/try.py')
  assert.match(shell(p, 'b', '2'), /edit/)
  assert.equal(p.edited, false)
  edit(p, '/work/src/a.py')
  assert.equal(p.edited, true)
})

test('a name that starts with two dots is still inside the project', () => {
  const p = new Progress({ root: '/work' })
  edit(p, '..cache/a.py')
  assert.equal(p.edited, true)
})

test('git commands and reading files are not counted', () => {
  const p = new Progress({ stall: 2 })
  for (let i = 0; i < 6; i++) {
    assert.equal(shell(p, 'git status', `s${i}`), undefined)
    assert.equal(p.after({ tool: 'read', input: { path: 'x' }, ok: true }), undefined)
  }
})

test('says so when a command gives the same output for the third time', () => {
  const p = new Progress({ stall: 99 })
  assert.equal(shell(p, 'python a', 'x = 4 in 0.012s'), undefined)
  assert.equal(shell(p, 'python b', 'x = 4 in 0.015s'), undefined)
  assert.match(shell(p, 'python c', 'x = 4 in 0.011s'), /same output/i)
  edit(p)
  assert.equal(shell(p, 'python a', 'x = 4 in 0.012s'), undefined)
})

test('after an edit it asks to finish or fix, not for another edit', () => {
  const p = new Progress({ stall: 3 })
  for (const c of 'ab') shell(p, c, c)
  assert.match(shell(p, 'c', 'c'), /smallest edit/)
  edit(p)
  for (const c of 'ab') shell(p, c, c)
  const said = shell(p, 'c', 'c')
  assert.match(said, /finish now/)
  assert.doesNotMatch(said, /smallest edit/)
})

test('empty output is not a repeat', () => {
  const p = new Progress({ stall: 99 })
  for (let i = 0; i < 5; i++) assert.equal(shell(p, 'true', ''), undefined)
})

test('stall 0 turns reminders off', () => {
  const p = new Progress({ stall: 0 })
  for (let i = 0; i < 20; i++) assert.equal(shell(p, 'x', 'same'), undefined)
})

test('knows whether the check already passed after the last edit', () => {
  const p = new Progress({})
  edit(p); shell(p, 'cd . && npm test 2>&1', 'ok', 0)
  assert.equal(p.verified('npm test'), true)
  edit(p)
  assert.equal(p.verified('npm test'), false)
  shell(p, 'npm test', 'bad', 1)
  assert.equal(p.verified('npm test'), false)
  shell(p, 'npm test | tail -5', 'bad', 0) // the pipe hides the exit code
  assert.equal(p.verified('npm test'), false)
})

test('a check in another folder does not count for the project', () => {
  const p = new Progress({ root: '/work' })
  edit(p); shell(p, 'cd frontend && npm test', 'ok', 0)
  assert.equal(p.verified('npm test'), false)
  shell(p, 'cd /work/ && npm test', 'ok', 0)
  assert.equal(p.verified('npm test'), true)
})

test('finds the check of a project', () => {
  const cases = [
    [{ 'AGENTS.md': '# X\n- Check: `make lint test`\n', 'package.json': '{"scripts":{"test":"x"}}' }, 'make lint test'],
    [{ 'package.json': '{"scripts":{"test":"node --test"}}' }, 'npm test'],
    [{ 'package.json': '{"scripts":{"test":"echo \\"Error: no test specified\\" && exit 1"}}' }, undefined],
    [{ 'package.json': 'broken' }, undefined],
    [{ 'Cargo.toml': '[package]' }, 'cargo test -q'],
    [{ Makefile: 'all:\n\ttrue\ncheck: all\n\ttrue\ntest:\n\ttrue\n' }, 'make check'],
    [{ Makefile: 'test:\n\ttrue\n' }, 'make test'],
    [{ 'tests/test_a.py': '', 'shop/a.py': '' }, 'python3 -m unittest'],
    [{ 'tests/test_a.py': 'import pytest\n' }, 'python3 -m pytest -q'],
    [{ 'test_a.py': '' }, 'python3 -m unittest'],
    [{ 'README.md': 'hi' }, undefined],
  ]
  for (const [files, expected] of cases) assert.equal(findCheck(folder(files)), expected, JSON.stringify(files))
})

test('runs the check and returns the end of the output when it fails', async () => {
  const dir = folder({})
  assert.deepEqual(await runCheck('true', dir, 5), { state: 'passed' })
  const bad = await runCheck('seq 1 5000; echo boom >&2; exit 3', dir, 5)
  assert.equal(bad.state, 'failed')
  assert.match(bad.output, /boom/)
  assert.ok(bad.output.length < 3500)
})

test('checks see CI=1, so test runners do not watch for changes', async () => {
  assert.equal((await runCheck('test "$CI" = 1 && test "$GIT_EDITOR" = true', folder({}), 5)).state, 'passed')
})

test('a check that takes too long is stopped with everything it started', async () => {
  const dir = folder({})
  const began = Date.now()
  assert.equal((await runCheck('sleep 33.7 & sleep 33.7', dir, 0.3)).state, 'timeout')
  assert.ok(Date.now() - began < 3000)
})

test('a missing command is not a failed check', async () => {
  assert.equal((await runCheck('no-such-command-xyz', folder({}), 5)).state, 'missing')
})
