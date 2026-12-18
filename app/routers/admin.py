import csv
import io

import qrcode
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import StreamingResponse
from qrcode.constants import ERROR_CORRECT_M
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..deps import admin_user
from ..models import Checkin, Checkpoint, Event, User
from ..schemas import CheckpointIn, CheckpointOut, EventIn, EventOut, EventPatch
from ..security import make_qr_token, new_checkpoint_secret
from ..services import leaderboard
from ..utils import iso_utc, normalize_digits, utcnow

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(admin_user)])


# ---------- رویدادها ----------
@router.post("/events", response_model=EventOut, status_code=201)
def create_event(body: EventIn, db: Session = Depends(get_db)):
    ev = Event(**body.model_dump())
    db.add(ev)
    db.commit()
    return ev


@router.get("/events", response_model=list[EventOut])
def list_events(db: Session = Depends(get_db)):
    return db.scalars(select(Event).order_by(Event.id.desc())).all()


@router.patch("/events/{event_id}", response_model=EventOut)
def patch_event(event_id: int, body: EventPatch, db: Session = Depends(get_db)):
    ev = db.get(Event, event_id)
    if not ev:
        raise HTTPException(404, "رویداد پیدا نشد")
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(ev, k, v)
    if ev.end_at <= ev.start_at:
        raise HTTPException(422, "زمان پایان باید بعد از شروع باشد")
    db.commit()
    return ev


@router.delete("/events/{event_id}", status_code=204)
def delete_event(event_id: int, db: Session = Depends(get_db)):
    ev = db.get(Event, event_id)
    if not ev:
        raise HTTPException(404, "رویداد پیدا نشد")
    db.delete(ev)
    db.commit()


# ---------- ایستگاه‌ها ----------
@router.post("/events/{event_id}/checkpoints", response_model=CheckpointOut, status_code=201)
def create_checkpoint(event_id: int, body: CheckpointIn, db: Session = Depends(get_db)):
    if not db.get(Event, event_id):
        raise HTTPException(404, "رویداد پیدا نشد")
    cp = Checkpoint(event_id=event_id, secret=new_checkpoint_secret(), **body.model_dump())
    db.add(cp)
    db.commit()
    return cp


@router.get("/events/{event_id}/checkpoints", response_model=list[CheckpointOut])
def list_checkpoints(event_id: int, db: Session = Depends(get_db)):
    return db.scalars(
        select(Checkpoint).where(Checkpoint.event_id == event_id).order_by(Checkpoint.order_no, Checkpoint.id)
    ).all()


@router.delete("/checkpoints/{cp_id}", status_code=204)
def delete_checkpoint(cp_id: int, db: Session = Depends(get_db)):
    cp = db.get(Checkpoint, cp_id)
    if not cp:
        raise HTTPException(404, "ایستگاه پیدا نشد")
    db.delete(cp)
    db.commit()


def scan_url(cp: Checkpoint) -> str:
    token = make_qr_token(cp.id, cp.secret, cp.rotating)
    return f"{settings.base_url.rstrip('/')}/scan.html?c={cp.id}&t={token}"


@router.get("/checkpoints/{cp_id}/qr.png")
def checkpoint_qr(cp_id: int, size: int = 10, db: Session = Depends(get_db)):
    cp = db.get(Checkpoint, cp_id)
    if not cp:
        raise HTTPException(404, "ایستگاه پیدا نشد")
    qr = qrcode.QRCode(error_correction=ERROR_CORRECT_M, box_size=min(max(size, 4), 20), border=3)
    qr.add_data(scan_url(cp))
    qr.make(fit=True)
    buf = io.BytesIO()
    qr.make_image(fill_color="#12263A", back_color="white").save(buf, format="PNG")
    return Response(buf.getvalue(), media_type="image/png", headers={"Cache-Control": "no-store"})


# ---------- گزارش‌ها ----------
@router.get("/events/{event_id}/stats")
def stats(event_id: int, db: Session = Depends(get_db)):
    ev = db.get(Event, event_id)
    if not ev:
        raise HTTPException(404, "رویداد پیدا نشد")
    per_cp = db.execute(
        select(Checkpoint.id, Checkpoint.name, func.count(Checkin.id))
        .outerjoin(Checkin, Checkin.checkpoint_id == Checkpoint.id)
        .where(Checkpoint.event_id == event_id)
        .group_by(Checkpoint.id)
        .order_by(Checkpoint.order_no)
    ).all()
    participants = db.scalar(
        select(func.count(func.distinct(Checkin.user_id)))
        .join(Checkpoint, Checkpoint.id == Checkin.checkpoint_id)
        .where(Checkpoint.event_id == event_id)
    )
    total_users = db.scalar(select(func.count(User.id)))
    return {
        "participants": participants or 0,
        "registered_users": total_users or 0,
        "total_scans": sum(r[2] for r in per_cp),
        "per_checkpoint": [{"id": r[0], "name": r[1], "scans": r[2]} for r in per_cp],
        "generated_at": utcnow().isoformat(),
    }


@router.get("/events/{event_id}/export.csv")
def export_csv(event_id: int, db: Session = Depends(get_db)):
    if not db.get(Event, event_id):
        raise HTTPException(404, "رویداد پیدا نشد")
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["رتبه", "شماره دانشجویی", "نام", "امتیاز", "تعداد ایستگاه", "آخرین اسکن (UTC)"])
    for r in leaderboard(db, event_id):
        w.writerow([r["rank"], r["student_id"], r["name"], r["score"], r["count"], r["last_scan"]])
    data = "\ufeff" + buf.getvalue()  # BOM برای نمایش درست فارسی در اکسل
    return StreamingResponse(
        iter([data]), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="leaderboard-{event_id}.csv"'},
    )


# ---------- دانشجویان ----------
def _user_stats(db: Session, ids: list[int], event_id: int | None) -> dict[int, tuple]:
    if not event_id or not ids:
        return {}
    rows = db.execute(
        select(Checkin.user_id, func.count(Checkin.id), func.coalesce(func.sum(Checkpoint.points), 0),
               func.max(Checkin.scanned_at))
        .join(Checkpoint, Checkpoint.id == Checkin.checkpoint_id)
        .where(Checkpoint.event_id == event_id, Checkin.user_id.in_(ids))
        .group_by(Checkin.user_id)
    ).all()
    return {r[0]: (r[1], int(r[2]), r[3]) for r in rows}


def _user_filter(q: str):
    stmt = select(User).where(User.is_admin.is_(False))
    q = normalize_digits(q or "")
    if q:
        stmt = stmt.where(or_(User.name.ilike(f"%{q}%"), User.student_id.like(f"%{q}%")))
    return stmt


@router.get("/users")
def list_users(q: str = "", event_id: int | None = None, limit: int = 25, offset: int = 0,
               db: Session = Depends(get_db)):
    limit, offset = min(max(limit, 1), 200), max(offset, 0)
    base = _user_filter(q)
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    users = db.scalars(base.order_by(User.id.desc()).limit(limit).offset(offset)).all()
    st = _user_stats(db, [u.id for u in users], event_id)
    return {
        "total": total or 0,
        "items": [{
            "id": u.id, "student_id": u.student_id, "name": u.name, "created_at": iso_utc(u.created_at),
            "count": st.get(u.id, (0, 0, None))[0], "score": st.get(u.id, (0, 0, None))[1],
            "last_scan": iso_utc(st[u.id][2]) if u.id in st else None,
        } for u in users],
    }


@router.get("/users/{user_id}")
def user_detail(user_id: int, db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u or u.is_admin:
        raise HTTPException(404, "دانشجو پیدا نشد")
    rows = db.execute(
        select(Event.title, Checkpoint.name, Checkpoint.points, Checkin.scanned_at)
        .join(Checkpoint, Checkpoint.id == Checkin.checkpoint_id)
        .join(Event, Event.id == Checkpoint.event_id)
        .where(Checkin.user_id == user_id)
        .order_by(Checkin.scanned_at.desc())
    ).all()
    return {
        "id": u.id, "student_id": u.student_id, "name": u.name, "created_at": iso_utc(u.created_at),
        "total_points": sum(r[2] for r in rows),
        "checkins": [{"event": r[0], "checkpoint": r[1], "points": r[2], "scanned_at": iso_utc(r[3])} for r in rows],
    }


@router.get("/users.csv")
def users_csv(event_id: int | None = None, db: Session = Depends(get_db)):
    users = db.scalars(select(User).where(User.is_admin.is_(False)).order_by(User.id)).all()
    st = _user_stats(db, [u.id for u in users], event_id)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["شماره دانشجویی", "نام", "تاریخ ثبت‌نام (UTC)", "تعداد ایستگاه", "امتیاز", "آخرین اسکن (UTC)"])
    for u in users:
        c, sc, last = st.get(u.id, (0, 0, None))
        w.writerow([u.student_id, u.name, iso_utc(u.created_at), c, sc, iso_utc(last) if last else ""])
    return StreamingResponse(
        iter(["\ufeff" + buf.getvalue()]), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="students.csv"'},
    )
