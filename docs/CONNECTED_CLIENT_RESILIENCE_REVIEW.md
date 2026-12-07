# Connected Client Resilience Review (T-C2)

**Scope:** client-side retry/herstel van `core/connected/*` + `ui/chat_window.py`.
**Bewijs:** CODE-VERIFIED (+ 4D.3 GEMETEN backend-kill 14/14).
**Geen productiecode gewijzigd.**

---

## 1. Bevindingen

### Architectuur (CODE-VERIFIED)

| Onderdeel | Gedrag |
|---|---|
| `HttpClient.request` | **Geen retries** — "Thin typed client. No retries, no background loops — the caller" (`client.py:38`). Één poging; `URLError/TimeoutError/OSError` → `OfflineError`; timeout default **8s** (`config.py:23`). |
| SSE stream (`chat.py:326-362`) | Exponentiële backoff 1s→30s, reconnect na clean EOF én bij fout; status `connecting/reconnecting/offline`. |
| Auth-fouten | `admin_accounts.py:68-76`: refresh + **één** retry bij `AuthError`. Overige services: geen retry. |
| Token-persistentie | Sessietokens overleven backend-restart (4D.3 GEMETEN). |
| Stream-lifecycle | `subscribe()/unsubscribe(token)` — multi-window-safe; `_teardown_stream` op élke destroy-pad (user WIP, `chat_window.py`, `probe_j/probe_stream.py`). |
| Offline-UX | sticky `_seen_offline` voorkomt status-flapping (`chat_window.py:188-199`); polling-fallback activeert bij stream-dood. |

### Mutatie-idempotentie

| Operatie | Idempotentie | Risico bij timeout→user-resend |
|---|---|---|
| `chat.send` | **Backend-dedup bestaat**: `client_key` + unique `(conversation_id, sender_user_id, client_key)` (`backend/migrations/0007`, `services/chat_messages.py:7`) | ⚠️ **client_key wordt per `send()`-call NIEUW gegenereerd** (`chat.py:235` `uuid4().hex`). Een resend na timeout = nieuwe key → dedup matcht niet → **mogelijke dubbele chatbericht**. |
| `chat.edit/delete/react` | operaties op `message_id` — edit/delete idempotent van aard; react toggle-achtig | Laag |
| `workspace create/update/delete` | **Geen idempotency-key** in contract | ⚠️ resend na "onbekende uitkomst" → dubbele workspace |
| `share/notifications/collab` | geen keys | zelfde klasse, lagere frequentie |

### UI-laag

- `_send_current` wist composer vóór de call → Enter-spam produceert
  géén dubbele send (lege composer = early return). CODE-VERIFIED.
- Foutpad: `messagebox.showerror` + status `offline` — geen retry, geen
  outbox, geen queued-mutations. **Bewust design** ("caller decides").

---

## 2. Classificatie

| # | Bevinding | Klasse |
|---|---|---|
| C2-1 | Geen automatische retries op HTTP-mutaties | **BEKENDE BEPERKING** (by design; fail-fast is VEILIGER dan blind retry) |
| C2-2 | `client_key` per call i.p.v. per gebruikersintentie → post-timeout resend kan dupliceren | **RISICO / ONVOLDOENDE ONDERZOCHT** — reproduceren vereist server-side verificatie dat eerste send landde (kleine race-window) |
| C2-3 | Workspace-mutaties zonder idempotency-contract | **BEKENDE BEPERKING** — zelfde resent-klasse als C2-2 |
| C2-4 | SSE reconnect + backoff + multi-window subscribe/unsubscribe | **OPGELOST/BEVESTIGD** (GEMETEN in e2e-fases + code) |
| C2-5 | Backend-kill → detect ~1.5s, fail-fast ~2s, restart ~3.9s, sessie+data intact | **GEMETEN PASS** (4D.3, 14/14) |

**Geen BEVESTIGDE BUG** die directe fix vereist. C2-2 is de enige met
echte data-integriteitsimpact (dubbele chatbericht is visible annoyance,
geen corruptie).

---

## 3. Aanbevelingen (aparte goedkeuring vereist)

1. **C2-2 fix (klein, geen contractwijziging):** `chat_service.send` accepter
   een optionele `client_key`; `chat_window._send_current` genereert de
   key bij composer-inhoud en hergebruikt 'm bij retry van dezelfde
   textarea-inhoud. Backend-dedup doet dan zijn werk. ~20 regels.
2. **C2-3:** idempotency-key voor `workspace_create` vereist backend-
   contract-uitbreiding → **aparte Ontwerp-beslissing**, niet 1.0-blokkerend
   (user-initiated resend is zeldzaam en zichtbaar).
3. Documenteer timeout-semantiek: `OfflineError` na 8s ≠ "niet uitgevoerd".
   Optioneel: pending-message indicator in UI (toekomst).

**Concludentie:** client-laag is consistent fail-fast + synchrone
worker-threads; duplicaat-risico beperkt tot user-resend na onzekere
uitkomst. Geen acute 1.0-blocker; C2-2 is de beste effort/fix-kandidaat.
