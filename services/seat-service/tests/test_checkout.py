from datetime import datetime, timedelta
from app import db


def test_lease_is_atomic_and_never_revives_an_expired_hold():
    now = datetime(2026,12,19,8)
    deadline = now + timedelta(seconds=2)
    until = now + timedelta(seconds=20)
    assert db.hold_seats(1, ["A1"], "one", deadline)
    assert db.hold_seats(1, ["A2"], "two", deadline)
    assert not db.protect_checkout(1, ["A1", "A2"], "one", now, until)
    assert db.get_seats(1, ["A1"])["A1"]["holdExpiresAt"] == deadline
    assert not db.protect_checkout(1, ["A2"], "two", deadline, until)
    assert db.protect_checkout(1, ["A1"], "one", now, until)
    assert db.expire_holds(deadline + timedelta(seconds=1)) == 1
    assert db.confirm_seats(1, ["A1"], "one", deadline + timedelta(seconds=2))
