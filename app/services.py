"""منطق مشترک: جدول امتیازات و رتبه."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import Checkin, Checkpoint, User
from .utils import iso_utc


def leaderboard(db: Session, event_id: int, limit: int | None = None) -> list[dict]:
    score = func.coalesce(func.sum(Checkpoint.points), 0).label("score")
    last = func.max(Checkin.scanned_at).label("last")
    q = (
        select(User.id, User.student_id, User.name, score, func.count(Checkin.id).label("count"), last)
        .join(Checkin, Checkin.user_id == User.id)
        .join(Checkpoint, Checkpoint.id == Checkin.checkpoint_id)
        .where(Checkpoint.event_id == event_id)
        .group_by(User.id)
        # امتیاز برابر؟ هرکس زودتر به آن امتیاز رسیده بالاتر است
        .order_by(score.desc(), last.asc())
    )
    if limit:
        q = q.limit(limit)
    rows = db.execute(q).all()
    return [
        {
            "rank": i + 1,
            "user_id": r.id,
            "student_id": r.student_id,
            "name": r.name,
            "score": int(r.score),
            "count": r.count,
            "last_scan": iso_utc(r.last),
        }
        for i, r in enumerate(rows)
    ]


def mask_student_id(sid: str) -> str:
    """نمایش عمومی: فقط سه رقم آخر."""
    return "•" * max(len(sid) - 3, 0) + sid[-3:]
