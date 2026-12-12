---
name: test-driven-development
description: Use when writing a feature or a bug fix in code that has, or can have, tests.
---

# Test-driven development

For each behaviour:

1. **Red**: write one small test for what the user asked, in their terms and with their numbers. Run it. It must fail because the behaviour is missing, not because of a typo or a compile error.
2. **Green**: write the simplest code that passes. Run all tests.
3. **Clean up** with the tests green. Commit.

Make tests strict:

- Take limits from the request, never from what your code happens to produce. If you are about to loosen a limit to get a pass, the code is wrong.
- "Doesn't bounce" needs a number that a bouncing version fails. Ask: which wrong implementation would still pass this?
- Test a case where the new code must do nothing (the player is dry, the list is empty, the flag is off).
- Print real values once and look at them before trusting the assertion.

Don't work out expected values by simulating the code in your head. Run it.
