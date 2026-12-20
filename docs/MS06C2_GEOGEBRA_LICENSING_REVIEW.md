# MS-06c.2 — GeoGebra Licensing Review

**Scope:** `apps/geogebra_studio.py` + `apps/geogebra_window.py` +
bundled `MarwanaOS-Geogebra.exe` (seen in ms04-prototype layout).
**This is NOT legal advice** — facts vs unresolved questions separated.

## Verified facts (from official GeoGebra sources)

- GeoGebra apps are **free for non-commercial use** — explicitly
  includes teachers/students using them for learning/teaching.
- **Commercial use requires a special license** — publishers, online
  schools, organizations generating revenue must contact
  office@geogebra.org for a License and Collaboration Agreement.
- GeoGebra source is GPLv3+ (geogebra-archive repo); applets/installers
  have their own license file (`_LICENSE.txt` in archive).
- Redistribution of the binary in a commercial product is NOT covered
  by the free non-commercial license.

## MarwanaOS context

- MarwanaOS is a teacher-focused product distributed (planned) via
  Microsoft Store — a commercial channel.
- GeoGebra Studio embeds/launches the official GeoGebra Calculator
  Suite as a subprocess (`MarwanaOS-Geogebra.exe`), not a reimplementation.
- "Non-commercial" depends on USE not user: MarwanaOS itself being a
  commercial product likely makes the bundled use commercial →
  **special license probably required**.

## Unresolved questions (require owner/legal)

1. Is MarwanaOS's Store distribution commercial? (almost certainly yes)
2. Does GeoGebra's non-commercial educational exemption extend to a
   commercial shell app used by teachers? (ambiguous — "use not user"
   clause suggests NO)
3. Does the current bundling (subprocess exe) constitute
   "redistribution" requiring the partnership license?
4. What are the terms/cost of the GeoGebra partnership license?

## Items requiring legal review

- Whether to bundle GeoGebra binaries in the Store MSIX at all.
- Whether a license agreement is needed BEFORE Store submission.
- Attribution requirements if included.

## Recommendation (non-legal)

- **EXCLUDE GeoGebra Studio from the initial Store build** (consistent
  with MS06C1 D5 CONDITIONAL → now leaning EXCLUDE pending license).
- GitHub channel may continue under owner's existing interpretation —
  but flag that the same question applies there.
- If owner wants it in Store: contact GeoGebra partnerships FIRST,
  get license terms in writing, THEN reassess.

## Status: OWNER/LEGAL DECISION REQUIRED — do not include without
written license clarification.
