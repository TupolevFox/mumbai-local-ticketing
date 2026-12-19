"""A rejection permits failover. An ambiguous write never permits a second charge."""
import time

import httpx

from . import config, incident_metrics as signals

REJECTED = {"GATEWAY_DOWN", "GATEWAY_INTERMITTENT_FAILURE", "MYSTERY_GATEWAY_FAILURE"}


def rejected(response):
    if response.status_code != 503:
        return False
    try:
        return response.json().get("code") in REJECTED
    except (ValueError, AttributeError):
        return False


def charge(booking_id, amount, cid):
    def send(url):
        with signals.duration.time():
            return httpx.post(url.rstrip("/") + "/charge",
                              json={"bookingId": booking_id, "amount": float(amount)},
                              headers={"X-Correlation-Id": cid, "Idempotency-Key": booking_id},
                              timeout=httpx.Timeout(config.GATEWAY_HARD_SECONDS, connect=1))

    start = time.monotonic()
    response = send(config.GATEWAY_URL)
    backup = rejected(response) and bool(config.BACKUP_GATEWAY_URL)
    if backup:
        signals.errors.labels("503").inc()
        response = send(config.BACKUP_GATEWAY_URL)
    response.raise_for_status()
    body = response.json()
    if not isinstance(body, dict) or body.get("status") != "APPROVED" or body.get("bookingId") != booking_id or body.get("amount") != float(amount):
        raise ValueError("Invalid approval")
    if backup:
        signals.fallback.inc()
    elif time.monotonic() - start > config.GATEWAY_TIMEOUT_SECONDS:
        signals.slow.inc()
    return body
