"""Fakes for Slack, Claude and Salesforce so the tests run with no credentials."""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from triage.config import Settings  # noqa: E402
from triage.salesforce_ctx import SalesforceContext  # noqa: E402
from triage.service import TriageService, load_runbooks  # noqa: E402
from triage.store import Store  # noqa: E402

RUNBOOKS = Path(__file__).resolve().parent.parent / "runbooks"


class FakeSlack:
    def __init__(self):
        self.posts, self.updates = [], []

    def chat_postMessage(self, **kw):
        self.posts.append(kw)
        return {"ok": True, "ts": f"{len(self.posts)}.0"}

    def chat_update(self, **kw):
        self.updates.append(kw)
        return {"ok": True}

    def chat_getPermalink(self, channel, message_ts):
        return {"permalink": f"https://example.slack.com/archives/{channel}/p{message_ts}"}


class FakeClaude:
    """Returns a fixed tool call and records the prompt it was given."""

    def __init__(self, tool_input):
        self.tool_input, self.calls = tool_input, []
        self.messages = self

    def create(self, **kw):
        self.calls.append(kw)
        if isinstance(self.tool_input, Exception):
            raise self.tool_input
        return SimpleNamespace(content=[SimpleNamespace(type="tool_use", name="record_triage", input=self.tool_input)])


class FakeSalesforce:
    def __init__(self):
        self.queries, self.cases = [], []
        self.Case = SimpleNamespace(create=self._create_case)

    def query(self, soql):
        self.queries.append(soql)
        return {"records": [{"attributes": {"type": "Opportunity"}, "Id": "006Ak00000AbCdEIAZ",
                             "StageName": "Negotiation", "Amount": 120000,
                             "Owner": {"attributes": {}, "Name": "Dana Rep"}}]}

    def _create_case(self, fields):
        self.cases.append(fields)
        return {"id": "500Ak00000XyZ12IAB", "success": True}


def triage_input(**over):
    base = dict(category="validation_rule_block", system="salesforce", urgency="high",
                summary="Rep can't move an opportunity to Closed Won.",
                likely_root_cause="Primary quote is not synced, so the close rule fails.",
                proposed_action="answer_from_runbook", route_team="none",
                runbook="validation-rule-blocks-close.md",
                reply_draft="Mark the approved quote as Primary, then try Closed Won again.",
                questions=[], confidence=0.9)
    base.update(over)
    return base


@pytest.fixture
def make_service(tmp_path):
    def _make(tool_input=None, with_sf=False):
        settings = Settings(approvers=frozenset({"UAPPROVER"}),
                            routes={"deal_desk": "CDEALDESK", "order_management": "CORDERS"})
        sf = FakeSalesforce() if with_sf else None
        service = TriageService(settings, Store(str(tmp_path / "t.db")),
                                FakeClaude(tool_input if tool_input is not None else triage_input()),
                                SalesforceContext(sf), load_runbooks(RUNBOOKS))
        return service, FakeSlack(), sf
    return _make
