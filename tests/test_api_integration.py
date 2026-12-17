"""End-to-end API integration tests across all endpoints."""


def test_full_api_lifecycle(client):
    assert client.get("/health").status_code == 200
    assert client.get("/ready").json()["database"] == "connected"

    # Ingest Hot Instagram lead
    res = client.post(
        "/api/leads/instagram",
        json={
            "event_id": "int_ig_1",
            "username": "int_user",
            "message": "Need a Shopify website ASAP, budget Rs 70000, 7 days. int@user.in",
        },
    )
    assert res.status_code == 201
    lead_id = res.json()["lead_id"]

    # Query leads, score, history, actions, analytics, workflows
    assert len(client.get("/api/leads").json()) == 1
    assert client.get(f"/api/leads/{lead_id}").json()["classification"] == "Hot"
    assert client.get(f"/api/leads/{lead_id}/score").json()["total_score"] >= 75
    assert len(client.get(f"/api/leads/{lead_id}/history").json()["events"]) == 1
    assert len(client.get("/api/actions").json()) >= 1
    assert client.get("/api/analytics").json()["hot_leads"] == 1
    assert len(client.get("/api/workflows").json()) == 1
