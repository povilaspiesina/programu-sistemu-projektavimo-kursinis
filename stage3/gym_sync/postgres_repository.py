"""PostgreSQL saugykla (API konteineryje ir debesyje).

Įgyvendina tas pačias sąsajas kaip SQLite saugykla (repository.py), todėl ReviewSyncService nekeičiamas.
Skiriasi tik SQL dialektas: %s vietoje ?, ON CONFLICT vietoje INSERT OR REPLACE.
"""

from contextlib import contextmanager

import psycopg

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
    displayed_review_count INTEGER CHECK (displayed_review_count >= 0),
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


def connect(url: str) -> psycopg.Connection:
    return psycopg.connect(url, autocommit=True)


def create_schema(connection: psycopg.Connection) -> None:
    connection.execute(SCHEMA)


class PostgresReviewRepository:
    def __init__(self, connection: psycopg.Connection, tenant_id: str):
        self._db = connection
        self._tenant_id = tenant_id

    @contextmanager
    def transaction(self):
        with self._db.transaction():
            yield

    def find(self, club_id, review_id):
        row = self._db.execute(
            f"SELECT {REVIEW_COLUMNS} FROM reviews WHERE tenant_id = %s AND club_id = %s AND review_id = %s",
            (self._tenant_id, club_id, review_id),
        ).fetchone()
        return Review(*row) if row else None

    def save(self, review):
        self._db.execute(
            f"INSERT INTO reviews (tenant_id, {REVIEW_COLUMNS}) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (tenant_id, club_id, review_id) DO UPDATE SET rating = EXCLUDED.rating, "
            "published_at = EXCLUDED.published_at, text = EXCLUDED.text, author = EXCLUDED.author, "
            "owner_reply_text = EXCLUDED.owner_reply_text",
            (self._tenant_id, review.club_id, review.review_id, review.rating, review.published_at,
             review.text, review.author, review.owner_reply_text),
        )

    def list_by_club(self, club_id):
        rows = self._db.execute(
            f"SELECT {REVIEW_COLUMNS} FROM reviews WHERE tenant_id = %s AND club_id = %s "
            "ORDER BY published_at DESC, review_id",
            (self._tenant_id, club_id),
        ).fetchall()
        return [Review(*row) for row in rows]

    def save_report(self, club_id, report):
        self._db.execute(
            "INSERT INTO collection_reports (tenant_id, club_id, displayed_review_count, last_error, checked_at) "
            "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (tenant_id, club_id) DO UPDATE SET "
            "displayed_review_count = EXCLUDED.displayed_review_count, last_error = EXCLUDED.last_error, "
            "checked_at = EXCLUDED.checked_at",
            (self._tenant_id, club_id, report.displayed_review_count, report.last_error, report.checked_at),
        )

    def find_report(self, club_id):
        row = self._db.execute(
            "SELECT displayed_review_count, last_error, checked_at FROM collection_reports "
            "WHERE tenant_id = %s AND club_id = %s",
            (self._tenant_id, club_id),
        ).fetchone()
        return CollectionReport(*row) if row else CollectionReport()


class PostgresSettingsRepository:
    def __init__(self, connection: psycopg.Connection):
        self._db = connection

    def get(self, tenant_id):
        row = self._db.execute("SELECT complete_tolerance FROM tenant_settings WHERE tenant_id = %s",
                               (tenant_id,)).fetchone()
        return TenantSettings(row[0]) if row else TenantSettings()

    def save(self, tenant_id, settings):
        self._db.execute(
            "INSERT INTO tenant_settings (tenant_id, complete_tolerance) VALUES (%s, %s) "
            "ON CONFLICT (tenant_id) DO UPDATE SET complete_tolerance = EXCLUDED.complete_tolerance",
            (tenant_id, settings.complete_tolerance),
        )


class PostgresUserRepository:
    def __init__(self, connection: psycopg.Connection):
        self._db = connection

    def find(self, username):
        row = self._db.execute("SELECT username, password_hash, tenant_id, role FROM users WHERE username = %s",
                               (username,)).fetchone()
        return User(row[0], row[1], row[2], Role(row[3])) if row else None

    def save(self, user):
        self._db.execute(
            "INSERT INTO users (username, password_hash, tenant_id, role) VALUES (%s, %s, %s, %s) "
            "ON CONFLICT (username) DO UPDATE SET password_hash = EXCLUDED.password_hash, "
            "tenant_id = EXCLUDED.tenant_id, role = EXCLUDED.role",
            (user.username, user.password_hash, user.tenant_id, user.role.value),
        )
