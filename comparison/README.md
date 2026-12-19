# Replaying the four incidents

This demo compares the incident-dashboard commit `3a289b92a2d848fc08a2d05e26d2a2304525f754` with reliability-fixes. Each stack has separate booking, seat, payment, notification and mock gateway processes. The fixed stack adds an independent standby mock gateway. Both use the same commuter UI. Prometheus scrapes the services every two seconds with a version label. Grafana refreshes every five seconds.

![Measured Grafana comparison](result.png)

| Same injected condition on both primary stacks | Before | After |
|---|---|---|
| Notification POSTs fail until the provider recovers | Confirmed, no notice | Confirmed, one delivered after recovery |
| Gateway explicitly rejects with GATEWAY_DOWN | HTTP 503 | Backup approved once |
| Gateway takes 10 seconds | HTTP 503 after 5 seconds | Original request approved after about 10 seconds |
| Payment starts with 2 seconds remaining and takes 3.5 seconds | Payment approved, seat lost, ₹35 refund required | Seat held through checkout and ticket issued |

One isolated run produced one confirmed booking, two stored approvals and no notices on the baseline. The fixed copy had four confirmed bookings, four approvals, four sold seats and four notices. These are simulated transactions. Counters accumulate until restart. Compare changes when repeating the run. The displayed missed notice count subtracts recovered notices from failed initial attempts in the same process. Check pending work separately.

## Start the local comparison

Use Python 3.11+, Node, Chrome, a local Grafana distribution and a Prometheus binary. Run from the fixes checkout. The reference run used Python 3.13, Grafana 11.4 and Prometheus 3.17. The comparison uses SQLite with a Decimal adapter. It does not require Docker or modify the historical baseline. Docker Compose in this branch starts only the fixed application. For an existing Compose .env, set PAYMENT_TIMEOUT_SECONDS=16.

```sh
git worktree add --detach ../rail-before 3a289b92a2d848fc08a2d05e26d2a2304525f754
python3 -m venv .venv
source .venv/bin/activate
for file in services/*/requirements.txt; do python -m pip install -r "$file"; done
python -m pip install playwright
(cd services/frontend && npm ci && npm run build)
python comparison/serve.py ../rail-before services/frontend/dist /path/to/grafana /path/to/prometheus ../rail-data
```

Keep that process running. Every launch starts fresh databases and a fresh Prometheus directory. Open [Before](http://127.0.0.1:18100), [After](http://127.0.0.1:18200) and [Grafana](http://127.0.0.1:13100/d/rail-compare/mumbai-local?from=now-5m&to=now&refresh=5s&kiosk).

In a second terminal, activate the same environment. Choose one workflow at a time.

- Run `python comparison/replay.py --output ../rail-results` to drive Chrome on both websites. The first run takes about 90 seconds. The script checks each HTTP result, checks notification delivery, restores both providers and saves screenshots plus the Grafana time range.
- To verify a first run with no other traffic, run `python comparison/verify.py ../rail-data/<timestamp>` using the directory printed by serve.py. It reads SQLite in read-only mode and verifies Prometheus.
- Run `python comparison/manual.py` to select faults yourself. Pick a new Western seat on each site. For notices, pay on both, select 0 to restore the provider, wait for a retry and refresh Notification Records. For down and slow, pay immediately. For limbo, click Pay with 2 seconds left on each site. Q restores normal settings. Do not run these controls on shared production systems.

## Recovery boundaries

- The normal hold is still 30 seconds. An in-flight payment started on a valid hold with at most 20 seconds left protects only that booking's seats for 20 seconds from checkout. The atomic update refuses expired or reassigned seats. A failed attempt can leave those seats reserved until that bounded lease ends. A post-approval seat rejection remains visible as REFUND_REQUIRED.
- Booking saves a confirmation delivery request in the same transaction as confirmation. The worker retries with capped backoff. Notification records a deduplication receipt transactionally. A permanently unavailable provider leaves pending work.
- Failover requires a known rejection from the mock. Never assume an arbitrary 503 means no debit. The original request can exceed the 5-second soft limit, with a 12-second read timeout and 16-second booking-to-payment timeout. Unknown outcomes retain the unique payment reservation and require reconciliation. No automatic debit retry occurs on an ambiguous timeout.
- A slow gateway still costs time. The fixed stack trades a longer wait for successful completion under the injected ten-second delay. The chart shows latency as a histogram estimate.
