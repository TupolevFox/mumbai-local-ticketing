from uuid import uuid4
from fastapi.testclient import TestClient
from app.main import app


def test_duplicate_outbox_attempt_returns_one_record():
    bid = str(uuid4())
    body = {"bookingId": bid, "type": "BOOKING_CONFIRMED", "message": "Confirmed"}
    with TestClient(app) as client:
        ids = [client.post("/api/v1/notifications", json=body,
                           headers={"Idempotency-Key": bid}).json()["notificationId"] for _ in range(2)]
        assert ids[0] == ids[1]
        assert len(client.get("/api/v1/notifications/"+bid).json()) == 1
