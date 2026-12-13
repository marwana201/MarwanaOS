# ROUND 48 — Final Beta.5 Close-Out & Beta.6 Baseline

> **SUPERSEDED (2026-12-04):** §9 "beta.6-uitgangspositie" is vervangen
> door het officiële besluit: er komt **geen** beta.6; de volgende
> release is stable 1.0.0. Zie
> `ROUND_48_BETA5_RELEASE_CLOSEOUT.md`. Overige inhoud blijft geldig.

**Datum:** 2026-12-03 · **Eindstatus: CLOSED WITH WARNINGS**

---

## 1. Managementsamenvatting

MarwanaOS **v1.0.0-beta.5** is formeel gereleased, publiek beschikbaar als prerelease op GitHub en onafhankelijk post-release geverifieerd. De volledige cyclus — van updater-hardening-port tot live publicatie — is uitgevoerd over Rounds 34–47 met afwisselend uitvoerende en onafhankelijke auditrondes. De release is closed; twee niet-blokkerende warnings zijn geregistreerd voor een volgende onderhoudsronde.

## 2. Definitieve releasegegevens

| Gegeven | Waarde |
|---|---|
| Product | MarwanaOS |
| Versie | `1.0.0-beta.5` |
| Tag | `v1.0.0-beta.5` (annotated → `a77732d`) |
| Release-commit | `a77732d` |
| Manifestpublicatie-commit | `6372ac0` |
| Canonical repository | `marwana201/MarwanaOS` (voorheen `marwana20`, redirect actief) |
| Status | Publiek prerelease |
| Release URL | https://github.com/marwana201/MarwanaOS/releases/tag/v1.0.0-beta.5 |
| ZIP SHA-256 | `5eadacd1148d30644c3c0a3b982783e541ce435fd92ca65c69807e8685fcdd7b` |
| Setup SHA-256 | `61544b3a23c0212bc0689c700a45e8d2cb0b9ee07ee23f526bc900ebda39e171` |
| Manifest (package) SHA-256 | `1a4d1ea7af5510770e2a210c78369f930ca0ecdf839a0aadacae8d0cdce04693` |
| Manifest (live) SHA-256 | `0457124020e6a98535bf55b1a8661f74394525cbfa99f5576129880ea1320ab3` (LF-genormaliseerd) |
| Minimum updater-versie | `1.0.0-beta.4` |
| Signing | Ed25519, pubkey `df6e24e5…7092f` (= `OFFICIAL_RELEASE_PUBLIC_KEY`) |

## 3. Overzicht Rounds 38–47

| Round | Onderwerp | Eindstatus |
|---|---|---|
| 38 | Versiebump + RC15-build | **BUILD SUCCESSFUL** |
| 39 | Onafhankelijke RC15-audit | **PASS** |
| 40 | Manifest-generatie + offline signing | **PASS** |
| 41 | Onafhankelijke finale release-audit | **READY WITH CONDITIONS** |
| 42 | Git-reconciliatiepreflight | **READY WITH CONDITIONS** |
| 43 | Git-reconciliatie (commit `e5fc08b` + merge `a77732d`) | **PASS** |
| 44 | Onafhankelijke pre-push-audit | **PASS — SAFE TO PUSH** |
| 45 | GitHub-synchronisatie | **PASS — GITHUB SYNCHRONIZED** |
| 46 | Officiële publicatie | **PASS — PUBLICLY RELEASED AND VERIFIED** |
| 47 | Onafhankelijke post-release-audit | **PASS WITH WARNINGS** |

Conclusies en versienummers zijn onderling consistent (`1.0.0-beta.5`, RC15, hashes identiek over alle rapporten). Eerdere context: Rounds 34–37 (strategieke audit, whiteboard-beslissing, updater-port, port-audit) vormden de basis voor beta.5.

## 4. Bewijs van officiële publicatie

- Tag `v1.0.0-beta.5` → `a77732d` op `origin` ✓
- GitHub Release publiek, prerelease, 3 assets met remote-digest = RC15-hashes ✓
- `updater_manifest.json` op `main` = ondertekende beta.5-manifest (commit `6372ac0`) ✓
- Live Ed25519-verificatie: **geldig**; tamper-afwijzing bevestigd ✓
- Updater-pad live getest: beta.4 → update aangeboden; beta.3 → geblokkeerd; beta.5+ → actueel ✓

## 5. Resultaten onafhankelijke verificatie (R47)

Onafhankelijke downloads reproduceerden exacte ZIP/Setup-hashes; manifest-crypto, updater-semantiek en releasegeschiedenis allemaal PASS. Het live/package manifest-hash-verschil is verklaard als onschuldige Git LF-normalisatie.

## 6. Bekende warnings en impact

| Warning | Omschrijving | Impact |
|---|---|---|
| **A — oude repo-URL's** | README/INSTALL/RELEASE_NOTES verwijzen naar `marwana20` i.p.v. `marwana201` | Geen blokkade — GitHub-redirects werken; cosmetisch/documentair |
| **B — manifesthashverschil** | live `04571240…` vs package `1a4d1ea7…` | Geen integriteitsprobleem — CRLF→LF; JSON + signature identiek |

Beide zijn niet-blokkerend en gedocumenteerd voor onderhoud.

## 7. Bescherming van oudere releases

- **Beta.4** blijft een bestaande, intacte publieke release (tag `c281d98`, release met ZIP-asset) — onaangeroerd.
- **Beta.5** is een afzonderlijke nieuwe release; geen overschrijving van beta.4-assets.
- **RC13/RC14** blijven historische releasekandidaten; hun manifesten zijn ongewijzigd en nooit gepubliceerd.
- Tags en manifesten beta.1–beta.4 onaangeroerd; publicatie-trail `a2bc42e`→`48d52e9`→`6372ac0` schoon.
- Canonical repository: `marwana201/MarwanaOS`.

## 8. Openstaande aandachtspunten

1. Documentatie-referenties `marwana20` → `marwana201` corrigeren (README, INSTALL, RELEASE_NOTES, evt. andere docs).
2. Overwegen om bij toekomstige releases de manifest-generatie direct met LF-regeleindes te doen en SHA256SUMS te harmoniseren (R47-constatering).
3. `git remote`-URL's in eventuele andere clones/omgevingen bijwerken.

## 9. Voorlopige beta.6-uitgangspositie (backlog — geen goedgekeurde planning)

**A. Documentatie**
- Repo-verwijzingen corrigeren; release notes uniformeren.

**B. Productontwikkeling**
- Whiteboard: dynamische constructiemeetkunde (JS-rebuild in `whiteboard/app/src/math/`, spec = `geometry_solver.py`; uitgesteld uit beta.5).
- Desktop: verdere verfijning Elegant Floating Glass.
- MARWANA AI: verdere gesprekskwaliteitsverbeteringen.
- Connected: uitbreiding en stabiliteit.

**C. Technische aandachtspunten**
- Updater-hardening bewaken; hardwarecompatibiliteit (ARM64-hosts); testdekking; releaseproces/signing controleren.

Prioriteiten worden later afzonderlijk vastgesteld.

## 10. Definitief oordeel

**CLOSED WITH WARNINGS** — beta.5 is volledig afgerond, publiek, cryptografisch ondertekend en onafhankelijk geverifieerd. De twee warnings zijn gedocumenteerde, niet-blokkerende onderhoudspunten.

**Repository ongewijzigd:** deze ronde wijzigde uitsluitend dit rapport; geen productcode, commits, tags, releases of manifesten.

---

*Einde beta.5-releasecyclus. Wacht op expliciete toestemming voor een volgende ontwikkelronde.*
