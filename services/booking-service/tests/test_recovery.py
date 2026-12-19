from app import db, delivery


def test_no_charge_on_lost_hold(client, fake, clock_, new_booking):
    b = new_booking()
    clock_.advance(28)
    fake.seat_owner.clear()
    response = client.post(f"/api/v1/bookings/{b['bookingId']}/pay", headers={"Idempotency-Key": "late"})
    assert response.status_code == 409
    assert fake.charge_calls == 0


def test_outbox_survives_notification_outage(client, fake, clock_, new_booking):
    b = new_booking()
    fake.notification_down = True
    response = client.post(f"/api/v1/bookings/{b['bookingId']}/pay", headers={"Idempotency-Key": "outage"})
    assert response.status_code == 200
    clock_.advance(6)
    delivery.sweep()
    assert db.pending_notices(clock_.now())[0] == 1
    fake.notification_down = False
    clock_.advance(5)
    delivery.sweep()
    delivery.sweep()
    assert len(fake.notifications) == 1
    assert db.pending_notices(clock_.now())[0] == 0
