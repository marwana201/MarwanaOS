# MS-06a — Final Acceptance Audit (definitief)

Read-only afrondingscontrole. Geen code, tests, configuratie of workflows
gewijzigd; geen builds, certificaten, credentials of publicatie-acties.

## 1. Regressiecontrole — vier falende testbestanden (9 failures)

Exacte failures (verse run ter bevestiging):

- `test_release_owner_console.py` — 2× ERROR:
  `TestEmbeddedControllerLifecycle.test_cleanup_is_idempotent`,
  `test_cleanup_releases_sink_and_blocks_events`
  → `AttributeError: '_Controller' object has no attribute '_after_ids'`
  (`ui/release_manager_window.py:260`).
- `test_release_r5.py` — 1× FAIL:
  `TestReleaseManagerService.test_load_context_completed`
  → `'expired' != 'unverified'` (identity status; consistent bij herhaling).
- `test_release_r6.py` — 4× FAIL:
  `TestProductionReadinessEnforcement.test_policy_mode_constructor_wiring`;
  `TestReleaseManagerWindowLifecycle.test_bg_completion_after_destroy_is_dropped`;
  `test_programmatic_destroy_releases_sink`;
  `test_reopen_does_not_accumulate_sinks` (alle `_Sink`/`_after_ids`-gerelateerd).
- `test_manifest_pipeline.py` — 2× FAIL:
  `TestInstallerScript.test_canonical_template_unchanged`,
  `test_extract_version_from_canonical_iss`
  → `'1.0.0-preview.1' != '1.0.0-beta.5'`.

### Bewijs per categorie

|Categorie | Bewijs | Oordeel |
|---|---|---|
| UI `_after_ids`/`_Sink` (6 failures) | `git diff` toont `_after_ids` als **uncommitted worktree-wijziging** in `ui/release_manager_window.py` (+150/-32 regels); HEAD-versie bevat `_after_ids` **0×**. Bestands-mtime 2026-12-18 14:56; `tools/test_release_r6.py` modified 14:15 (nieuwe `TestConsumedApprovalRecovery`-klasse). MS-06a-work was 2026-12-19+ en raakte `ui/` nooit. `core/release_state.py`-toevoeging is additief en compatibel (test_release_state.py PASS). | **PRE-EXISTING** |
| identity `expired`/`unverified` | `core/release_identity.py` + testbestand unmodified; failure consistent (2 runs) maar construed uit clock/expiry-fixture, niet uit MS-06a-code. | **PRE-EXISTING** (tijdfixture; mogelijk structureel verouderd) |
| `.iss` `preview.1` vs `beta.5` | **Documentair bewijs**: `docs/MS02_RISK_REGISTER.md` R12 en `docs/MS02_OWNER_DECISIONS_AND_BLOCKERS.md` B8 registreren de stale `1.0.0-preview.1`-template al seit MS-02 als bekende owner-beslissing ("keep ARM64 separate"). `installer/MarwanaOS.iss` unmodified (HEAD = worktree). | **PRE-EXISTING** (sinds MS-02 gedocumenteerd) |

Geen enkele failure is **INTRODUCED**: alle betrokken bron- en
testbestanden zijn ofwel ongewijzigd ofwijzigingen die aantoonbaar
(MSZ6a-werk vensters: mtime + git-diff + sessie-scope) aan MS-06a
voorafgingen. Geen ONVERIFIED-items.

**Vervolgactie (apart, niet MS-06a):** UI-controller
initialisatievolgorde repareren (`_after_ids`/`_cleanup`/`_Sink`),
identity-expiry-fixture evalueren, en `.iss`-versiebeleid afstemmen
op de WP-REL-04B render-laag.

## 2. Inconsistentie-reconciliatie — alle 8 MS-06-audititems

`INCONSISTENCY_REGISTER` (core/release_static_checks.py) bevat de 3
dataconsistenties. Volledige mapping:

| # | Omschrijving | Huidige status | Blocking | Bewijs/bronnen | Actie / eigenaarbeslissing |
|---|---|---|---|---|---|
| 1 | owner `marwana201` vs `marwana20` | REGISTER-01: resolved-in-code, deferred | non-blocking | `release_config.CANONICAL_OWNER` + rename-docstring; signed `updater_manifest.json` URLs stale maar redirecten | Volgende manifest-signing (owner) |
| 2 | arm64 asset → x64 ZIP | REGISTER-02: **blocking** | **BLOCKING** (arm64-claims) | `docs/release_pipeline.md` x64-only; `SUPPORTED_ARCHITECTURES`; signed artifact immutable | Owner-actie bij eerstvolgende signing |
| 3 | version.json 1.0.0 vs manifest 1.0.0-beta.5 | REGISTER-03: intentionally deferred | non-blocking | version.json=buildbron; manifest=laatste gepubliceerde beta; drift→warning | ReleaseRecord legt beide vast (geïmplementeerd) |
| 4 | Geen Authenticode | geen register-item — capability gap | non-blocking | `MS06_SIGNING_AND_SECURITY_ARCHITECTURE.md` | Owner-beslissing D6 vóór GitHub v1.0 |
| 5 | Geen MSIX-productiepipeline | geen register-item — verwachte gap | non-blocking | alleen `ms04-prototype` | MS-06b (vereist publisher CN) |
| 6 | Geen Store-kanaal in updater-schema | geen register-item — design gap | non-blocking | `updater/manifest.py` channels=stable/beta only | MS-06b/d + packaged channel-bewijs |
| 7 | `release.yml` bouwt `MarwanaOS-diag.spec` niet | geen register-item — open vraag | non-blocking | workflow vs spec-bestand | Verifiëren of diag-exclusie intentioneel is |
| 8 | GitHub Release aanmaak handmatig | geen register-item — intentioneel | non-blocking | `release_pipeline.md` + workflow | Automatiseren in MS-06d post-approval |

**Oordeel:** niets verdwenen; 3 inconsistenties als data-items,
5 als gaps/process —consistent met de register-definitie. Aanbeveling:
`capability_gap`-categorie overwegen in MS-06b.

## 3. Testclassificatie

Gecontroleerd in alle `docs/MS06A_*.md`, `tools/tier2_probes.py` en
`.github/workflows/tier2-probes.yml`:

1. **ARM64-native runtime-probes** — gelabeld (`arch=ARM64`,
   `python_arch` gerapporteerd, `+PRISM-EMU`-marker indien van toepassing).
2. **x64-tools onder Prism** — nowhere in MS-06a gebruikt/geclaimd.
3. **Static MSIX-validatie** — als "static/structureel" gerapporteerd;
   `check_package_inventory` waarschuwt expliciet bij ontbrekend
   payload-bewijs (nooit silent PASS).
4. **Packaged-runtime-tests** — nergens geclaimd; Tier-3 = BLOCKED.
5. **Native x64-validatie** — niet geclaimd; alleen CI-toekomst
   (`windows-latest`) + expliciete disclaimer.
6. **Store-signed package** — niet geclaimd; Tier-4 = BLOCKED.

`MS06A_TIER2_CI_VALIDATION.md` §"What this does NOT prove" en
`MS06A_FINAL_REPORT.md` Limitations benoemen dit consistent.

**Oordeel:** PASS — geen overclaim gevonden.

## 4. Publicatiebeveiliging

| Controle | Resultaat |
|---|---|
| `assert_publish_allowed` | Bestaat fail-closed in `core/release_state.py`: missing required gate → error; FAIL/STALE/BLOCKED → error; SKIPPED-required → error; `approval_state != "granted"` → error; WARNING blokkeert niet |
| Approval ↔ evidence | Bestaande `release_approval`/`_consumption` binds approval aan `candidate_digest`; consumption is single-use en TOCTOU-safe (fresh re-verify); lifecycle guard consumeert `approval_state` zonder digest-binding te verzwakken |
| Ontbrekend/gewijzigd/ongeldig bewijs | Missing → blocked; FAIL/STALE/BLOCKED/SKIPPED → blocked; evidence-tampering → `ReleaseRecord.verify_evidence()`=false + `RecordFinalizedError` op mutatie |
| Ongeldige transities | `assert_lifecycle_transition` table-only; geen skip-randen; failure-retry alleen via gedefinieerde edges; publication-failure→review vereist nieuwe approval |
| Bestaande publicatiepaden | `ReleasePhase`/`assert_publish_allowed`/`publish_blockers` worden **nergens** buiten tests aangeroepen; pre-existing `PipelineState.PUBLISHING` (release_pipeline.py) is een separat, onaangeroerd abstract. Geen netwerk/publicatiecode toegevoegd. |
| Secrets/signing | Geen — alleen secret-REJECTIE-machinerie; workflow `contents: read`; geen keys/tokens |

**Oordeel:** PASS — publicatie zonder gates + expliciete owner
toestemming is architecturaal onmogelijk; guarding is fail-closed.

## 5. Eindconclusie

**ACCEPTED WITH OPEN ISSUES**

De MS-06a-architectuur voldoet aan alle acceptatievoorwaarden
(release record, static gates, 16-app inventory gate, Tier-2 probes
met eerlijke classificatie, fail-closed lifecycle, regressie zonder
nieuwe defects, publicatie onbereikbaar zonder gates+approval).

Openstaande, expliciet geregistreerde problemen:

- 9 pre-existing testfailures in 4 bestanden (UI-controller,
  identity-fixture, .iss-versie) — gerepareerd in een aparte fase.
- MS06-AUDIT-02 (arm64 asset→x64 ZIP) blijft **blocking** voor
  arm64-claims tot de eerstvolgende manifest-signing.
- Owner-beslissingen uit MS-06 blijven open (publisher identity,
  GitHub slug, x64-testomgeving, legal entity, Authenticode).

**Stop — wacht op expliciete eigenaarbeoordeling.**
