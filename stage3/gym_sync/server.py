"""API paleidimo taškas: visa konfigūracija iš aplinkos kintamųjų.

Paleidimas: uvicorn --factory gym_sync.server:build_app
"""

import os
from pathlib import Path

from .api import create_app
from .auth import TokenService
from .club_directory import load_club_directory
from .storage import storage_from_url
from .tenants import load_tenants

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def config_from_env(environ=os.environ):
    secret = environ.get("AUTH_SECRET")
    if not secret:
        raise RuntimeError("Nenustatytas AUTH_SECRET aplinkos kintamasis")
    return {
        "storage": storage_from_url(environ.get("DATABASE_URL", f"sqlite:///{PROJECT_ROOT / 'data' / 'api.sqlite3'}")),
        "tenants": load_tenants(environ.get("GYM_SYNC_TENANTS", PROJECT_ROOT / "config" / "tenants.json")),
        "tokens": TokenService(secret, int(environ.get("TOKEN_TTL_MINUTES", "60"))),
        "clubs": load_club_directory(environ.get("GYM_SYNC_CLUBS", PROJECT_ROOT / "config" / "clubs.json")),
    }


def build_app():
    config = config_from_env()
    config["storage"].create_schema()
    return create_app(**config)

