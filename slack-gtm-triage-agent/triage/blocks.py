"""Slack Block Kit messages for the approval card."""
from __future__ import annotations

ACTION_LABELS = {
    "answer_from_runbook": "Post this reply in the thread",
    "route_to_team": "Route to {team} with full context",
    "create_case": "Create a Salesforce Case",
    "needs_human": "No automatic step: a person should take this",
}
URGENCY_ICON = {"low": "⚪", "normal": "🔵", "high": "🟠", "blocking": "🔴"}


def _cut(text: str, n: int = 2800) -> str:
    return text if len(text) <= n else text[: n - 1] + "…"


def describe_action(triage) -> str:
    return ACTION_LABELS[triage.proposed_action].format(team=triage.route_team.replace("_", " "))


def approval_card(request_id: int, triage, sf_records: list[dict]) -> list[dict]:
    fields = [
        f"*Category:* {triage.category.replace('_', ' ')}",
        f"*System:* {triage.system}",
        f"*Urgency:* {URGENCY_ICON[triage.urgency]} {triage.urgency}",
        f"*Confidence:* {triage.confidence:.0%}",
    ]
    blocks: list[dict] = [
        {"type": "section", "text": {"type": "mrkdwn", "text": _cut(f"*Request #{request_id}:* {triage.summary}")}},
        {"type": "section", "fields": [{"type": "mrkdwn", "text": f} for f in fields]},
        {"type": "section", "text": {"type": "mrkdwn",
                                     "text": _cut(f"*Likely root cause:* {triage.likely_root_cause}")}},
    ]
    if sf_records:
        lines = []
        for r in sf_records[:5]:
            shown = ", ".join(f"{k}: {v}" for k, v in r.items() if k not in ("object",) and v is not None)
            lines.append(f"• {r.get('object', 'Record')} — {shown}")
        blocks.append({"type": "context", "elements": [{"type": "mrkdwn", "text": _cut("\n".join(lines), 2000)}]})
    blocks.append({"type": "section", "text": {"type": "mrkdwn",
                                               "text": f"*Proposed step:* {describe_action(triage)}"}})
    if triage.reply_draft:
        blocks.append({"type": "section", "text": {"type": "mrkdwn",
                                                   "text": _cut("*Draft reply:*\n>" + triage.reply_draft.replace("\n", "\n>"))}})
    if triage.questions:
        blocks.append({"type": "section", "text": {"type": "mrkdwn",
                                                   "text": _cut("*Questions to ask:*\n" + "\n".join(f"• {q}" for q in triage.questions))}})
    if triage.proposed_action != "needs_human":
        blocks.append({"type": "actions", "elements": [
            {"type": "button", "action_id": "triage_approve", "style": "primary", "value": str(request_id),
             "text": {"type": "plain_text", "text": "Approve"}},
            {"type": "button", "action_id": "triage_reject", "style": "danger", "value": str(request_id),
             "text": {"type": "plain_text", "text": "Reject"}},
        ]})
    else:
        blocks.append({"type": "actions", "elements": [
            {"type": "button", "action_id": "triage_take", "value": str(request_id),
             "text": {"type": "plain_text", "text": "I'll take it"}},
        ]})
    blocks.append({"type": "context", "elements": [{"type": "mrkdwn",
                   "text": "Proposed by Claude. Nothing happens until a GTM Systems approver clicks Approve."}]})
    return blocks


def decision_card(request_id: int, triage, outcome: str) -> list[dict]:
    return [
        {"type": "section", "text": {"type": "mrkdwn", "text": _cut(f"*Request #{request_id}:* {triage.summary}")}},
        {"type": "context", "elements": [{"type": "mrkdwn", "text": _cut(outcome, 2000)}]},
    ]
