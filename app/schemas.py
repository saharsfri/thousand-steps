from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator, model_validator

from .utils import iso_utc, normalize_digits, to_naive_utc


class RegisterIn(BaseModel):
    student_id: str = Field(min_length=4, max_length=20, pattern=r"^[0-9A-Za-z_]+$")
    name: str = Field(min_length=2, max_length=80)
    password: str = Field(min_length=6, max_length=100)

    @field_validator("student_id", mode="before")
    @classmethod
    def _digits(cls, v):
        return normalize_digits(v) if isinstance(v, str) else v


class LoginIn(BaseModel):
    student_id: str
    password: str

    @field_validator("student_id", mode="before")
    @classmethod
    def _digits(cls, v):
        return normalize_digits(v) if isinstance(v, str) else v


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    name: str
    is_admin: bool


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    student_id: str
    name: str
    is_admin: bool


class EventIn(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    start_at: datetime
    end_at: datetime
    min_gap_seconds: int = Field(default=20, ge=0, le=3600)
    enforce_order: bool = False
    is_active: bool = True

    @field_validator("start_at", "end_at")
    @classmethod
    def _utc(cls, v):
        return to_naive_utc(v)

    @model_validator(mode="after")
    def _range(self):
        if self.end_at <= self.start_at:
            raise ValueError("زمان پایان باید بعد از شروع باشد")
        return self


class EventPatch(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=120)
    start_at: datetime | None = None
    end_at: datetime | None = None
    min_gap_seconds: int | None = Field(default=None, ge=0, le=3600)
    enforce_order: bool | None = None
    is_active: bool | None = None

    @field_validator("start_at", "end_at")
    @classmethod
    def _utc(cls, v):
        return to_naive_utc(v) if v else v


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    start_at: datetime
    end_at: datetime
    is_active: bool
    min_gap_seconds: int
    enforce_order: bool

    @field_serializer("start_at", "end_at")
    def _ser(self, v: datetime):
        return iso_utc(v)


class CheckpointIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    order_no: int = Field(default=1, ge=1)
    points: int = Field(default=100, ge=1, le=100000)
    rotating: bool = False


class CheckpointOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    event_id: int
    name: str
    order_no: int
    points: int
    rotating: bool


class ScanIn(BaseModel):
    checkpoint_id: int
    token: str = Field(min_length=1, max_length=64)
