"""The triage workflow, kept separate from Slack wiring so it can be tested with fakes."""
from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

from .blocks import approval_card, decision_card
from .claude_triage import Triage, triage_request
from .salesforce_ctx import SalesforceContext
from .store import Store

log = logging.getLogger(__name__)
MENTION_RE = re.compile(r"<@[A-Z0-9]+>")


def load_runbooks(folder: str | Path) -> dict[str, str]:
    return {p.name: p.read_text(encoding="utf-8") for p in sorted(Path(folder).glob("*.md"))}


class TriageService:
    def __init__(self, settings, store: Store, claude: Any, sf: SalesforceContext, runbooks: dict[str, str]):
        self.settings = settings
        self.store = store
        self.claude = claude
        self.sf = sf
        self.runbooks = runbooks

    # ---- 1. a request arrives -------------------------------------------------
    def handle_request(self, slack: Any, channel: str, thread_ts: str, user_id: str, text: str) -> int:
        text = MENTION_RE.sub("", text).strip()
        request_id = self.store.add(channel, thread_ts, user_id, text)
        records = self.sf.lookup(text)
        try:
            triage = triage_request(self.claude, self.settings.claude_model, text, records, self.runbooks,
                                    self.settings.routes, self.settings.min_confidence)
        except Exception:
            log.exception("triage failed for request %s", request_id)
            self.store.finish(request_id, "failed", "triage-bot", "Claude triage failed")
            slack.chat_postMessage(channel=channel, thread_ts=thread_ts,
                                   text=f"Request #{request_id} logged. Triage failed, so a person will pick this up.")
            return request_id
        self.store.save_triage(request_id, triage)
        slack.chat_postMessage(channel=channel, thread_ts=thread_ts, text=f"Request #{request_id}: {triage.summary}",
                               blocks=approval_card(request_id, triage, records))
        return request_id

    # ---- 2. an approver decides -------------------------------------------------
    def handle_decision(self, slack: Any, request_id: int, approver: str, decision: str,
                        card_channel: str, card_ts: str) -> str:
        """decision is 'approve', 'reject' or 'take'. Returns the outcome text."""
        if approver not in self.settings.approvers:
            return "Only GTM Systems approvers can act on this card."
        record = self.store.get(request_id)
        if record is None or not record["triage_json"]:
            return f"Request #{request_id} not found."
        triage = Triage.from_json(record["triage_json"])
        if not self.store.claim(request_id):
            return f"Request #{request_id} was already handled."

        if decision == "reject":
            self.store.finish(request_id, "rejected", approver, "Rejected by approver")
            outcome = f"❌ Rejected by <@{approver}>. A person will handle this request."
        elif decision == "take":
            self.store.finish(request_id, "routed", approver, "Taken by approver")
            outcome = f"🙋 <@{approver}> is taking this one."
        else:
            try:
                status, outcome = self._execute(slack, record, triage, approver)
            except Exception as exc:
                log.exception("approved step failed for request %s", request_id)
                status, outcome = "failed", f"⚠️ Approved by <@{approver}>, but the step failed ({type(exc).__name__})."
            self.store.finish(request_id, status, approver, outcome)

        slack.chat_update(channel=card_channel, ts=card_ts, text=outcome,
                          blocks=decision_card(request_id, triage, outcome))
        return outcome

    def _execute(self, slack: Any, record: dict, triage: Triage, approver: str) -> tuple[str, str]:
        channel, thread_ts = record["channel"], record["thread_ts"]
        if triage.proposed_action == "answer_from_runbook":
            slack.chat_postMessage(channel=channel, thread_ts=thread_ts, text=triage.reply_draft)
            return "resolved", f"✅ Approved by <@{approver}>. Reply posted from `{triage.runbook}`."
        if triage.proposed_action == "route_to_team":
            target = self.settings.routes[triage.route_team]
            link = slack.chat_getPermalink(channel=channel, message_ts=thread_ts).get("permalink", "")
            slack.chat_postMessage(channel=target, text=(
                f"*Routed GTM request #{record['id']}* from <@{record['user_id']}>\n"
                f"*Summary:* {triage.summary}\n*Likely root cause:* {triage.likely_root_cause}\n"
                f"*Urgency:* {triage.urgency}\n*Original thread:* {link}"))
            slack.chat_postMessage(channel=channel, thread_ts=thread_ts,
                                   text=f"Routed to {triage.route_team.replace('_', ' ')} with full context.")
            return "routed", f"✅ Approved by <@{approver}>. Routed to {triage.route_team.replace('_', ' ')}."
        if triage.proposed_action == "create_case":
            case_id = self.sf.create_case(f"[Slack] {triage.summary}",
                                          f"{record['text']}\n\nLikely root cause: {triage.likely_root_cause}")
            if not case_id:
                return "failed", f"⚠️ Approved by <@{approver}>, but Salesforce is not connected, so no Case was created."
            slack.chat_postMessage(channel=channel, thread_ts=thread_ts, text=f"Logged as Salesforce Case {case_id}.")
            return "resolved", f"✅ Approved by <@{approver}>. Case {case_id} created."
        return "routed", f"🙋 <@{approver}> is handling this by hand."

    # ---- 3. how are we doing? ----------------------------------------------------
    def stats_text(self, days: int = 7) -> str:
        s = self.store.stats(days)
        ttr = f"{s['median_minutes_to_resolve']} min" if s["median_minutes_to_resolve"] is not None else "n/a"
        themes = "\n".join(f"• {t['category'].replace('_', ' ')} / {t['system']}: {t['count']}"
                           for t in s["top_themes"]) or "• none yet"
        return (f"*GTM requests, last {days} days*\nVolume: {s['volume']}  |  Closed: {s['closed']}  |  "
                f"Median time to resolve: {ttr}  |  Repeat rate: {s['repeat_rate']:.0%}\n*Top themes:*\n{themes}")
