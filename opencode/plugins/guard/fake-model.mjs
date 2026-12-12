// Fake model server: fake-model.mjs STEPS.json LOG. Answers request n with step n: {tool, input} or {text}; after
// the last step it says "done". Writes its port to stdout and every request to LOG.
import http from 'node:http'
import fs from 'node:fs'

const steps = JSON.parse(fs.readFileSync(process.argv[2]))
let n = 0
const server = http.createServer(async (request, response) => {
  let body = ''
  for await (const data of request) body += data
  if (!request.url.includes('completions')) return response.end('{"data": []}')
  const { tools, messages } = JSON.parse(body)
  const title = !tools?.length // opencode also asks for a session title
  const step = title ? { text: 'Title' } : (steps[n++] ?? { text: 'done' })
  fs.appendFileSync(process.argv[3], JSON.stringify({ title, messages }) + '\n')
  const send = (data) => response.write(`data: ${JSON.stringify({ id: 'x', object: 'chat.completion.chunk', created: 1, model: 'm', ...data })}\n\n`)
  const delta = step.tool
    ? { tool_calls: [{ index: 0, id: `call${n}`, type: 'function', function: { name: step.tool, arguments: JSON.stringify(step.input) } }] }
    : { content: step.text }
  response.writeHead(200, { 'content-type': 'text/event-stream' })
  send({ choices: [{ index: 0, delta: { role: 'assistant', ...delta }, finish_reason: null }] })
  send({ choices: [{ index: 0, delta: {}, finish_reason: step.tool ? 'tool_calls' : 'stop' }] })
  send({ choices: [], usage: { prompt_tokens: 10, completion_tokens: 5, total_tokens: 15 } })
  response.end('data: [DONE]\n\n')
})
server.listen(0, '127.0.0.1', () => console.log(server.address().port))
