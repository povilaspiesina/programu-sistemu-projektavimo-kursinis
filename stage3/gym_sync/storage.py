"""Saugyklos pasirinkimas pagal DATABASE_URL ir vienos užklausos DB sesija.

API kiekvienai užklausai atidaro naują sesiją ir po atsakymo ją uždaro, todėl tarp užklausų
proceso atmintyje nelieka jokių duomenų – visa būsena yra duomenų bazėje.
"""

import threading
from contextlib import contextmanager
from typing import Iterator

from . import postgres_repository as pg
from .repository import (SqliteReviewRepository, SqliteSettingsRepository, SqliteUserRepository,
                         open_database)


class Session:
    """Vienos užklausos saugyklos: atsiliepimai (tik vieno kliento), nustatymai ir naudotojai."""

    def __init__(self, review_factory, settings, users):
        self._review_factory = review_factory
        self.settings = settings
        self.users = users

    def reviews(self, tenant_id: str):
        return self._review_factory(tenant_id)


class PostgresStorage:
    kind = "postgresql"

    def __init__(self, url: str):
        self._url = url

    def create_schema(self) -> None:
        with pg.connect(self._url) as connection:
            pg.create_schema(connection)

    def close(self) -> None:
        pass  # jungtys atidaromos ir uždaromos kiekvienai užklausai

    @contextmanager
    def session(self) -> Iterator[Session]:
        with pg.connect(self._url) as connection:
            yield Session(lambda tenant_id: pg.PostgresReviewRepository(connection, tenant_id),
                          pg.PostgresSettingsRepository(connection), pg.PostgresUserRepository(connection))


class SqliteStorage:
    """Vietiniam bandymui be Docker ir testams. Viena jungtis, todėl prieiga sinchronizuojama užraktu."""

    kind = "sqlite"

    def __init__(self, path=":memory:"):
        self._connection = open_database(path)
        self._lock = threading.Lock()

    def create_schema(self) -> None:
        pass  # open_database jau sukuria schemą

    def close(self) -> None:
        self._connection.close()

    @contextmanager
    def session(self) -> Iterator[Session]:
        with self._lock:
            db = self._connection
            yield Session(lambda tenant_id: SqliteReviewRepository(db, tenant_id),
                          SqliteSettingsRepository(db), SqliteUserRepository(db))


def storage_from_url(url: str):
    if url.startswith(("postgres://", "postgresql://")):
        return PostgresStorage(url)
    if url.startswith("sqlite:///"):
        return SqliteStorage(url[len("sqlite:///"):])
    raise ValueError("DATABASE_URL turi prasidėti postgresql:// arba sqlite:///")
