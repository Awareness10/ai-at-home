## Libraries and APIs

Your knowledge of libraries, frameworks and tools may be out of date: check today's date in the system prompt against your training data.

- Before writing code against a library, check the installed version (`uv pip show <pkg>`, `uv tree`, `cargo tree -i <crate>`, `npm ls <pkg>`, `<tool> --version`).
- For "how do I do X with this library" questions (how to test it, structure state, use timers, wire up events, configure it), use `websearch` for the library's official guide, then `webfetch` that page, BEFORE writing code. One guide page usually answers what would take many calls of reading source.
- Read the installed source only to confirm an exact signature or behaviour. If you have spent 2 tool calls inspecting a library's internals, stop and search its docs instead.
- If two attempts at a design fail, step back: look up the documented pattern and change the approach rather than patching around it.
