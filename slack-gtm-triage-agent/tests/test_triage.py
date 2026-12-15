from conftest import triage_input

from triage.claude_triage import validate
from triage.salesforce_ctx import find_record_ids, guard_soql

import pytest

RUNBOOKS = {"validation-rule-blocks-close.md", "access-request.md"}
ROUTES = {"deal_desk": "C1"}


def test_valid_proposal_is_kept():
    t = validate(triage_input(), RUNBOOKS, ROUTES, 0.6)
    assert t.proposed_action == "answer_from_runbook"
    assert t.runbook == "validation-rule-blocks-close.md"


def test_low_confidence_goes_to_a_person():
    assert validate(triage_input(confidence=0.3), RUNBOOKS, ROUTES, 0.6).proposed_action == "needs_human"


def test_made_up_runbook_goes_to_a_person():
    t = validate(triage_input(runbook="invented.md"), RUNBOOKS, ROUTES, 0.6)
    assert t.runbook == "none" and t.proposed_action == "needs_human"


def test_route_to_unconfigured_team_goes_to_a_person():
    t = validate(triage_input(proposed_action="route_to_team", route_team="order_management"), RUNBOOKS, ROUTES, 0.6)
    assert t.proposed_action == "needs_human"


def test_unknown_values_fall_back_safely():
    t = validate({"category": "drop table", "urgency": "panic", "proposed_action": "delete_everything",
                  "confidence": "high"}, RUNBOOKS, ROUTES, 0.6)
    assert (t.category, t.urgency, t.proposed_action, t.confidence) == ("other", "normal", "needs_human", 0.0)


def test_record_ids_found_in_text():
    text = "Opp 006Ak00000AbCdEIAZ and quote 0Q0Ak0000012345 are stuck; 0010000000000000000 is noise"
    assert find_record_ids(text) == ["006Ak00000AbCdEIAZ", "0Q0Ak0000012345"]


def test_soql_guard():
    assert guard_soql("SELECT Id FROM Account") == "SELECT Id FROM Account LIMIT 200"
    assert guard_soql("select Id from Case limit 5000").endswith("LIMIT 200")
    with pytest.raises(ValueError):
        guard_soql("DELETE FROM Account")
    with pytest.raises(ValueError):
        guard_soql("SELECT Id FROM Account; SELECT Id FROM Contact")
