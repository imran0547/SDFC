"""Read-only Salesforce lookups that give Claude (and the approver) context."""
from __future__ import annotations

import re
from typing import Any

# Key prefixes of the standard objects GTM requests usually mention.
OBJECTS = {
    "001": ("Account", "Id, Name, Type, Owner.Name"),
    "006": ("Opportunity", "Id, Name, StageName, Amount, CloseDate, IsClosed, Owner.Name, Account.Name"),
    "0Q0": ("Quote", "Id, Name, Status, ExpirationDate, OpportunityId"),
    "801": ("Order", "Id, OrderNumber, Status, EffectiveDate, TotalAmount, Account.Name"),
    "500": ("Case", "Id, CaseNumber, Status, Subject, Owner.Name"),
}
ID_RE = re.compile(r"\b((?:001|006|0Q0|801|500)[a-zA-Z0-9]{12}(?:[a-zA-Z0-9]{3})?)\b")
MAX_ROWS = 200


def find_record_ids(text: str) -> list[str]:
    seen: list[str] = []
    for match in ID_RE.findall(text):
        if any(c.isdigit() for c in match[3:]) and match not in seen:
            seen.append(match)
    return seen[:5]


def guard_soql(soql: str) -> str:
    """Allow one SELECT statement only, and cap the rows returned."""
    q = " ".join(soql.strip().rstrip(";").split())
    if ";" in q or not q.upper().startswith("SELECT "):
        raise ValueError("Only a single SELECT query is allowed.")
    limit = re.search(r"\bLIMIT\s+(\d+)\s*$", q, re.IGNORECASE)
    if limit is None:
        q += f" LIMIT {MAX_ROWS}"
    elif int(limit.group(1)) > MAX_ROWS:
        q = q[: limit.start()] + f"LIMIT {MAX_ROWS}"
    return q


def _clean(record: dict) -> dict:
    out = {}
    for key, value in record.items():
        if key == "attributes":
            continue
        if isinstance(value, dict):
            value = {k: v for k, v in value.items() if k != "attributes"}
        out[key] = value
    return out


class SalesforceContext:
    def __init__(self, sf: Any | None):
        self.sf = sf

    @classmethod
    def connect(cls, settings) -> "SalesforceContext":
        if not settings.salesforce_enabled:
            return cls(None)
        from simple_salesforce import Salesforce
        return cls(Salesforce(username=settings.sf_username, password=settings.sf_password,
                              security_token=settings.sf_security_token, domain=settings.sf_domain))

    def query(self, soql: str) -> list[dict]:
        if self.sf is None:
            return []
        return [_clean(r) for r in self.sf.query(guard_soql(soql)).get("records", [])]

    def lookup(self, text: str) -> list[dict]:
        """Fetch the records whose Ids appear in the request text."""
        records: list[dict] = []
        for record_id in find_record_ids(text):
            obj, fields = OBJECTS[record_id[:3]]
            try:
                rows = self.query(f"SELECT {fields} FROM {obj} WHERE Id = '{record_id}'")
            except Exception as exc:  # a lookup failure should not block triage
                rows = [{"Id": record_id, "lookup_error": type(exc).__name__}]
            records.extend({"object": obj, **row} for row in rows)
        return records

    def create_case(self, subject: str, description: str) -> str | None:
        if self.sf is None:
            return None
        result = self.sf.Case.create({"Subject": subject[:255], "Description": description[:32000],
                                      "Origin": "Slack"})
        return result.get("id")
