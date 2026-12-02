"""Wait until a URL answers the expected status (a2at-wait)."""
from __future__ import annotations

import argparse
import sys
import time

import httpx


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--expect", type=int, default=200)
    parser.add_argument("--timeout", type=float, default=180.0)
    args = parser.parse_args(argv)
    deadline = time.monotonic() + args.timeout
    last = None
    while time.monotonic() < deadline:
        try:
            last = httpx.get(args.url, trust_env=False, timeout=5).status_code
            if last == args.expect:
                print(f"ready {args.url} status {last}")
                return 0
        except httpx.HTTPError as error:
            last = type(error).__name__
        time.sleep(1.0)
    print(f"timeout {args.url} last={last}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
