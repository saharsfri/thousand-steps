import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from .config import settings
from .database import Base, SessionLocal, engine
from .models import User
from .routers import admin, auth, events, scan
from .security import hash_password


log = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.secret_key == "change-me-in-production":
        log.warning("SECRET_KEY مقدار پیش‌فرض دارد؛ قبل از انتشار در .env تغییرش دهید.")
    if settings.admin_password == "admin1234":
        log.warning("رمز ادمین مقدار پیش‌فرض (admin1234) است؛ قبل از انتشار در .env تغییرش دهید.")
    Base.metadata.create_all(engine)
    # ساخت خودکار حساب مدیر در اولین اجرا
    with SessionLocal() as db:
        if not db.scalar(select(User).where(User.student_id == settings.admin_student_id)):
            db.add(User(student_id=settings.admin_student_id, name="مدیر مسابقه",
                        password_hash=hash_password(settings.admin_password), is_admin=True))
            db.commit()
    yield


app = FastAPI(title="مسابقه هزار قدم", description="ثبت مشارکت پیاده‌روی با QR — کانون سبک زندگی هوشمند",
              lifespan=lifespan)

app.include_router(auth.router)
app.include_router(events.router)
app.include_router(scan.router)
app.include_router(admin.router)


@app.get("/api/health", tags=["meta"])
def health():
    return {"status": "ok"}


# فرانت‌اند ساده (HTML/JS) — باید آخرین mount باشد
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="static")
