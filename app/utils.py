from datetime import datetime, timezone

_PERSIAN = "۰۱۲۳۴۵۶۷۸۹"
_ARABIC = "٠١٢٣٤٥٦٧٨٩"
_TABLE = {ord(c): str(i) for i, c in enumerate(_PERSIAN)} | {ord(c): str(i) for i, c in enumerate(_ARABIC)}


def utcnow() -> datetime:
    """زمان UTC بدون tzinfo (همه‌ی زمان‌ها در دیتابیس به همین شکل ذخیره می‌شوند)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def to_naive_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


def iso_utc(dt: datetime) -> str:
    return dt.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")


def normalize_digits(s: str) -> str:
    """تبدیل ارقام فارسی و عربی به انگلیسی (برای شماره دانشجویی)."""
    return s.translate(_TABLE).strip()
