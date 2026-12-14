# WP-Connected-13.1 · Selective Local Commit Report

## Commit

- **Hash:** `06bb93eb694105d386cbb374d96a799245bfb2c3`
- **Message:** `feat(connected): add full conversation messaging workflows`
- **Branch:** `main` — local only, **not pushed**
- **Parent:** `b9e4199` (WP-Connected-12B)
- **origin/main:** `7eedca7` — unchanged; now **4 unpushed local commits**

## Files committed (8)

| File | Change |
|---|---|
| `ui/connected_chat.py` | new — `ConversationPane`, full Conversations surface (+1082) |
| `ui/connected_common.py` | new — shared pure helpers + palette (+180) |
| `ui/connected_window.py` | orchestration only; chat surface delegated to pane (−305 net) |
| `test/test_connected_13_1.py` | new focused suite, 41 tests (+649) |
| `test/test_connected_notif_sse.py` | key-scan extended to all three ui modules; count 36→67 |
| `locales/en.json` | +31 `connected.*` keys (67 total) |
| `locales/nl.json` | +31 `connected.*` keys — exact parity verified |
| `docs/connected/WP_CONNECTED_13_1_IMPLEMENTATION_REPORT.md` | implementation report |

## Selective-staging detail

### `ui/connected_window.py` — crafted per-hunk patch
Working-tree diff had 22 hunks. **12 staged, 10 excluded:**

- **Staged (13.1):** import rewiring, helper removal (modified hunk — `beta_gate` lines surgically dropped), `_chat_pane` lifecycle, SSE/badge/list delegation, conversations-surface replacement, `_render_message`/`_send_message` removal, `_share_selected` + group/DM creation dialog, colleague-chat deep link, cleanup.
- **Excluded (parallel WIP):** the `tr()` i18n sweep hunks (hardcoded Dutch → `tr()` conversions in overview/teams/share/org/colleague dialogs) and the `ensure_beta_ack` gate — all remain uncommitted in the working tree.

### `locales/en.json` / `nl.json` — blob-level crafted staging
Each working-tree diff was a single ~1078-line hunk mixing 31 new `connected.*` keys with ~1000 unrelated WIP keys (`marwanai_f.*`, `tutorial.*`, `settings.*`, `whiteboard.*`). Staged blobs were constructed as **HEAD content + only the 31 `connected.*` key-lines** (verified contiguous block, comma-boundary corrected, JSON re-validated, en/nl parity = 67 keys each). All unrelated locale WIP remains uncommitted.

### Wholesale-staged (verified pure 13.1)
`test/test_connected_notif_sse.py` diff inspected in full — only the key-scan/count changes.

## Verification before commit

- Staged `connected_window.py` compiles (`ast.parse` on staged blob).
- Staged locale JSON valid; connected.* parity en == nl == 67.
- Staged diff scanned: zero `beta_gate`, `marwanai`, `whiteboard`, `math_studio` content (the only match is a WIP-preservation sentence inside the report itself).
- **Tests (working tree ≡ staged content for 13.1 scope):**
  - `pytest test/ -k connected` — **112 passed**
  - focused 4-file run — **90 passed**
  - `tools/test_connected.py` — **72/72 OK**

## Excluded / preserved WIP

- `beta_gate` call + `ui/toast.py` + toast tests, `tr()` i18n sweep in `connected_window.py`, open_dialog migration — still uncommitted.
- All `marwanai_f.*`, `tutorial.*`, `settings.*`, `whiteboard.*` and other locale WIP — still uncommitted.
- Math Studio, Whiteboard, MarwanAI and all other parallel work untouched.
- **540 porcelain entries** remain after commit.

## Remaining uncommitted 13.1-adjacent changes

`ui/connected_window.py` and both locale files remain modified — exclusively parallel WIP (tr-sweep/beta_gate and non-connected keys). No 13.1 content was left behind: every staged hunk was verified against the implementation report scope.

## Boundary confirmation

No push, fetch, deploy, tag, release, amend, reset, stash, clean or revert performed. `origin/main` remains `7eedca7`.
