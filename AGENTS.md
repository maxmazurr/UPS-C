# C migration

- User explicitly requested complete autonomous C migration before learning.
  Implement and verify all remaining modules without exercise pauses. Learning
  can resume later on request; docs/learning.md is an optional exercise only.
- Explain decisions in concise Russian. Keep code simple and readable.
- Preserve behavior and verify with existing regression/integration tests;
  add focused C checks for new memory and parsing boundaries.
- Keep the existing Python client and wire protocol compatible. Use standard C
  and POSIX APIs; no external network or packet serialization libraries.
- Apply the Ponytail ladder: no speculative features, prefer standard/native
  facilities, smallest clear implementation. Preserve bounds and input validation.
- UPS is the C++/Python backup. Make new changes in UPS-C. See
  docs/c-migration.md and docs/learning.md. Record stable decisions in the Obsidian
  project note at C:/Users/mgrom/Documents/Obsidian Codex Vault/UPS-C AI Context.md.
