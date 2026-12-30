# Daily security brief

**Sample report:** [keyboardmonkey.github.io/vibe-artifacts/scheduled-tasks/daily-security-brief](https://keyboardmonkey.github.io/vibe-artifacts/scheduled-tasks/daily-security-brief/)

**Prompt:** [PROMPT.md](./PROMPT.md) ([plain text to copy](https://raw.githubusercontent.com/KeyboardMonkey/vibe-artifacts/main/scheduled-tasks/daily-security-brief/PROMPT.md))

A Claude scheduled task that reads 24 sources every morning, matches them to your own tools, and sends one email with a designed HTML report attached.

## What you get

1. **Email:** counts per priority, what stands out, and a coloured table per priority with the fix for each finding.
2. **Attached report:** a deadline board for exploited flaws, findings you can filter, tick off and copy as tickets, the critical items of the running week, charts, breaches and the state of every source. Light and dark mode.
3. **Honest gaps:** a source that failed or returned an old copy is listed, and never counted as "nothing new".

## Set it up

You need a Claude plan with scheduled tasks, and the Gmail connector.

1. Copy [PROMPT.md](https://raw.githubusercontent.com/KeyboardMonkey/vibe-artifacts/main/scheduled-tasks/daily-security-brief/PROMPT.md) into a new Claude chat.
2. Upload your asset list when Claude asks for it. [assets-example.csv](./assets-example.csv) shows the format.
3. Give the recipient and the time, check the test email, and let Claude create the task.

The asset list is **not** part of the prompt. It is stored only in your own private scheduled task.

| Column | Meaning |
| --- | --- |
| Vendor | Who makes it. Several names can be separated by `/` |
| Tool | What you call it |
| Severity | P0 (most critical) to P4 |
| Aliases | Optional extra names, separated by `;`. A name with `-` in front is ignored. `pypi:name` tracks a Python package |

## Priorities

| Priority | When |
| --- | --- |
| Act now | P0 or P1 tool, already attacked. Or a P0 tool with a critical flaw that needs no login |
| Ask the supplier | Equipment or a service someone else runs |
| This week | Attacked in a lower-rated tool, or a serious flaw in a P0 or P1 tool |
| Plan | Everything else, and vendor deadlines |

## Files

| File | Purpose |
| --- | --- |
| `PROMPT.md` | The prompt: setup and daily run |
| `collect.py` | Reads the CISA exploited list, new CVE records, industrial advisories and PyPI |
| `render.py` | Checks the findings, then builds the email and the report |
| `brief-example.json` | Every field the renderer expects |
| `index.html` | Sample report for a made-up company |

Both scripts use only the Python standard library. The prompt pins their version and checksum, so a change here does not reach a running task until its prompt is updated.

## Good to know

- The brief matches names, not versions. It tells you what to check, not whether you are affected.
- CISA deadlines bind only US federal agencies. They are used here as a sign of urgency.
- Some mail gateways block HTML attachments. The email contains all findings on its own.
- Delivery depends on the Gmail connection. Quiet days still get an email, so a missing one means something broke.

Sources were checked on 30 December 2026.
