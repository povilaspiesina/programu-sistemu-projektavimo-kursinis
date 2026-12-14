"""CSV eksportas (I etapo funkcija „Eksportas“): filtruoti atsiliepimai ir klubų palyginimas.

Atsiliepimų CSV pirmi stulpeliai sutampa su importo formatu, todėl failą galima vėl įkelti per „Įkėlimas“
(papildomi stulpeliai club_name ir city importuojant ignoruojami).
"""

import csv
import io
from typing import Dict, List

from .club_directory import ClubInfo, club_info
from .domain import Review

REVIEW_COLUMNS = ("club_id", "review_id", "rating", "published_at", "text", "author", "owner_reply_text",
                  "club_name", "city")
CLUB_COLUMNS = ("club_id", "name", "address", "city", "count", "average", "reply_share")


def _write(columns, rows) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(columns)
    writer.writerows(rows)
    return buffer.getvalue()


def reviews_csv(reviews: List[Review], directory: Dict[str, ClubInfo]) -> str:
    def row(review):
        info = club_info(directory, review.club_id)
        return (review.club_id, review.review_id, review.rating, review.published_at, review.text, review.author,
                review.owner_reply_text, info.name, info.city)
    return _write(REVIEW_COLUMNS, (row(review) for review in reviews))


def clubs_csv(clubs: List[dict]) -> str:
    return _write(CLUB_COLUMNS, ([club[column] for column in CLUB_COLUMNS] for club in clubs))
