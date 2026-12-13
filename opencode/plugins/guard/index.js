// Keeps the model on course, in code instead of in the prompt (why: docs/agent-research.md):
// - after `stall` commands without an edit, or three times the same output, the tool result ends with a reminder
// - when it stops after changing files, the project's check runs; a failure goes back to it, `checks` times at most
// - with `review`, after that many edits, it is asked once to compare its work with the request
// - git never opens an editor, a pager or a password prompt: `git rebase --continue` would hang until the timeout
// Options and defaults: {"stall": 8, "checks": 3, "review": 0, "seconds": 120}. 0 turns a part off.
import { Progress, findCheck, plain, runCheck } from './guard.js'

export default {
  id: 'guard',
  async setup(ctx) {
    const { stall = 8, checks = 3, review = 0, seconds = 120 } = ctx.options ?? {}
    const sessions = new Map()
    const follow = (id) => {
      if (!sessions.has(id)) sessions.set(id, new Progress({ stall, root: ctx.location.directory }))
      return sessions.get(id)
    }

    await ctx.tool.hook('execute.after', (event) => {
      const { output, content = [] } = event.result ?? {}
      const reminder = follow(event.sessionID).after({
        tool: event.tool, input: event.input, ok: event.status === 'completed', output: output?.output, exit: output?.exitCode,
      })
      if (reminder) event.result = { ...event.result, content: [...content, { type: 'text', text: reminder }] }
    })

    await ctx.shell.hook('create.before', (event) => {
      Object.assign(event.env, { GIT_EDITOR: 'true', GIT_PAGER: 'cat', PAGER: 'cat', GIT_TERMINAL_PROMPT: '0' })
    })

    // Runs when the model has nothing left to do. Without a new message from here, the session ends its turn.
    await ctx.session.hook('experimental.idle', async ({ sessionID, background }) => {
      const progress = sessions.get(sessionID)
      if (!progress?.edited || background.length) return
      const say = (text) => ctx.session.synthetic({ sessionID, text: `[guard] ${text}` })
      const check = checks > 0 && findCheck(ctx.location.directory)
      if (check && !progress.verified(check)) {
        const result = await runCheck(check, ctx.location.directory, seconds)
        if (result.state === 'failed' && progress.checks < checks) {
          progress.checks++
          return say(`\`${check}\` fails after your changes:\n\n${result.output}\n\nFix the cause and run it again. If it already failed before your changes and is not part of the request, leave it and say so.`)
        }
        if (result.state === 'passed') progress.passed.add(plain(check))
      }
      if (review && !progress.reviewed && progress.edits >= review) {
        progress.reviewed = true
        return say('Before you finish, once: read the request and the rules it points to (README) again. For every point, name the test that proves it; where there is none, write it and run it. Fix what fails. Then give your summary.')
      }
      sessions.delete(sessionID) // the turn is over, the next one starts from zero
    })
  },
}
