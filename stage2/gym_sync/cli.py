"""Komandinės eilutės sąsaja. Čia tik argumentai, failai ir išvedimas; logika yra ReviewSyncService."""

import argparse
import os
import sys
from pathlib import Path

from .domain import AccessDeniedError, ImportValidationError
from .report_file import load_reports
from .repository import SqliteReviewRepository, open_database
from .sync_service import ReviewSyncService
from .tenants import load_tenants

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = PROJECT_ROOT / "data" / "archive.sqlite3"
DEFAULT_TENANTS = PROJECT_ROOT / "config" / "tenants.json"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m gym_sync", description="Atsiliepimų sinchronizavimas ir aprėptis")
    parser.add_argument("--tenant", required=True, help="kliento ID iš config/tenants.json")
    commands = parser.add_subparsers(dest="command", required=True)
    sync = commands.add_parser("sync", help="importuoti CSV ir rinkimo ataskaitą")
    sync.add_argument("--csv", required=True, type=Path)
    sync.add_argument("--report", type=Path, help="rinkimo ataskaitos JSON (nebūtina)")
    commands.add_parser("coverage", help="parodyti visų kliento klubų aprėptį")
    reviews = commands.add_parser("reviews", help="parodyti klubo atsiliepimus")
    reviews.add_argument("--club", required=True)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    tenants = load_tenants(os.environ.get("GYM_SYNC_TENANTS", DEFAULT_TENANTS))
    if args.tenant not in tenants:
        return _fail(f"Nežinomas klientas {args.tenant!r}. Galimi: {', '.join(sorted(tenants))}")
    connection = open_database(os.environ.get("GYM_SYNC_DB", DEFAULT_DB))
    service = ReviewSyncService(tenants[args.tenant], SqliteReviewRepository(connection, args.tenant))
    try:
        COMMANDS[args.command](service, args)
    except (ImportValidationError, AccessDeniedError, ValueError, OSError) as error:
        return _fail(str(error))
    finally:
        connection.close()
    return 0


def run_sync(service, args):
    reports = load_reports(args.report) if args.report else {}
    with open(args.csv, newline="", encoding="utf-8-sig") as csv_file:
        result = service.sync(csv_file, reports)
    print(f"Priimta CSV eilučių: {result.received}")
    print_coverage(result.coverage)


def run_coverage(service, args):
    print_coverage(service.coverage_for_all_clubs())


def run_reviews(service, args):
    for review in service.reviews(args.club):
        print(f"{review.review_id}\t{review.rating}★\t{review.published_at}\t{review.text}")
        if review.owner_reply_text:
            print(f"\t\tSavininko atsakymas: {review.owner_reply_text}")


def print_coverage(items):
    print(f"{'Klubas':45} {'Būsena':11} {'Archyve':>7} {'Maps':>5} {'Trūksta':>7} {'Sutrump.':>8}")
    for item in items:
        print(f"{item.club_id:45} {item.status.value:11} {item.stored:>7} {_text(item.displayed):>5} "
              f"{_text(item.missing):>7} {item.shortened:>8}")


def _text(value):
    return "–" if value is None else str(value)


def _fail(message) -> int:
    print(f"Klaida: {message}", file=sys.stderr)
    return 1


COMMANDS = {"sync": run_sync, "coverage": run_coverage, "reviews": run_reviews}
