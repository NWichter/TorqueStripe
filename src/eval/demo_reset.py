"""Reset the demo state of a running TorqueStripe server to the seed (projects, notes, drafts, cases, prepared mails).

Prints the dry-run; --apply performs it. Needs ADMIN_TOKEN in the environment.
Run: ADMIN_TOKEN=... python src/eval/demo_reset.py [--url http://localhost:8000] [--apply]
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=os.getenv("TS_URL", "http://localhost:8000"))
    ap.add_argument(
        "--apply", action="store_true", help="perform the reset (default: dry run)"
    )
    a = ap.parse_args()
    token = os.getenv("ADMIN_TOKEN", "")
    if not token:
        print("ADMIN_TOKEN is not set.", file=sys.stderr)
        return 2
    req = urllib.request.Request(
        a.url.rstrip("/") + "/api/admin/demo-reset",
        data=json.dumps({"dry_run": not a.apply}).encode(),
        headers={"X-Admin-Token": token, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            print(json.dumps(json.load(r), indent=2, ensure_ascii=False))
    except urllib.error.HTTPError as e:
        print(f"HTTP {e.code}: {e.read().decode(errors='replace')}", file=sys.stderr)
        return 1
    if not a.apply:
        print("\nDry run only. Add --apply to perform it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
