"""آزمون سریع روی دیتای نمونه، بدون دست‌زدن به رویدادهای واقعی.

  python -m app.seed        # اول دیتای نمونه را بسازید
  python -m app.selftest    # بعد این را اجرا کنید

دو کاربر تستی (40299901 و 40299902) می‌سازد و روی رویدادهای «(نمونه)» اسکن واقعی می‌زند.
اجرای دوباره مشکلی ندارد. پاک‌کردن همه‌چیز: python -m app.seed --reset
"""
import sys

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from .database import SessionLocal
from .main import app
from .models import Checkin, Checkpoint, Event, User
from .security import make_qr_token
from .seed import ENDED_TITLE, PASSWORD, PREFIX, RUN_TITLE, UPCOMING_TITLE

A_ID, B_ID = PREFIX + "901", PREFIX + "902"
_pass = _fail = 0


def check(name: str, cond: bool, detail: str = "") -> None:
    global _pass, _fail
    _pass, _fail = _pass + cond, _fail + (not cond)
    print(("  ✓ " if cond else "  ✗ ") + name + ("" if cond else f"   ← {detail}"))


def token_of(c: TestClient, sid: str, name: str) -> str:
    r = c.post("/api/auth/login", json={"student_id": sid, "password": PASSWORD})
    if r.status_code != 200:
        r = c.post("/api/auth/register", json={"student_id": sid, "name": name, "password": PASSWORD})
    return r.json()["access_token"]


def main() -> int:
    with SessionLocal() as db:
        ev = {t: db.scalar(select(Event).where(Event.title == t)) for t in (RUN_TITLE, ENDED_TITLE, UPCOMING_TITLE)}
        if not all(ev.values()):
            print("رویدادهای نمونه پیدا نشد. اول این را اجرا کنید:  python -m app.seed")
            return 1
        cps = {t: list(e.checkpoints) for t, e in ev.items()}
        qr = {cp.id: make_qr_token(cp.id, cp.secret, cp.rotating) for l in cps.values() for cp in l}
        ids = db.scalars(select(User.id).where(User.student_id.in_([A_ID, B_ID]))).all()
        if ids:  # اجرای دوباره: اسکن‌های قبلی کاربران تستی پاک می‌شود
            db.execute(delete(Checkin).where(Checkin.user_id.in_(ids)))
            db.commit()
        run_id = ev[RUN_TITLE].id

    run = cps[RUN_TITLE]
    with TestClient(app) as c:
        a = {"Authorization": "Bearer " + token_of(c, A_ID, "تست‌کاربر اول")}
        b = {"Authorization": "Bearer " + token_of(c, B_ID, "تست‌کاربر دوم")}
        scan = lambda h, cp, t=None: c.post("/api/scan", json={"checkpoint_id": cp.id, "token": t or qr[cp.id]}, headers=h)

        print("رویداد در جریان:", RUN_TITLE)
        check("بدون ورود، اسکن رد می‌شود (۴۰۱)", c.post("/api/scan", json={"checkpoint_id": run[0].id, "token": "x"}).status_code == 401)
        r = scan(a, run[0], "tokenغلط")
        check("QR جعلی رد می‌شود (۴۰۰)", r.status_code == 400, r.text)
        r = scan(a, run[0])
        check("اسکن درست ثبت می‌شود", r.status_code == 200 and r.json().get("points") == run[0].points, r.text)
        if r.status_code == 200:
            print(f"      امتیاز کل {r.json()['total_score']}، رتبه‌ی {r.json()['rank']}")
        r = scan(a, run[0])
        check("اسکن تکراری رد می‌شود (۴۰۹)", r.status_code == 409, r.text)
        r = scan(a, run[1])
        check("اسکن پشت‌سرهم قبل از ۲۰ ثانیه رد می‌شود (۴۲۹)", r.status_code == 429, r.text)
        r = scan(b, run[1])
        check("کاربر دیگر مستقل است و ثبت می‌شود", r.status_code == 200, r.text)

        prog = c.get(f"/api/me/progress?event_id={run_id}", headers=a).json()
        check("«مسیر من» همان یک ایستگاه را نشان می‌دهد", prog.get("done") == 1, str(prog))
        board = c.get(f"/api/events/{run_id}/leaderboard?limit=100").json()
        check("کاربر تستی در جدول امتیازات هست", any(r["name"] == "تست‌کاربر اول" for r in board))

        print("رویداد تمام‌شده:", ENDED_TITLE)
        r = scan(a, cps[ENDED_TITLE][0])
        check("اسکن بعد از پایان رد می‌شود (۴۰۰)", r.status_code == 400, r.text)
        print("رویداد آینده:", UPCOMING_TITLE)
        r = scan(a, cps[UPCOMING_TITLE][0])
        check("اسکن قبل از شروع رد می‌شود (۴۰۰)", r.status_code == 400, r.text)

        print("دسترسی‌ها")
        check("دانشجو به پنل مدیر دسترسی ندارد (۴۰۳)", c.get("/api/admin/events", headers=a).status_code == 403)
        check("صفحه‌ی اصلی بالا است", c.get("/").status_code == 200)

    print(f"\nنتیجه: {_pass} موفق، {_fail} ناموفق")
    return 1 if _fail else 0


if __name__ == "__main__":
    sys.exit(main())
