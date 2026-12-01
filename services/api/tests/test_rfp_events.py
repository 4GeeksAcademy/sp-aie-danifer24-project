import json
import re

from services.api.routes.rfp import rfp_events_stream
from services.api.services.rfp_events import RFPEventBroker, stream_rfp_events


def test_rfp_event_broker_emits_named_json_event():
    import asyncio

    async def exercise():
        broker = RFPEventBroker()
        queue = broker.subscribe()
        broker.publish("rfp_ticket_created", {
            "ticket_id": "tkt_0341",
            "rfp_id": None,
            "client_name": "NubeSoft",
            "client_hq": "Miami",
            "services_requested": ["soporte"],
            "status": "analizando",
            "created_at": "2026-07-24T14:32:00Z",
        })
        await asyncio.sleep(0)
        frame = await queue.get()
        broker.unsubscribe(queue)
        assert frame.startswith("event: rfp_ticket_created\n")
        raw_data = re.search(r"^data: (.+)$", frame, re.MULTILINE)
        assert raw_data
        payload = json.loads(raw_data.group(1))
        assert set(payload) >= {
            "ticket_id", "rfp_id", "client_name", "client_hq",
            "services_requested", "status", "created_at",
        }
        assert payload["ticket_id"] == "tkt_0341"
        assert payload["status"] == "analizando"

    import asyncio
    asyncio.run(exercise())


def test_stream_endpoint_sets_sse_headers(api, monkeypatch):
    from unittest.mock import patch

    client, tables, _ = api
    register = client.post("/users", json={"email": "stream@example.test", "password": "initial-password"})
    assert register.status_code == 201
    login = client.post("/auth/login", json={"email": "stream@example.test", "password": "initial-password"})
    token = login.json()["access_token"]
    with patch("services.api.routes.rfp.stream_rfp_events", return_value=iter([": keep-alive\n\n"])):
        response = client.get("/rfp/events/stream", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "keep-alive" in response.text


def test_rfp_stream_requires_auth(api):
    client, _, _ = api
    response = client.get("/rfp/events/stream")
    assert response.status_code == 401
