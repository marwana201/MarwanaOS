# F-07 Dialog Reassessment

Fresh verification this increment: `grab_set(` inventory =
exactly 5 files (re-grepped).

| File | Class | Status |
|---|---|---|
| ui/dialogs.py | shared contract | RESOLVED — correct by definition |
| ui/command_palette.py | intentional modal palette | INTENTIONAL (also user-modified) |
| apps/marwana_chat_parts/lesson_flow.py | tool-consent dialog | WIP-BLOCKED (untracked ??) |
| apps/marwana_chat_parts/providers.py | cloud-consent dialog | WIP-BLOCKED (untracked ??) |
| apps/math_studio.py | whiteboard-transfer preview | WIP-BLOCKED (modified M, B6-MS9) |

Plus 3 more CTkToplevels inside untracked marwana_chat_parts/
(dialogs.py picker/editor, quality.py) — same WIP gate.

## Contract adoption (5.4, re-verified green in 5.8)

14 dialogs across 9 files on `open_dialog`; test-enforced no
raw grab outside allowlist; contract suite 8/8 + consistency
9/9 + escape 8/8 + 5.5 inventory 5/5 — all re-run green today.

## Verdict

**RESOLVED within safe scope.** Remaining = 3 consent/confirm
dialogs + palette, all fail-closed today (Escape inert ≠
grant). Post-WIP backlog documented with migration conditions.
GUI-verification of migrated dialogs remains a minor
PENDING-USER item bundled into general GUI checks — not a
separate gate.
