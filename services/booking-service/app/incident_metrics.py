"""Count outcomes at the decision boundary, never from request payloads or IDs."""
from prometheus_client import Counter

refund_inr = Counter("rail_refund_inr", "Gross INR requiring refund after seat rejection")
refunds = Counter("rail_refunds", "Post-approval seat rejections")
missed = Counter("rail_notice_failures", "Confirmed bookings with unsuccessful notification calls")
confirmed = Counter("rail_confirmed", "Successful booking confirmations")
replays = Counter("rail_replays", "Saved pay responses returned without another attempt")
responses = Counter("rail_booking_responses", "Booking API conflict and validation responses", ["code"])
for code in ("409", "422"):
    responses.labels(code)
