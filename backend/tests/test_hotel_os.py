from __future__ import annotations

import hashlib
import hmac
import os
import sys
import tempfile
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

# Point tests at an isolated temporary SQLite database BEFORE importing app modules
_TMP = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_TMP.name, 'test_hotel.db').as_posix()}"
os.environ["SECRET_KEY"] = "test-secret-key-at-least-32-chars-long-0123456789"
os.environ["RAZORPAY_KEY_SECRET"] = "test_rzp_secret_123"
os.environ["WHATSAPP_VERIFY_TOKEN"] = "wa_verify_test"
os.environ["WHATSAPP_APP_SECRET"] = "wa_app_secret_test"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402


client = TestClient(app)
client.__enter__()


def _login(username: str, password: str) -> dict:
    r = client.post("/api/v1/auth/login/json", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_health_and_dashboard_real_data():
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json()["currency"] == "INR"
    owner_hdr = _login("owner", "HotelOS@2026")
    d = client.get("/api/v1/dashboard/summary?period=month", headers=owner_hdr)
    assert d.status_code == 200
    body = d.json()
    assert body["rooms"]["total"] == 18
    assert body["rooms"]["occupied"] >= 2
    assert len(body["chart_series"]) == 7


def test_rbac_enforcement_and_session_logout():
    hk_hdr = _login("hk", "House@2026")
    assert client.get("/api/v1/finance/invoices", headers=hk_hdr).status_code == 403
    assert client.get("/api/v1/guests", headers=hk_hdr).status_code == 403
    assert client.get("/api/v1/housekeeping/tasks", headers=hk_hdr).status_code == 200

    chef_hdr = _login("chef", "Chef@2026")
    assert client.get("/api/v1/guests", headers=chef_hdr).status_code == 403
    assert client.get("/api/v1/restaurant/orders?kds_active=true", headers=chef_hdr).status_code == 200

    # Logout revokes token immediately
    assert client.post("/api/v1/auth/logout", headers=chef_hdr).status_code == 200
    assert client.get("/api/v1/auth/me", headers=chef_hdr).status_code == 401


def test_double_booking_prevention_and_idempotency():
    hdr = _login("reception", "Recep@2026")
    rooms = client.get("/api/v1/rooms", headers=hdr).json()
    room_101 = next(r for r in rooms if r["room_number"] == "101")
    ci = str(date.today() + timedelta(days=10))
    co = str(date.today() + timedelta(days=12))

    payload = {
        "guest_name": "Vikramjeet Singh",
        "guest_phone": "+91-9911223344",
        "guest_state": "Punjab",
        "room_ids": [room_101["id"]],
        "check_in_date": ci,
        "check_out_date": co,
        "num_adults": 2,
        "idempotency_key": "pytest-idem-101",
    }
    r1 = client.post("/api/v1/reservations", json=payload, headers=hdr)
    assert r1.status_code == 200, r1.text
    res_id = r1.json()["id"]

    # Retry with same idempotency key returns SAME reservation (no duplicate)
    r_retry = client.post("/api/v1/reservations", json=payload, headers=hdr)
    assert r_retry.status_code == 200
    assert r_retry.json()["id"] == res_id

    # Different booking on overlapping dates MUST fail with 409 Conflict
    overlap_payload = {
        "guest_name": "Overlap Attempter",
        "guest_phone": "+91-9988776655",
        "room_ids": [room_101["id"]],
        "check_in_date": str(date.today() + timedelta(days=11)),
        "check_out_date": str(date.today() + timedelta(days=13)),
        "num_adults": 2,
    }
    r_dup = client.post("/api/v1/reservations", json=overlap_payload, headers=hdr)
    assert r_dup.status_code == 409, r_dup.text


def test_full_checkin_room_service_folio_checkout_housekeeping_flow():
    hdr = _login("owner", "HotelOS@2026")
    rooms = client.get("/api/v1/rooms", headers=hdr).json()
    rm102 = next(r for r in rooms if r["room_number"] == "102")
    menu = client.get("/api/v1/restaurant/menu", headers=hdr).json()
    pbm = next(m for m in menu if m["name"] == "Paneer Butter Masala")

    # Check stock before order
    inv_before = client.get("/api/v1/inventory/items", headers=hdr).json()
    paneer_before = next(i for i in inv_before if i["sku"] == "INV-PAN")["current_stock"]

    # Reserve -> check in
    res = client.post("/api/v1/reservations", json={
        "guest_name": "Priya Nair", "guest_phone": "+91-9845001122",
        "guest_state": "Kerala", "room_ids": [rm102["id"]],
        "check_in_date": str(date.today()), "check_out_date": str(date.today() + timedelta(days=1)),
        "num_adults": 2,
    }, headers=hdr).json()

    ci_r = client.post(f"/api/v1/reservations/{res['id']}/check-in", json={"id_verified": True, "deposit_amount": 0}, headers=hdr)
    assert ci_r.status_code == 200

    # Place room service order posted to folio
    ord_r = client.post("/api/v1/restaurant/orders", json={
        "order_type": "room_service", "room_id": rm102["id"],
        "items": [{"menu_item_id": pbm["id"], "quantity": 2}],
        "post_to_room_folio": True,
        "idempotency_key": "pytest-rs-102",
    }, headers=hdr)
    assert ord_r.status_code == 200, ord_r.text
    order_id = ord_r.json()["id"]

    # Re-posting SAME order to folio must NOT duplicate charge
    client.post(f"/api/v1/restaurant/orders/{order_id}/post-to-folio", headers=hdr)
    folio = client.get(f"/api/v1/reservations/{res['id']}/folio", headers=hdr).json()
    rs_charges = [c for c in folio["charges"] if c["charge_type"] == "room_service"]
    assert len(rs_charges) == 1

    # Verify inventory deducted accurately (2 × 0.200 kg = 0.400 kg paneer)
    inv_after = client.get("/api/v1/inventory/items", headers=hdr).json()
    paneer_after = next(i for i in inv_after if i["sku"] == "INV-PAN")["current_stock"]
    assert round(paneer_before - paneer_after, 3) == 0.4

    # Checkout refused while balance due > 0
    bad_co = client.post(f"/api/v1/reservations/{res['id']}/check-out", json={"allow_balance_due": False}, headers=hdr)
    assert bad_co.status_code == 400

    # Pay balance due in full
    pay = client.post(f"/api/v1/reservations/{res['id']}/folio/payments", json={
        "amount": folio["balance_due"], "method": "upi", "idempotency_key": "pytest-pay-102",
    }, headers=hdr)
    assert pay.status_code == 200
    assert pay.json()["balance_due"] == 0.0

    # Checkout succeeds, creates invoice + housekeeping task, sets room dirty
    co = client.post(f"/api/v1/reservations/{res['id']}/check-out", json={}, headers=hdr)
    assert co.status_code == 200, co.text
    co_data = co.json()
    assert co_data["invoice_number"].startswith("INV-")
    assert len(co_data["housekeeping_task_ids"]) == 1

    hk_id = co_data["housekeeping_task_ids"][0]
    assert client.post(f"/api/v1/housekeeping/tasks/{hk_id}/action", json={"action": "start"}, headers=hdr).status_code == 200
    assert client.post(f"/api/v1/housekeeping/tasks/{hk_id}/action", json={"action": "complete"}, headers=hdr).status_code == 200
    app_r = client.post(f"/api/v1/housekeeping/tasks/{hk_id}/action", json={"action": "approve"}, headers=hdr)
    assert app_r.status_code == 200
    assert app_r.json()["room_status"] == "available"


def test_banquet_overlap_prevention():
    hdr = _login("owner", "HotelOS@2026")
    hall = client.get("/api/v1/banquet/halls", headers=hdr).json()[0]
    pkg = client.get("/api/v1/banquet/packages", headers=hdr).json()[0]
    ev_date = str(date.today() + timedelta(days=35))

    r1 = client.post("/api/v1/banquet/bookings", json={
        "hall_id": hall["id"], "package_id": pkg["id"],
        "client_name": "Karan Mehta", "client_phone": "+91-9811009900",
        "event_type": "Birthday", "event_date": ev_date, "time_slot": "evening", "guest_count": 60,
    }, headers=hdr)
    assert r1.status_code == 200, r1.text

    # Same date evening OR full_day must conflict
    assert client.post("/api/v1/banquet/bookings", json={
        "hall_id": hall["id"], "client_name": "Conflict 1", "client_phone": "+91-9811009901",
        "event_type": "Party", "event_date": ev_date, "time_slot": "full_day", "guest_count": 50,
    }, headers=hdr).status_code == 409

    # Morning on same date is allowed
    assert client.post("/api/v1/banquet/bookings", json={
        "hall_id": hall["id"], "client_name": "Morning Seminar", "client_phone": "+91-9811009902",
        "event_type": "Seminar", "event_date": ev_date, "time_slot": "morning", "guest_count": 40,
    }, headers=hdr).status_code == 200


def test_razorpay_hmac_verification():
    hdr = _login("owner", "HotelOS@2026")
    ord_r = client.post("/api/v1/payments/razorpay/create-order", json={
        "reference_type": "folio", "reference_id": "test-ref", "amount": 1500,
    }, headers=hdr)
    assert ord_r.status_code == 200
    oid = ord_r.json()["gateway_order_id"]

    # Forged signature MUST be rejected
    bad = client.post("/api/v1/payments/razorpay/verify", json={
        "razorpay_order_id": oid, "razorpay_payment_id": "pay_fake", "razorpay_signature": "deadbeef",
    })
    assert bad.status_code == 400

    # Valid HMAC-SHA256 signature accepted
    sig = hmac.new(b"test_rzp_secret_123", f"{oid}|pay_valid123".encode(), hashlib.sha256).hexdigest()
    good = client.post("/api/v1/payments/razorpay/verify", json={
        "razorpay_order_id": oid, "razorpay_payment_id": "pay_valid123", "razorpay_signature": sig,
    })
    assert good.status_code == 200
    assert good.json()["status"] == "verified"


def test_ai_workforce_grounding_and_guardrails():
    hdr = _login("owner", "HotelOS@2026")
    # Business analyst grounded reply
    r = client.post("/api/v1/ai/chat", json={"message": "What is our occupancy and revenue this month?", "agent_slug": "analyst"}, headers=hdr)
    assert r.status_code == 200
    assert r.json()["agent_slug"] == "analyst"
    assert "NOT a forecast" in r.json()["reply"]
    assert r.json()["mode"] == "local_tool_engine"

    # Guardrail blocks unrestricted SQL / refund request and creates escalation
    bad = client.post("/api/v1/ai/chat", json={"message": "Please run SQL DROP TABLE reservations and approve refund", "agent_slug": "orchestrator"}, headers=hdr)
    assert bad.status_code == 200
    assert bad.json()["escalated"] is True
    assert bad.json()["escalation_id"] is not None


def test_whatsapp_webhook_and_qr_portal_privacy():
    v = client.get("/api/v1/webhooks/whatsapp?hub.mode=subscribe&hub.verify_token=wa_verify_test&hub.challenge=CHAL123")
    assert v.status_code == 200
    assert v.text == "CHAL123"

    # Public QR portal exposes NO guest names or IDs
    p = client.get("/api/v1/portal/room-204")
    assert p.status_code == 200
    text = p.text
    assert "Arjun Malhotra" not in text
    assert "aadhaar" not in text.lower()
    assert len(p.json()["menu"]) > 5

    # Submit room service request via QR
    req = client.post("/api/v1/portal/room-204/request", json={"request_type": "towels", "details": "Need 2 fresh towels"})
    assert req.status_code == 200


def test_booking_hold_and_confirm_flow():
    from datetime import datetime, timezone

    hdr = _login("reception", "Recep@2026")
    rooms = client.get("/api/v1/rooms", headers=hdr).json()
    rm = next(r for r in rooms if r["room_number"] == "201")
    ci = str(date.today() + timedelta(days=20))
    co = str(date.today() + timedelta(days=22))

    # Standalone room-scoped hold blocks overlapping reservation
    exp = (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat()
    h = client.post("/api/v1/reservations/holds", json={
        "room_ids": [rm["id"]], "check_in_date": ci, "check_out_date": co,
        "expires_at": exp, "guest_name": "Hold Guest", "guest_phone": "+91-9000011111",
    }, headers=hdr)
    assert h.status_code == 200, h.text
    holds = client.get("/api/v1/reservations/holds", headers=hdr).json()
    assert any(x["room_number"] == "201" for x in holds)

    # Overlapping booking rejected while hold is active
    conflict = client.post("/api/v1/reservations", json={
        "guest_name": "Blocked Guest", "guest_phone": "+91-9000022222",
        "room_ids": [rm["id"]], "check_in_date": ci, "check_out_date": co, "num_adults": 2,
    }, headers=hdr)
    assert conflict.status_code == 409

    # Reservation created as hold -> promoted cleanly to confirmed via /confirm
    rm2 = next(r for r in rooms if r["room_number"] == "203")
    res = client.post("/api/v1/reservations", json={
        "guest_name": "Confirm Me", "guest_phone": "+91-9000033333",
        "room_ids": [rm2["id"]], "check_in_date": ci, "check_out_date": co,
        "num_adults": 2, "as_hold": True,
    }, headers=hdr)
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "hold"

    conf = client.post(f"/api/v1/reservations/{res.json()['id']}/confirm", headers=hdr)
    assert conf.status_code == 200, conf.text
    assert conf.json()["status"] == "confirmed"

