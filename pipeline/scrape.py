"""Run the scrapers: python -m pipeline.scrape [--source NAME] [--backfill-weeks N] [--full]"""
import argparse
import csv
import io
import logging
import sys
from dataclasses import asdict, fields
from datetime import datetime, timedelta, timezone

from .http import PoliteSession
from .scrapers import Row, forex, metro, naheed, occ, pbs_spi
from .storage import get_storage

log = logging.getLogger("scrape")
SOURCES = {m.NAME: m for m in (pbs_spi, metro, occ, naheed, forex)}
# Naheed refuses automated clients (HTTP 403, checked 2026-12-08), so it only runs when asked for.
# Enable it only with the store's permission; do not disguise the User-Agent to get through.
DEFAULT_SOURCES = [pbs_spi.NAME, metro.NAME, forex.NAME]
# occ is opt-in too: most of its products had not been edited for months (checked 2026-12-08).
PKT = timezone(timedelta(hours=5))


def to_csv(rows) -> bytes:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=[f.name for f in fields(Row)], lineterminator="\n")
    writer.writeheader()
    writer.writerows(asdict(r) for r in rows)
    return out.getvalue().encode("utf-8")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", choices=SOURCES, action="append")
    parser.add_argument("--backfill-weeks", type=int, default=0, help="older PBS weeks to fetch")
    parser.add_argument("--full", action="store_true",
                        help="every Metro category in its sitemap (takes much longer)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    storage, session = get_storage(), PoliteSession()
    now = datetime.now(PKT)
    today, stamp = now.date(), now.strftime("%H%M%S")
    failures = []
    for name in args.source or DEFAULT_SOURCES:
        def save_raw(filename, body, name=name):
            storage.put(f"raw/{name}/{today}/{stamp}_{filename}", body)

        extra = {"backfill_weeks": args.backfill_weeks} if name == pbs_spi.NAME else {}
        if name == metro.NAME:
            extra = {"full": args.full}
        try:
            rows = SOURCES[name].run(session, save_raw, today, **extra)
            if not rows:
                raise ValueError("no rows parsed")
            where = storage.put(f"parsed/{name}/{today}/{stamp}.csv", to_csv(rows))
            log.info("%s: %d rows -> %s", name, len(rows), where)
        except Exception:
            log.exception("%s failed", name)
            failures.append(name)
    if failures:
        log.error("failed sources: %s", ", ".join(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
