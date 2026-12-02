# AMBIENT LIGHT — Final Specification (Frozen, v2.6)

Status: **frozen** na validatie in 2.2 (display-path fix), 2.4
(perceptuele curve) en 2.5 (maths/integratie/regressie). Geen verdere
redesigns zonder reproduceerbaar issue of expliciet ontwerpverzoek.

## Architectuur

- Renderer: `ui/ambient_light.py` — autonome module, geen Tk-afhankelijkheid.
- Weergavepad: `ui/desktop.py::_compose_wallpaper()` — de RGBA-verlichtingslaag
  wordt **in de wallpaper-pixels gecomposited** via
  `Image.alpha_composite()`. Er is GEEN apart widget: decorrelatie is
  onmogelijk, widgets/panels/taskbar blijven altijd boven de composiet.
-Wallpaper-bestand op schijf wordt nooit gewijzigd; de composiet is
  display-time only en wordt herberekend bij elke personalisatie-wijziging.
- Live apply: `desktop.apply_ambient()` → recomposite van
  `_wallpaper_base` zonder desktop-rebuild.
- Cache: `ambient_light._cache`(max 10 entries),key
  `(width, height, style, quantized_intensity, accent)`; desktop-side
  `_ambient_shown`-guard voorkomt re-render bij ongewijzigde states.

## Verlichtingsstijlen (ruimtelijke velden)

Velden worden op een 192px canvas getekend, genormaliseerd naar piek 255,
vervolgens BICUBIC gestretched naar het target (banding-vrij).

| Style | Veld | Alpha-plafond @1.0 |
|---|---|---|
| `horizon` (Soft Horizon, default) | Één brede bron boven de upper edge, lange falloff | **34** |
| `architectural` | Grazing light top+linker rand, corner-gewogen | **30** |
| `diffused` | Vier softnessbronnen, geen hotspot, milde lift | **26** |

Tint: `_tint(accent)` = 72% neutraal (214,224,240) + 28% accent —
geen hardcoded blauw; accent wordt live uit `personalization.accent_color` gelezen.

## Intensiteitsmapping (2.4, frozen)

```
i_eff = intensity ** 0.7        # _INTENSITY_GAMMA
lum   = field * i_eff           # genormaliseerd veld 0..255
alpha = lum * PEAK_ALPHA[style] // 255
rgb   = tint[i] * lum // 255    # per kanaal
```

Piek-alpha per sliderpositie (horizon): `0%→0, 15%→8, 25%→12, 35%→16,
50%→20, 75%→27, 100%→34`.
Motivatie: de lineaire mapping liet het onderste ~60% van de slider
onder de zichtbaarheidsdrempel op donkere wallpapers (+0.13 lum bij
default). De gamma tilt het lage/middenbereik in de perceptibele band;
`gamma(1.0)=1.0` houdt het maximum exact intact.

## Configuratie

`personalization.ambient_light = {enabled, style, intensity}`

- Defaults: `enabled=false`, `style="horizon"`, `intensity=0.35`.
- Legacy-migratie: oude `ambient_*`-keys migreren on-read; onaangeroerde
  6.1-defaults (enabled + intensity 1.0 + geen kleur) → OFF.
- Ongeldige `style` → `horizon`; intensity geclampt `[0,1]`.
- Persistentie: config-write via Settings; overleeft herstart.

## UI

Instellingen → Weergave & personalisatie → Ambient Light:
enable-switch, style segmented control (Soft Horizon / Architectural /
Diffused), intensity-slider 0–100% met live % — apply is live, save op
release. i18n: `nl.json` + `en.json`.

## Bekende beperkingen

- Het effect is bewust subtiel (plafond ≤34/255 ≈ 13% alpha);
  op zeer donkere wallpapers is het bij lage intensiteit nog amper
  waarneembaar — dat is het ontwerp, geen bug.
- Renderer-previews (`tools/ambient_preview_24.py`) tonen
  wallpaper+ambient zonder widgets/greeting/taskbar.
- Geen multi-monitor-specifieke velden — het veld strekt over de
  desktop-root-afmetingen.

## Testbewijs

- `tools/test_ambient_light.py`: **17/17 OK** (config/migratie, styles,
  cache, curve, zero-transparantie, alpha_composite-broncheck).
- `tools/test_desktop_layout.py`: 10/10 · `test_desktop4_i18n.py`: 4/4 ·
  `test_desktop_widgets_phase3.py`: 24/24 · `test_desktop4_taskbar.py`: 34/34.
- Volledige suite (2.4-run): 82 ok / 12 failed — alle failures in
  unrelated WIP-areas (ai_tool_g46, math_studio, update_*, e.a.).
- Math-validatie (2.5): ceilings exact, zero→zero, strikt monotoon,
  identieke intensity-mapping over stijlen.
- EXE: `dist/MarwanaOS/MarwanaOS.exe` herbouwd 2026-12-02 ~14:35 met
  de 2.4-curve; launch-validatie naar een vrije mutex-window uitgesteld.
