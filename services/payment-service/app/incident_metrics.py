"""Observe the gateway hop separately from booking HTTP outcomes."""
from prometheus_client import Counter, Histogram

errors = Counter("rail_gateway_failures", "Unsuccessful calls to the gateway", ["cause"])
for cause in ("503", "timeout", "other"):
    errors.labels(cause)
duration = Histogram("rail_gateway_seconds", "Gateway round trip including failed calls",
                     buckets=(.01, .05, .1, .25, .5, 1, 2, 3, 4, 5, 8, 10))

fallback = Counter("rail_backup_approved", "Backup approvals after explicit primary rejection")
slow = Counter("rail_slow_approved", "Original charges approved beyond the soft deadline")
unknown = Counter("rail_uncertain", "Unresolved outcomes retained for reconciliation")
