import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..deps import current_user
from ..models import Checkin, Checkpoint, Event, User
from ..schemas import ScanIn
from ..security import verify_qr_token
from ..services import leaderboard
from ..utils import utcnow

router = APIRouter(prefix="/api", tags=["scan"])

# محدودسازی نرخ در حافظه‌ی همین پردازش (برای چند worker از Redis استفاده کنید)
_hits: dict[int, deque] = defaultdict(deque)


def _rate_limit(user_id: int):
    now, q = time.time(), _hits[user_id]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= settings.scan_rate_limit:
        raise HTTPException(429, "درخواست‌های اسکن بیش از حد است؛ کمی صبر کنید")
    q.append(now)


@router.post("/scan")
def scan(body: ScanIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _rate_limit(user.id)

    cp = db.get(Checkpoint, body.checkpoint_id)
    if not cp or not verify_qr_token(cp.id, cp.secret, cp.rotating, body.token):
        msg = "این QR منقضی شده؛ دوباره اسکن کنید" if cp and cp.rotating else "QR نامعتبر است"
        raise HTTPException(400, msg)

    event: Event = cp.event
    now = utcnow()
    if not event.is_active or not (event.start_at <= now <= event.end_at):
        raise HTTPException(400, "مسابقه در حال حاضر فعال نیست")

    done_ids = set(
        db.scalars(
            select(Checkin.checkpoint_id)
            .join(Checkpoint, Checkpoint.id == Checkin.checkpoint_id)
            .where(Checkin.user_id == user.id, Checkpoint.event_id == event.id)
        )
    )
    if cp.id in done_ids:
        raise HTTPException(409, f"ایستگاه «{cp.name}» را قبلاً ثبت کرده‌اید")

    # حداقل فاصله‌ی زمانی از آخرین اسکن
    last = db.scalar(
        select(func.max(Checkin.scanned_at))
        .join(Checkpoint, Checkpoint.id == Checkin.checkpoint_id)
        .where(Checkin.user_id == user.id, Checkpoint.event_id == event.id)
    )
    if last:
        wait = event.min_gap_seconds - (now - last).total_seconds()
        if wait > 0:
            raise HTTPException(429, f"فاصله‌ی اسکن‌ها خیلی کم است؛ {int(wait) + 1} ثانیه دیگر تلاش کنید")

    # ترتیب اجباری
    if event.enforce_order:
        nxt = next((c for c in event.checkpoints if c.id not in done_ids), None)
        if nxt and nxt.id != cp.id:
            raise HTTPException(400, f"ایستگاه بعدی شما «{nxt.name}» است")

    db.add(Checkin(user_id=user.id, checkpoint_id=cp.id, scanned_at=now))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, f"ایستگاه «{cp.name}» را قبلاً ثبت کرده‌اید")

    board = leaderboard(db, event.id)
    mine = next((r for r in board if r["user_id"] == user.id), None)
    done = len(done_ids) + 1
    return {
        "ok": True,
        "checkpoint": cp.name,
        "points": cp.points,
        "total_score": mine["score"] if mine else cp.points,
        "rank": mine["rank"] if mine else None,
        "done": done,
        "total": len(event.checkpoints),
        "finished": done >= len(event.checkpoints),
        "event_title": event.title,
    }
