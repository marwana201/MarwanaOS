# Desktop 3.0 — Widget Library

All widgets read real data sources; nothing is fabricated.

| ID | Naam | Categorie | Data-bron | Size (fr) | Resize | Config |
|---|---|---|---|---|---|---|
| clock | Tijd & datum | Essentials | `datetime.now()` | .20×.13 | nee | hour24 (12/24u) |
| agenda | Agenda vandaag | Productivity | `calendar.json` Today events | .24×.30 | ja | — |
| favorites | Favorieten | Applications | config `favorites` + registry | .26×.34 | ja | — |
| notifications | Notificaties | System | `notification_service` | .24×.26 | ja | — |
| recents | Recent gebruikt | Applications | config `recent_apps` + registry | .24×.26 | ja | — |
| system | Systeem | System | `psutil` cpu_percent + virtual_memory | .18×.17 | nee | — |

## Contract (`WidgetDef`)

`id` stable · `name`/`description` display · `category` grouping ·
`default_size`/`min_size`/`max_size` · `resizable` · `removable` ·
`configurable` + `config_defaults` schema · `allow_multiple`.

## Deliberately absent (documented, not fake)

- **Greeting widget** — greeting is already composited into the
  wallpaper; a second one would duplicate.
- **Weather / network status** — no reliable data source in repo.
- **Focus/productivity timer widget** — classroom_timer is an app;
  embedding it is a future integration, not a stub.
- **Multi-instance widgets** — framework supports it; no shipped
  widget needs it yet.
