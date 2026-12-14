"""Pagrindinis modulis: sinchronizuoja atsiliepimus su archyvu ir nustato klubo aprėptį."""

from dataclasses import dataclass
from typing import Dict, Iterable, List

from .csv_parser import ReviewCsvParser
from .domain import AccessDeniedError, CollectionReport, Coverage, Review, classify_coverage, is_shortened, merge_review
from .repository import ReviewRepository
from .settings import TenantSettings
from .tenants import Tenant


@dataclass(frozen=True)
class SyncResult:
    received: int
    coverage: List[Coverage]


class ReviewSyncService:
    """Priklausomybės (klientas, saugykla ir kliento nustatymai) perduodamos per konstruktorių.

    Paslauga nežino, ar saugykla yra SQLite (testai, CLI), ar PostgreSQL (API), ir pati neskaito nustatymų.
    """

    def __init__(self, tenant: Tenant, repository: ReviewRepository, settings: TenantSettings = TenantSettings()):
        self._tenant = tenant
        self._repository = repository
        self._settings = settings
        self._parser = ReviewCsvParser(tenant.club_ids)

    def sync(self, csv_lines: Iterable[str], reports: Dict[str, CollectionReport]) -> SyncResult:
        reviews = self._parser.parse(csv_lines)
        for club_id in reports:
            self._ensure_owned(club_id)
        with self._repository.transaction():
            for review in reviews:
                self._store(review)
            for club_id, report in reports.items():
                self._repository.save_report(club_id, report)
        touched = sorted({review.club_id for review in reviews} | set(reports))
        return SyncResult(len(reviews), [self.coverage(club_id) for club_id in touched])

    def coverage(self, club_id: str) -> Coverage:
        reviews = self.reviews(club_id)
        shortened = sum(1 for review in reviews if _has_shortened_text(review))
        return classify_coverage(club_id, len(reviews), shortened, self._repository.find_report(club_id),
                                 self._settings.complete_tolerance)

    def coverage_for_all_clubs(self) -> List[Coverage]:
        return [self.coverage(club_id) for club_id in sorted(self._tenant.club_ids)]

    def reviews(self, club_id: str) -> List[Review]:
        self._ensure_owned(club_id)
        return self._repository.list_by_club(club_id)

    def _store(self, incoming: Review) -> None:
        stored = self._repository.find(incoming.club_id, incoming.review_id)
        self._repository.save(merge_review(stored, incoming))

    def _ensure_owned(self, club_id: str) -> None:
        if not self._tenant.owns(club_id):
            raise AccessDeniedError(f"Klubas {club_id!r} nepriklauso klientui {self._tenant.tenant_id!r}")


def _has_shortened_text(review: Review) -> bool:
    return is_shortened(review.text) or is_shortened(review.owner_reply_text)
