# Administrator Account Setup — MarwanaOS Online Administration

This guide explains the **online administrator** identity used by the
Owner Console's connected tabs (Accounts, Chat, Share, Workspaces,
Invitations, Notifications administration).

## What it is — and what it is NOT

| | Local Owner | Online Administrator |
|---|---|---|
| Protects | Local MarwanaOS administration (Owner Console gate) | Online account administration via the Connected backend |
| Credential | Local Owner passphrase (set on this PC) | Separate email + password stored in the backend database |
| Created by | First-run provisioning on this machine | `backend/scripts/provision_admin.py` CLI |
| Grants | Local console access | Backend admin API access (accounts, audit, moderation) |

**The two are intentionally separate security domains.** Your local
Owner passphrase does NOT authenticate against the online admin API,
and an online administrator account does NOT unlock the local Owner
Console gate.

## Is there a default administrator?

**No.** There is no self-registration endpoint, no default account,
and no default password. An administrator can only be created by an
operator running a local CLI command on the machine that runs the
backend. This is deliberate — it prevents privilege escalation through
the public API.

## How to create the first administrator

Prerequisite: the backend database must be migrated
(`alembic upgrade head` — already done for the dev SQLite DB).

1. Open a terminal (PowerShell or CMD) and change to the `backend/`
   folder of the MarwanaOS project:

   ```powershell
   cd "C:\Users\marwa\OneDrive - HvA\Bureaublad\MarwanaOS\backend"
   ```

2. Run the provisioning script with the project virtualenv. Omit
   `--password` to be prompted securely (password is never echoed or
   logged):

   ```powershell
   ..\.venv\Scripts\python.exe scripts\provision_admin.py --email admin@jouw-voorbeeld.nl
   ```

   Or non-interactively (only on a trusted machine — the password then
   appears in shell history):

   ```powershell
   ..\.venv\Scripts\python.exe scripts\provision_admin.py --email admin@jouw-voorbeeld.nl --password "JouwSterkeWachtwoord!"
   ```

3. Optional flags: `--name "Display Name"`, `--add` (required to create
   a *second* administrator — the script refuses to run twice without
   it).

4. Sign in via **Owner Console → Accounts → Administrator Sign-In**
   (or the help button "Hoe krijg ik een administratoraccount?" on the
   sign-in card, which shows these same steps).

## What to enter at sign-in

- **Administrator email** — the exact email passed to `--email`.
- **Password** — the password you chose during provisioning.

NOT your MarwanaOS account email/password, and NOT the local Owner
passphrase.

## If sign-in fails

| Symptom | Meaning | Action |
|---|---|---|
| "Backend unreachable" | API not running | Start MarwanaOS (the backend supervisor auto-starts it) or run `uvicorn app.main:app --port 8000` from `backend/` |
| "Onjuiste administrator-e-mail of -wachtwoord" | Wrong credentials or no admin exists | Re-run the provisioning command; check for typos |
| "administratoraccount is geschorst" | Account disabled | Re-enable via `admin_accounts` service / database admin tooling |
| "Te veel pogingen" | Rate limited | Wait a minute and retry |
| "sessie verlopen" | Token expired | Sign in again |

## Credential safety

- Never commit passwords, JWT secrets, or `.env` files.
- The provisioning script reads passwords via `getpass` when
  `--password` is omitted — prefer that on shared machines.
- If the password is lost, there is no reset endpoint: provision
  another administrator with `--add`, or update the hash directly in
  the database as an operator action.
