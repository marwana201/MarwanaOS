"""One-time administrator provisioning — LOCAL OPERATOR ACTION ONLY.

Usage (from the ``backend/`` directory, with the project venv):

    .venv/Scripts/python.exe backend/scripts/provision_admin.py \
        --email owner@example.com --password 'Str0ng!Passphrase' \
        [--name "Owner"] [--add]

Security model:
- There is NO admin registration endpoint. This CLI is the only way to
  create an administrator.
- By default it refuses to run when an administrator already exists;
  pass ``--add`` for a deliberate second/third admin.
- The password is read interactively if ``--password`` is omitted
  (getpass, never echoed, never logged).
- Requires a migrated database (run alembic upgrade head first).
"""

from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

# Allow running from repo root or backend/: put backend/ on sys.path.
_BACKEND = Path(__file__).resolve().parents[1]
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from app.db import SessionLocal          # noqa: E402
from services.admin_auth_service import provision_admin  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Provision a MarwanaOS online administrator.")
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", default=None,
                        help="Admin password (prompted if omitted).")
    parser.add_argument("--name", default="Owner")
    parser.add_argument("--add", action="store_true",
                        help="Allow creating an additional admin when one "
                             "already exists.")
    args = parser.parse_args()

    password = args.password
    if not password:
        password = getpass.getpass("Admin password: ")
        confirm = getpass.getpass("Confirm password: ")
        if password != confirm:
            print("ERROR: passwords do not match.", file=sys.stderr)
            return 2

    db = SessionLocal()
    try:
        result = provision_admin(
            db, args.email, password, args.name,
            allow_additional=args.add)
        if not result.ok:
            print(f"ERROR ({result.code}): {result.message}",
                  file=sys.stderr)
            return 1
        print(f"Administrator '{result.admin.email}' provisioned "
              f"(id={result.admin.id}).")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
