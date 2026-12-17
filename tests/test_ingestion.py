"""Tests for Instagram and Website lead ingestion endpoints."""


def test_instagram_lead_ingestion(client):
    payload = {
        "event_id": "ig_001",
        "username": "rahul123",
        "message": "I need a business website. My budget is Rs 50000 and I need it within 7 days.",
        "timestamp": "2026-12-16T10:00:00Z",
    }
    resp = client.post("/api/leads/instagram", json=payload)
    assert resp.status_code == 201
    data = resp.json()
    assert data["source"] == "instagram"
    assert data["source_event_id"] == "ig_001"
    assert data["classification"] == "Hot"
    assert data["total_score"] >= 75
    assert data["status"] == "completed"


def test_website_lead_ingestion(client):
    payload = {
        "event_id": "web_001",
        "name": "Rahul Sharma",
        "email": "rahul@example.com",
        "phone": "9876543210",
        "requirement": "Business website",
        "budget": 50000,
        "timeline": "7 days",
    }
    resp = client.post("/api/leads/website", json=payload)
    assert resp.status_code == 201
    data = resp.json()
    assert data["source"] == "website"
    assert data["classification"] == "Hot"
    assert len(data["actions_created"]) == 4
    assert any(a["action_type"] == "meeting_booking_invite_simulated" for a in data["actions_created"])


def test_malformed_payload_returns_422(client):
    resp = client.post("/api/leads/instagram", json={"event_id": "ig_bad"})
    assert resp.status_code == 422
    assert resp.json()["detail"] == "Validation error"
