# WP-RELEASE-1.0.0-GITHUB-AUTH-AND-FINAL-PRECHECK — Rapport

Datum: 2026-12-16
Scope: authenticatie-integratie, credential-providercompatibiliteit,
read-only GitHub-toegang, permissies, repositorystatus, resterende blockers.
Grenzen gerespecteerd: geen tokens getoond/logged, geen commits, pushes,
tags, releases of deploys, geen GCM-wijzigingen, geen Owner Console Publish.

---

## 1. Authenticatie-discovery

| Component | Bevinding |
|---|---|
| Git Credential Manager | **2.9.1** geïnstalleerd (`git-credential-manager.exe` in Git for Windows dir) |
| `git credential fill` (host=github.com) | **WERKT** — rc=0, retourneert `username` + `password` |
| Tokentype | `gho_…` (40 chars) — **OAuth access token** (geen fine-grained `github_pat_`) |
| Account | `marwana201` (geverifieerd via `GET /api.github.com/user` → 200, login=`marwana201`) |
| OAuth-scopes (`x-oauth-scopes` header) | **`gist, repo, workflow`** |

**Let op**: de pipeline-documentatie đề‍†fineerde een fine-grained PAT
als verwachte credential (`MARWANAOS_GITHUB_TOKEN` env → GCM). De werkelijke
GCM-token is een **classic OAuth token met `repo`-scope** — die dekt
repo-read/write, releases en contents API (see §3). Functioneel
geschikt; formal anders dan de documentatie aanname.

## 2. Credential-providercompatibiliteit

`core/release_credentials.py::publication_credential_provider()`:
```
ChainedCredentialProvider([
    EnvironmentWriteCredentialProvider(),   # MARWANAOS_GITHUB_TOKEN / GITHUB_TOKEN
    GitCredentialManagerTokenProvider(),    # git credential fill
])
```

- `GitCredentialManagerTokenProvider._fill()` gebruikt exact hetzelfde
  `git credential fill`-mechanisme als de read-only `GitHubClient` →
  **compatibel met de geïnstalleerde GCM 2.9.1** (live geverifieerd).
- Tokens: memory-only, `CredentialGrant` heeft geen `to_dict`,
  `__repr__` lekt niets, foutpaden geredigeerd.
- `CredentialBroker` eist alle 3 publicatie-scopes
  (UPLOAD_ASSETS, PUBLISH_RELEASE, MANIFEST_WRITE) — granulaire
  handhaving, geen blanket-toekenning.
- Volgorde: env-PAT wint van GCM — owner's PAT heeft voorrang indien
  gezet; GCM is de werkende fallback **vanaf nu**.

## 3. Read-only repository-toegang (LIVE gevalideerd)

Alle calls via `GET` met de GCM-token; geen writes uitgevoerd.

| Endpoint | Resultaat |
|---|---|
| `GET /user` | 200 — `marwana201` |
| `GET /repos/marwana201/MarwanaOS` | 200 — public, perms `admin/maintain/push/triage/pull` |
| `GET /repos/marwana201/marwanaos-website` | 200 — public, idem |
| `GET /repos/…/MarwanaOS/releases` | 200 — **6 published betas** (beta.1→beta.5), **geen v1.0.0** |
| `GET /repos/…/tags` | 200 — tags t/m `v1.0.0-beta.5`, geen `v1.0.0` |
| `GET /contents/updater_manifest.json?ref=main` | 200 (beta.5-inhoud) |

**Permissies**: `repo`-scope + admin-repo-perms dekken in principe
alle benodigde writes (release draft/assets/publish, contents PUT voor
manifest, git push). **Write-pad is niet uitgeoefend** — capability is
afgeleid uit scopes, niet proven. De live adapter faalt.fail-closed bij
onvoldoende rechten (401/403 → definitieve fout).

## 4. Repositorystatus

### marwana201/MarwanaOS (lokaal `main`)
- Remote `main` = `9b56b26`; lokale `HEAD` = `bf6ec54`.
- **Lokaal 32 commits VOOR / 0 achter** remote → fast-forward push
  mogelijk zodra commits gemaakt zijn.
- Working tree: ~281 changed paden (123M + ~151?? na .gitignore-schoonmaak);
  selectief commitplan klaar (`FINAL_CLEANUP_REPORT.md` §WP-06).
- Release-artifacts aanwezig: `release/MarwanaOS-1.0.0-win-x64.zip`
  (120.8 MB, gevalideerd), `installer/output/MarwanaOS-Setup-1.0.0-win-x64.exe`,
  `release/SHA256SUMS-1.0.0.txt`; beta's gearchiveerd.
- `broadcasts.json` = `[]` (productie-schoon).
- Signing key aanwezig; pubkey matcht `OFFICIAL_RELEASE_PUBLIC_KEY`.

### marwana201/marwanaos-website (lokaal `preview/next-01`)
- Remote `main` = `92a5f29`; na **twee** merges (lokale main +
  `origin/main`) is HEAD **3 ahead / 0 behind** → FF-push klaar.
- Working tree: 17 modified (16 content + .gitignore) + 54 untracked
  docs-rapporten (niet in deploy-scope; `git add -u` deactivateert
  ongetrackte files — deploy=predictable).
- `functions/` Share-proxy: al op remote main (inert zonder env-vars).

## 5. Resterende blockers

| # | Blocker | Type |
|---|---|---|
| 1 | **Geen commits gemaakt** — 281 paden MarwanaOS + 17 website-bestanden oncommitted (strikte grens: geen commits zonder owner's expliciete plan-goedkeuring) | owner-beslissing/actie |
| 2 | Owner-passphrase vereist voor Owner Console (dry-run → plan → approval → Publish) | owner-actie |
| 3 | `source_commit` niet gepind in release-config (warning; pipeline pusht commit zelf) | informatief |
| 4 | Write-capability nog niet live-geëxerciseerd (bewust — geen writes toegestaan) | informatief |
| 5 | 54 ongetrackte website-docs + `experiments/`/`spikes/` owner's keuze | optioneel |

## 6. Exacte volgende veilige actie

1. **Owner** beoordeelt commitplan (`FINAL_CLEANUP_REPORT.md` §WP-06)
   en geeft expliciete toestemming voor selectieve commits
   (of commits zelf uit).
2. Committen → lokale `main` ahead met release-code.
3. Website: 16 files + `.gitignore` committen op `preview/next-01`.
4. Owner Console → Release Management → dry-run → plan → approval →
   **Publish MarwanaOS 1.0.0** (GCM-token wordt automatisch opgepakt;
   geen PAT nodig mits `repo`-scope volstaat — first write is de echte
   test; mislukt hij, fail-closed zonder schade).

## Conclusie

Authenticatie werkt (GCM→gho_-token, `repo`+`workflow` scopes, admin
op beide repos). API-toegang is live geverifieerd; write-capability is
scope-afgeleid maar niet uitgeoefend. Alle lokale preparatie is klaar;
alleen owner-beslissingen (commits + publicatiebevestiging) resteren.

**READY FOR OWNER REVIEW**
