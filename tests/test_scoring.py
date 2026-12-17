"""Tests for deterministic scoring boundaries and rubric integrity."""

from datetime import datetime, timezone
from app.agents.scoring import compute_deterministic_score
from app.schemas import QualifiedLeadRecord


def _make_record(**overrides) -> QualifiedLeadRecord:
    base = {
        "lead_id": "lead_test",
        "source": "website",
        "source_event_id": "evt_score",
        "purchase_intent": "high",
        "requirement_fit": "strong",
        "budget": 50000.0,
        "currency": "INR",
        "timeline_days": 7,
        "timestamp": datetime.now(timezone.utc),
    }
    base.update(overrides)
    return QualifiedLeadRecord(**base)


def test_hot_boundary_100():
    res = compute_deterministic_score(_make_record())
    assert res.total_score == 100
    assert res.classification == "Hot"


def test_hot_lower_boundary_75():
    # high(30) + budget 25k(18) + timeline 15-30d(15) + moderate(13) = 76 >= 75
    res = compute_deterministic_score(
        _make_record(budget=25000.0, timeline_days=20, requirement_fit="moderate")
    )
    assert res.total_score == 76
    assert res.classification == "Hot"


def test_warm_boundaries():
    # medium(18) + missing budget(6) + missing timeline(6) + strong(20) = 50 -> Warm
    res = compute_deterministic_score(
        _make_record(purchase_intent="medium", budget=None, timeline_days=None)
    )
    assert res.total_score == 50
    assert res.classification == "Warm"


def test_cold_boundary():
    # low(6) + low budget(4) + >60d(4) + weak(4) = 18 -> Cold
    res = compute_deterministic_score(
        _make_record(purchase_intent="low", budget=2000.0, timeline_days=120, requirement_fit="weak")
    )
    assert res.total_score == 18
    assert res.classification == "Cold"
