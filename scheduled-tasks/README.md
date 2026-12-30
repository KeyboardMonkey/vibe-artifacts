# Scheduled tasks

Prompts that turn Claude into a task that runs on its own, in the cloud, at a set time.

| Task | What it does | Runs |
| --- | --- | --- |
| [Daily security brief](./daily-security-brief) | Matches new vulnerabilities and breaches to your own asset list, then emails a brief with an HTML report | Every day, in the cloud |

## How these work

1. Open the task's `PROMPT.md` and copy the whole file into a new Claude chat.
2. Claude asks for what it needs, such as your list, the recipient and the time.
3. Claude sends a test, then creates the scheduled task in your own account.

## Rules for this folder

- **No private data.** Asset lists, email addresses and notes are asked for during setup and stay in your own private task.
- **Cloud only.** A task must not need a computer that is switched on.
- **Fixed versions.** If a task downloads a script from here, the prompt names the exact version and its checksum.
