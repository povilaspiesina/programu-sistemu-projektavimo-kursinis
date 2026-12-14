"""SQLite saugykla (CLI ir testai). Atsiliepimų objektas dirba tik su vieno kliento (tenant_id) duomenimis."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import List, Optional, Protocol

from .auth import Role, User
from .domain import CollectionReport, Review
from .settings import TenantSettings

SCHEMA = """
CREATE TABLE IF NOT EXISTS reviews (
    tenant_id TEXT NOT NULL,
    club_id TEXT NOT NULL,
    review_id TEXT NOT NULL,
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    published_at TEXT NOT NULL,
    text TEXT NOT NULL,
    author TEXT NOT NULL DEFAULT '',
    owner_reply_text TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (tenant_id, club_id, review_id)
);
CREATE TABLE IF NOT EXISTS collection_reports (
    tenant_id TEXT NOT NULL,
    club_id TEXT NOT NULL,
    displayed_review_count INTEGER,
    last_error TEXT,
    checked_at TEXT,
    PRIMARY KEY (tenant_id, club_id)
);
CREATE TABLE IF NOT EXISTS users (
    username TEXT PRIMARY KEY,
    password_hash TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('manager', 'analyst'))
);
CREATE TABLE IF NOT EXISTS tenant_settings (
    tenant_id TEXT PRIMARY KEY,
    complete_tolerance INTEGER NOT NULL DEFAULT 0 CHECK (complete_tolerance >= 0)
);
"""

REVIEW_COLUMNS = "club_id, review_id, rating, published_at, text, author, owner_reply_text"


class ReviewRepository(Protocol):
    """Abstrakcija, nuo kurios priklauso sinchronizavimo paslauga (DIP)."""

    def transaction(self): ...
    def find(self, club_id: str, review_id: str) -> Optional[Review]: ...
    def save(self, review: Review) -> None: ...
    def list_by_club(self, club_id: str) -> List[Review]: ...
    def save_report(self, club_id: str, report: CollectionReport) -> None: ...
    def find_report(self, club_id: str) -> CollectionReport: ...


class SettingsRepository(Protocol):
    def get(self, tenant_id: str) -> TenantSettings: ...
    def save(self, tenant_id: str, settings: TenantSettings) -> None: ...


class UserRepository(Protocol):
    def find(self, username: str) -> Optional[User]: ...
    def save(self, user: User) -> None: ...


def open_database(path) -> sqlite3.Connection:
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, check_same_thread=False)
    connection.executescript(SCHEMA)
    return connection


class SqliteReviewRepository:
    def __init__(self, connection: sqlite3.Connection, tenant_id: str):
        self._db = connection
        self._tenant_id = tenant_id

    @contextmanager
    def transaction(self):
        with self._db:
            yield

    def find(self, club_id, review_id):
        row = self._db.execute(
            f"SELECT {REVIEW_COLUMNS} FROM reviews WHERE tenant_id = ? AND club_id = ? AND review_id = ?",
            (self._tenant_id, club_id, review_id),
        ).fetchone()
        return Review(*row) if row else None

    def save(self, review):
        self._db.execute(
            f"INSERT OR REPLACE INTO reviews (tenant_id, {REVIEW_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (self._tenant_id, review.club_id, review.review_id, review.rating, review.published_at,
             review.text, review.author, review.owner_reply_text),
        )

    def list_by_club(self, club_id):
        rows = self._db.execute(
            f"SELECT {REVIEW_COLUMNS} FROM reviews WHERE tenant_id = ? AND club_id = ? "
            "ORDER BY published_at DESC, review_id",
            (self._tenant_id, club_id),
        )
        return [Review(*row) for row in rows]

    def save_report(self, club_id, report):
        self._db.execute(
            "INSERT OR REPLACE INTO collection_reports "
            "(tenant_id, club_id, displayed_review_count, last_error, checked_at) VALUES (?, ?, ?, ?, ?)",
            (self._tenant_id, club_id, report.displayed_review_count, report.last_error, report.checked_at),
        )

    def find_report(self, club_id):
        row = self._db.execute(
            "SELECT displayed_review_count, last_error, checked_at FROM collection_reports "
            "WHERE tenant_id = ? AND club_id = ?",
            (self._tenant_id, club_id),
        ).fetchone()
        return CollectionReport(*row) if row else CollectionReport()


class SqliteSettingsRepository:
    def __init__(self, connection: sqlite3.Connection):
        self._db = connection

    def get(self, tenant_id):
        row = self._db.execute("SELECT complete_tolerance FROM tenant_settings WHERE tenant_id = ?",
                               (tenant_id,)).fetchone()
        return TenantSettings(row[0]) if row else TenantSettings()

    def save(self, tenant_id, settings):
        with self._db:
            self._db.execute("INSERT OR REPLACE INTO tenant_settings (tenant_id, complete_tolerance) VALUES (?, ?)",
                             (tenant_id, settings.complete_tolerance))


class SqliteUserRepository:
    def __init__(self, connection: sqlite3.Connection):
        self._db = connection

    def find(self, username):
        row = self._db.execute("SELECT username, password_hash, tenant_id, role FROM users WHERE username = ?",
                               (username,)).fetchone()
        return User(row[0], row[1], row[2], Role(row[3])) if row else None

    def save(self, user):
        with self._db:
            self._db.execute("INSERT OR REPLACE INTO users (username, password_hash, tenant_id, role) "
                             "VALUES (?, ?, ?, ?)", (user.username, user.password_hash, user.tenant_id, user.role.value))
