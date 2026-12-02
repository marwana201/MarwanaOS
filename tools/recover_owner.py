"""MarwanaOS Owner credential recovery — controlled local procedure.

Run ONLY while MarwanaOS is closed:

    python tools/recover_owner.py            # interactive recovery
    python tools/recover_owner.py --dry-run  # preflight report only
    python tools/recover_owner.py --status   # show journal status

Replaces the Owner Master Passphrase while preserving owner identity
(owner_id, owner_handle), audit history and broadcast data. Original
security files are archived, never deleted. See docs/security/owner_recovery.md.
"""

import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.owner_recovery import (  # noqa: E402
    RecoveryError, preflight, resolve_interrupted, run_recovery,
    recovery_status, validate_new_passphrase,
)


def _dry_run() -> int:
    interrupted = resolve_interrupted()
    if interrupted:
        print(f"[i] {interrupted}\n")
    report = preflight()
    print("Owner recovery preflight")
    print("=" * 60)
    print(report.render())
    if report.owner_handle:
        print(f"\n  Owner handle : {report.owner_handle}")
        print(f"  Owner id     : {report.owner_id}")
    print("=" * 60)
    return 0 if report.ok else 1


def _status() -> int:
    journal = recovery_status()
    if not journal:
        print("No recovery transaction on record.")
        return 0
    print(f"txid    : {journal.get('txid')}")
    print(f"status  : {journal.get('status')}")
    print(f"started : {journal.get('started_at')}")
    print(f"updated : {journal.get('updated_at')}")
    print(f"method  : {journal.get('method')}")
    if journal.get("archive_dir"):
        print(f"archive : {journal['archive_dir']}")
    return 0


def _interactive() -> int:
    interrupted = resolve_interrupted()
    if interrupted:
        print(f"[i] {interrupted}\n")

    report = preflight()
    print("Owner credential recovery — MarwanaOS")
    print("=" * 60)
    print(report.render())
    if not report.ok:
        return 1

    print("\nThis replaces the Owner Master Passphrase.")
    print("Preserved : owner_id, owner_handle, audit history, broadcasts.")
    print("Archived : owner_registry.json, owner_audit.json, owner_lock.json")
    print("\nOriginal files are archived, never deleted.")

    confirm = input("\nType RECOVER to continue: ").strip()
    if confirm != "RECOVER":
        print("Aborted — nothing was changed.")
        return 1

    while True:
        secret = getpass.getpass("New Master Passphrase (min 10 chars): ")
        err = validate_new_passphrase(secret)
        if err:
            print(f"  ! {err}")
            continue
        confirm_secret = getpass.getpass("Repeat passphrase: ")
        if secret != confirm_secret:
            print("  ! Passphrases do not match — try again.")
            continue
        break

    try:
        result = run_recovery(secret, method="cli_manual")
    except RecoveryError as exc:
        print(f"\n[FAIL] {exc}")
        return 1

    print("\n[OK] Owner credential recovery completed.")
    print(f"     txid        : {result['txid']}")
    print(f"     owner       : {result['owner_handle']}")
    print(f"     archive     : {result['archive_dir']}")
    print("\nSign in to the Owner Console with the NEW passphrase.")
    print("Old passphrase and all previous sessions are invalid.")
    return 0


def main() -> int:
    args = set(sys.argv[1:])
    if "--status" in args:
        return _status()
    if "--dry-run" in args or "-n" in args:
        return _dry_run()
    return _interactive()


if __name__ == "__main__":
    raise SystemExit(main())
