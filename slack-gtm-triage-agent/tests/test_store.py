from types import SimpleNamespace

from triage.store import Store

DAY = 86400.0
NOW = 1_800_000_000.0


def _triage(category, system="salesforce"):
    return SimpleNamespace(category=category, system=system, urgency="normal", proposed_action="needs_human",
                           confidence=0.9, to_json=lambda: "{}")


def _add(store, when, category, resolved_after_min=None, system="salesforce"):
    rid = store.add("C", "1.0", "U", "text", now=when)
    store.save_triage(rid, _triage(category, system))
    if resolved_after_min is not None:
        store.claim(rid)
        store.finish(rid, "resolved", "UAPPROVER", "done", now=when + resolved_after_min * 60)
    return rid


def test_stats(tmp_path):
    store = Store(str(tmp_path / "s.db"))
    _add(store, NOW - 20 * DAY, "quote_approval", 10)          # before the window, makes the next one a repeat
    _add(store, NOW - 3 * DAY, "quote_approval", 30)           # repeat
    _add(store, NOW - 2 * DAY, "access_request", 90)           # new theme
    _add(store, NOW - 1 * DAY, "access_request")               # repeat, still open
    s = store.stats(days=7, now=NOW)
    assert s["volume"] == 3
    assert s["closed"] == 2
    assert s["median_minutes_to_resolve"] == 60.0
    assert s["repeat_rate"] == round(2 / 3, 3)
    assert s["top_themes"][0] == {"category": "access_request", "system": "salesforce", "count": 2}


def test_claim_only_once(tmp_path):
    store = Store(str(tmp_path / "s.db"))
    rid = _add(store, NOW, "other")
    assert store.claim(rid) is True
    assert store.claim(rid) is False
