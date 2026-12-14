"""HTTP API ir valdymo skydelio tarnavimas.

Kiekviena užklausa yra savarankiška: klientas ir rolė atkuriami iš žetono, nustatymai ir duomenys
skaitomi iš DB, ReviewSyncService sukuriamas užklausai ir po jos išmetamas.
"""

from pathlib import Path
from typing import Dict, Optional

from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .analytics import summarize
from .auth import AuthenticationError, PermissionDeniedError, Principal, Role, TokenService, authenticate
from .club_directory import club_info
from .export import clubs_csv, reviews_csv
from .domain import AccessDeniedError, Coverage, ImportValidationError, Review
from .report_file import parse_reports
from .settings import MAX_COMPLETE_TOLERANCE, TenantSettings
from .sync_service import ReviewSyncService

STATIC_DIR = Path(__file__).resolve().parent / "static"
MAX_REVIEWS_SHOWN = 500


class LoginRequest(BaseModel):
    username: str
    password: str


class SyncRequest(BaseModel):
    csv: str = Field(description="CSV tekstas su antrašte club_id,review_id,rating,published_at,text,...")
    reports: Dict[str, dict] = Field(default_factory=dict, description="Rinkimo ataskaita {klubo_id: {...}}")


class SettingsRequest(BaseModel):
    complete_tolerance: int = Field(ge=0, le=MAX_COMPLETE_TOLERANCE)


def create_app(storage, tenants, tokens: TokenService, clubs=None) -> FastAPI:
    clubs = clubs or {}
    app = FastAPI(title="Sporto klubų atsiliepimų SaaS", version="3.0")
    _register_error_handlers(app)

    def current_user(authorization: Optional[str] = Header(default=None)) -> Principal:
        scheme, _, token = (authorization or "").partition(" ")
        if scheme.lower() != "bearer" or not token:
            raise AuthenticationError("Reikia prisijungti (Authorization: Bearer <žetonas>)")
        principal = tokens.verify(token)
        if principal.tenant_id not in tenants:
            raise AuthenticationError("Žetono klientas nebeegzistuoja")
        return principal

    def require_role(*roles: Role):
        def check(principal: Principal = Depends(current_user)) -> Principal:
            principal.require(*roles)
            return principal
        return check

    readers = require_role(Role.MANAGER, Role.ANALYST)
    managers = require_role(Role.MANAGER)

    def service_for(session, principal: Principal) -> ReviewSyncService:
        tenant = tenants[principal.tenant_id]  # klientas tik iš žetono, ne iš užklausos
        return ReviewSyncService(tenant, session.reviews(tenant.tenant_id), session.settings.get(tenant.tenant_id))

    def selected_clubs(principal: Principal, city: str, club: str):
        """Kliento klubai, atrinkti pagal miestą ir klubą. Svetimas klubas nepatenka (filtras tik siaurina)."""
        own = sorted(tenants[principal.tenant_id].club_ids)
        return [club_id for club_id in own
                if (not city or club_info(clubs, club_id).city == city) and (not club or club_id == club)]

    def reviews_by_club(session, principal: Principal, club_ids):
        service = service_for(session, principal)
        return {club_id: service.reviews(club_id) for club_id in club_ids}

    @app.get("/health")
    def health():
        with storage.session() as session:
            session.settings.get("health-check")
        return {"status": "ok", "database": storage.kind}

    @app.post("/api/login")
    def login(body: LoginRequest):
        with storage.session() as session:
            principal = authenticate(session.users.find(body.username), body.password)
        return {"access_token": tokens.issue(principal), "token_type": "bearer", "username": principal.username,
                "tenant": _tenant_json(tenants[principal.tenant_id]), "role": principal.role.value}

    @app.get("/api/me")
    def me(principal: Principal = Depends(readers)):
        return {"username": principal.username, "role": principal.role.value,
                "tenant": _tenant_json(tenants[principal.tenant_id])}

    @app.get("/api/coverage")
    def coverage(principal: Principal = Depends(readers)):
        with storage.session() as session:
            service = service_for(session, principal)
            items = service.coverage_for_all_clubs()
            settings = session.settings.get(principal.tenant_id)
        return {"complete_tolerance": settings.complete_tolerance,
                "clubs": [_coverage_json(item, club_info(clubs, item.club_id)) for item in items]}

    @app.get("/api/clubs/{club_id}/reviews")
    def reviews(club_id: str, principal: Principal = Depends(readers)):
        with storage.session() as session:
            items = service_for(session, principal).reviews(club_id)
        return {"club_id": club_id, "reviews": [_review_json(item) for item in items]}

    def matching_reviews(principal: Principal, city: str, club: str, rating: Optional[int], q: str):
        """Tie patys filtrai sąrašui ir eksportui. Naujausi pirmi."""
        query = q.strip().lower()
        with storage.session() as session:
            by_club = reviews_by_club(session, principal, selected_clubs(principal, city, club))
        rows = [review for reviews in by_club.values() for review in reviews
                if (rating is None or review.rating == rating)
                and (not query or query in f"{review.text} {review.owner_reply_text}".lower())]
        return sorted(rows, key=lambda review: (review.published_at, review.review_id), reverse=True)

    def club_summary(principal: Principal, city: str):
        with storage.session() as session:
            by_club = reviews_by_club(session, principal, selected_clubs(principal, city, ""))
        return summarize(by_club, clubs)

    @app.get("/api/reviews")
    def filtered_reviews(principal: Principal = Depends(readers), city: str = "", club: str = "",
                         rating: Optional[int] = Query(default=None, ge=1, le=5), q: str = "",
                         limit: int = Query(default=200, ge=1, le=MAX_REVIEWS_SHOWN)):
        rows = matching_reviews(principal, city, club, rating, q)
        return {"total": len(rows), "reviews": [_review_json(review, club_info(clubs, review.club_id))
                                                for review in rows[:limit]]}

    @app.get("/api/export/reviews.csv")
    def export_reviews(principal: Principal = Depends(readers), city: str = "", club: str = "",
                       rating: Optional[int] = Query(default=None, ge=1, le=5), q: str = ""):
        rows = matching_reviews(principal, city, club, rating, q)
        return _csv_response(reviews_csv(rows, clubs), f"atsiliepimai-{principal.tenant_id}.csv")

    @app.get("/api/analytics")
    def analytics(principal: Principal = Depends(readers), city: str = ""):
        return {"city": city or None, **club_summary(principal, city)}

    @app.get("/api/export/clubs.csv")
    def export_clubs(principal: Principal = Depends(readers), city: str = ""):
        return _csv_response(clubs_csv(club_summary(principal, city)["clubs"]), f"klubu-palyginimas-{principal.tenant_id}.csv")

    @app.post("/api/sync")
    def sync(body: SyncRequest, principal: Principal = Depends(managers)):
        reports = parse_reports(body.reports)
        with storage.session() as session:
            result = service_for(session, principal).sync(body.csv.splitlines(keepends=True), reports)
        return {"received": result.received,
                "coverage": [_coverage_json(item, club_info(clubs, item.club_id)) for item in result.coverage]}

    @app.get("/api/settings")
    def get_settings(principal: Principal = Depends(managers)):
        with storage.session() as session:
            return {"complete_tolerance": session.settings.get(principal.tenant_id).complete_tolerance}

    @app.put("/api/settings")
    def put_settings(body: SettingsRequest, principal: Principal = Depends(managers)):
        settings = TenantSettings(body.complete_tolerance)
        with storage.session() as session:
            session.settings.save(principal.tenant_id, settings)
        return {"complete_tolerance": settings.complete_tolerance}

    if STATIC_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

        @app.get("/", include_in_schema=False)
        def dashboard():
            return FileResponse(STATIC_DIR / "index.html")

    return app


def _register_error_handlers(app: FastAPI) -> None:
    def handler(status: int):
        async def respond(request: Request, error: Exception):
            body = {"detail": str(error)}
            if isinstance(error, ImportValidationError):
                body["line"] = error.line_number
            headers = {"WWW-Authenticate": "Bearer"} if status == 401 else None
            return JSONResponse(body, status_code=status, headers=headers)
        return respond

    app.add_exception_handler(AuthenticationError, handler(401))
    app.add_exception_handler(PermissionDeniedError, handler(403))
    app.add_exception_handler(AccessDeniedError, handler(403))
    app.add_exception_handler(ImportValidationError, handler(422))
    app.add_exception_handler(ValueError, handler(422))


def _csv_response(text: str, filename: str) -> Response:
    return Response(text, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def _tenant_json(tenant):
    return {"id": tenant.tenant_id, "name": tenant.name}


def _coverage_json(item: Coverage, info=None):
    body = {"club_id": item.club_id, "status": item.status.value, "stored": item.stored,
            "displayed": item.displayed, "missing": item.missing, "shortened": item.shortened}
    if info:
        body.update(name=info.name, address=info.address, city=info.city)
    return body


def _review_json(item: Review, info=None):
    body = {"review_id": item.review_id, "rating": item.rating, "published_at": item.published_at,
            "text": item.text, "author": item.author, "owner_reply_text": item.owner_reply_text}
    if info:
        body.update(club_id=item.club_id, club_name=info.name, city=info.city)
    return body
