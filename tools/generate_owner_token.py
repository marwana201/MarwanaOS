"""Command-line utility for authorized owner provisioning token generation."""

import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.owner_auth import owner_auth_service


def main():
    if owner_auth_service.is_provisioned() or owner_auth_service.is_lock_active():
        print("[!] Security Lock: An official owner profile is already provisioned and locked.")
        sys.exit(1)

    token = owner_auth_service.generate_provisioning_token()
    print("=" * 64)
    print("MARWANAOS OFFICIAL OWNER PROVISIONING AUTHORIZATION")
    print("=" * 64)
    print("\nA one-time provisioning token has been generated:")
    print(f"\n   >>> {token} <<<\n")
    print("Instructions:")
    print("1. Open MarwanaOS Owner Console ('⚡') in the desktop environment.")
    print("2. Enter your desired Owner Handle (e.g. 'marwana').")
    print("3. Enter your Master Passphrase (minimum 10 characters).")
    print("4. Paste the Provisioning Token above into the authorization field.")
    print("5. Click 'INITIALIZE OWNER PROFILE'.")
    print("=" * 64)


if __name__ == "__main__":
    main()
