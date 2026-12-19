"""Exercise only the starter's local mock controls on a dedicated demo stack."""
import argparse
import time
import uuid
from datetime import datetime, timezone

import httpx
from prometheus_client.parser import text_string_to_metric_families

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--port", type=int, default=8001, help="Local booking port, next four ports must follow Compose")
parser.add_argument("--seats", nargs=3, default=["A1", "A2", "A3"], help="Three available Western seats")
args = parser.parse_args()
client = httpx.Client(timeout=12, trust_env=False)


def url(offset, path):
    return f"http://127.0.0.1:{args.port + offset}{path}"


def totals():
    return {s.name: s.value for offset in (0, 2)
            for family in text_string_to_metric_families(client.get(url(offset, "/metrics")).raise_for_status().text)
            for s in family.samples if s.name.startswith("rail_") and s.name.endswith("_total") and not s.labels}


def mode(value):
    client.post(url(4, "/admin/mode"), json={"mode": value}).raise_for_status()


def notices(rate):
    client.post(url(3, "/admin/degrade"), json={"failure_rate": rate, "delay_seconds": 0}).raise_for_status()


def hold(seat):
    return client.post(url(0, "/api/v1/bookings"), json={
        "eventId": 1, "seats": [seat], "customerEmail": "demo@example.com"}).raise_for_status().json()


def pay(b, key, expected):
    r = client.post(url(0, f"/api/v1/bookings/{b['bookingId']}/pay"), headers={"Idempotency-Key": key})
    data = r.json()
    print(b["bookingId"], r.status_code, data.get("code", data.get("status")), flush=True)
    if r.status_code != expected:
        raise RuntimeError(f"Expected HTTP {expected}, got {r.status_code}")
    return r


if __name__ == "__main__":
    before = totals()
    try:
        mode("ok")
        notices(1)
        first = hold(args.seats[0])
        key = str(uuid.uuid4())
        pay(first, key, 200)
        if pay(first, key, 200).headers.get("Idempotent-Replayed") != "true":
            raise RuntimeError("Missing saved response")
        notices(0)
        second = hold(args.seats[1])
        pay(second, key, 422)
        mode("down")
        pay(second, str(uuid.uuid4()), 503)
        mode("slow")
        pay(second, str(uuid.uuid4()), 503)
        mode("ok")
        pay(second, str(uuid.uuid4()), 200)
        mode("limbo")
        third = hold(args.seats[2])
        expiry = datetime.fromisoformat(third["holdExpiresAt"].replace("Z", "+00:00"))
        time.sleep(max(0, (expiry - datetime.now(timezone.utc)).total_seconds() - 2))
        pay(third, str(uuid.uuid4()), 409)
        after = totals()
        for name, expected in {"refunds": 1, "refund_inr": float(third["amount"]), "notice_failures": 1,
                               "replays": 1, "confirmed": 2}.items():
            metric = f"rail_{name}_total"
            delta = after[metric] - before[metric]
            print(metric, delta)
            if delta != expected:
                raise RuntimeError(f"Expected {expected} for {metric}, got {delta}")
    finally:
        try:
            mode("ok")
        finally:
            notices(0)
            client.close()
