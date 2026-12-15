from conftest import triage_input


def _request(service, slack, text="<@UBOT> can't close 006Ak00000AbCdEIAZ, it errors"):
    return service.handle_request(slack, "CSALES", "1700000000.000100", "UREP", text)


def test_request_posts_card_and_waits_for_approval(make_service):
    service, slack, _ = make_service()
    rid = _request(service, slack)
    assert service.store.get(rid)["status"] == "awaiting_approval"
    card = slack.posts[-1]
    assert card["thread_ts"] == "1700000000.000100"
    action_ids = [e["action_id"] for b in card["blocks"] if b["type"] == "actions" for e in b["elements"]]
    assert action_ids == ["triage_approve", "triage_reject"]
    assert len(slack.posts) == 1  # nothing posted to the requester before approval


def test_salesforce_context_reaches_claude(make_service):
    service, slack, sf = make_service(with_sf=True)
    _request(service, slack)
    assert "FROM Opportunity WHERE Id = '006Ak00000AbCdEIAZ'" in sf.queries[0]
    prompt = service.claude.calls[0]["messages"][0]["content"]
    assert "Negotiation" in prompt and "<request>" in prompt and "<@UBOT>" not in prompt


def test_non_approver_cannot_act(make_service):
    service, slack, _ = make_service()
    rid = _request(service, slack)
    out = service.handle_decision(slack, rid, "UREP", "approve", "CSALES", "1.0")
    assert out.startswith("Only")
    assert service.store.get(rid)["status"] == "awaiting_approval" and len(slack.posts) == 1


def test_approve_posts_reply_once_even_if_clicked_twice(make_service):
    service, slack, _ = make_service()
    rid = _request(service, slack)
    first = service.handle_decision(slack, rid, "UAPPROVER", "approve", "CSALES", "1.0")
    second = service.handle_decision(slack, rid, "UAPPROVER", "approve", "CSALES", "1.0")
    assert first.startswith("✅") and "already handled" in second
    replies = [p for p in slack.posts if p.get("text", "").startswith("Mark the approved quote")]
    assert len(replies) == 1
    assert service.store.get(rid)["status"] == "resolved"


def test_route_to_team_carries_context(make_service):
    service, slack, _ = make_service(triage_input(proposed_action="route_to_team", route_team="order_management",
                                                  runbook="none", category="order_issue"))
    rid = _request(service, slack)
    service.handle_decision(slack, rid, "UAPPROVER", "approve", "CSALES", "1.0")
    routed = next(p for p in slack.posts if p["channel"] == "CORDERS")
    assert "Likely root cause" in routed["text"] and "archives/CSALES" in routed["text"]
    assert service.store.get(rid)["status"] == "routed"


def test_create_case_needs_salesforce(make_service):
    service, slack, sf = make_service(triage_input(proposed_action="create_case", runbook="none"), with_sf=True)
    rid = _request(service, slack)
    out = service.handle_decision(slack, rid, "UAPPROVER", "approve", "CSALES", "1.0")
    assert "500Ak00000XyZ12IAB" in out and sf.cases[0]["Origin"] == "Slack"


def test_reject_does_nothing_in_the_thread(make_service):
    service, slack, _ = make_service()
    rid = _request(service, slack)
    service.handle_decision(slack, rid, "UAPPROVER", "reject", "CSALES", "1.0")
    assert len(slack.posts) == 1 and service.store.get(rid)["status"] == "rejected"


def test_claude_failure_is_logged_not_lost(make_service):
    service, slack, _ = make_service(RuntimeError("API down"))
    rid = _request(service, slack)
    assert service.store.get(rid)["status"] == "failed"
    assert "a person will pick this up" in slack.posts[-1]["text"]
