from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import current_user
from ..models import Checkin, Checkpoint, Event, User
from ..schemas import EventOut
from ..services import leaderboard, mask_student_id
from ..utils import iso_utc, utcnow

router = APIRouter(prefix="/api", tags=["events"])


def _active_event(db: Session) -> Event | None:
    return db.scalar(select(Event).where(Event.is_active.is_(True)).order_by(Event.id.desc()))


@router.get("/events/active")
def active_event(db: Session = Depends(get_db)):
    ev = _active_event(db)
    if not ev:
        return None
    now = utcnow()
    state = "upcoming" if now < ev.start_at else "ended" if now > ev.end_at else "running"
    return {**EventOut.model_validate(ev).model_dump(), "state": state, "checkpoint_count": len(ev.checkpoints),
            "total_points": sum(c.points for c in ev.checkpoints), "now": iso_utc(now)}


@router.get("/events/{event_id}/leaderboard")
def event_leaderboard(event_id: int, limit: int = 20, db: Session = Depends(get_db)):
    if not db.get(Event, event_id):
        raise HTTPException(404, "رویداد پیدا نشد")
    rows = leaderboard(db, event_id, limit=min(max(limit, 1), 100))
    return [{"rank": r["rank"], "name": r["name"], "student_id": mask_student_id(r["student_id"]),
             "score": r["score"], "count": r["count"]} for r in rows]


@router.get("/me/progress")
def my_progress(event_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    ev = db.get(Event, event_id)
    if not ev:
        raise HTTPException(404, "رویداد پیدا نشد")
    done = {
        cid: at
        for cid, at in db.execute(
            select(Checkin.checkpoint_id, Checkin.scanned_at)
            .join(Checkpoint, Checkpoint.id == Checkin.checkpoint_id)
            .where(Checkin.user_id == user.id, Checkpoint.event_id == ev.id)
        )
    }
    cps = [{"id": c.id, "name": c.name, "order_no": c.order_no, "points": c.points,
            "done": c.id in done, "scanned_at": iso_utc(done[c.id]) if c.id in done else None}
           for c in ev.checkpoints]
    mine = next((r for r in leaderboard(db, ev.id) if r["user_id"] == user.id), None)
    return {"checkpoints": cps, "score": mine["score"] if mine else 0, "rank": mine["rank"] if mine else None,
            "done": len(done), "total": len(cps)}
