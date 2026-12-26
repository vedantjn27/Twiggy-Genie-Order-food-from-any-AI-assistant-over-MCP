"""Probe a deployed service; fail unless both process and database are healthy."""

import argparse
import json
import urllib.error
import urllib.request


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--timeout", type=float, default=90)
    args = parser.parse_args()
    failed = False
    for path, expected in (("/healthz", "ok"), ("/readyz", "ready")):
        try:
            request = urllib.request.Request(f"{args.base_url.rstrip('/')}{path}")
            with urllib.request.urlopen(request, timeout=args.timeout) as response:
                valid = response.status == 200 and json.load(response).get("status") == expected
            print(f"{path}: {'PASS' if valid else 'FAIL'}")
            failed |= not valid
        except (urllib.error.URLError, TimeoutError, ValueError):
            print(f"{path}: FAIL (unavailable or invalid response)")
            failed = True
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
