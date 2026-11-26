# Voorstel: PE-gebaseerde architectuurtherkenning voor de updater

Status: **geïmplementeerd + praktijktest geslaagd — merge-ready** · Branch: `feat/pe-arch-detection` · Commits: `52b2c40` (voorstel), `0c3a106` (implementatie).

## Probleem

`normalized_architecture()` gebruikt `platform.machine()`, dat op Windows de
**host**-architectuur rapporteert — niet die van het proces. Een x64-build van
MarwanaOS die op ARM64 Windows draait via Prism-emulatie identificeert zich
als `arm64` → de updater eist een arm64-asset → x64-releases worden geblokkeerd
ook al zou de x64-binary perfect werken. De gate meet het verkeerde ding.

Bewijs (dev-machine, Windows 11 ARM64): x64 `python.exe` (PE `0x8664`) →
`platform.machine()` = `"ARM64"`, `PROCESSOR_ARCHITECTURE` = `AMD64`.

## Ontwerp

### Nieuwe functie `binary_architecture()` in `updater/update_checker.py`

```python
def binary_architecture(exe_path: str | Path | None = None) -> str | None:
    """Return 'x64' or 'arm64' from the PE header of the executable.

    Defaults to sys.executable — for a frozen app that is MarwanaOS.exe
    (or MarwanaOS-Updater.exe inside the updater process), i.e. exactly the
    binary whose release asset must match.
    """
```

Implementatie (pure stdlib, ~25 regels):

1. Open `exe_path` (default `sys.executable`) binaire leesmodus.
2. Lees `e_lfanew` op offset `0x3C` (DWORD) → seek PE-signature.
3. Verifieer `PE\0\0` magic; lees `Machine` (WORD op +4).
4. Mapping: `0x8664 → "x64"`, `0xAA64 → "arm64"`; alles andere
   (`0x14C` i386, `0xAA64`-varianten, ARM64EC `0xA641`, garbage) → `None`.
5. Elke `OSError`/`struct.error`/onverwachte layout → `None` (nooit raise).

### Integratiepunten (main)

| Locatie | Huidig | Nieuw |
|---|---|---|
| `updater/update_checker.py:43` | `architecture or normalized_architecture()` | `architecture or binary_architecture() or normalized_architecture()` |
| `updater_app.py:109` | `arch = normalized_architecture()` | `arch = binary_architecture() or normalized_architecture()` |
| `updater/orchestrator.py:26` | dode import | verwijderen (opruiming) |

`normalized_architecture()` blijft bestaan als **fallback** (host-arch) — de
gate verzwakt niet: unknown binary → fallback → mogelijk `None` →
`unsupported_arch` → update geblokkeerd (fail-closed, zelfde als nu).

### Waarom fallback naar host-arch en niet falen?

PE-leesfout is zeldzaam (corrupte exe zou sowieso niet booten). Fallback op
`platform.machine()` behoudt het huidige gedrag — geen regressie. De
voorkeurvolgorde_binary → host_ is de kern: in 99% van de gevallen wint de
PE-header en is het antwoord correct óók onder emulatie.

### Logregel

Bij detectie via fallback loggen we de bron (`binary` vs `host-fallback`) —
behulpzaam bij diagnose, geen gedrag-verandering.

## Wat NIET verandert

- Manifest- en signaturevalidatie: onaangeroerd.
- Gate-strengheid: asset moet nog steeds exact matchen met detectie.
- `UpdateResult.code`/`reason`-mechanisme (branch `fix/updater-arch-ux`):
  orthogonal, werkt samen.
- Geen ARM64-release, geen native build.

## Testplan

### Unittests (`tools/test_update_foundation.py` of nieuw `test_update_arch.py`)

| # | Scenario | Verwachting |
|---|---|---|
| 1 | `binary_architecture()` op x64 python.exe (deze machine = ARM64 host) | `"x64"` — **de kernfix** |
| 2 | `binary_architecture()` met gefabriceerde PE (`0xAA64`) | `"arm64"` |
| 3 | Gefabriceerde PE `0x14C` (i386) / `0xA641` (ARM64EC) | `None` |
| 4 | Non-PE bestand / leeg / pad | `None` → fallback |
| 5 | `UpdateChecker(..., architecture=None)` op ARM64 host met x64-python | `"x64"` → asset gevonden → `available` (vorige: `no_asset`) |
| 6 | `UpdateChecker(..., architecture="arm64")` expliciet | `no_asset` — gate blijft strict |
| 7 | Bestaande tests | geen regressies |

### Handmatige verificatie (deze machine ís ARM64)

- `binary_architecture()` → `"x64"` (venv python is x64 onder emulatie).
- UpdateChecker zonder architecture-param op manifest met alleen x64-asset
  → `available=True` (was `no_asset`).

### Acceptatiecriteria

- Alle bestaande updater-tests groen + nieuwe arch-tests groen.
- Op een x64 host: identiek gedrag als nu (PE van x64-exe → x64).
- Op ARM64 host met x64-build: update wordt aangeboden (gedrag dat we willen).
- Bij corrupt/onleesbare exe: fallback → zelfde uitkomst als vandaag.

## Risico's

- **PE-parse-bug**: mitigated door conservatieve parsing + `None`-fallback;
  onjuiste arch kan nooit Một asset forceren — gate matcht exact.
- **Toekomstige arm64-native build**: PE zegt `arm64` → gate eist arm64-asset
  → correct automatisch.
- **Updater exe zelf**: `sys.executable` in updater-proces =
  `MarwanaOS-Updater.exe` (x64) → correct.

## Praktijktest op ARM64-laptop — resultaat en bewaarpunten

Getest met `MarwanaOS-ArchTest.exe` (build van `0c3a106`, windowed,
versie `1.0.0-beta.2.1`) op de ARM64-testlaptop:

**Bewijst de test wél:**

- de testbuild start op ARM64 Windows;
- de executable wordt correct als **x64** herkend (PE-header);
- de updater kan de **signed GitHub-manifest** uitlezen en valideren;
- huidige en nieuwste versie worden correct weergegeven
  (`1.0.0-beta.2.1` = `1.0.0-beta.2.1`, geen "up-to-date"-masker, geen
  "geen asset voor architectuur"-melding).

**Bewijst de test NIET:**

- dat een **beta.2**-installatie op de laptop `beta.2.1` daadwerkelijk
  als *beschikbare* update aangeboden krijgt. De testbuild was zelf al
  `beta.2.1`, dus het pad "oudere versie → update aangeboden" is in het
  veld nog niet end-to-end aangetoond (op de dev-machine wel via
  `UpdateChecker` → `available=True`, maar niet via een echte
  beta.2-installatie).

**Expliciete afbakening:** de oorspronkelijke
`Failed to start embedded Python interpreter`-fout bij de
beta.2 → beta.2.1-update wordt **niet** door deze
architectuurfix opgelost. Die crashdiagnose (windowed `runw.exe`-
bootloader vs updater-geëxtraheerde bestanden) loopt afzonderlijk door
en is nog open.

## Open punt voor jou

- Fallback-volgorde `binary → host` vs `binary → fail-closed`: **besloten
  `binary → host`** (goedgekeurd). Implementatie en tests conform.
