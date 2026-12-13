"""Polite HTTP client: honours robots.txt, waits between requests, retries temporary failures."""
import logging
import os
import random
import time
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import requests

log = logging.getLogger(__name__)
DEFAULT_UA = "PriceResearchBot/0.1 (non-commercial price research)"
RETRY_STATUS = {429, 500, 502, 503, 504}


class PoliteSession:
    def __init__(self, delay=(2.0, 5.0), retries=3, timeout=60):
        self.delay, self.retries, self.timeout = delay, retries, timeout
        self.session = requests.Session()
        self.user_agent = os.environ.get("SCRAPER_USER_AGENT") or DEFAULT_UA
        self.session.headers["User-Agent"] = self.user_agent
        self._robots = {}
        self._last = 0.0

    def _wait(self):
        pause = random.uniform(*self.delay) - (time.monotonic() - self._last)
        if pause > 0:
            time.sleep(pause)

    def _request(self, url):
        for attempt in range(1, self.retries + 1):
            self._wait()
            try:
                response = self.session.get(url, timeout=self.timeout)
                if response.status_code not in RETRY_STATUS:
                    return response
                error = f"HTTP {response.status_code}"
            except (requests.ConnectionError, requests.Timeout) as exc:
                error = str(exc)
            finally:
                self._last = time.monotonic()
            log.warning("attempt %d/%d failed for %s: %s", attempt, self.retries, url, error)
            if attempt < self.retries:
                time.sleep(5 * attempt)
        raise RuntimeError(f"giving up on {url}: {error}")

    def allowed(self, url) -> bool:
        parts = urlsplit(url)
        root = f"{parts.scheme}://{parts.netloc}"
        if root not in self._robots:
            parser = RobotFileParser()
            response = self._request(root + "/robots.txt")
            if response.status_code == 404:
                parser.parse([])
            elif response.ok:
                parser.parse(response.text.splitlines())
            else:
                parser.parse(["User-agent: *", "Disallow: /"])
            self._robots[root] = parser
        # Note: the standard-library parser ignores * wildcards, so check new URL patterns by hand.
        return self._robots[root].can_fetch(self.user_agent, url)

    def get(self, url) -> requests.Response:
        if not self.allowed(url):
            raise PermissionError(f"robots.txt disallows {url}")
        response = self._request(url)
        response.raise_for_status()  # 403 and friends are not retried or worked around
        return response
