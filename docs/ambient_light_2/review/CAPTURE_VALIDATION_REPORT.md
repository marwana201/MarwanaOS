# AMBIENT LIGHT 2.3 — Visual Review & Capture Validation

## 1. Qué contienen realmente los screenshots

Los 5 PNGs en `docs/ambient_light_2/review/` (capturados 2026-12-01
10:43–10:45 contra el EXE frozen recién construido con el fix 2.2)
**sí contienen el desktop real de MarwanaOS**:

- 1920×1080 px, con el monitor Samsung primario a 125% DPI.
- La franja inferior (~y 1018–1058) coincide con la cápsula de la
  taskbar flotante (geometría física 200,996 1520×72).
- Distribución de luminancia variada con widgets/ventanas visibles —
  no es wallpaper-only, no es el desktop de Windows, no es frame negro.
- `04_architectural_25` contiene además una ventana abierta en la zona
  inferior (contaminación externa durante la captura, documentada en
  la propia galería).

## 2. Galería de comparación

`docs/ambient_light_2/review/gallery.html` — HTML estático que muestra
los 5 PNGs reales a tamaño natural (1920×1080) con estado y metadata de
captura. Sin previews sintéticos ni recreación del efecto: las etiquetas
`<img>` apuntan directamente a los archivos capturados.

Abrir en navegador: `docs/ambient_light_2/review/gallery.html`

## 3. Root cause del "screenshot problem"

La captura en vivo falló por **tres causas ambientales concurrentes**,
no por un defecto del ambient lighting:

1. **Desktop shell-layer**: MarwanaOS es una capa shell — las apps
   (WhatsApp/Chrome del usuario) se sitúan ENCIMA. Un `mss` fullscreen
   captura la app del foreground, no el desktop. Las capturas oscuras
   (mean ~16–31, ~450 colores) eran ventanas foreign en dark mode.
2. **Display sleep**: mss/BitBlt devuelve frames negros con el panel
   en DPMS-off. `SetThreadExecutionState(ES_DISPLAY_REQUIRED)` mitiga
   pero no despierta un panel ya apagado.
3. **Churn de instancias**: durante la sesión el usuario ejecutó
   `tools/admin_login_gui_verify.py` y múltiples `python main.py` que
   spawnean/terminan instancias MarwanaOS constantemente (mutex
   `MarwanaOS_SingleInstance`). El EXE frozen detecta la instancia
   source-run, muestra "MarwanaOS draait al." y termina con rc=0 ~14s
   después del boot — por eso ninguna instancia conseguía estabilizarse
   el tiempo suficiente para una captura HWND-verificada.

Intentos realizados: topmost temporal de HWNDs (funcionó
estructuralmente pero los HWNDs se recrean cada ~8s — "Root mapped"
burst), PrintWindow (Tk no renderiza vía GDI → frame negro), grabs
opportunistas (siempre había una ventana foreign encima).

## 4. Estado de la implementación

Sin cambios — renderer, normalización alpha, techos, estilos,
intensidad, config y UI intactos. Solo se añadió el guard de display
awake al harness de captura (2.2).

## 5. Limitaciones honestas

- **No pude obtener una captura live nueva**: el entorno tenía churn
  de instancias + ventanas foreign cubriendo el shell durante toda la
  sesión. Las 5 PNGs de la galería son del set post-fix 2.2 y son la
  referencia válida para la review estética.
- **No puedo evaluar estéticas visualmente** (sin image-input) — la
  revisión estética queda para el usuario abriendo `gallery.html`.
- El set 04 tiene contaminación de ventana documentada; si se quiere
  una versión limpia, re-ejecutar `tools/ambient_review_capture.py`
  cuando no haya otras instancias MarwanaOS ni apps cubriendo el
  desktop.

## Recomendación

Abrir `docs/ambient_light_2/review/gallery.html` en el navegador para
la review visual de los 5 estados. Si el resultado estético es
satisfactorio, Ambient Light 2.0 queda cerrado; si no, el feedback
visual orientará el siguiente ajuste de diseño.
