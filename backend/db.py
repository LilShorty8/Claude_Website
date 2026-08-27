"""
backend/db.py — SQLite storage for businesses, leads, chat messages, bookings.

One multi-tenant database keyed by business_id (a slug). Plain sqlite3 from the
standard library; no ORM. Connections are per-call and short-lived, which is the
safe pattern for SQLite under a threaded server.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from config import DATABASE_PATH

_SCHEMA = """
CREATE TABLE IF NOT EXISTS businesses (
    id            TEXT PRIMARY KEY,          -- slug, matches the site folder
    name          TEXT NOT NULL,
    phone         TEXT,
    email         TEXT,                      -- where lead notifications go
    address       TEXT,
    hours         TEXT,
    services      TEXT,                      -- freeform, fed to the receptionist
    faq           TEXT,                      -- freeform Q&A, fed to the receptionist
    password_hash TEXT,                      -- for the owner dashboard login
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS leads (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    business_id TEXT NOT NULL,
    name        TEXT,
    phone       TEXT,
    email       TEXT,
    detail      TEXT,
    source      TEXT NOT NULL DEFAULT 'form', -- form | chat | booking
    status      TEXT NOT NULL DEFAULT 'new',  -- new | contacted | won | lost
    created_at  TEXT NOT NULL,
    FOREIGN KEY (business_id) REFERENCES businesses(id)
);

CREATE TABLE IF NOT EXISTS messages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    business_id TEXT NOT NULL,
    session_id  TEXT NOT NULL,
    role        TEXT NOT NULL,                -- user | assistant
    content     TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    FOREIGN KEY (business_id) REFERENCES businesses(id)
);

CREATE TABLE IF NOT EXISTS bookings (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    business_id TEXT NOT NULL,
    name        TEXT,
    phone       TEXT,
    service     TEXT,
    slot_start  TEXT NOT NULL,                -- ISO datetime requested
    notes       TEXT,
    status      TEXT NOT NULL DEFAULT 'requested', -- requested | confirmed | cancelled
    created_at  TEXT NOT NULL,
    FOREIGN KEY (business_id) REFERENCES businesses(id)
);

CREATE INDEX IF NOT EXISTS idx_leads_business    ON leads(business_id, created_at);
CREATE INDEX IF NOT EXISTS idx_messages_session  ON messages(business_id, session_id, id);
CREATE INDEX IF NOT EXISTS idx_bookings_business ON bookings(business_id, slot_start);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def connect() -> sqlite3.Connection:
    Path(DATABASE_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    with connect() as conn:
        conn.executescript(_SCHEMA)


# --- password hashing (PBKDF2; no external deps) ---------------------------

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000)
    return f"{salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: Optional[str]) -> bool:
    if not stored or "$" not in stored:
        return False
    salt_hex, dk_hex = stored.split("$", 1)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), 200_000)
    return hmac.compare_digest(dk.hex(), dk_hex)


# --- businesses ------------------------------------------------------------

def upsert_business(
    business_id: str,
    name: str,
    *,
    phone: str = "",
    email: str = "",
    address: str = "",
    hours: str = "",
    services: str = "",
    faq: str = "",
    password: Optional[str] = None,
) -> None:
    """Insert or update a business. Only sets the password if one is provided."""
    with connect() as conn:
        existing = conn.execute(
            "SELECT password_hash FROM businesses WHERE id = ?", (business_id,)
        ).fetchone()
        pw_hash = existing["password_hash"] if existing else None
        if password:
            pw_hash = hash_password(password)
        if existing:
            conn.execute(
                """UPDATE businesses
                   SET name=?, phone=?, email=?, address=?, hours=?, services=?,
                       faq=?, password_hash=?
                   WHERE id=?""",
                (name, phone, email, address, hours, services, faq, pw_hash, business_id),
            )
        else:
            conn.execute(
                """INSERT INTO businesses
                   (id, name, phone, email, address, hours, services, faq,
                    password_hash, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (business_id, name, phone, email, address, hours, services, faq,
                 pw_hash, _now()),
            )


def get_business(business_id: str) -> Optional[dict[str, Any]]:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM businesses WHERE id = ?", (business_id,)
        ).fetchone()
        return dict(row) if row else None


# --- leads -----------------------------------------------------------------

def add_lead(
    business_id: str,
    *,
    name: str = "",
    phone: str = "",
    email: str = "",
    detail: str = "",
    source: str = "form",
) -> int:
    with connect() as conn:
        cur = conn.execute(
            """INSERT INTO leads (business_id, name, phone, email, detail, source, created_at)
               VALUES (?,?,?,?,?,?,?)""",
            (business_id, name, phone, email, detail, source, _now()),
        )
        return int(cur.lastrowid)


def list_leads(business_id: str, limit: int = 200) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM leads WHERE business_id=? ORDER BY id DESC LIMIT ?",
            (business_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]


def set_lead_status(business_id: str, lead_id: int, status: str) -> None:
    with connect() as conn:
        conn.execute(
            "UPDATE leads SET status=? WHERE id=? AND business_id=?",
            (status, lead_id, business_id),
        )


# --- messages (chat transcripts) -------------------------------------------

def add_message(business_id: str, session_id: str, role: str, content: str) -> None:
    with connect() as conn:
        conn.execute(
            """INSERT INTO messages (business_id, session_id, role, content, created_at)
               VALUES (?,?,?,?,?)""",
            (business_id, session_id, role, content, _now()),
        )


def get_session_messages(business_id: str, session_id: str, limit: int = 40) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            """SELECT role, content FROM messages
               WHERE business_id=? AND session_id=? ORDER BY id ASC LIMIT ?""",
            (business_id, session_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]


def list_recent_sessions(business_id: str, limit: int = 50) -> list[dict[str, Any]]:
    """Latest message per chat session, for the dashboard."""
    with connect() as conn:
        rows = conn.execute(
            """SELECT session_id,
                      MAX(created_at) AS last_at,
                      COUNT(*)        AS turns
               FROM messages WHERE business_id=?
               GROUP BY session_id ORDER BY last_at DESC LIMIT ?""",
            (business_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]


# --- bookings --------------------------------------------------------------

def add_booking(
    business_id: str,
    *,
    name: str = "",
    phone: str = "",
    service: str = "",
    slot_start: str = "",
    notes: str = "",
) -> int:
    with connect() as conn:
        cur = conn.execute(
            """INSERT INTO bookings (business_id, name, phone, service, slot_start, notes, created_at)
               VALUES (?,?,?,?,?,?,?)""",
            (business_id, name, phone, service, slot_start, notes, _now()),
        )
        return int(cur.lastrowid)


def list_bookings(business_id: str, limit: int = 200) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM bookings WHERE business_id=? ORDER BY slot_start DESC LIMIT ?",
            (business_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]


def booked_slots(business_id: str) -> set[str]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT slot_start FROM bookings WHERE business_id=? AND status!='cancelled'",
            (business_id,),
        ).fetchall()
        return {r["slot_start"] for r in rows}
