"""Check that every learning-resource link still answers, and date the ones that do.

Usage (from ``backend/``)::

    python -m scripts.check_links                 # report only
    python -m scripts.check_links --update        # also set last_verified_at for passing links

A link counts as verified only if a real HTTP request, after following redirects, got a 2xx
answer today. A failing link is reported and never marked verified; remove or replace it.
Some sites refuse automated requests (for example with 403); those cannot be verified this way.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

REPO_ROOT = Path(__file__).resolve().parents[2]
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"


@dataclass(frozen=True)
class LinkResult:
    url: str
    ok: bool
    status: int | None
    error: str | None


def check_url(url: str, *, timeout: float = 12.0) -> LinkResult:
    """Request ``url`` (following redirects) and report whether it answered 2xx.

    Only ``http`` and ``https`` are ever requested; ``urlopen`` would also open ``file:`` URLs.
    """
    if urlsplit(url).scheme not in ("http", "https"):
        return LinkResult(url, False, None, "unsupported URL scheme (only http and https)")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310  # nosec B310
    try:
        # The scheme was validated above, so this cannot open file: or custom schemes.
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310  # nosec B310  # nosemgrep
            status = int(response.status)
            return LinkResult(url, 200 <= status < 300, status, None)
    except urllib.error.HTTPError as exc:
        return LinkResult(url, False, exc.code, f"HTTP {exc.code}")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return LinkResult(url, False, None, f"{type(exc).__name__}: {exc}")


def check_urls(urls: Sequence[str], *, workers: int = 8, timeout: float = 12.0) -> list[LinkResult]:
    """Check many URLs concurrently; results come back in the input order."""
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(lambda url: check_url(url, timeout=timeout), urls))


def main(argv: Sequence[str] | None = None, today: Callable[[], date] = date.today) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--data-dir", type=Path, default=REPO_ROOT / "data")
    parser.add_argument(
        "--update", action="store_true", help="date passing links as verified today"
    )
    parser.add_argument("--timeout", type=float, default=12.0)
    args = parser.parse_args(argv)

    path = args.data_dir / "resources.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    entries = document["resources"]
    results = check_urls([entry["url"] for entry in entries], timeout=args.timeout)

    failed = 0
    for entry, result in zip(entries, results, strict=True):
        flag = "ok  " if result.ok else "FAIL"
        detail = result.status if result.status is not None else result.error
        print(f"{flag} {entry['id']:8} {detail!s:>6}  {entry['url']}")
        if result.ok and args.update:
            entry["last_verified_at"] = today().isoformat()
        if not result.ok:
            failed += 1

    if args.update:
        path.write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\n{len(entries) - failed} of {len(entries)} links verified")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
