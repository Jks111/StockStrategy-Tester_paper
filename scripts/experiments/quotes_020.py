"""Historical stock quotes for cycle 020 only. Explicit download required."""

import argparse
from concurrent.futures import ThreadPoolExecutor

import quotes_018 as source

OUT = source.OUT.parent / "ql-cycle-020"
CACHE = OUT / "quotes"


def jobs():
    for day, feed, offset, names in source.jobs():
        if feed != "sip":
            continue
        if offset == 60:
            yield day, "sip", 960, names
        yield day, "iex", 960, names


def download():
    # The 018 downloader binds its destination and job list at module level.
    # Run only in this standalone command and restore these globals even on failure.
    work = list(jobs())
    CACHE.mkdir(parents=True, exist_ok=True)
    old = source.CACHE
    try:
        source.CACHE = CACHE
        missing = [j for j in work if not source.path(*j[:2]).exists()]
        if not missing:
            return
        client = source.Download()
        print(
            "Pending", len(missing), "first", missing[0][0], client.fetch(*missing[0]), flush=True
        )
        with ThreadPoolExecutor(max_workers=5) as pool:
            for n, _ in enumerate(pool.map(lambda j: client.fetch(*j), missing[1:]), 2):
                if n % 50 == 0 or n == len(missing):
                    print(n, "of", len(missing), "requests", client.count, flush=True)
    finally:
        source.CACHE = old


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fetch", action="store_true", required=True)
    parser.parse_args()
    download()
