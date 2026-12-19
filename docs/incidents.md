# Mumbai Local incident baseline

This branch preserves the starter's booking, expiry, charging and notification behavior. It observes the Booking and Payment services directly through Prometheus. The dashboard works independently of the unfinished Track 3 tracing, logs and alerting work.

## Reproduce on a dedicated local stack

Use the default 30-second hold, 5-second gateway timeout and ₹35 fare. Run from the repository root with Docker Compose and Python 3.11+.

```sh
cp -n .env.example .env
docker compose up -d --build --wait
python3 -m venv .venv
.venv/bin/python -m pip install 'httpx==0.27.*' prometheus-client==0.22.1
.venv/bin/python scripts/incident_demo.py
```

Open [Ticketing incidents](http://localhost:3000/d/rail-incidents/mumbai-local-ticketing-incidents). Wait for two scrapes before the replay. Keep other traffic off during the run. The script changes local mock settings, creates bookings and leaves the gateway healthy with notification delay and failure rate set to zero on exit. Repeat with three unused Western seats, for example `--seats B1 B2 B3`. No database reset is required.

## Read the evidence

- **Failed notice** — Booking returns 200 but Notification returns 503. Search Booking logs for the first printed ID and `notification answered 503`.
- **Gateway failures** — the second booking sees one upstream HTTP 503 and one timeout. Both look like 503 to the passenger. The gateway chart distinguishes them. A subsequent healthy attempt confirms the booking.
- **Paid without ticket** — the third payment starts two seconds before expiry. The delayed approval arrives after the hold expires. Check the same ID for `payment approved` followed by `REFUND_REQUIRED`. Only this explicit seat rejection counts toward gross refund exposure.
- **Controls** — one saved response and one rejected key reuse demonstrate that retry activity alone is insufficient evidence of a second charge. The 409 includes the paid expiry and must not be counted twice.

```sh
docker compose logs booking-service | grep -F '<printed booking ID>'
docker compose logs payment-service | grep 'Payment gateway unavailable'
```

Cards are process counters at the selected end time. Restarts reset counters. Compare deltas across runs. Gross exposure is neither a settled loss nor an outstanding refund balance. Gateway latency is a rolling histogram estimate, so expect gaps with no calls. Missing metrics produce no data rather than an assumed zero.

## Recorded baseline

![Grafana showing the controlled run](incident-baseline.png)

Local run on 19 December 2026, 14:54–14:55 IST, using the five FastAPI processes, SQLite with a Decimal adapter, Prometheus and Grafana 11.4. The screenshot records a controlled demo with simulated money. The dashboard JSON uses live queries.

| Local time | Booking ID | Evidence |
|---|---|---|
| 14:54:43 | 8a8575c8-9228-44e2-8fb1-53891fb457e9 | HTTP 200 confirmation despite Notification 503. The next request replayed the result. |
| 14:54:43–14:54:50 | fecac337-786c-4a5c-b96a-7d5c30d49550 | Reused key rejected, gateway 503 and timeout, then confirmation on recovery. |
| 14:55:19.549 | 7671ba04-498b-4f09-96a0-8e02a75e56d4 | Booking logged payment approval. |
| 14:55:19.564 | 7671ba04-498b-4f09-96a0-8e02a75e56d4 | Seat confirmation rejected with HOLD_EXPIRED. Booking logged REFUND_REQUIRED for ₹35. |

The gateway histogram uses bucket interpolation. On small samples, p95 can exceed the actual timeout. Check the timeout counter for direct evidence.
