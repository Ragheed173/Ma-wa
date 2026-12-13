"""Admin/reviewer accounts. Passwords are stored only as salted scrypt hashes (werkzeug)."""
from __future__ import annotations

from werkzeug.security import check_password_hash, generate_password_hash

from . import audit

ROLES = {"admin", "reviewer"}
MIN_PASSWORD = 12
_DUMMY = generate_password_hash("dummy-password-for-timing")


class UserError(ValueError):
    pass


def create_user(db, username: str, password: str, role: str) -> None:
    if role not in ROLES:
        raise UserError(f"role must be one of {sorted(ROLES)}")
    if not username or len(password) < MIN_PASSWORD:
        raise UserError(f"password must have at least {MIN_PASSWORD} characters")
    db.users.insert_one({"username": username.lower(), "password_hash": generate_password_hash(password),
                         "role": role, "created_at": audit.utcnow(), "active": True})


def authenticate(db, username: str, password: str):
    user = db.users.find_one({"username": (username or "").lower(), "active": True})
    if user is None:
        check_password_hash(_DUMMY, password or "")  # keep timing similar for unknown users
        return None
    return user if check_password_hash(user["password_hash"], password or "") else None
