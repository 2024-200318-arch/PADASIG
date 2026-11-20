# PADASIG Development Workflow

Project identifier: `padasig-portal`

The current repository is the source of truth. Mnemosyne is supporting context,
not authority over the code, tests, or the user's latest instructions.

## Before each development task

1. Recall relevant Mnemosyne memories using `padasig-portal` and terms from
   the task.
2. Inspect the current source code, repository status, and applicable tests
   before deciding what to change.
3. If a memory conflicts with the current code or user instructions, follow
   the current source and instructions. Correct or invalidate stale memories
   when appropriate.

## After meaningful changes

1. Verify the change with focused tests or checks.
2. Recall related `padasig-portal` memories before writing a new one. Update
   an existing memory when it covers the same decision or feature; avoid
   duplicate entries.
3. Save concise, durable facts: architectural decisions, implemented features,
   affected file paths, verification results, and remaining tasks. Clearly
   distinguish completed work from planned work.
4. Use the identifier `padasig-portal` in every PADASIG memory.

Never store passwords, tokens, `.env` contents, real Senior IDs, private
contact details, beneficiary data, or other sensitive personal information
in Mnemosyne. Do not use memories as a substitute for reading the code.
If Mnemosyne is unavailable, continue from the repository and note that
memory retrieval or saving could not be completed.
