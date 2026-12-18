from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import current_user
from ..models import User
from ..schemas import LoginIn, RegisterIn, TokenOut, UserOut
from ..security import create_access_token, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _token_out(user: User) -> TokenOut:
    return TokenOut(access_token=create_access_token(user.id), name=user.name, is_admin=user.is_admin)


@router.post("/register", response_model=TokenOut, status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.student_id == body.student_id)):
        raise HTTPException(409, "این شماره دانشجویی قبلاً ثبت‌نام کرده است")
    user = User(student_id=body.student_id, name=body.name.strip(), password_hash=hash_password(body.password))
    db.add(user)
    db.commit()
    return _token_out(user)


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.student_id == body.student_id))
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "شماره دانشجویی یا رمز عبور درست نیست")
    return _token_out(user)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user
