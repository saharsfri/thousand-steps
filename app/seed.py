"""ساخت دیتای نمونه برای دمو/MVP.

  python -m app.seed            # ساخت ۳ رویداد نمونه (در جریان / تمام‌شده / آینده) + کاربران و اسکن‌های ساختگی
  python -m app.seed --reset    # حذف فقط دیتای نمونه (کاربران واقعی دست نمی‌خورند)
  python -m app.seed --users 80 # تعداد کاربر دلخواه

کاربران نمونه: شماره دانشجویی 40299001 و ... ، رمز همه: demo1234
"""
import argparse
import random
from datetime import timedelta

from sqlalchemy import delete, select

from .database import Base, SessionLocal, engine
from .models import Checkin, Checkpoint, Event, User
from .security import hash_password, new_checkpoint_secret
from .utils import utcnow

PREFIX = "40299"
SUFFIX = "(نمونه)"
RUN_TITLE = "مسابقه‌ی هزار قدم " + SUFFIX          # در جریان
ENDED_TITLE = "پیاده‌روی پاییزه " + SUFFIX         # تمام‌شده (نتایج نهایی دارد)
UPCOMING_TITLE = "پیاده‌روی زمستانه " + SUFFIX     # آینده (ترتیب اجباری)
PASSWORD = "demo1234"

FIRST = ["علی", "محمد", "امیر", "رضا", "حسین", "سینا", "آرین", "پارسا", "مهدی", "کیان", "بهنام", "نیما", "آرش", "یاسین", "ماهان",
         "سارا", "نیلوفر", "مریم", "فاطمه", "زهرا", "الهام", "مینا", "ترانه", "هستی", "پریسا", "مهسا", "یگانه", "الناز", "آیدا", "رها"]
LAST = ["احمدی", "رضایی", "کریمی", "حسینی", "موسوی", "صادقی", "جعفری", "نوری", "قاسمی", "رحیمی", "مرادی", "یوسفی", "حیدری",
        "اکبری", "عباسی", "شریفی", "طاهری", "کاظمی", "فروزان", "سلیمانی", "باقری", "زارعی", "نیک‌پور", "امینی", "رستمی"]
CHECKPOINTS = [("ورودی دانشکده فنی", 100), ("کتابخانه مرکزی", 150), ("سلف دانشجویی", 100),
               ("پارک دانشگاه", 150), ("استخر و سالن ورزشی", 200), ("آزمایشگاه سیستم‌های هوشمند", 200)]
ENDED_CPS = [("دروازه‌ی اصلی", 100), ("چمن‌زار مرکزی", 100), ("نمازخانه و حیاط", 150), ("پارکینگ شرقی", 150)]
UPCOMING_CPS = [("ورودی خوابگاه", 100), ("کافه‌تریا", 100), ("سالن مطالعه", 150), ("بام دانشکده", 200)]


def reset(db) -> None:
    ids = list(db.scalars(select(User.id).where(User.student_id.like(PREFIX + "%"))))
    if ids:
        db.execute(delete(Checkin).where(Checkin.user_id.in_(ids)))
        db.execute(delete(User).where(User.id.in_(ids)))
    for ev in db.scalars(select(Event).where(Event.title.like("%" + SUFFIX))).all():
        db.delete(ev)  # ایستگاه‌ها و اسکن‌های وابسته هم حذف می‌شوند
    db.commit()


def make_event(db, title, start, end, active, spec, enforce_order=False):
    ev = Event(title=title, start_at=start, end_at=end, is_active=active, min_gap_seconds=20,
               enforce_order=enforce_order)
    db.add(ev)
    db.flush()
    cps = []
    for i, (name, pts) in enumerate(spec, 1):
        cp = Checkpoint(event_id=ev.id, name=name, order_no=i, points=pts, secret=new_checkpoint_secret())
        db.add(cp)
        cps.append(cp)
    db.flush()
    return ev, cps


def add_scans(db, ev, cps, users, rnd, cap, skip) -> int:
    """اسکن‌های ساختگی؛ بیشتر آدم‌ها وسط راه می‌مانند. هیچ اسکنی بعد از cap ثبت نمی‌شود."""
    weights = [10, 14, 14, 10, 8, 6][: len(cps)]
    window = max(int((cap - ev.start_at).total_seconds() // 60), 30)
    n = 0
    for u in users:
        if rnd.random() < skip:
            continue
        done = rnd.choices(range(1, len(cps) + 1), weights)[0]
        t = ev.start_at + timedelta(minutes=rnd.randint(10, max(11, window - 120)))
        for cp in cps[:done]:
            if t > cap:
                break
            db.add(Checkin(user_id=u.id, checkpoint_id=cp.id, scanned_at=t))
            n += 1
            t += timedelta(minutes=rnd.randint(4, 25))
    return n


def seed(db, n_users: int) -> None:
    rnd = random.Random(1405)  # ثابت: هر بار همان دیتا ساخته می‌شود
    now = utcnow()

    pw = hash_password(PASSWORD)  # یک‌بار هش؛ رمز همه یکی است
    users, used = [], set()
    for i in range(1, n_users + 1):
        while True:
            name = f"{rnd.choice(FIRST)} {rnd.choice(LAST)}"
            if name not in used:
                used.add(name)
                break
        u = User(student_id=f"{PREFIX}{i:03d}", name=name, password_hash=pw, is_admin=False,
                 created_at=now - timedelta(days=rnd.randint(0, 12), hours=rnd.randint(0, 20)))
        db.add(u)
        users.append(u)
    db.flush()

    # ۱) تمام‌شده: نتایج نهایی برای تست خروجی CSV (غیرفعال، تا صفحه‌ی اصلی را اشغال نکند)
    ended, ecps = make_event(db, ENDED_TITLE, now - timedelta(days=10), now - timedelta(days=3), False, ENDED_CPS)
    s1 = add_scans(db, ended, ecps, users, rnd, ended.end_at, skip=0.3)
    # ۲) آینده: ایستگاه دارد ولی هنوز شروع نشده، با ترتیب اجباری (غیرفعال؛ از پنل مدیر فعالش کنید)
    make_event(db, UPCOMING_TITLE, now + timedelta(days=3), now + timedelta(days=4), False, UPCOMING_CPS,
               enforce_order=True)
    # ۳) در جریان: آخر ساخته می‌شود تا «رویداد فعال» صفحه‌ی اصلی همین باشد
    run, rcps = make_event(db, RUN_TITLE, now - timedelta(days=2), now + timedelta(days=5), True, CHECKPOINTS)
    s3 = add_scans(db, run, rcps, users, rnd, now, skip=0.12)
    db.commit()
    print(f"۳ رویداد ساخته شد و {n_users} کاربر نمونه:")
    print(f"  • {RUN_TITLE}: {len(rcps)} ایستگاه، {s3} اسکن (فعال)")
    print(f"  • {ENDED_TITLE}: {len(ecps)} ایستگاه، {s1} اسکن (تمام‌شده، غیرفعال)")
    print(f"  • {UPCOMING_TITLE}: {len(UPCOMING_CPS)} ایستگاه، ترتیب اجباری (آینده، غیرفعال)")
    print(f"ورود نمونه: {PREFIX}001 / {PASSWORD}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true", help="فقط حذف دیتای نمونه")
    ap.add_argument("--users", type=int, default=40)
    args = ap.parse_args()
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        reset(db)  # اجرای دوباره، دیتای نمونه را تکرار نمی‌کند
        if args.reset:
            print("دیتای نمونه حذف شد")
        else:
            seed(db, args.users)
