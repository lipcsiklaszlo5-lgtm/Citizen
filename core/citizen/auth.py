"""Authentication and sessions. Stdlib only.

Passwords: PBKDF2-HMAC-SHA256 with per-user salt. Session tokens are
random, only their SHA-256 hash is stored, with expiry. Roles come
from the tenant model; unknown roles are refused at creation time.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
import time

ITERATIONS = 200_000
SESSION_TTL_SECONDS = 12 * 3600


class AuthError(Exception):
    pass


def hash_password(password: str) -> str:
    if len(password) < 10:
        raise AuthError("A jelszó legalább 10 karakter legyen.")
    salt = secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return f"pbkdf2${ITERATIONS}${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iterations, salt_hex, hash_hex = stored.split("$")
        derived = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), bytes.fromhex(salt_hex), int(iterations))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(derived.hex(), hash_hex)


class AuthStore:
    def __init__(self, db: sqlite3.Connection, allowed_roles: set[str]):
        self.db = db
        self.allowed_roles = allowed_roles
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS users(
              id TEXT PRIMARY KEY, role TEXT, password_hash TEXT);
            CREATE TABLE IF NOT EXISTS sessions(
              token_hash TEXT PRIMARY KEY, user_id TEXT, expires INTEGER);
            CREATE TABLE IF NOT EXISTS login_attempts(
              user_id TEXT, attempted_at INTEGER, success INTEGER);
            CREATE TABLE IF NOT EXISTS password_resets(
              token_hash TEXT PRIMARY KEY, user_id TEXT, expires INTEGER,
              used INTEGER);
            """)

    def create_user(self, user_id: str, role: str, password: str) -> dict:
        if role not in self.allowed_roles:
            raise AuthError(f"Ismeretlen szerepkör: {role}")
        with self.db:
            if self.db.execute("SELECT 1 FROM users WHERE id=?", (user_id,)).fetchone():
                raise AuthError(f"A felhasználó már létezik: {user_id}")
            self.db.execute("INSERT INTO users VALUES (?,?,?)",
                            (user_id, role, hash_password(password)))
        return {"id": user_id, "role": role}

    def login(self, user_id: str, password: str) -> str:
        now = int(time.time())
        failures = self.db.execute(
            "SELECT COUNT(*) FROM login_attempts WHERE user_id=? "
            "AND success=0 AND attempted_at > ?", (user_id, now - 900)).fetchone()[0]
        if failures >= 5:
            raise AuthError("Túl sok sikertelen bejelentkezés. "
                            "Próbáld újra 15 perc múlva.")
        row = self.db.execute(
            "SELECT role, password_hash FROM users WHERE id=?", (user_id,)).fetchone()
        if row is None or not verify_password(password, row[1]):
            with self.db:
                self.db.execute("INSERT INTO login_attempts VALUES (?,?,0)",
                                (user_id, now))
            raise AuthError("Hibás felhasználónév vagy jelszó.")
        with self.db:
            self.db.execute("INSERT INTO login_attempts VALUES (?,?,1)",
                            (user_id, now))
        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        with self.db:
            self.db.execute("INSERT INTO sessions VALUES (?,?,?)",
                            (token_hash, user_id, int(time.time()) + SESSION_TTL_SECONDS))
        return token

    def authenticate(self, token: str | None) -> dict:
        if not token:
            raise AuthError("Bejelentkezés szükséges.")
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        row = self.db.execute(
            "SELECT s.user_id, s.expires, u.role FROM sessions s "
            "JOIN users u ON u.id = s.user_id WHERE s.token_hash=?",
            (token_hash,)).fetchone()
        if row is None or row[1] < int(time.time()):
            raise AuthError("A munkamenet lejárt, jelentkezz be újra.")
        return {"id": row[0], "role": row[2]}

    def logout(self, token: str) -> None:
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        with self.db:
            self.db.execute("DELETE FROM sessions WHERE token_hash=?", (token_hash,))


    def create_password_reset(self, user_id: str) -> str:
        """Single-use, hashed, 30-minute reset token (admin-issued)."""
        if not self.db.execute("SELECT 1 FROM users WHERE id=?",
                               (user_id,)).fetchone():
            raise AuthError("Ismeretlen felhasználó.")
        token = secrets.token_urlsafe(32)
        with self.db:
            self.db.execute(
                "INSERT INTO password_resets VALUES (?,?,?,0)",
                (hashlib.sha256(token.encode()).hexdigest(), user_id,
                 int(time.time()) + 1800))
        return token

    def reset_password(self, token: str, new_password: str) -> None:
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        row = self.db.execute(
            "SELECT user_id, expires, used FROM password_resets "
            "WHERE token_hash=?", (token_hash,)).fetchone()
        if row is None or row[2] or row[1] < int(time.time()):
            raise AuthError("A visszaállító hivatkozás érvénytelen vagy lejárt.")
        with self.db:
            self.db.execute(
                "UPDATE users SET password_hash=? WHERE id=?",
                (hash_password(new_password), row[0]))
            self.db.execute(
                "UPDATE password_resets SET used=1 WHERE token_hash=?",
                (token_hash,))
            self.db.execute("DELETE FROM sessions WHERE user_id=?", (row[0],))
