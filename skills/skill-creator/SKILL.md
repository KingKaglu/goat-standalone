---
name: skill-creator
description: Write or improve one of Aeon's own skills (a reusable procedure in workspace/.claude/skills/<name>/SKILL.md). Use when the user says "learn this as a skill", "remember how to do this", or when you repeated the same multi-step procedure and it worked.
---
# Skill creator

A skill is a folder `workspace/.claude/skills/<kebab-name>/` with a `SKILL.md`:

```
---
name: <kebab-name>
description: <what it does>. Use when the user says "<typical words>", "<other words>".
---
# <Title>
<numbered procedure: exact commands, where files go, how to check the result>
```

Rules:
- The description decides when the skill is used: name the triggers in the user's words.
- Write the procedure that actually worked, with exact commands and paths relative to
  the workspace; no secrets, no personal data.
- Extend an existing skill instead of making a near-duplicate; delete skills that no
  longer work.
- New skills load on Aeon's next start: say so in the one-line confirmation.
