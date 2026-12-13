# Round 47 — Independent Post-Release Audit v1.0.0-beta.5

**Datum:** 2026-12-03 · **Eindstatus:** PASS WITH WARNINGS · **Scope:** read-only verificatie van de gepubliceerde release

---

## 1. Samenvatting

De publieke beta.5-release is **volledig intact en cryptografisch correct**. Onafhankelijke downloads reproduceren exact de goedgekeurde RC15-hashes; het live manifest is geldig ondertekend en de updater-semantiek is correct. Enkele niet-blokkerende documentatie-referenties gebruiken nog de oude `marwana20`-orgnaam (redirects werken).

## 2. Verificatiemethoden

- GitHub REST API (releases, tags, assets, digest)
- Onafhankelijke downloads naar `%TEMP%\r47_audit` + lokale SHA-256
- `raw.githubusercontent.com` live manifest + `updater.integrity` / `updater.manifest` / `updater.update_checker` (echte updater-codepaden)
- `git ls-remote`, `git status`, git-geschiedenis
- Tamper-tests op live manifest

## 3. Publieke releasecontrole — **PASS**

| Controle | Resultaat |
|---|---|
| Tag `v1.0.0-beta.5` | bestaat; peeled commit **`a77732d`** ✓ |
| Release | `draft: False`, `prerelease: True`, target `a77732d` ✓ |
| Assets | ZIP + Setup + SHA256SUMS, alle `uploaded` ✓ |
| Consistentie | bestandsnamen/versie/notes komen overeen met RC15 ✓ |
| Externe downloads | HTTP 200 voor alle 3 assets (109 MB / 73 MB / 465 B) ✓ |

## 4. Download- en hashresultaten — **PASS**

| Asset | Onafhankelijke SHA-256 | Verwacht (R38–R46) | Match |
|---|---|---|---|
| `MarwanaOS-1.0.0-beta.5-win-x64.zip` | `5eadacd1148d30644c3c0a3b982783e541ce435fd92ca65c69807e8685fcdd7b` | idem | ✓ |
| `MarwanaOS-Setup-1.0.0-beta.5-win-x64.exe` | `61544b3a23c0212bc0689c700a45e8d2cb0b9ee07ee23f526bc900ebda39e171` | idem | ✓ |
| `SHA256SUMS.txt` | `dff03c825d568c75cbf8b24df125ffe48332d946657bb13a94d31c05096c4c5b` | idem | ✓ |

Volledige hashes geverifieerd — geen verkorte hashes gebruikt.

## 5. Manifest & cryptografie — **PASS**

Live manifest (`main/updater_manifest.json`):

- version `1.0.0-beta.5` · channel `beta` · `minimum_version 1.0.0-beta.4` ✓
- assets x64 + arm64-alias → ZIP `5eadacd1…dd7b`, filename correct ✓
- Ed25519: `verify_manifest_authenticity` = **True**; public key = `OFFICIAL_RELEASE_PUBLIC_KEY` ✓
- Tamper-tests: adjusted version → rejected · adjusted hash → rejected · missing signature → rejected ✓

**Hash-verschil verklaard:** live SHA-256 `04571240…0ab3` vs package `1a4d1ea7…4693` — uitsluitend CRLF→LF-normalisatie door Git (live: 0 CRLF / 21 LF; package: 21/21). `json.loads` van beide is **identiek**; canonical signing-payload is whitespace-ongevoelig → handtekening blijft geldig. Geen inhoudsafwijking.

## 6. Updater-compatibiliteit — **PASS** (echte `UpdateChecker`-code, live manifest)

| Huidige versie | Resultaat | Verwacht |
|---|---|---|
| beta.3 | blocked — "too old for this update path" | handmatige installatie ✓ |
| beta.4 | **UPDATE** beschikbaar | update ✓ |
| beta.5 | up-to-date | actueel ✓ |
| beta.6 | up-to-date | actueel, geen downgrade ✓ |

Geen live update uitgevoerd op de primaire laptop.

## 7. Bescherming oudere releases — **PASS**

- Tags beta.1–beta.4 intact (`c281d98` voor beta.4) ✓
- GitHub Releases beta.1–beta.4 live, niet-draft, onaangeroerd (beta.4: 1 asset) ✓
- RC13/RC14 ReleasePackage-manifesten ongewijzigd (RC13/RC14 = `1.0.0-beta.4`, nooit gepubliceerd) ✓
- Root `updater_manifest.json`-geschiedenis: `a2bc42e` (beta.3) → `48d52e9` (beta.4) → `6372ac0` (beta.5) — schone publicatie-trail ✓

## 8. Documentatiecontrole — **WARNING**

- `version.json` = beta.5; README/INSTALL/CHANGELOG/RELEASE_NOTES(NL) consistent met beta.5 ✓
- **Afwijking:** `README.md`, `INSTALL.md`, `RELEASE_NOTES.md` verwijzen nog naar `github.com/marwana20/MarwanaOS` ( Releases/Issues/clone-URL's). De canonical org is `marwana201`. GitHub-redirects maken de links functioneel, maar de referenties zijn niet up-to-date.（：documentatie in een volgende ronde bijwerken — vereist commit, buiten read-only scope.)
- Lokale `main` = `origin/main` = `6372ac0`, schoon (alleen bestaande WIP) ✓

## 9. Afwijkingen

| # | Ernst | Beschrijving |
|---|---|---|
| 1 | WARNING | Docs verwijzen naar oude `marwana20`-org i.p.v. canonical `marwana201` — redirects dekken het, cosmetisch |
| 2 | WARNING | Live-manifest hash (`04571240…`) ≠ package hash (`1a4d1ea7…`) door LF-normalisatie — verklaard, onschuldig |

Geen kritieke afwijkingen.

## 10. Definitief oordeel

**PASS WITH WARNINGS** — release is integer, downloads reproduceren exacte hashes, cryptografie en updater-pad kloppen, geschiedenis is beschermd. De twee warnings zijn niet-blokkerende documentatie/constatatiepunten.

**Geen wijzigingen uitgevoerd.** Wacht op expliciete Round-48-instructies.
