---
name: brainstorming
description: Use before building a feature when the request leaves real choices open. Settles what to build, with the user, before any code.
---

# Brainstorming

Find out what the user wants before building it. Don't write code in this skill.

1. Read the parts of the project the request touches. Never ask what the code already answers.
2. If nothing important is open, say in 3-5 lines what you will build and which defaults you chose, then go on to the work. Small, clear requests don't need a conversation.
3. Otherwise ask the one question whose answer changes the result most, with 2-3 concrete options and the one you recommend. Use the question tool. One question at a time, three at most.
4. Offer 2 approaches when they really differ: one line each on how it works, what it costs, and your pick. Leave out what wasn't asked for.
5. Write the agreed design in at most 15 lines: behaviour, the rule for every edge case you know, files touched, what stays unchanged. Ask for a yes.

After the yes: load `writing-plans` if it takes more than about three edits, otherwise `test-driven-development`.
