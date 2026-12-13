# Round 46 — Official Public Release v1.0.0-beta.5

**Datum:** 2026-12-03 · **Status:** PASS — PUBLICLY RELEASED AND VERIFIED

---

## 1. Canonical repository

- GitHub meldde repo-verhuizing `marwana20` → **`marwana201/MarwanaOS`** (API id `1350667420`, public)
- `marwana20/MarwanaOS` redirect → `marwana201/MarwanaOS` (bevestigd via API + raw + download-URLs)
- Lokale `origin`-URL bijgewerkt naar `https://github.com/marwana201/MarwanaOS.git` (geen commitinhoud-wijziging)
- Canonical `main` HEAD voor publicatie: `a77732d` ✓

## 2. Tag

- `v1.0.0-beta.5` bestond niet → aangemaakt als **annotated tag** op `a77732d`
- Remote: tag object `1538629`, peeled commit **`a77732d3d209…`** ✓

## 3. GitHub Release

- **URL:** https://github.com/marwana201/MarwanaOS/releases/tag/v1.0.0-beta.5
- draft: **False** (publiek) · prerelease: True · tag `v1.0.0-beta.5` → `a77732d`
- Body: goedgekeurde `RELEASE_NOTES.md` (EN)

## 4. Gepubliceerde assets (remote digest geverifieerd)

| Asset | Size | SHA-256 (API digest) | = RC15? |
|---|---|---|---|
| `MarwanaOS-1.0.0-beta.5-win-x64.zip` | 109.346.078 | `5eadacd1…dd7b` | ✓ |
| `MarwanaOS-Setup-1.0.0-beta.5-win-x64.exe` | 73.219.292 | `61544b3a…e171` | ✓ |
| `SHA256SUMS.txt` | 465 | `dff03c82…4c5b` | ✓ |

Geen dubbele/verkeerde assets; beta.4-assets onaangeroerd.

## 5. Manifestpublicatie

- Officiële locatie: `updater_manifest.json` in repo-root op `main` (wordt geserveerd via `raw.githubusercontent.com`, geraadpleegd door `DEFAULT_MANIFEST_URL` in `core/auto_update.py`)
- Commit `6372ac0` "chore(release): publish 1.0.0-beta.5 updater manifest" — exact de ondertekende RC15-file, ongewijzigd
- `main` nu `6372ac0`, synchroon met origin
- **Let op:** live hash = `04571240…` i.p.v. package `1a4d1ea7…` — **uitsluitend regeleindes** (git normaliseerde CRLF→LF); JSON-inhoud is identiek, handtekening blijft geldig

## 6. Ed25519-verificatie (live)

- `verify_manifest_authenticity` op live manifest: **True**
- Tampered manifest → rejected (eerder bevestigd)
- Public key = `OFFICIAL_RELEASE_PUBLIC_KEY` (`df6e24e5…7092f`); private key nooit getoond/gekopieerd

## 7. Live-updaterresultaten (tegen live manifest, `UpdateChecker`)

| Huidige versie | Resultaat |
|---|---|
| `1.0.0-beta.3` | **geblokkeerd** — "too old for this update path" ✓ |
| `1.0.0-beta.4` | **UPDATE aangeboden** ✓ |
| `1.0.0-beta.5` | up-to-date ✓ |
| `1.0.0-beta.6` | up-to-date (geen downgrade) ✓ |

- `minimum_version=1.0.0-beta.4`, channel `beta`, assets x64+arm64 (alias) ✓
- Asset-URL's (`marwana20`-host) redirect correct → HTTP 200, juiste filename — updater's HTTP-client volgt redirects

## 8. Beta.4-integriteit

- Tag `v1.0.0-beta.4` → `c281d98` intact; GitHub Release live met origineel ZIP-asset
- Releases beta.1–beta.4 onaangeroerd (beta.4: 1 asset, beta.3: 1 asset)
- RC13/RC14-manifesten niet gewijzigd

## 9. Afwijkingen

- Geen blokkerende. Observaties: (a) repo-verhuizing marwana20→marwana201 — alle oude URLs redirecten correct; (b) live-manifest SHA-256 (= `04571240…`) verschilt van package-hash door LF-normalisatie — inhoud + signature identiek; (c) `gh` CLI afwezig → publicatie via REST API met bestaande git-credentials.

## 10. Publicatiestatus

- Tag `v1.0.0-beta.5` → `a77732d` ✓ · Release publiek met 3 geverifieerde assets ✓ · Manifest live op officiële locatie, signed, semantiek correct ✓
- **v1.0.0-beta.5 is officieel en aantoonbaar gepubliceerd.**

## Eindstatus: **PASS — PUBLICLY RELEASED AND VERIFIED**
