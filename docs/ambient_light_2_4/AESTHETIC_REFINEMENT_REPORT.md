# AMBIENT LIGHT 2.4 — Aesthetic Refinement Report

## 1. Visual baseline findings (Phase 1)

**Limitación explícita: no puedo inspeccionar imágenes visualmente**
(sin image-input). Todo lo siguiente es análisis cuantitativo de los
previews renderizados + los 5 PNGs de captura del set 2.2.

Baseline medido sobre el wallpaper real (`assets/wallpaper.png`,
modo center, 1920×1080, accent #4A90E2). Luminancia media del wallpaper
sin tocar: **21.9** (muy oscuro).

| Estado 2.2 | Δ luminancia media | Δ max | Veredicto |
|---|---|---|---|
| horizon 15% | +0.00 | +0.0 | literalmente invisible |
| horizon 25% | +0.04 | +1.3 | invisible |
| **horizon 35% (default)** | **+0.13** | +2.3 | **imperceptible** |
| horizon 50% | +0.37 | +5.7 | apenas |
| horizon 75% | +1.01 | +13.3 | tenue |
| horizon 100% | +1.99 | +25.3 | visible solo arriba |
| architectural 25% | +0.08 | +1.3 | invisible |
| diffused 25% | +0.40 | +1.0 | apenas |

Distribución espacial confirmada (correcta por diseño):
- **horizon**: solo tercio superior (+5.9 a 100%, ~0 abajo) — direccional ✓
- **architectural**: edges superior/laterales — grazing ✓
- **diffused**: lift uniforme en los tres tercios — broad ✓

**Hallazgo central:** el modelo de intensidad lineal deja el ~60% inferior
del slider **por debajo del umbral de visibilidad** sobre este wallpaper
oscuro. El default (35%) producía +0.13 de luminancia — el feature era
técnicamente correcto pero prácticamente invisible.

## 2. Design decisions (Phase 2–4)

**Único cambio implementado: curva perceptual de intensidad `i^0.7`.**

Justificación matemática: el alpha efectivo es lineal en intensidad,
pero la percepción de luz añadida sobre fondos oscuros sigue una ley de
potencia — los deltas pequeños quedan sumergidos bajo el umbral de
contraste del display (~gamma 2.2 del panel + nivel de negro). Una gamma
<1 en la entrada compensa esa compresión perceptiva en el rango bajo.

Propiedades:
- `1.0 → 1.0`: techo alpha intacto (26–34 según estilo, sin cambios).
- `0.35 → ~0.48` efectivo: el default pasa de invisible a sutil-perceptible.
- `0.15 → ~0.27`: antes literalmente 0, ahora traza tenue.
- Monotonía estricta preservada; slider perceptualmente más uniforme.

**No se tocaron** (a propósito, sin evidencia visual para justificarlos):
campos de los 3 estilos, techos alpha, mezcla de tintes 72/28, canvas
de render, caché, config, UI, defaults (enabled=false, horizon, 35%).

## 3. Implementation changes

`ui/ambient_light.py` — 2 cambios quirúrgicos:
```python
_INTENSITY_GAMMA = 0.7          # nueva constante + comentario
# en _render():
i_eff = intensity ** _INTENSITY_GAMMA
lum = stretched.point(lambda v: min(255, int(v * i_eff)))
```
`tools/ambient_preview_24.py` — nuevo: generador de previews
wallpaper+ambient con `scale_wallpaper()` y `alpha_composite()` reales.
`tools/test_ambient_light.py` — +2 tests (curva perceptual).

## 4. Before/after (medido, no estimado)

| Estado | 2.2 dLum | 2.4 dLum |
|---|---|---|
| horizon 15% | +0.00 | +0.05 |
| horizon 25% | +0.04 | +0.17 |
| horizon 35% default | +0.13 | +0.33 (top +1.0, max +5) |
| horizon 50% | +0.37 | +0.63 |
| horizon 75% | +1.01 | +1.24 |
| horizon 100% | +1.99 | **+1.99 (idéntico)** |
| architectural 25% | +0.08 | +0.37 |
| diffused 25% | +0.40 | +1.30 |

## 5. Comparison gallery

`docs/ambient_light_2_4/review/gallery.html` — 22 previews lado a lado
(2.2 vs 2.4), escalera de intensidad completa + architectural/diffused.
**Etiquetados como renderer previews** (wallpaper+ambient, sin widgets/
greeting/taskbar) — no son screenshots de la app.

## 6. Test results

- `tools/test_ambient_light.py`: **17/17 OK** (15 originales + 2 nuevos:
  curva levanta low-end, techo 1.0 preservado, monotonía estricta)
- Suite completa `tools/run_tests.py`: corriendo en background al cierre
  de este informe (resultado en consola; los tests de ambient pasan).

## 7. Performance impact

Un `pow()` adicional por render (cacheado por `(size,style,intensity,
accent)`) — despreciable. Sin cambios de arquitectura ni dependencias.

## 8. Frozen EXE verification

**No rebuilt ni capturado** — el entorno sigue inestable (la tooling de
verify del usuario spawnea/termina instancias MarwanaOS; el EXE frozen
muere ~14s post-boot por el mutex de single-instance). El exe en `dist/`
está además stale respecto a muchos cambios fuente recientes del usuario.
La verificación se hizo con previews del renderer real + tests.

## 9. Remaining limitations

- **Sin aprobación estética**: no puedo juzgar visualmente si el resultado
  "se siente premium". Los previews están para que el usuario decida.
- Los previews no incluyen widgets, greeting ni taskbar — la integración
  con floating glass solo puede juzgarse en la app real.
- Si el usuario considera que incluso el 100% es demasiado sutil o que
  los campos necesitan otra forma, eso requiere otra iteración con
  feedback visual.

## 10. Recommended default configuration

**Sin cambios**: `enabled=false, style=horizon, intensity=0.35`.
Con la curva nueva, el default 35% produce ahora un horizonte suave
perceptible pero contenido (+0.33 lum media, +1.0 en tercio superior,
max +5) — dentro del espíritu "restrained premium".

## Acceptance rule status

Ambient Light 2.4 **NO está aprobada estéticamente** — los tests pasan
y la curva está justificada matemáticamente, pero la aprobación visual
corresponde al usuario abriendo `docs/ambient_light_2_4/review/gallery.html`.
