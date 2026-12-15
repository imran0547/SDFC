# Slack GTM Triage Agent

A Slack bot for a GTM Systems team: sellers, deal desk and order management @-mention it with a
problem, **Claude triages it**, and **a person approves** the step before anything happens.
Every request is logged, so the team can see which problems keep coming back and automate them away.

```
Seller in Slack: "@gtm-triage can't move 006Ak00000AbCdE to Closed Won, it errors"
        │
        ▼
1. Log the request (SQLite)
2. Pull the Salesforce records mentioned in it (read-only SOQL)
3. Claude triages: category, system, urgency, likely root cause, proposed step,
   draft reply, confidence (structured output via a forced tool call)
4. Code re-checks the proposal: unknown values, invented runbooks, unconfigured
   routes or low confidence → "a person should take this"
5. Approval card in the thread:  [Approve]  [Reject]
        │  only APPROVER_USER_IDS can click; a double click acts once
        ▼
6. Approved step runs: post the runbook reply │ route to the owning team with full
   context and a link │ create a Salesforce Case
7. /gtm-stats → volume, median time to resolve, repeat rate, top themes
```

## Why it's built this way

| Decision | Reason |
| --- | --- |
| Claude proposes, a person approves | Replies, routing and Case creation reach other people or write to the CRM; that's the step that needs a person. |
| Forced tool call + re-validation in code | The model's answer is always structured, and nothing it says can trigger an action outside the four allowed ones. |
| Answers only from runbooks | If no runbook covers the request, the bot doesn't improvise; it hands off to a person with the questions to ask. |
| Request text and CRM data treated as data | The system prompt tells Claude to ignore instructions inside them (prompt-injection guard). |
| Read-only, row-capped SOQL | Context lookups can't change data or pull large exports. |
| Every request logged | "Requests as data": tag, size, rank the top themes, and show volume, time to resolve and repeat rate going down. |

## Measuring the work

`/gtm-stats 30` in Slack, or ask Claude Code through the MCP server, returns:

- **Volume** and **closed** count
- **Median time to resolve** (request → approved step done)
- **Repeat rate**: share of requests whose category and system already appeared in the previous 30 days, meaning the same problem showing up in a new place
- **Top themes**: the ranked list of what to automate next

## MCP server

`mcp_server.py` exposes the request log, runbooks and read-only Salesforce to Claude Code or Claude Desktop,
so you can ask *"what are the top three repeat problems this month, and which runbook is missing?"*

Tools: `request_stats`, `top_themes`, `list_runbooks`, `get_runbook`, `salesforce_query` (SELECT only, 200-row cap).

```bash
claude mcp add gtm-triage -- python /path/to/slack-gtm-triage-agent/mcp_server.py
```

## Setup

1. Create a Slack app from `manifest.yml` (Socket Mode, no public URL needed). Install it, then copy the bot token (`xoxb-`) and an app-level token with `connections:write` (`xapp-`).
2. `cp .env.example .env` and fill it in. Use a **sandbox** or an integration user for Salesforce.
3. Run:

```bash
pip install -r requirements.txt
set -a; source .env; set +a
python run.py
```

4. Invite `@gtm-triage` to your support channel and the routing channels, then mention it with a request.

## Tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

17 tests run with fake Slack, Claude and Salesforce clients and need no credentials. They cover the approval gate (non-approvers can't act, double clicks act once), routing context, Case creation, safe fallbacks for bad model output, the SOQL guard, and the metrics.

## Layout

```
triage/claude_triage.py   prompt, tool schema, validation of Claude's proposal
triage/salesforce_ctx.py  record-Id detection, read-only SOQL, Case creation
triage/service.py         the workflow: request → triage → card → decision → step
triage/store.py           SQLite log and metrics
triage/blocks.py          Slack Block Kit cards
triage/slack_app.py       Slack Bolt wiring (Socket Mode)
mcp_server.py             MCP server for Claude Code / Claude Desktop
runbooks/                 the answers the bot is allowed to give (edit for your org)
```

## Limits

- Runbooks are generic examples; replace them with your org's real fixes.
- Repeat detection groups by category and system. It does not yet compare request text.
- Built with Claude as a pair programmer and covered by the tests above.
- Tested against fakes. A live run needs your own Slack app, Anthropic API key and Salesforce sandbox.
