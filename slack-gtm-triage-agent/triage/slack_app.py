"""Slack wiring (Bolt, Socket Mode). All logic lives in TriageService."""
from __future__ import annotations

import logging
from pathlib import Path

from .config import Settings
from .salesforce_ctx import SalesforceContext
from .service import TriageService, load_runbooks
from .store import Store

RUNBOOK_DIR = Path(__file__).resolve().parent.parent / "runbooks"


def build_app(settings: Settings, service: TriageService):
    from slack_bolt import App

    app = App(token=settings.slack_bot_token)

    @app.event("app_mention")
    def on_mention(event, client):
        thread_ts = event.get("thread_ts") or event["ts"]
        service.handle_request(client, event["channel"], thread_ts, event.get("user", ""), event.get("text", ""))

    def _decide(decision):
        def handler(ack, body, client):
            ack()
            outcome = service.handle_decision(
                client, int(body["actions"][0]["value"]), body["user"]["id"], decision,
                body["channel"]["id"], body["message"]["ts"])
            if outcome.startswith(("Only", "Request #")):
                client.chat_postEphemeral(channel=body["channel"]["id"], user=body["user"]["id"], text=outcome)
        return handler

    app.action("triage_approve")(_decide("approve"))
    app.action("triage_reject")(_decide("reject"))
    app.action("triage_take")(_decide("take"))

    @app.command("/gtm-stats")
    def on_stats(ack, respond, command):
        ack()
        text = (command.get("text") or "").strip()
        days = int(text) if text.isdigit() and 0 < int(text) <= 365 else 7
        respond(service.stats_text(days))

    return app


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    from anthropic import Anthropic
    from slack_bolt.adapter.socket_mode import SocketModeHandler

    settings = Settings.from_env()
    missing = [n for n in ("slack_bot_token", "slack_app_token", "anthropic_api_key") if not getattr(settings, n)]
    if missing:
        raise SystemExit(f"Missing settings: {', '.join(missing)} (see .env.example)")
    if not settings.approvers:
        raise SystemExit("Set APPROVER_USER_IDS: nobody could approve a step otherwise.")
    service = TriageService(settings, Store(settings.db_path), Anthropic(api_key=settings.anthropic_api_key),
                            SalesforceContext.connect(settings), load_runbooks(RUNBOOK_DIR))
    SocketModeHandler(build_app(settings, service), settings.slack_app_token).start()


if __name__ == "__main__":
    main()
