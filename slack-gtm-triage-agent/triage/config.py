"""Settings read from environment variables (see .env.example)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field

TEAMS = ("deal_desk", "order_management", "sales_ops", "business_systems")


def _parse_routes(raw: str) -> dict[str, str]:
    """ROUTES="deal_desk:C0123,order_management:C0456" -> {"deal_desk": "C0123", ...}"""
    routes: dict[str, str] = {}
    for part in filter(None, (p.strip() for p in raw.split(","))):
        team, _, channel = part.partition(":")
        if team in TEAMS and channel:
            routes[team] = channel.strip()
    return routes


@dataclass(frozen=True)
class Settings:
    slack_bot_token: str = ""
    slack_app_token: str = ""
    anthropic_api_key: str = ""
    claude_model: str = "claude-sonnet-5-5"
    approvers: frozenset[str] = field(default_factory=frozenset)
    routes: dict[str, str] = field(default_factory=dict)
    db_path: str = "triage.db"
    min_confidence: float = 0.6
    sf_username: str = ""
    sf_password: str = ""
    sf_security_token: str = ""
    sf_domain: str = "login"

    @property
    def salesforce_enabled(self) -> bool:
        return bool(self.sf_username and self.sf_password)

    @classmethod
    def from_env(cls) -> "Settings":
        env = os.environ.get
        return cls(
            slack_bot_token=env("SLACK_BOT_TOKEN", ""),
            slack_app_token=env("SLACK_APP_TOKEN", ""),
            anthropic_api_key=env("ANTHROPIC_API_KEY", ""),
            claude_model=env("CLAUDE_MODEL", "claude-sonnet-5-5"),
            approvers=frozenset(u.strip() for u in env("APPROVER_USER_IDS", "").split(",") if u.strip()),
            routes=_parse_routes(env("ROUTES", "")),
            db_path=env("TRIAGE_DB", "triage.db"),
            min_confidence=float(env("MIN_CONFIDENCE", "0.6")),
            sf_username=env("SF_USERNAME", ""),
            sf_password=env("SF_PASSWORD", ""),
            sf_security_token=env("SF_SECURITY_TOKEN", ""),
            sf_domain=env("SF_DOMAIN", "login"),
        )
