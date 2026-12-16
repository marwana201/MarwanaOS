# CROSS_APP_CONTRACT — Increment 3.5 Phase B

## Transport-contract (bestaand, hergebruikt)

`POST /__wb_lesson` op de whiteboard-host:

```json
{
  "request_id": "ms-<12 hex>",
  "payload": {
    "spec_version": "1.0",
    "title": "≤200 tekens",
    "topic": "≤60 tekens",
    "pages": [
      {"name": "≤80 tekens",
       "items": [ {"kind": "…", "x": 0, "y": 0, …}, … ]}
    ],
    "stats": {"page_count": n, "item_count": n, "skipped_items": 0}
  }
}
```

- **Idempotentie:** host dedupt op `request_id` (`_lesson_rids`,
  FIFO 200) én de webapp dedupt durable via localStorage
  (`marwanaos.whiteboard.lesson_results`, M6-4) — retry's kunnen
  nooit een tweede document maken.
- **Resultaat:** webapp POST't `{request_id, ok, document_id,
  document_name, page_count, object_count, errors[]}` naar
  `/__wb_lesson_result`; `deliver_lesson` pollt tot timeout (30s).
- **Limieten:** payload ≤2MB, title ≤200, name ≤80, items ≤400/pagina,
  ≤30 pagina's, strings ≤4000, pts ≤500, x/y eindig numeriek.

## Item-contract (ongewijzigd uit `whiteboard_bridge`)

| kind | vereist | optioneel |
|---|---|---|
| text | `text` | x, y, size, color |
| formula | `latex` | x, y |
| expressie | `text` of `latex` | x, y |
| function | `expr` | x, y, label, color |
| segment/triangle/polygon/point | `pts` | x, y, color |
| circle | cx, cy, rx | ry, color |
| ellipse | cx, cy, rx, ry | color |

Alleen deze kinds; alles daarbuiten wordt door
`normalize_item` geweigerd (nooit executie, nooit deserialize-
gevaar — pure dicts met scalars/arrays).

## Nieuw in 3.5: `core/math_whiteboard_transfer.py`

| Functie | Contract |
|---|---|
| `normalize_item(s)` | Defensieve kopie: kinds-allowlist, string-clamp 4000, NaN/inf-coords verwijderd, pts gesaneerd, payload-vereiste per kind. Onbekende velden vallen weg. |
| `build_lesson_payload(title, items, page_name)` | → gevalideerde spec; **pagineert** >380 items over meerdere pagina's (nooit stilletjes afkappen); raise ValueError met NL-problemen bij invaliditeit; eindigt altijd in `validate_lesson_spec` == []. |
| `preview_summary(spec, scope, include_answers)` | Docent-dict voor de dialog: title/scope/item_count/page_count/kinds_nl/include_answers/destination. |
| `new_request_id()` | `ms-<12hex>` — idempotentie-sleutel. |
| `deliver(spec, request_id, timeout)` | Dunne wrapper op `apps.whiteboard.deliver_lesson`; **nooit raise** → foutdict. |

## Wat NIET in het contract zit

- Geen GUI-objecten, geen callables, geen bestandspaden, geen
  Math-Studio-internal document-ID's (document_id blijft bron-
  intern; de whiteboard krijgt een eigen document_id terug).
- Geen teacher_only/ANTWOORD-markering op item-niveau — answers
  zijn gewoon items met ANSWER_COLOR; de *beslissing* zit in
  `include_answers` (checkbox) + preview-waarschuwing.
