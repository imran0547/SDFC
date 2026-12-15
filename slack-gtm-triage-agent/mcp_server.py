"""MCP server: lets Claude Code or Claude Desktop read the request log, the runbooks and
Salesforce (read-only), so you can ask "what should we automate next?" in plain language.

Run:  python mcp_server.py          (stdio transport)
"""
from __future__ import annotations

from pathlib import Path

from mcp.server.mcpserver import MCPServer

from triage.config import Settings
from triage.salesforce_ctx import SalesforceContext
from triage.service import load_runbooks
from triage.store import Store

ROOT = Path(__file__).resolve().parent
settings = Settings.from_env()
store = Store(settings.db_path)
_sf: SalesforceContext | None = None

server = MCPServer(
    name="gtm-triage",
    instructions="Read-only access to the GTM Systems request log, runbooks and Salesforce. "
                 "Use request_stats and top_themes to find the repeat problems worth automating.",
)


@server.tool(description="Volume, closed count, median minutes to resolve, repeat rate and top themes "
                         "for the last `days` days.")
def request_stats(days: int = 7) -> dict:
    return store.stats(max(1, min(days, 365)))


@server.tool(description="The most common category/system pairs over the last `days` days, ranked. "
                         "These are the candidates for an automation that removes a whole class of requests.")
def top_themes(days: int = 30) -> list[dict]:
    return store.stats(max(1, min(days, 365)))["top_themes"]


@server.tool(description="List the runbook file names the triage agent can answer from.")
def list_runbooks() -> list[str]:
    return sorted(load_runbooks(ROOT / "runbooks"))


@server.tool(description="Return the text of one runbook by file name.")
def get_runbook(name: str) -> str:
    books = load_runbooks(ROOT / "runbooks")
    return books.get(name, f"No runbook named {name!r}. Available: {', '.join(sorted(books))}")


@server.tool(description="Run one read-only SOQL SELECT query (capped at 200 rows). Requires SF_* settings.")
def salesforce_query(soql: str) -> list[dict]:
    global _sf
    if _sf is None:
        _sf = SalesforceContext.connect(settings)
    if _sf.sf is None:
        raise ValueError("Salesforce is not configured: set SF_USERNAME, SF_PASSWORD and SF_SECURITY_TOKEN.")
    return _sf.query(soql)


if __name__ == "__main__":
    server.run()
