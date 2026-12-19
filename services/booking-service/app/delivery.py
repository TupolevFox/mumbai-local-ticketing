"""Keep a durable intent until Notification acknowledges the booking."""
import asyncio
import logging
from datetime import timedelta

from . import clients, clock, db, incident_metrics as signals

log = logging.getLogger("booking-service")


def deliver(b, retry=False):
    booking_id = b["id"]
    if clients.notify(booking_id, "BOOKING_CONFIRMED",
                      f"Booking {booking_id} confirmed for seats {', '.join(b['seats'])}",
                      b["customer_email"]):
        if db.finish_notice(booking_id) and retry:
            signals.recovered.inc()
        return True
    return False


def sweep():
    count, due = db.pending_notices(clock.now())
    signals.pending.set(count)
    for row in due:
        if not deliver(db.get_booking(row.booking_id), retry=True):
            db.defer_notice(row.booking_id, clock.now() + timedelta(seconds=min(60, 2 ** min(row.attempt+1, 6))))


async def run():
    while True:
        try:
            await asyncio.to_thread(sweep)
        except Exception:
            log.exception("Outbox retry deferred")
        await asyncio.sleep(1)
