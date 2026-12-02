# G4.6 — Tool Intelligence, OS Integration & Safe Action Execution

Generatie 4, fase G4.6 (security-critical). Architectuuraudit:
`docs/g4_tool_use_audit_g46.md`.

## 1. Architectuur

```
User message
   │
   ▼
core/ai_tools/chat_bridge.py   select_tools() — deterministische
   │                          intentie→toolmapping (GEEN LLM-
   │                          tool-calling; die infra bestaat niet)
   ▼
ToolExecutor.execute()         registry → schema → policy →
   │                          confirm → handler → ToolResult
   ├─ core/ai_tools/registry.py    ToolDefinition/ToolRegistry/
   │                              validate_arguments/audit_event
   ├─ core/ai_tools/policy.py      levels 0-3 + ConfirmationBroker
   ├─ core/ai_tools/executor.py    timeouts, cancel, idempotency,
   │                              output-truncatie, sanitizing
   └─ core/ai_tools/orchestrator.py max-5-stappen workflows
   ▼
core/ai_tools/catalog.py       20 first-party tools
   ▼
bestaande componenten: math_*, math_visualizer,
math_step_verifier, algebra_engine, apps.whiteboard,
AppRegistry.launch, core.system, document-root (read-only)
```

De executor is de **enige** route voor AI-geïnitieerde
tooluitvoering. Geen dynamische imports, geen eval/exec,
geen shell, geen provider-selectie.

## 2. Tool Registry

`ToolDefinition` (frozen dataclass): tool_id (regex
`domein.actie`), name, description, category (8 canonieke +
uitbreidbaar via tuple), input_schema/output_schema,
permission_level (0-3), requires_confirmation, timeout,
enabled, version, mutating.

- `__post_init__` handhaaft invarianten: ongeldige ID/
  categorie/niveau → ValueError; level≥2 forceert
  `requires_confirmation=True`; **level 3 wordt altijd
  disabled** (principieel niet beschikbaar in G4.6).
- `validate_arguments`: JSON-schema-subset (type incl.
  union-types, required, additionalProperties, enum,
  maxLength, pattern, minimum/maximum, items). bool wordt
  voor integer/number geweigerd.
- `public_manifest()`: model-veilige weergave (geen handler).
- Registry is immutable-na-registratie: geen
  register-from-model API.

## 3. Permission Engine

| Level | Betekenis | Confirm |
|---|---|---|
| 0 read-only | math.*, viz.* (create/validate/update), whiteboard.get_*, app.list/get_status, document.* (read), system.get_info | nee |
| 1 app-actie | app.open (AppRegistry-whitelist), whiteboard.create_document | nee |
| 2 muterend | whiteboard.add_visualization, whiteboard.add_math_expression | **ja, single-use** |
| 3 gevoelig | — | nooit beschikbaar |

`ConfirmationBroker`: tokens `cfm-<request_id>`, single-use,
bound aan request_id én argumenten (`consume` verifieert
beide). Geen permanente toestemming.

## 4. Executor

`ToolRequest(tool_id, arguments, request_id, source,
idempotency_key)` → `ToolResult(success, status,
output, error, duration_ms, requires_followup, untrusted=True)`.

- Statussen: completed / failed / denied /
  confirmation_required / timeout / cancelled.
- Handler draait in daemon-thread met `tool.timeout`;
  timeout → `request_cancel` + status timeout.
- `request_cancel(request_id)` markeert pending én lopend.
- Idempotency: voltooide `idempotency_key` → replay-markering
  zonder heruitvoering (voorkomt dubbele whiteboard-inserts).
- Output: JSON-gecontroleerd, ≤8KB, dict→`_truncated`-preview;
  `untrusted=True` — tooloutput is data, nooit instructie.
- Audit: JSONL in `APP_DATA_DIR/tool_audit/` — alleen
  metadata (tool_id, status, level, duration, request_id);
  argumenten met key/token/secret/password-pass-achtige
  namen → `<redacted>`; strings >200 tekens afgekapt.
  Audit-falen breekt nooit de executie.

## 5. Orchestrator

`ToolOrchestrator.run([WorkflowStep])`:
- max `MAX_STEPS = 5`; leeg/te lang → failed;
- sequentieel via executor — elke stap opnieuw
  gevalideerd/geautoriseerd;
- stop bij denied/failed/timeout/cancelled;
- `confirmation_required` pauzeert de workflow (caller kan
  hervatten; idempotente keys voorkomen dubbele mutaties);
- status `partial` wanneer ≥1 stap slaagde maar workflow
  afbreekt; `cancel(wid)` blokkeert volgende stappen;
  geen recursie, geen tool-may-trigger-tool.

## 6. Catalogus (20 tools)

- **mathematics** (L0): `math.calculate` (veilige AST-expr),
  `math.verify_solution` (math_verifier),
  `math.analyze_steps` (step_verifier),
  `math.solve_equation` (algebra_engine),
  `math.compare_methods` (advisory obv solver).
- **visualization** (L0): `math.create_visualization`
  (G4.5-spec + SVG, segments geslimd tot summary),
  `math.validate_visualization`, `math.update_visualization`.
- **whiteboard**: `get_status`, `get_document_summary` (L0);
  `create_document` (L1); `add_visualization`,
  `add_math_expression` (L2, mutating → confirm).
  Items altijd via `to_whiteboard_items`/bridge —
  geen vrije HTML.
- **applications**: `app.list_available`, `app.get_status`
  (L0); `app.open` (L1) → `AppRegistry.launch` (whitelist,
  hidden apps geweigerd, geen paden).
- **documents** (L0, read-only): `list_available`,
  `get_metadata`, `read_content` — root-gated op
  `APP_DATA_DIR` (of `document_root`-context),
  pad-containment (`relative_to`), extensie-whitelist
  (.txt/.md/.json/.csv/.log), ≤200KB, output `untrusted`.
- **system** (L0): `system.get_info` — versie, cpu/ram/disk,
  uptime; geen secrets/processen.

## 7. Chat-integratie

`apps/marwana_chat.py` `send()`:
1. `select_tools(message, executor)` → `ToolPlan` (max 3
   requests); intents: whiteboard-mutatie/open, app.open,
   solve_equation, calculate, analyze_steps.
2. `execute_plan(plan, executor, on_confirm=
   self._confirm_tool_request)` — confirm-dialog is CTkToplevel
   met tool-ID, permissieniveau, argumenten, Bevestigen/
   Annuleren; **lift()+topmost+focus** zodat de modal grab de
   invoer niet onzichtbaar blokkeert (bugfix: "kan niet typen").
3. `summarize_results` → compacte systeemaantekening in
   `full_message` (gemarkeerd als onbetrouwbare data).
4. Diagnostics: `tools` = `tool_id:status`-lijst.
5. Executor lazy-init met `app_registry`-context van
   `self.app.registry`.

`chat_bridge.select_tools` is deterministisch (regex-intenties);
app-naam-extractie stript vulwoorden ("even de calculator"→
"calculator"); expressie-extractie trimt tot parseerbare
Expr. Geen tool alleen "omdat hij er is"; plain vragen →
leeg plan.

## 8. Prompt-injection & onbetrouwbare output

- Tooloutput → `untrusted=True`, ≤8KB, gestructureerd;
  `summarize_results` labelt expliciet "onbetrouwbare data".
- Documenten via `document.read_content` → `untrusted` flag.
- Geen mechanisme output→tool; executor heeft geen
  "execute_output"-pad (getest).
- Args: `additionalProperties: False` waar zinvol → injectie-
  keys (`permission_level`, `confirmed`, `__import__`) denied.
- Path traversal: `resolve()`+`relative_to` containment;
  absolute paths en `..` falen (getest).
- AST-whitelist parser voor `math.calculate`; catalog bevat
  geen eval/exec/subprocess/os.system (AST-gecontroleerd).

## 9. Privacy & provider-gates

- Geen cloud/provider-imports in `core/ai_tools` (test).
- Audit log bevat geen secrets (sanitize + test).
- `local_only`/`hybrid`/`cloud`-gates onaangeroerd; tool-
  uitvoering is per definitie lokaal.
- Geen `.mwbd`-wijziging; whiteboardItems via bestaande IPC.

## 10. Performance (gemeten)

| Meting | Waarde |
|---|---|
| Registry lookup | <0.001 ms |
| Policy evaluation | <0.001 ms |
| Tool execute (math.calculate, L0) | avg 1.19 ms, max 8.08 ms |
| Doel <5ms lookup/policy, <20ms routing | **gehaald** |

## 11. Testen

Zes suites, **123 tests, 0 failures**:
- `test_ai_tool_registry_g46` (23): registratie, duplicaten,
  schema-validatie, disabled, ongeldige IDs.
- `test_ai_tool_policy_g46` (18): levels, confirm-flow,
  broker single-use/arg-binding, level-3 denied.
- `test_ai_tool_executor_g46` (25): execution, args, timeout,
  cancel, idempotency, truncatie, catalogus-smoke.
- `test_ai_tool_orchestrator_g46` (11): sequentieel, max-5,
  fout-stop, partial, confirm-pauze, idempotency.
- `test_ai_tool_security_g46` (22): injection, traversal,
  unauthorized tools, secrets-in-logs, perm-manipulatie,
  output-safety.
- `test_ai_tool_integration_g46` (24): G4.x-intact,
  whiteboard-flow (gemockt), chat-bridge-selectie,
  performance, privacy.

Regressiesweep (16 relevante suites): G4.1–G4.5, provider_
router, math_verifier, chat_*, data_isolation,
config_persistence, ai_lab, consent, chat_providers —
**allemaal OK**.

## 12. GUI-acceptatie

- `_confirm_tool_request` is code-compleet; de lift/topmost-
  fix is op code-niveau geverifieerd. De handmatige GUI-flow
  (dialog openen, Bevestigen/Annuleren, whiteboard daadwerkelijk
  gevuld) is **niet** end-to-end getest — die vereist de
  draaiende applicatie.
- Bekende fix: modal grab blokkeerde invoer als dialog
  onzichtbaar was → lift/topmost toegevoegd.

## 13. Bekende beperkingen

- Toolselectie is regex-deterministisch, geen LLM-tool-calling;
  subtiele intenties ("verplaats die grafiek") worden gemist.
- `whiteboard.get_document_summary` kan webapp-state niet
  synchronisch uitlezen → retourneert host-status.
- `app.open` opent de app maar kan niet vaststellen of de
  app "bezig" is; `get_status` dekt registry-status.
- `document.*` is read-only; schrijf-acties ontbreken nog
  (bewust — pas ná een bewezen confirm-flow).
- Orchestrator-workflows worden niet door de chat automatisch
  gecalled; `chat_bridge` doet max-3 sequentiële requests.
- `math.analyze_steps` uit chat krijgt lege `steps` (caller-
  injectie nog niet gekoppeld aan gesprekscontext).

## 14. Voorstel G4.7

- LLM-tool-calling via provider-structuur (indien_models
  chains ondersteunen),
- document-schrijftools met twee-traps confirm,
- whiteboard-document-state via IPC-uitlezing,
- toolresultaten visueel in chat (chips/badges),
-usage metrics + feedback-loop op toolkeuze.
