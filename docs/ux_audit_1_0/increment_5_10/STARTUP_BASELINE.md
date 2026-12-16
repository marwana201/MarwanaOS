# Startup Baseline (eerfgoed van 5.6/5.7)

Geen nieuwe launches in 5.10 — spec §3 staat overtollige
app-launches niet toe, en er is niets te meten wat die launches
zou vereisen.

## Bestaande metingen (warm, frozen exe)

| Build | Mediaan | Runs |
|---|---:|---|
| 5.6 stale beta.2.1 | 14.158s | 14.16 / 14.88 / 12.04 |
| 5.7 current dirty-tree | 11.464s | 13.53 / 11.46 / 11.40 |

Contract: launch → eerste `<Map>` (boot-marker = desktop-ready).

## Startup-fasen (uit 5.7-analyse)

1. Process spawn + Python/import init (~0.4–2s)
2. **Signature Boot-animatie ~9.5s** — geplande brand-UX, 65–83%
   van startup
3. Desktop-build (widgets/taskbar) — resteert

**Geen app-init in enige fase.** App-windows zijn user-triggered.
