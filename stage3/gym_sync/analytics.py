"""Filtravimo ir statistikos modulis (I etapo schema): suvestinės analizės skydeliui.

Grynos funkcijos be DB ir HTTP: gauna jau atrinktus kliento atsiliepimus ir grąžina JSON tinkamas struktūras.
Datos daugeliu atvejų apytikslės (Maps rodo „prieš 2 mėnesius“), todėl laikotarpis skaičiuojamas mėnesiais.
"""

from collections import defaultdict
from typing import Dict, List

from .club_directory import ClubInfo, club_info
from .domain import Review

MONTHS_SHOWN = 24


def _average(ratings: List[int]):
    return round(sum(ratings) / len(ratings), 2) if ratings else None


def _share(part: int, whole: int):
    return round(part / whole, 3) if whole else None


def summarize(reviews_by_club: Dict[str, List[Review]], directory: Dict[str, ClubInfo]) -> dict:
    everything = [review for reviews in reviews_by_club.values() for review in reviews]
    return {
        "totals": _totals(everything, reviews_by_club),
        "ratings": _rating_distribution(everything),
        "months": _by_month(everything),
        "clubs": _by_club(reviews_by_club, directory),
        "cities": _by_city(reviews_by_club, directory),
    }


def _totals(everything: List[Review], reviews_by_club) -> dict:
    return {
        "reviews": len(everything),
        "clubs": sum(1 for reviews in reviews_by_club.values() if reviews),
        "average": _average([review.rating for review in everything]),
        "with_text_share": _share(sum(1 for review in everything if review.text), len(everything)),
        "reply_share": _share(sum(1 for review in everything if review.owner_reply_text), len(everything)),
    }


def _rating_distribution(everything: List[Review]) -> List[dict]:
    counts = defaultdict(int)
    for review in everything:
        counts[review.rating] += 1
    return [{"rating": rating, "count": counts[rating]} for rating in range(1, 6)]


def _by_month(everything: List[Review]) -> List[dict]:
    ratings = defaultdict(list)
    for review in everything:
        ratings[review.published_at[:7]].append(review.rating)
    if not ratings:
        return []
    months = _month_range(max(ratings), MONTHS_SHOWN)
    return [{"month": month, "count": len(ratings[month]), "average": _average(ratings[month])} for month in months]


def _month_range(last: str, count: int) -> List[str]:
    year, month = int(last[:4]), int(last[5:7])
    months = []
    for _ in range(count):
        months.append(f"{year:04d}-{month:02d}")
        year, month = (year - 1, 12) if month == 1 else (year, month - 1)
    return list(reversed(months))


def _by_club(reviews_by_club, directory) -> List[dict]:
    rows = []
    for club_id, reviews in reviews_by_club.items():
        if not reviews:
            continue
        info = club_info(directory, club_id)
        rows.append({"club_id": club_id, "name": info.name, "address": info.address, "city": info.city,
                     "count": len(reviews), "average": _average([review.rating for review in reviews]),
                     "reply_share": _share(sum(1 for review in reviews if review.owner_reply_text), len(reviews))})
    return sorted(rows, key=lambda row: (-row["count"], row["club_id"]))


def _by_city(reviews_by_club, directory) -> List[dict]:
    ratings, clubs = defaultdict(list), defaultdict(int)
    for club_id, reviews in reviews_by_club.items():
        if not reviews:
            continue
        city = club_info(directory, club_id).city
        clubs[city] += 1
        ratings[city].extend(review.rating for review in reviews)
    return sorted(({"city": city, "clubs": clubs[city], "count": len(values), "average": _average(values)}
                   for city, values in ratings.items()), key=lambda row: (-row["count"], row["city"]))
