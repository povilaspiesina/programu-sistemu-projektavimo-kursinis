"""CSV eilučių validavimas ir vertimas į Review objektus."""

import csv
import hashlib
from datetime import date, datetime
from typing import Iterable, List, Set

from .domain import ImportValidationError, Review

REQUIRED_COLUMNS = ("club_id", "rating", "published_at", "text")


class ReviewCsvParser:
    """Tikrina visą CSV prieš įrašymą: klaidinga eilutė atmeta visą failą."""

    def __init__(self, allowed_club_ids: Set[str]):
        self._allowed_club_ids = allowed_club_ids

    def parse(self, lines: Iterable[str]) -> List[Review]:
        reader = csv.DictReader(lines)
        self._check_header(reader.fieldnames or [])
        return [self._parse_row(row, line_number) for line_number, row in enumerate(reader, start=2)]

    def _check_header(self, columns):
        missing = [name for name in REQUIRED_COLUMNS if name not in columns]
        if missing:
            raise ImportValidationError(1, "trūksta stulpelių: " + ", ".join(missing))

    def _parse_row(self, row, line_number) -> Review:
        try:
            return self._to_review(row)
        except ValueError as error:
            raise ImportValidationError(line_number, str(error)) from error

    def _to_review(self, row) -> Review:
        club_id = _field(row, "club_id")
        if club_id not in self._allowed_club_ids:
            raise ValueError(f"klubas {club_id!r} nėra šio kliento kataloge")
        rating = _parse_rating(_field(row, "rating"))
        published_at = _parse_iso_date(_field(row, "published_at"))
        text = _field(row, "text")
        author = _field(row, "author")
        review_id = _field(row, "review_id") or fallback_review_id(club_id, published_at, rating, author, text)
        return Review(club_id, review_id, rating, published_at, text, author, _field(row, "owner_reply_text"))


def fallback_review_id(club_id, published_at, rating, author, text) -> str:
    """Silpnesnė tapatybė, kai review_id nepateiktas: pakeitus tekstą gaunamas naujas ID."""
    fingerprint = "\x1f".join((club_id, published_at, str(rating), author, text))
    return "sha256:" + hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()


def _field(row, name) -> str:
    return (row.get(name) or "").strip()


def _parse_rating(value: str) -> int:
    if not value.isdigit() or not 1 <= int(value) <= 5:
        raise ValueError(f"rating turi būti sveikas skaičius nuo 1 iki 5, gauta {value!r}")
    return int(value)


def _parse_iso_date(value: str) -> str:
    try:
        if len(value) == 10:
            return date.fromisoformat(value).isoformat()
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        raise ValueError(f"published_at turi būti ISO data (YYYY-MM-DD), gauta {value!r}") from None
