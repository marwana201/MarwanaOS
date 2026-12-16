# WP-RELEASE-1.0.0-FINAL-CLEANUP-AND-MERGE — Eindrapport

Datum: 2026-12-16
Grenzen gerespecteerd: geen commits, pushes, tags, releases of deploys.

---

## WP-01 — broadcasts.json ✅ OPGELOST

**Bevindingen**
- `broadcasts.json` (repo-root, git-tracked) is de **publisher-bron** van de
  broadcast-feed: `core/broadcast_sync.py` pusht hem naar GitHub
  `main/broadcasts.json`; clients fetchen `raw.githubusercontent.com/…`.
- Hij zit **niet** in `MarwanaOS.spec` → niet in de app-bundle. Maar hij
  wordt wél mee-gecommit in de release-commit → testdata was bestemd om
  live te gaan.
- Inhoud: 4 items — 3× `retracted` testposts ("HI WORLD", "HELLO WORLD!",
  "Test") + 1× **actieve** "NEW UPDATE COMMING SOON! / Whiteboard 3.0".
  Allemaal dev-era testdata; de "aankondiging" is stale (Whiteboard 3.0
  bestaat al). Geen echte gebruikersdata (alleen owner's gepubliceerde
  feed-items, volledig herstelderbaar uit git-historie).

**Oplossing**: `broadcasts.json` → `[]` (lege productie-feed, format
behouden). Pipeline-guarden (prepare + validate) passeren nu.
**Test**: `tools/test_broadcasts_clean.py` (3 tests) — valideert JSON,
absentie van testmarkers, pipeline-guard-pariteit.

## WP-02 — Website-branchreconciliatie ✅

- `main` zat 8 commits vóór `preview/next-01`; diff bestond **uitsluitend**
  uit `functions/` (3 bestanden, Share-lesproxy WP-SHARE-03/20).
- Merge `main → preview/next-01` uitgevoerd (`380e497`, merge-commit):
  **0 behind / 9 ahead** → `push HEAD:main` is nu fast-forward.✅
- Conflict-check: lokale untracked `functions/`-kopieën bleken identiek
  aan main, behalve `les/[token].js` — de lokale was **ouder** (miste de
  WP-SHARE-20 waking-pagina). Back-up in `%TEMP%\website-functions-backup`;
  de nieuwere tracked versie is leidend. Geen content verloren.
- Gewijzigde 16 HTML/CSS-bestanden (1.0.0-content) onaangeroerd;
  spotcheck NL/EN/preview: `1.0.0`-markers consistent, "beta"-vermeldingen
  zijn correct (historische referenties + echte beta-apps).

## WP-03 — Share-proxy ✅ BEVINDING GEKORRIGEERD

**Belangrijke correctie op het WP-uitgangspunt**: `functions/` staat
**al committed op `main`** (f639f33 + a316c38, inclusief WP-SHARE-20
waking-pagina) — de proxy is dus al deel van de-deployment. Hij is
inert zolang `SHARE_BACKEND_URL`/`SHARE_PROXY_KEY` niet als Pages-env
zijn geconfigureerd (function geeft 503). "Uitsluiten"zou tracked
bestanden van main moeten verwijderen = destructief en buiten scope.
- Geen nieuwe activatie: merge(bring t identieke files; deploy pusht
  geen nieuwe Share-code.
- Mijn eerdere `functions/`-gitignore-regel is verwijderd (tracked files
  negeren .gitignore toch; de rule was dood configuratie).
- Resterende "beta"-teksten op de site zijn legitiem.

## WP-04 — Website-publicatiehygiëne ✅

- **`core/website_deploy.py`**: `git add -A` vervangen door
  `git add -u` (alleen tracked wijzigingen) + optionele
  `include_paths`-allowlist. Ongetrackte bestanden (docs-rapporten,
  screenshots, evt. functions-restanten) komen **nooit** meer in een
  deploy-commit.
- **`.gitignore` (website)**: `docs/website/screenshots/` (15 MB
  WP-werkbestanden, niet gerefereerd — publieke screenshots leven in
  `assets/screenshots/`) genegeerd. 54 ongetrackte `docs/website/*.md`
  rapporten blijven lokaal (commit is owner's aparte keuze;
  de site-repo's docs-conventie is wel tracked).
- Deploy-scope is damit deterministisch: alleen de 16 goedgekeurde
  content-bestanden + evt. `.gitignore`.

## WP-05 — Release- en buildhygiëne ✅

- `release/`: 3 beta-zips → `release/archive/` (discovery scant alleen
  top-level → buiten active scope). `release/` bevat nu alleen
  `MarwanaOS-1.0.0-win-x64.zip` + `.sha256` + `SHA256SUMS-1.0.0.txt`.
- `installer/output/`: 3 beta-installers → `installer/archive/`;
  output bevat alleen `MarwanaOS-Setup-1.0.0-win-x64.exe`.
- **`.gitignore` uitgebreid**: `dist_*/` (dekt dist_100, dist_preview,
  dist_stable02, dist_ownerprep), `tools/_*`, `tests/_*`,
  `_selftest_*`, `%TEMP%*`, `X core.config`, `math_studio_documents.json`,
  `backend/*.log`, `backend/*.db-shm/-wal`, `installer/*.tempout.iss`.
  Untracked: **254 → 151**. Geen echte artifacts genegeerd
  (`release/*.zip` was al via `*.zip` gedekt —, diehoren niet in git).
- **Installer/dist-ondersoek opgelost**: `tools/build_installer.ps1`
  had hardcoded `dist\`. Nieuw `-DistPath`-param (default `dist`,
  identiek gedrag; validatie als build_release.ps1; rendered .iss
  Source-line wordt herschreven — templates nooit aangeraakt).
  **Getest**: `-DistPath dist_ownerprep` →
  `MarwanaOS-Setup-1.0.0-win-x64.exe` (72 MB) succesvol gecompileerd.
- **Extra bevinding + fix**: `release_candidate.py` band **alle**
  installers in de candidate — een stale installer in een
  discovery-dir zou als release-asset gepubliceerd. Nu: installers
  met mismatched versie (`MarwanaOS-Setup-<versie>-win-*`) worden
  geskippt + warning. Bug in eigen fix (greedy regex + `record.version`
  is None) direct verholpen; test toegevoegd
  (`test_foreign_version_installer_is_excluded`).

## WP-06 — Selectief commitplan (marwana201/MarwanaOS, 377 paden)

**Commit A — release 1.0.0 code** (logisch samenhangend):
-Gewijzigd: alle 123 `M` bestanden (core/, ui/, apps/, whiteboard/,
  locales/, docs/, tests/, specs, installer/*.iss, version.json,
  CHANGELOG.md, RELEASE_NOTES*.md, .github/workflows/).
- Nieuw: `core/{app_status,release_pipeline,release_live_client,
  release_git_remote,website_deploy,animation_library,math_lesson,
  broadcast_keys}.py`, `core/tutorials/`, `ui/tutorials/`,
  `assets/icons/` (ná verificatie dat ze vereist zijn),
  `tools/test_release_{pipeline,live_client,status_gate}.py`,
  `tools/test_broadcasts_clean.py`, `tools/test_{tutorial_*,...}.py`,
  `release-config.json`, `docs/release/*`, `docs/**/*.md`,
  `whiteboard/app/*` nieuwe test/html/js, `.github/workflows/ai-tests.yml`.
- **Bewust NIET**: `experiments/`, `spikes/` (owner-keuze),
  `docs/` screenshots-platen, alle `_`-prefixed probes (nu genegeerd),
  runtime-data (`math_studio_documents.json`), build-output.
- AI Math Animations / GeoGebra: alleen 변경ingen die aantoonbaar bij
  deze release horen (spec-wijzigingen, geogebra-release-packaging-test);
  losse experimenten blijven buiten scope.

**Website-repo**: deploy commit = `git add -u` van de 16 bestanden +
`.gitignore`; 54 docs-rapporten apart owner-besluit.

## WP-07 — Eindvalidatie ✅

| Controle | Resultaat |
|---|---|
| broadcasts.json | `[]`, tests 3/3 ✅ |
| Release-tests (candidate/orchestrator/pipeline/approval/execution/gates/integrity/plan) | **151 passed**, 1 skipped ✅ |
| Installer-version-consistency | 9/9 ✅ |
| Isolated build + installer (-DistPath) | SUCCES ✅ |
| Dry-run met volledige artefactset (zip+installer+checksums) | **DRY_RUN_COMPLETED**, READY_FOR_REVIEW, 36 pass / 0 fail ✅ |
| Installer-lek (beta's) | candidate-filter + archivering ✅ |
| Website branch | 0 behind main, FF-push mogelijk ✅ |
| Share-proxy | geen nieuwe activatie (was al op main, inert zonder env) ✅ |
| `.gitignore` | check-ignore geverifieerd voor alle patronen ✅ |

## Gewijzigde bestanden (deze WP)

- `broadcasts.json` → `[]`
- `.gitignore` (MarwanaOS + marwanaos-website)
- `core/website_deploy.py` — add -u + include_paths
- `core/release_candidate.py` — installer-versiefilter
- `tools/build_installer.ps1` — -DistPath
- `tools/test_broadcasts_clean.py` (nieuw), `tools/test_release_candidate.py` (+1 test)
- `release-config.json` (nieuw), `release/MarwanaOS-1.0.0-win-x64.zip{,.sha256}`,
  `release/SHA256SUMS-1.0.0.txt`
- Verplaatst: `release/archive/`, `installer/archive/` (beta's)
- Website: merge-commit `380e497` (lokaal)

## Resterende eigenaaracties

1. **Committen** MarwanaOS-repo volgens plan WP-06 (of toestemming om
   mij selectief te laten committen — `git add` per pad, nooit `-A`).
2. **Website**: de 16 gewijzigde files + `.gitignore` committen op
   `preview/next-01` (of direct op `main` na merge — keuze), dan
   deploy via pipeline (`push HEAD:main` is FF).
3. **GitHub credential**: PAT (`Contents: Read and write` op beide
   repos) → `MARWANAOS_GITHUB_TOKEN` of GCM.
4. **Owner Console**: dry-run → plan → approval → **Publish**.
5. Optioneel: 54 `docs/website/*.md` rapporten committen; `experiments/`
   en `spikes/`ulieren.
6. Ter info: `functions/`-Share-proxy staat al op main; activeer pas
   als Share truly release is (backend-env's optioneel).
