"""The daily run on this computer: python -m pipeline.daily [--dry-run]

Every day: PBS, Metro (grocery categories), forex and Rainbow.
Sundays: Cosmetic Store, Tayyab Store and the Vegas listings.
Other days: Vegas products that its listings leave out.
Then the Parquet files are rebuilt. Output goes to data/logs/daily_<date>.log.
"""
import logging
import os
import sys
from datetime import datetime
from pathlib import Path

from . import build_dataset, scrape, shops

ROOT = Path(__file__).resolve().parent.parent
log = logging.getLogger("daily")


def steps(day: datetime):
    other = (["cosmeticstore", "tayyabstore", "vegas"] if day.weekday() == 6
             else ["vegas_pages"])
    chosen = [argument for name in ["rainbow", *other] for argument in ("--shop", name)]
    return [("scrape", scrape.main, ([],)),
            ("shops " + " ".join(chosen), shops.main, (chosen,)),
            ("build_dataset", build_dataset.main, ())]


def main(argv=None) -> int:
    dry_run = "--dry-run" in (sys.argv[1:] if argv is None else argv)
    os.chdir(ROOT)  # the pipeline uses paths relative to the project folder
    now = datetime.now(shops.PKT)
    Path("data/logs").mkdir(parents=True, exist_ok=True)
    with open(f"data/logs/daily_{now.date()}.log", "a", encoding="utf-8", buffering=1) as out:
        sys.stdout = sys.stderr = out  # a scheduled task has no console
        logging.basicConfig(level=logging.INFO, stream=out, force=True,
                            format="%(asctime)s %(levelname)s %(name)s: %(message)s")
        failed = []
        for name, run, arguments in steps(now):
            log.info("%s %s", "would run" if dry_run else "start", name)
            if dry_run:
                continue
            try:
                if run(*arguments):
                    failed.append(name)
            except Exception:  # a failed step must not stop the later ones
                log.exception("%s failed", name)
                failed.append(name)
        log.info("finished; failed steps: %s", ", ".join(failed) or "none")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
