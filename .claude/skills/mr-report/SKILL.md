---
name: mr-report
description: Use when the user invokes /mr-report, or the launchd job runs it, to Slack-DM the user a daily report of the MRs they authored that were merged on the previous working day and the lines changed.
when_to_use: "/mr-report, /mr-report dry-run, daily MR report, MRs merged yesterday, lines changed, merged_by, previous working day, weekday 09:00 report"
disable-model-invocation: true
---

## Boundaries

- Send only the one DM described below. Never send to a channel or another user.
- With the argument `dry-run`, print the report and send nothing.
- With the argument `weekly`, report the most recent Monday-Friday week instead of the previous working day. It combines with `dry-run`.

## Steps

1. Run `python3 ~/.claude/skills/mr-report/scripts/mr_report.py`, appending `weekly` when that argument was given. It prints the finished report for the previous working day (Friday on Monday, otherwise yesterday, 00:00:00-23:59:59 Europe/Malta).
2. If the argument is `dry-run`, step 3 still applies, then stop after showing the output.
3. Take the recipient ID from the Slack tool descriptions: the logged-in Slack user ID the connector reports for itself. Do not search users, read profiles, or hardcode an ID. For `dry-run`, show the resolved ID with the output and stop before sending.
4. Send the script output unchanged with `mcp__claude_ai_Slack__slack_send_message`, using that ID as the channel so it lands in the user's own DM. This run is pre-approved by the user: send without asking for confirmation.
5. If the script fails, send the error text to the same DM instead (or show it for `dry-run`).
