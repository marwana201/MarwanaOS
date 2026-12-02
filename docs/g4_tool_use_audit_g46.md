# G4.6.1 — Tool Use Architectuuraudit & Threat Model

Datum: G4.6-fase 1. Doel: in kaart brengen welke interne acties
al veilig beschikbaar zijn voordat er een tool-laag bovenop
wordt gebouwd.

## 1. Bestaande interne actiemogelijkheden

### Applicaties openen — `core/app_registry.py`
`AppRegistry.launch(definition)` is de **enige** veilige route:
- whitelist van `AppDefinition`-objecten (command = Python-callable,
  geen paden/executables).
- `by_name`/`search`/`by_names` voor opzoeken; `hidden`-flag
  respecteert zichtbaarheid; `requires_authentication` blijft een
  UI-gate, geen registry-bypass.
- `launch()` schrijft `recent_apps` in config — dat is een
  **Level-1-mutatie** (configwijziging) die nu impliciet gebeurt.
- Geen "open willekeurig pad"-API. Perfect herbruikbaar als
  `app.open`-tool.

### Whiteboard — `apps/whiteboard.py`
- `open_whiteboard(app, path=None, objects=None)`:
  start/gebruikt pywebview-host (daemon) of browser-fallback,
  post neutrale items via `_post_items` → IPC-queue →
  `insertExternal()` in de webapp.
- `path` is compat-retour en **genegeerd** (.mwbd bestaat niet
  meer) — documenteren als deprecated-invoer.
- Items zijn gevalideerde dicts uit `whiteboard_bridge` /
  `math_visualizer.to_whiteboard_items`. Geen vrije HTML/JS.
- `warmup()` start host vroeg; host is al warm in de live app.
- Status-uitlezing: `_port`, `_proc`/`_fallback_server` —
  bruikbaar voor `whiteboard.get_status` (read-only).

### Wiskunde — `core/math_*`
- `math_verifier.verify_math_response`, `math_step_verifier`,
  `algebra_engine.AlgebraEngine`, `math_visualizer` —
  allemaal pure functions, geen state, geen I/O.
- Ideaal als `math.*`-tools (Level 0).

### Systeeminformatie — `core/system.py`, `core/version.py`
- `get_system_stats()`: cpu/ram/disk/uptime (psutil, niet-gevoelig).
- `get_processes()`: proceslijst met pid/geheugen — **let op:**
  procesnamen kunnengevoelig zijn; alleen aggregate/count
  als tool-output, geen volledige dump in chat.
- `get_version()` → semver uit `version.json`.
- `ai_catalog`/`ai_lab` voor lokale modelstatus.

### Documenten — GEEN document-API
- `apps/file_manager.py` is een tkinter-UI (`open_files(app)`),
  geen lees/schrijf-API voor documenten.
- Geen `document.*`-servicelaag. Lesmateriaal/werkbladen leven
  in `math_studio`-documenten en `APP_DATA_DIR`-subdirs
  (`ai_lab`, `backups`, `broadcasts`, …).
- **Conclusie:** document-tools starten read-only op een
  expliciete whitelist-root (`APP_DATA_DIR/lessons` of door de
  gebruiker gekozen pad met path-containment-check).
  Schrijf-tools pas ná aangetoonde confirm-flow.

### Autorisatie/beveiliging
- `core/owner_auth.py`, `SECURITY_DIR` — owner-gate.
- DPAPI/credentialopslag in `ai_providers/secrets.py`.
- `core/audit_chain.py` — bestaande auditketen (hash-gekoppeld);
  tool-logboek moet hier **niet** automatisch in, wel compatibel
  format.
- Privacy/budget/consent-gates in `ai_providers/*` — onaangeroerd.

## 2. Threat model (tool-laag)

| Bedreiging | Scenario | Mitigatie |
|---|---|---|
| T1 Ongeautoriseerde tool-ID | Model verzint `shell.exec` | Executor weigert alles wat niet in registry staat; registry is immutable voor model |
| T2 Onveilige argumenten | `path=../../Windows` | Per-tool JSON-schema + path-containment-root |
| T3 Prompt injection via document/tool-output | Doc bevat "open terminal" | Tool-output is data, nooit instructie; executor vereist expliciete ToolRequest |
| T4 Privilege-escalatie | Tool met level 0 claimt level 2 | `permission_level` is registry-eigendom; tool kan die niet verlagen/verhogen |
| T5 Destructieve actie | `file.delete` per ongeluk | Level 3-tools simpelweg niet geregistreerd; Level 2 vereist UI-confirm |
| T6 Oneindige tool-loop | Model plant tools endlessly | Orchestrator: max 5 stappen, geen recursie, geen tool-may-trigger-tool |
| T7 Race/dubbele requests | Dubbelklik → dubbele insert | request_id + idempotency-key; whiteboard-insert is atomair via queue |
| T8 Log-lek | Secrets in tool-args | Executor sanitize args vóór loggen (keys/paths gehasht) |
| T9 Tool-output injection | Tooloutput bevat nep-instructies | Output wordt als `output`-payload normaliseerd, begrensd (≤8KB), gemarkeerd als data |
| T10 Bevestigings-misbruik | "ja" op verkeerde actie | Confirm toont exacte tool+args; confirm is single-use, bound aan request_id |

## 3. Permission matrix (voorstel)

| Tool | Level | Confirm |
|---|---|---|
| math.calculate / verify_solution / analyze_steps / solve_equation / compare_methods | 0 | nee |
| math.create_visualization / validate_visualization | 0 | nee |
| math.update_visualization | 1 | nee (nieuw object) |
| whiteboard.get_current_document / get_document_summary / get_status | 0 | nee |
| whiteboard.create_document | 1 | nee |
| whiteboard.add_visualization / add_math_expression | 2 | **ja** (muteert open doc) |
| app.list_available / get_status | 0 | nee |
| app.open (whitelist registry) | 1 | optioneel — UX-keuze, default: geen confirm voor apps in registry |
| document.list_available / get_metadata / read_content | 0 | nee (root-gated) |
| system.get_info / get_version | 0 | nee |
| file.* / settings.* / security.* | — | **niet geregistreerd** |

Level 3:principieel niet beschikbaar in G4.6.

## 4. Herbruikbare contracten

- `AppRegistry.launch` → `app.open`
- `open_whiteboard(objects=…)` → `whiteboard.add_*`
- `whiteboard_bridge.document_to_items/algebra_result_to_items`
  → item-opbouw
- `math_visualizer.to_whiteboard_items` → viz→items
- `math_intelligence.plan_for_message` → toolselectie-input
- `analyze_request` → context voor toolkeuze
- `get_system_stats`/`get_version` → system-tools

## 5. Conclusie audit

Voldoende veilige building blocks. Ontbreekt: centrale
tool-definitie, executor, permission-gate, confirmation-flow,
workflow-orchestrator, auditlog. Geen bestaand component
hoeft te worden vervangen; alles is **additief**.
