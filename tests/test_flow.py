import os
from datetime import datetime, timedelta, timezone

os.environ["DATABASE_URL"] = "sqlite:///./test_run.db"
os.environ["ADMIN_PASSWORD"] = "adminpass1"

import pytest
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.models import Checkpoint
from app.security import make_qr_token, verify_qr_token


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c
    os.remove("test_run.db")


def auth(tok):
    return {"Authorization": f"Bearer {tok}"}


def iso(delta_h):
    return (datetime.now(timezone.utc) + timedelta(hours=delta_h)).isoformat()


def token_for(cp_id):
    with SessionLocal() as db:
        cp = db.get(Checkpoint, cp_id)
        return make_qr_token(cp.id, cp.secret, cp.rotating)


def scan(client, tok, cp_id, token=None):
    return client.post("/api/scan", json={"checkpoint_id": cp_id, "token": token or token_for(cp_id)}, headers=auth(tok))


def setup_event(client, admin, **kw):
    body = {"title": "هزار قدم", "start_at": iso(-1), "end_at": iso(1), "min_gap_seconds": 0, **kw}
    ev = client.post("/api/admin/events", json=body, headers=auth(admin)).json()
    cps = [client.post(f"/api/admin/events/{ev['id']}/checkpoints",
                       json={"name": f"ایستگاه {i}", "order_no": i, "points": 100 * i}, headers=auth(admin)).json()
           for i in (1, 2, 3)]
    return ev, cps


def test_full_flow(client):
    r = client.post("/api/auth/login", json={"student_id": "admin", "password": "adminpass1"})
    admin = r.json()["access_token"]
    assert r.json()["is_admin"]

    # ثبت‌نام با ارقام فارسی
    r = client.post("/api/auth/register", json={"student_id": "۴۰۱۱۲۳۴۵", "name": "ستاره", "password": "secret12"})
    assert r.status_code == 201
    user = r.json()["access_token"]
    assert client.post("/api/auth/register", json={"student_id": "40112345", "name": "x y", "password": "secret12"}).status_code == 409
    assert client.post("/api/auth/login", json={"student_id": "40112345", "password": "bad"}).status_code == 401

    # دانشجو به پنل مدیر دسترسی ندارد
    assert client.get("/api/admin/events", headers=auth(user)).status_code == 403
    assert client.get("/api/admin/events").status_code == 401

    ev, cps = setup_event(client, admin, min_gap_seconds=30)
    assert client.get("/api/events/active").json()["state"] == "running"

    # QR
    r = client.get(f"/api/admin/checkpoints/{cps[0]['id']}/qr.png", headers=auth(admin))
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"

    # توکن اشتباه
    assert scan(client, user, cps[0]["id"], "bad").status_code == 400
    # توکن با حروف فارسی نباید خطای ۵۰۰ بدهد
    assert scan(client, user, cps[0]["id"], "توکن-غلط").status_code == 400
    # اسکن درست
    r = scan(client, user, cps[0]["id"])
    assert r.status_code == 200 and r.json()["points"] == 100 and r.json()["rank"] == 1
    # تکراری
    assert scan(client, user, cps[0]["id"]).status_code == 409
    # فاصله‌ی زمانی
    assert scan(client, user, cps[1]["id"]).status_code == 429

    client.patch(f"/api/admin/events/{ev['id']}", json={"min_gap_seconds": 0}, headers=auth(admin))
    r = scan(client, user, cps[1]["id"])
    assert r.status_code == 200 and r.json()["total_score"] == 300 and r.json()["done"] == 2

    prog = client.get(f"/api/me/progress?event_id={ev['id']}", headers=auth(user)).json()
    assert prog["score"] == 300 and [c["done"] for c in prog["checkpoints"]] == [True, True, False]

    lb = client.get(f"/api/events/{ev['id']}/leaderboard").json()
    assert lb[0]["score"] == 300 and lb[0]["student_id"].endswith("345") and "4011" not in lb[0]["student_id"]

    assert client.get(f"/api/admin/events/{ev['id']}/stats", headers=auth(admin)).json()["total_scans"] == 2
    csv = client.get(f"/api/admin/events/{ev['id']}/export.csv", headers=auth(admin))
    assert csv.status_code == 200 and "ستاره" in csv.text

    # لیست و جزئیات دانشجویان (فقط مدیر)
    assert client.get("/api/admin/users", headers=auth(user)).status_code == 403
    lst = client.get(f"/api/admin/users?event_id={ev['id']}&q=ستاره", headers=auth(admin)).json()
    assert lst["total"] == 1 and lst["items"][0]["student_id"] == "40112345" and lst["items"][0]["score"] == 300
    assert client.get("/api/admin/users?q=۴۰۱۱۲", headers=auth(admin)).json()["total"] >= 1  # ارقام فارسی
    assert client.get("/api/admin/users?q=zzzz", headers=auth(admin)).json()["total"] == 0
    det = client.get(f"/api/admin/users/{lst['items'][0]['id']}", headers=auth(admin)).json()
    assert det["total_points"] == 300 and len(det["checkins"]) == 2
    assert client.get("/api/admin/users/1", headers=auth(admin)).status_code == 404  # حساب مدیر
    ucsv = client.get(f"/api/admin/users.csv?event_id={ev['id']}", headers=auth(admin))
    assert ucsv.status_code == 200 and "40112345" in ucsv.text and "ستاره" in ucsv.text


def test_inactive_and_order(client):
    admin = client.post("/api/auth/login", json={"student_id": "admin", "password": "adminpass1"}).json()["access_token"]
    user = client.post("/api/auth/register", json={"student_id": "40199999", "name": "سپنتا", "password": "secret12"}).json()["access_token"]

    # رویداد تمام‌شده
    ev, cps = setup_event(client, admin)
    client.patch(f"/api/admin/events/{ev['id']}", json={"start_at": iso(-3), "end_at": iso(-2)}, headers=auth(admin))
    assert scan(client, user, cps[0]["id"]).status_code == 400

    # ترتیب اجباری
    ev, cps = setup_event(client, admin, enforce_order=True)
    assert scan(client, user, cps[1]["id"]).status_code == 400
    assert scan(client, user, cps[0]["id"]).status_code == 200
    assert scan(client, user, cps[1]["id"]).status_code == 200
    r = scan(client, user, cps[2]["id"])
    assert r.status_code == 200 and r.json()["finished"] is True


def test_rotating_token():
    assert verify_qr_token(1, "s", True, make_qr_token(1, "s", True))
    assert not verify_qr_token(1, "s", True, make_qr_token(1, "other", True))
    assert not verify_qr_token(2, "s", False, make_qr_token(1, "s", False))
