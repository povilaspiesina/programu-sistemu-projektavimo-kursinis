"""Domeno objektai ir grynosios verslo taisyklės. Nepriklauso nuo SQLite, failų ar CLI."""

import re
from dataclasses import dataclass, replace
from enum import Enum
from typing import Optional

SHORTENED_SUFFIX = re.compile(r"(?:…|\.\.\.)\s*(?:More|Daugiau)\s*$", re.IGNORECASE)


class ImportValidationError(ValueError):
    """CSV atmetamas visas, nes bent viena eilutė netinkama."""

    def __init__(self, line_number: int, reason: str):
        super().__init__(f"CSV {line_number} eilutė: {reason}")
        self.line_number = line_number
        self.reason = reason


class AccessDeniedError(LookupError):
    """Klubas nepriklauso dabartiniam klientui (tenant)."""


@dataclass(frozen=True)
class Review:
    club_id: str
    review_id: str
    rating: int
    published_at: str
    text: str
    author: str = ""
    owner_reply_text: str = ""


@dataclass(frozen=True)
class CollectionReport:
    """Rinktuvo ataskaita vienam klubui. displayed_review_count=None reiškia, kad Maps skaičius nežinomas."""

    displayed_review_count: Optional[int] = None
    last_error: Optional[str] = None
    checked_at: Optional[str] = None


class CoverageStatus(str, Enum):
    COMPLETE = "complete"
    PARTIAL = "partial"
    UNVERIFIED = "unverified"
    ERROR = "error"


@dataclass(frozen=True)
class Coverage:
    club_id: str
    status: CoverageStatus
    stored: int
    shortened: int
    displayed: Optional[int]
    missing: Optional[int]


def is_shortened(text: str) -> bool:
    return bool(SHORTENED_SUFFIX.search(text))


def keep_full_text(stored: str, incoming: str) -> str:
    """Sutrumpintas naujas tekstas nepakeičia anksčiau išsaugoto pilno teksto."""
    if is_shortened(incoming) and stored and not is_shortened(stored):
        return stored
    return incoming


def merge_review(stored: Optional[Review], incoming: Review) -> Review:
    if stored is None:
        return incoming
    return replace(
        incoming,
        text=keep_full_text(stored.text, incoming.text),
        owner_reply_text=keep_full_text(stored.owner_reply_text, incoming.owner_reply_text),
    )


def classify_coverage(club_id: str, stored: int, shortened: int, report: CollectionReport,
                      tolerance: int = 0) -> Coverage:
    """tolerance - kliento nustatymas: kiek trūkstamų įrašų dar leidžia laikyti aprėptį pilna (numatyta 0)."""
    displayed = report.displayed_review_count
    missing = None if displayed is None else max(displayed - stored, 0)
    if report.last_error:
        status = CoverageStatus.ERROR
    elif displayed is None:
        status = CoverageStatus.UNVERIFIED
    elif missing <= tolerance and shortened == 0:
        status = CoverageStatus.COMPLETE
    else:
        status = CoverageStatus.PARTIAL
    return Coverage(club_id, status, stored, shortened, displayed, missing)
