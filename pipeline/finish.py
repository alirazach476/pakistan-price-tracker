"""Read everything still missing from Rainbow in one pass: python -m pipeline.finish

Takes more than a day. Progress is saved every 25 pages, so after a stop (closed window, sleep,
restart) the same command carries on. Pages are still 2-5 seconds apart on each site, and a
site that refuses (HTTP 403 or 429) is left alone. Do not start two copies at once.
"""
import logging
import sys
import threading
import time
from datetime import datetime

from . import build_dataset, shops
from .http import PoliteSession
from .storage import get_storage

log = logging.getLogger("finish")
# Vegas is read from its lists instead (pipeline.vegas_lists). Rainbow lists need /api/, which
# its robots.txt disallows, so Rainbow is read from product pages.
NAMES = ("rainbow",)
ATTEMPTS = 12  # a dropped internet connection is retried after PAUSE seconds
PAUSE = 300


def complete(name, run, storage, sleep=time.sleep) -> bool:
    for attempt in range(1, ATTEMPTS + 1):
        now = datetime.now(shops.PKT)

        def save(filename, body):
            storage.put(f"raw/{name}/{now.date()}/{now:%H%M%S}_{filename}", body)

        try:
            run(name, PoliteSession(), save)
            return True
        except PermissionError as exc:
            log.error("%s refused us, stopping: %s", name, exc)
            return False
        except Exception as exc:
            if "HTTP 429" in str(exc):
                log.error("%s asked us to slow down, stopping: %s", name, exc)
                return False
            log.warning("%s attempt %d/%d stopped: %s", name, attempt, ATTEMPTS, str(exc)[:200])
            if attempt < ATTEMPTS:
                sleep(PAUSE)
    return False


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    shops.PAGE_BUDGET = 10**6  # no per-run limit for this one pass
    storage, results = get_storage(), {}
    # Different websites, so they can run side by side without adding load to either.
    threads = [threading.Thread(
        target=lambda n=name: results.update({n: complete(n, shops.SHOPS[n], storage)}))
        for name in NAMES]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    build_dataset.main()
    failed = [name for name in NAMES if not results.get(name)]
    log.info("finished; not completed: %s", ", ".join(failed) or "none")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
