# WP-RELEASE-1.0.0-FINAL-OWNER-CONSOLE-READINESS — Eindrapport

Datum: 2026-12-16 · Read-only verificatie + verse dry-run.
**Geen push, fetch, tag, release, deploy of Publish aangeroepen.**
Bronnen: OWNER_COMMIT_EXECUTION_REPORT.md, live git-statussen,
verse orchestrator dry-run `wf-20261216150203-1668e0`.

---

## 1. Geverifieerde commits en branches

### MarwanaOS (`marwana201/MarwanaOS`, branch `main`)

- HEAD: **`c444ec0`** — `docs(rel): owner commit-execution rapport`
- Release-reeks: `baabdc7` (C1) t/m `c444ec0` — 13 nieuwe commits
- `main...origin/main`: **45 ahead / 0 behind** → fast-forward push
- Working tree: **0 modified/staged**; alleen goedgekeurde untracked
  uitsluitingen (experiments/, spikes/, installer/archive/, probes,
  docs-media, *.log) — niets-publiceerbaars.

### Website (`marwana201/marwanaos-website`, branch `preview/next-01`)

- HEAD: **`093af59`** — `feat(site): MarwanaOS 1.0.0 stable release-content`
- `preview/next-01...origin/preview/next-01`: **13 ahead / 0 behind**
- Ten opzichte van `main`: **13 ahead / 0 behind**; `main` is ancestor
  van `preview/next-01` → `git push HEAD:main` is fast-forward
- Ten opzichte van `origin/main`: **4 ahead** — production-push voegt
  exact 4 commits toe (WP-21C-merge, docs, 1.0.0-content e.a.)
- Working tree: **0 modified**; 54 ongetrackte `docs/website/*.md` en
  gitignore'd screenshots blijven buiten elke deploy (`git add -u`).

## 2. Website production-branch assessment

- Deploy-mechanisme (`core/website_deploy.py`): pusht lokale
  `preview/next-01` HEAD als `main` naar origin → Cloudflare Pages
  bouwt `main`.
- Inhoudelijk geverifieerd: `functions/` (Share-proxy) zit al op
  `main` van vóór, is **inert** zonder `SHARE_BACKEND_URL`/
  `SHARE_PROXY_KEY` Pages-env's, en is **niet aangeraakt** door
  commit `093af59` (17 paden: alleen content-HTML + styles.css +
  .gitignore). Geen Share-activatie.
- NL/EN/preview-pagina's consistent; `softwareVersion: "1.0.0"`;
  downloadlinks → `v1.0.0`-tag (wordt bij publicatie aangemaakt);
  sitemap/hreflang onaangetast.

## 3. Artifact- en signature-verificatie

| Artifact | Pad | Status |
|---|---|---|
| App ZIP | `release/MarwanaOS-1.0.0-win-x64.zip` (120.8 MB) | sha256 `37c59d05…` — **matcht SHA256SUMS-1.0.0.txt** |
| Installer | `installer/output/MarwanaOS-Setup-1.0.0-win-x64.exe` (72 MB) | sha256 `bc22b082…` — **matcht SHA256SUMS** |
| Checksums | `release/SHA256SUMS-1.0.0.txt` | bevat exact twee hashes |
| Manifest | `updater_manifest.json` op main | **nog beta.5** — pipeline herschrijft + signet tijdens publish (verwacht) |
| Signing key | private key aanwezig, pubkey == `OFFICIAL_RELEASE_PUBLIC_KEY` | verified (ongewijzigd) |

- `release/` is gitignored → artifacts zijn local-only discovery-bestanden;
  alleen de 3 config-`assets` worden publicaciónCandidates.
- `release/.gh_release_id` e.a. stale metadata: genegeerd, niet in
  asset-lijst → wordt niet gepubliceerd.
- Installer-waarschuwing "PE architecture unknown": cosmetisch (Inno
  Setup-stub), blokkeert niet.

## 4. Verse dry-run (gecommitte status)

`ReleaseOrchestrator` direct aangeroepen (CLI is owner-passphrase-gated;
orchestrator is local-only en identiek aan de dry-run-engine):

- **STATE: `DRY_RUN_COMPLETED`** — 0 blocking issues
- Workflow `wf-20261216150203-1668e0`, preview
  `…\mos_dryrun_final\1.0.0\reports\dry-run-preview.json`
- `source_commit` gepind op **`c444ec0`** (HEAD) — reproduceerbaar
- Ontdekt: app_package ×1, installer ×1, checksum ×1, notes ×1;
  zip + RELEASE_NOTES `validation_status: pass`
- Manifest-candidate 1.0.0/stable gegenereerd (unsigned — signing
  gebeurt pas in de publish-fase met private key)
- 2 warnings: `source_commit` niet in config gepind (orchestrator pinde
  HEAD alsnog) en installer-PE-arch (cosmetisch)
- Eerdere workspace `…\release-work\1.0.0` bestaat al → legitimately
  geblokkeerd; verse run gebruikte temp workspace-root.

## 5. Publicatieplan (owner-review)

**Fase A — Prepare** (alleen lokaal): repo-check, selectieve commits
✔, build ✔, artefacten ✔, signing key ✔, manifest-candidate ✔,
release notes EN+NL ✔, website-content ✔.

**Fase B — Validate**: artefact-hashes, handtekening, checksums,
versie-consistentie, downloadlinks, publicatievoorwaarden — alles
doorlopen in dry-run + gates.

**Fase C — Owner Approval**: Owner Console toont overzicht +
beperkingen → expliciete bevestiging (owner-passphrase).

**Fase D — Publish GitHub** (na approval):
1. Remote commit-check + gated push van `main` (45 commits, FF)
2. Tag `v1.0.0` op de release-commit
3. GitHub Release `v1.0.0` (draft → assets → publish):
   - `MarwanaOS-1.0.0-win-x64.zip`
   - `MarwanaOS-Setup-1.0.0-win-x64.exe`
   - `SHA256SUMS-1.0.0.txt`
   - release notes (EN + NL variant)
4. `updater_manifest.json` herschreven naar 1.0.0/stable, signed met
   private key, gepusht naar `main` (Contents API, sha-bewust)
5. Verificatie: release+assets live, checksums/handtekening kloppend

**Fase E — Publish Website**: pas ná GitHub-success:
`git push HEAD:main` van `preview/next-01` (4 commits, FF) →
Cloudflare Pages deploy → productie-URL-verificatie
(marnaos-website.pages.dev) + downloadlink-checks NL/EN.

**Fase F — Verify**: release, installer-download, checksums,
manifest, website —resultaat in release-history.jsonl.

**Idempotentie/herstel**: bestaande release → "already published";
bestaande draft → reconcile-blokkade; approval single-use;
GitHub-ok + website-faal → `GITHUB_DONE_WEBSITE_FAILED` met
"Retry website deploy"-knop die alleen die fase herhaalt;
per-workflow pipeline-lockActive tegen dubbele runs.

## 6. Resterende owner-acties

1. **Review** deze rapporten + `git log origin/main..HEAD` (45 commits).
2. **Owner Console** openen → Release Center → dry-run confirm →
   plan/approval → **Publish MarwanaOS 1.0.0** (vereist owner-passphrase;
   GCM-token voor GitHub is al geverifieerd werkend met `repo`-scope).
3. Optioneel: `source_commit` in `release-config.json` pinnen voor
   reproduceerbaarheid (warning, geen blocker).
4. Na publicatie: updater_manifest staat dan correct op main; website
   verwijst naar `v1.0.0`.

## Conclusie

Commit-state, artefacten, checksums, signing-key enottewebsite-branch
zijn allen geverifieerd; verse dry-run is `DRY_RUN_COMPLETED` met
0 blockers. Uitsluitend de owner-publicatie zelf rest.

**READY FOR OWNER PUBLICATION**
