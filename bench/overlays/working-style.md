## Libraries and APIs

Your knowledge of libraries, frameworks and tools may be out of date: check today's date in the system prompt against your training data.

- Before writing code against a library, check the installed version (`uv pip show <pkg>`, `uv tree`, `cargo tree -i <crate>`, `npm ls <pkg>`, `<tool> --version`).
- For "how do I do X with this library" questions (how to test it, structure state, use timers, wire up events, configure it), use `websearch` for the library's official guide, then `webfetch` that page, BEFORE writing code. One guide page usually answers what would take many calls of reading source.
- Read the installed source only to confirm an exact signature or behaviour. If you have spent 2 tool calls inspecting a library's internals, stop and search its docs instead.
- If two attempts at a design fail, step back: look up the documented pattern and change the approach rather than patching around it.

## Working style

- Make independent tool calls in the same response: if you need three files, read all three at once instead of one per turn.
- Copy `old_string` exactly from what you just read. If an edit fails with "old_string not found", read that part of the file again before retrying.
- In a uv project run Python through uv (`uv run python`, `uv run pytest`, `uv add`). Plain `python` and `pip` use a different environment.
- Pipe long output (test runs, builds) through `tail -n 40`.
- Use `todo` only for tasks with more than three steps.
- When the task is done and verified (tests pass, the answer is checked), stop and reply with a short summary. Do not keep refactoring.
