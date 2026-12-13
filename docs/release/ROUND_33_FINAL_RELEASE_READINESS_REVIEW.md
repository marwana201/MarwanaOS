# ROUND 33 — FINAL RELEASE READINESS REVIEW & PUBLICATION PREPARATION

**Date:** 2026-12-02
**Verdict:** **NOT READY** — publicatie van RC14 als `v1.0.0-beta.4` is geblokkeerd: beta.4 is **reeds publiek uitgebracht** vanaf een andere coderegel.

---

## 1. Sourcecontrole

| Check | Resultaat |
|---|---|
| Branch | `main` ✅ |
| HEAD | `50d62bb` — `fix(desktop): provide feedback for empty lesson assistant` ✅ |
| Parent | `17e2b7a` ✅ |
| Version | `1.0.0-beta.4` (RC14 `_internal/version.json`) ✅ |
| R28–R32 rapporten | Alle aanwezig ✅ |
| Tracked wijzigingen | **0** productcode-wijzigingen; alleen bekende screenshot-docs (`docs/phase_v/shots/*`) ✅ |
| RC14-package hashes | Alle 5 hashes identiek aan R29–R32 ✅ |

## 2. Releaseartefacten — `dist_phase5/RC14/ReleasePackage/`

| Bestand | SHA-256 | Status |
|---|---|---|
| `MarwanaOS-1.0.0-beta.4-win-x64.zip` | `54273ddb…f7f9` | ✅ match |
| `MarwanaOS-Setup-1.0.0-beta.4-win-x64.exe` | `546793d8…1cd2` | ✅ match |
| `updater_manifest.json` (signed) | `d3753200…66ad` | ✅ match, handtekening previously verified |
| `RELEASE_NOTES.md` / `_NL.md` | `4b5ef3c4…` / `8693d8c3…` | ✅ |

Signature/updater-controle herhaald in R32: geldig, pubkey = `OFFICIAL_RELEASE_PUBLIC_KEY`, tamper-rejects OK, update-semantiek correct.

## 3. KRITIEKE VONDST — beta.4 is al publiek

Remote-state (`git ls-remote` + GitHub API, read-only):

- **Tag `v1.0.0-beta.4` bestaat** → commit `c281d98` op branch `release/beta-4` (`chore(release): bump version to 1.0.0-beta.4`)
- **GitHub Release `v1.0.0-beta.4` is GEpubliceerd** (2026-11-28, prerelease, niet-draft) met asset `MarwanaOS-1.0.0-beta.4-win-x64-c281d98.zip` (93 MB, sha256 `17acca4d…4767`, 3 downloads)
- **`origin/main` bevat reeds een ondertekend beta.4-manifest** (`48d52e9 chore(release): publish 1.0.0-beta.4 updater manifest`) dat naar die `-c281d98`-ZIP verwijst — d.w.z. **de updater fetcht op dit moment al een ander beta.4-pakket**
- Publieke beta.3-release blijft intact (tag + release aanwezig)

### Divergentie

- Public beta.4 komt uit `release/beta-4` (`abb7fde` "integrate local WIP" → `c281d98`)
- RC14 komt uit lokale `main` (`aceafc2` → `17e2b7a` → `50d62bb`)
- Lokale `main` is **ahead 4 / behind 2** t.o.v. `origin/main` — de histories divergeren; reconciliatie is nog niet gedaan
- **De gepubliceerde beta.4 bevat de Lesassistent-fix NIET** (geverifieerd: `has_open_items`/`_lesson_assistant_toast` afwezig in `c281d98`)

## 4. Gevolg voor het publicatieplan

Het geplande scenario (tag `v1.0.0-beta.4` aan `50d62bb`, release maken, RC14-manifest publishen) is **onuitvoerbaar zonder damage**:

- Tag `v1.0.0-beta.4` bestaat al en wijst naar een andere commit — verplaatsen zou een gepubliceerde tag herschrijven
- De versie-string `1.0.0-beta.4` is bezet; updaters van beta.3 zien RC14 als "up-to-date" (zelfde versie) — de fix zou **nooit automatisch aankomen**
- Het gepubliceerde manifest op `origin/main` verwijst naar de `-c281d98`-ZIP; RC14-manifest ernaast plaatsen zou conflicteren

### Vereiste herziene opties (beslissing nodig — geen productcode-wijziging in deze ronde)

**Optie A — `v1.0.0-beta.5` (aanbevolen):**
1. Versie bump `1.0.0-beta.4` → `1.0.0-beta.5` in bron (version.json, CHANGELOG, README, INSTALL, installer-config)
2. RC15-build vanaf bumped commit → installer/ZIP → manifest genereren/signen (bestaande tooling)
3. `main` reconciliëren met `origin/main` (merge of herbaseer — divergerende histories)
4. Publiceer als `v1.0.0-beta.5`: nieuwe tag, release, assets; manifest naar repo
5. Bestaande beta.4-release + tag + manifest ongemoeid laten

**Optie B — `v1.0.0-beta.4.1`:** zelfde mechanisme, andere naamgeving.

**Optie C — beta.4 patchen in-place:** NIET aanbevolen — zelfde versie-string omzeilt updater-semantiek; vereist manifest-hash-wijziging onder identieke versie (updaters met cache/`up-to-date`-status mislukken).

In alle opties moet eerst worden beslist of RC14's coderegel (`main`) de toekomstige hoofdlijn wordt, of dat de fix geport moet worden naar `release/beta-4`-stijl. De twee histories delen niet dezelfde inhoud — een merge-beslissing is substantieel.

## 5. Release notes / documentatie

- `RELEASE_NOTES.md` / `_NL.md` in het package: consistent, correcte versie, installation/update-instructies correct, assistant-fix impliciet gedekt onder taskbar/lesondersteuning — geen onware claims gevonden
- `CHANGELOG.md` `[1.0.0-beta.4] — 2026-12-02` aanwezig; README "Current Release: 1.0.0-beta.4 (Public Beta)" — consistent met RC14, maar **deze claim is nu misleidend** zolang public beta.4 een andere build is
- `INSTALL.md` updatestappen consistent

## 6. Rollbackplan (voor toekomstige publicatie)

| Scenario | Actie |
|---|---|
| Verkeerde ZIP geüpload | Asset verwijderen/ Corrigeren op dezelfde release; manifest-hash eerst fixen — anders delivered updater corrupte/afgewezen package |
| Verkeerd manifest | Opruimen/commit revert van `updater_manifest.json` op `main`; publiceer correct ondertekend manifest |
| Ongeldige signature | Niet publiceerbaar — updater wijst af; her-sign met officiële key |
| Installerprobleem | Installer is niet updater-relevant; ZIP is het updatekanaal |
| Updater-probleem | `minimum_version` in manifest kan blokkerende installs uitsluiten; rollback naar beta.3 blijft beschikbaar als release + manifest-backup |
| Publicatie-fout generally | Beta.3 release/tag/manifest ongemoeid laten = theatrale rollbackbasis |

**Nooit** historische releases/tags verwijderen of overschrijven.

## 7. Openstaande voorwaarden

1. **Versiebeslissing**: beta.5 vs beta.4.1 (Optie A/B) — vereist expliciete keuze
2. **Coderegel-beslissing**: `main` (RC14-lijn) vs `release/beta-4` integreren — merge/rebase vereist
3. `main` ↔ `origin/main` divergeren (ahead 4/behind 2) — reconciliatie vóór elke push
4. Versie-bump + RC15-build + nieuwe signing + GitHub release-flow (volledige release-cyclus opnieuw)
5. Eventueel: changelog/notities updaten met expliciete vermelding dat de fix in beta.5 zit

## 8. Definitief oordeel

**NOT READY** — niet omdat het RC14-pakket onvolledig is (het is volledig gevalideerd en ondertekend), maar omdat **de beoogde publicatie-target `v1.0.0-beta.4` al bezet is** door een andere, reeds gepubliceerde build zonder de Lesassistent-fix.

RC14 is release-ready als **inhoud**; het is **niet publiceerbaar onder beta.4**. De kleinste correcte route is Optie A (`v1.0.0-beta.5`), wat een nieuwe releasecyclus entails (versie-bump → build → manifest → sign → release) plus een merge-beslissing tussen de divergerende histories.

**Geen publicatiehandelingen uitgevoerd.** Wacht op expliciete instructie voor de versiebeslissing / Round 34.
