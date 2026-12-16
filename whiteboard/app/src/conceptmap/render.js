// Conceptmap-rendering — twee passes:
//
//   renderConceptMaps(ctx, cam, W, H, dpr, maps)
//     Object-pass op het HOOFDcanvas (via de _drawGrid-hook in
//     backgrounds.js): nodes + verbindingscurves in paginacoördinaten.
//     Mee in PDF-export, thumbnails en scherm — zelfde contract als
//     renderMathObjects.
//
//   renderConceptChrome(overlay)
//     Interactie-chrome op de MathOverlay-canvas (CSS-px, zoom-onaf-
//     hankelijk): selectieranden, vier plusknoppen, verbindingsgreep,
//     sleep-indicator en connect-preview. Nooit in export.

import { FONTS } from '../../../quickdraw/packages/core/src/index.js'
import {
  CM_COLORS, CM_SELECTED, CM_LINE, CM_GRIP, CM_PLUS_BG, CM_PLUS_BORDER,
  NODE_RADIUS, colorOf, nodeCX, nodeCY, nodeFont,
  nodeRect, nodeWrappedLines, roundedRectPath, borderPoint,
} from './model.js'

// ---------- object-pass (hoofdcanvas, device-px) ----------------------------

export function renderConceptMaps(ctx, cam, W, H, dpr, maps) {
  if (!Array.isArray(maps) || !maps.length || !(cam.z > 0)) return
  const z = cam.z * dpr
  const devX = (p) => (p + cam.x) * z
  const devY = (p) => (p + cam.y) * z
  const lw = Math.max(1.4, 1.9 * cam.z) * dpr   // lijn breedte, meeschalend

  ctx.save()
  ctx.lineJoin = 'round'
  ctx.lineCap = 'round'

  const nodeById = new Map()
  for (const m of maps) for (const n of m.nodes || []) nodeById.set(n.id, n)

  // verbindingscurves onder de nodes
  ctx.strokeStyle = CM_LINE
  ctx.lineWidth = lw
  for (const m of maps) {
    for (const c of m.connections || []) {
      const a = nodeById.get(c.from), b = nodeById.get(c.to)
      if (!a || !b) continue
      const p1 = borderPoint(a, { x: nodeCX(b), y: nodeCY(b) })
      const p2 = borderPoint(b, { x: nodeCX(a), y: nodeCY(a) })
      // van de aanhechtingen → vloeiende S-curve (boogjes)
      const dx = nodeCX(b) - nodeCX(a), dy = nodeCY(b) - nodeCY(a)
      const len = Math.hypot(dx, dy) || 1
      const k = Math.min(len * 0.5, 120)
      const c1 = { x: p1.x + (dx / len) * k, y: p1.y + (dy / len) * k }
      const c2 = { x: p2.x - (dx / len) * k, y: p2.y - (dy / len) * k }
      ctx.beginPath()
      ctx.moveTo(devX(p1.x), devY(p1.y))
      ctx.bezierCurveTo(devX(c1.x), devY(c1.y), devX(c2.x), devY(c2.y),
                        devX(p2.x), devY(p2.y))
      ctx.stroke()
    }
  }

  // begrippenblokken
  for (const m of maps) {
    for (const n of m.nodes || []) {
      const col = colorOf(n.color)
      const x = devX(n.x), y = devY(n.y)
      const w = n.w * z, h = n.h * z
      const r = NODE_RADIUS * cam.z * dpr
      roundedRectPath(ctx, x, y, w, h, r)
      ctx.fillStyle = col.bg
      ctx.fill()
      ctx.strokeStyle = col.border
      ctx.lineWidth = Math.max(1, 1.5 * cam.z) * dpr
      ctx.stroke()
      // tekst: gecentreerd, automatisch gewrapped op de blokbreedte;
      // fontgrootte per node (resize schaalt node.font mee)
      const lines = nodeWrappedLines(n)
      if (lines.length && String(n.text || '').trim()) {
        const fPx = nodeFont(n) * cam.z * dpr
        ctx.fillStyle = col.ink
        ctx.font = `${fPx}px ${FONTS.sans || 'system-ui, sans-serif'}`
        ctx.textAlign = 'center'
        ctx.textBaseline = 'middle'
        const cy = y + h / 2
        const step = nodeFont(n) * 1.3 * cam.z * dpr
        const y0 = cy - ((lines.length - 1) * step) / 2
        ctx.save()
        roundedRectPath(ctx, x + 2, y + 2, w - 4, h - 4, Math.max(0, r - 2))
        ctx.clip()
        lines.forEach((ln, i) => {
          ctx.fillText(ln, x + w / 2, y0 + i * step)
        })
        ctx.restore()
        ctx.textAlign = 'left'
        ctx.textBaseline = 'alphabetic'
      }
    }
  }
  ctx.restore()
}

// ---------- chrome-pass (overlay, CSS-px) -----------------------------------
// overlay: MathOverlay-instantie. Gebruikt pageToScreen voor posities;
// knoppen/handles zijn schrmvaste formaten (zoom-onafhankelijk) zoals
// in de GeoGebra-referentie.

export const PLUS_R = 9
export const GRIP_R = 5.5
const BTN_GAP = 20   // offset van de rand in CSS-px

// —— helpers die door interact.js gedeeld worden ——

export function cmapScreenRect(ov, node) {
  const ed = ov.hooks.getEditor()
  if (!ed?.pageToScreen) return null
  const a = ed.pageToScreen(node.x, node.y)
  const b = ed.pageToScreen(node.x + node.w, node.y + node.h)
  return { x: a.x, y: a.y, x2: b.x, y2: b.y }
}

// Posities van de 4 plusknoppen + grip voor een node (CSS-px).
export function cmapChromePoints(ov, node) {
  const r = cmapScreenRect(ov, node)
  if (!r) return null
  const cx = (r.x + r.x2) / 2, cy = (r.y + r.y2) / 2
  return {
    rect: r,
    plus: {
      top:    { x: cx, y: r.y - BTN_GAP },
      bottom: { x: cx, y: r.y2 + BTN_GAP },
      left:   { x: r.x - BTN_GAP, y: cy },
      right:  { x: r.x2 + BTN_GAP, y: cy },
    },
    // verbindingsgreep: klein ringetje los van de rand, NEXT TO de
    // top-plus (top-centre is bezet door plus+resize-handle) — zelfde
    // console-hoogte als de plusknoppen zodat het als één bedieningspaar
    // leest. Visueel een ring met link-glyph, geen '+'.
    grip: { x: cx - 17, y: r.y - BTN_GAP },
    // acht resize-handles op de rand/middens (WP-03) — vierkante
    // vorm, visueelDistinct van de ronde plusknoppen
    handles: {
      nw: { x: r.x, y: r.y }, n: { x: cx, y: r.y }, ne: { x: r.x2, y: r.y },
      e:  { x: r.x2, y: cy }, se: { x: r.x2, y: r.y2 }, s: { x: cx, y: r.y2 },
      sw: { x: r.x, y: r.y2 }, w:  { x: r.x, y: cy },
    },
  }
}

export const CM_PLUS_DIRS = ['top', 'bottom', 'left', 'right']

// CSS-cursor per resize-richting
export function cmapResizeCursor(dir) {
  if (dir === 'n' || dir === 's') return 'ns-resize'
  if (dir === 'e' || dir === 'w') return 'ew-resize'
  return dir === 'nw' || dir === 'se' ? 'nwse-resize' : 'nesw-resize'
}

function _drawPlus(ctx, x, y, { hover = false, active = false } = {}) {
  ctx.save()
  ctx.beginPath()
  ctx.arc(x, y, PLUS_R + (hover ? 1.5 : 0), 0, Math.PI * 2)
  ctx.fillStyle = CM_PLUS_BG
  ctx.fill()
  ctx.strokeStyle = active ? CM_SELECTED : (hover ? '#9A8FD0' : CM_PLUS_BORDER)
  ctx.lineWidth = active ? 2 : 1.2
  ctx.stroke()
  // '+'-teken
  ctx.strokeStyle = active ? CM_SELECTED : '#6E63B8'
  ctx.lineWidth = 1.8
  ctx.lineCap = 'round'
  const l = 4
  ctx.beginPath()
  ctx.moveTo(x - l, y); ctx.lineTo(x + l, y)
  ctx.moveTo(x, y - l); ctx.lineTo(x, y + l)
  ctx.stroke()
  ctx.restore()
}

// Hoofd-chrome: selectie + knoppen + grip + connect-preview.
// `st` = ov._cmap-state; wordt door interact.js gevuld.
export function renderConceptChrome(ctx, ov) {
  const st = ov._cmap
  if (!st) return
  const page = ov.hooks.getPage?.()
  if (!page) return
  const maps = page.extensions?.conceptmap?.maps
  if (!maps?.length) return
  const ed = ov.hooks.getEditor?.()
  if (!ed?.pageToScreen) return

  // helper: node opzoeken over alle maps
  const findNode = (mapId, nodeId) => {
    const m = maps.find((x) => x.id === mapId)
    return m ? (m.nodes || []).find((n) => n.id === nodeId) : null
  }

  // 1) selectieranden + vier plusknoppen + grip per geselecteerde node
  const hover = st.hover
  for (const [mapId, ids] of st.sel || []) {
    for (const nodeId of ids) {
      const node = findNode(mapId, nodeId)
      if (!node) continue
      const cp = cmapChromePoints(ov, node)
      if (!cp) continue
      const { rect } = cp
      // selectierand (rect + radius-look via stroked roundrect in
      // schermpx — de page-radix schaalt mee)
      const rr = Math.min(NODE_RADIUS * (ed.camera?.z || 1), 14)
      ctx.save()
      ctx.strokeStyle = CM_SELECTED
      ctx.lineWidth = 2
      roundedRectPath(ctx, rect.x - 3, rect.y - 3,
        rect.x2 - rect.x + 6, rect.y2 - rect.y + 6, rr + 3)
      ctx.stroke()
      ctx.restore()

      // plusknoppen — alleen zichtbaar als deze node "focus" heeft
      // (één geselecteerde node per map toont ze; bij multi-select
      // alleen op de nodes zelf — GeoGebra-gedrag: knoppen op alle
      // geselecteerde nodes is druk; we tonen ze op de hele selectie)
      for (const dir of CM_PLUS_DIRS) {
        const p = cp.plus[dir]
        const hov = hover?.kind === 'plus' && hover.nodeId === node.id &&
                    hover.mapId === mapId && hover.dir === dir
        _drawPlus(ctx, p.x, p.y, { hover: hov, active: hov })
      }
      // verbindingsgreep (kleine ring bovenop de rand — visueel
      //onderscheiden van de plusknoppen)
      const g = cp.grip
      const gHov = hover?.kind === 'grip' && hover.nodeId === node.id &&
                  hover.mapId === mapId
      ctx.save()
      ctx.beginPath()
      ctx.arc(g.x, g.y, GRIP_R + (gHov ? 1 : 0), 0, Math.PI * 2)
      ctx.fillStyle = gHov ? '#FFFFFF' : '#F4F2FB'
      ctx.fill()
      ctx.strokeStyle = gHov ? CM_SELECTED : CM_GRIP
      ctx.lineWidth = gHov ? 2 : 1.4
      ctx.stroke()
      // mini-link-glyph: twee Small punthjes + boog
      ctx.strokeStyle = gHov ? CM_SELECTED : CM_GRIP
      ctx.lineWidth = 1.1
      ctx.beginPath()
      ctx.moveTo(g.x - 2.4, g.y - 0.6); ctx.lineTo(g.x - 0.8, g.y + 1.6)
      ctx.lineTo(g.x + 0.8, g.y - 1.4); ctx.lineTo(g.x + 2.4, g.y + 0.4)
      ctx.stroke()
      ctx.restore()

      // acht resize-handles: kleine vierkanten op de randen/hoeken.
      // Wit met grijze rand; paars bij hover — bewust vierkant zodat
      // ze visueel zijn van de ronde plusknoppen en de grip-ring.
      const HR = 4
      for (const [dir, hp] of Object.entries(cp.handles)) {
        const hOv = hover?.kind === 'resize' && hover.nodeId === node.id &&
                    hover.mapId === mapId && hover.dir === dir
        ctx.fillStyle = hOv ? CM_SELECTED : '#FFFFFF'
        ctx.strokeStyle = hOv ? CM_SELECTED : CM_PLUS_BORDER
        ctx.lineWidth = 1
        ctx.fillRect(hp.x - HR, hp.y - HR, HR * 2, HR * 2)
        ctx.strokeRect(hp.x - HR, hp.y - HR, HR * 2, HR * 2)
      }
    }
  }

  // 2) marquee (sleep over lege ruimte) — rubberrect in schermpx
  if (st.marquee?.active && st.marquee.rect) {
    const r = st.marquee.rect
    const a = ed.pageToScreen(r.x, r.y)
    const b = ed.pageToScreen(r.x2, r.y2)
    ctx.save()
    ctx.strokeStyle = 'rgba(105,82,200,.8)'
    ctx.lineWidth = 1
    ctx.setLineDash([5, 4])
    ctx.strokeRect(Math.min(a.x, b.x), Math.min(a.y, b.y),
      Math.abs(b.x - a.x), Math.abs(b.y - a.y))
    ctx.setLineDash([])
    ctx.restore()
  }

  // 3) connect-preview: tijdelijke curve van grip naar cursor
  if (st.connect) {
    const src = findNode(st.connect.mapId, st.connect.fromId)
    if (src) {
      const cp = cmapChromePoints(ov, src)
      const cur = ed.pageToScreen(st.connect.cursor.x, st.connect.cursor.y)
      if (cp) {
        ctx.save()
        ctx.strokeStyle = CM_SELECTED
        ctx.lineWidth = 2
        ctx.setLineDash([6, 4])
        ctx.beginPath()
        ctx.moveTo(cp.grip.x, cp.grip.y)
        // lichte boog naar de cursor
        const mx = (cp.grip.x + cur.x) / 2, my = (cp.grip.y + cur.y) / 2 - 24
        ctx.quadraticCurveTo(mx, my, cur.x, cur.y)
        ctx.stroke()
        ctx.setLineDash([])
        // doelnode-highlight
        if (st.connect.overId) {
          const dst = findNode(st.connect.mapId, st.connect.overId)
          if (dst) {
            const dr = cmapScreenRect(ov, dst)
            if (dr) {
              roundedRectPath(ctx, dr.x - 3, dr.y - 3,
                dr.x2 - dr.x + 6, dr.y2 - dr.y + 6, 12)
              ctx.strokeStyle = CM_SELECTED
              ctx.lineWidth = 2
              ctx.stroke()
            }
          }
        }
        ctx.restore()
      }
    }
  }
}

// Cursor voor een schermpositie (CSS-px) — 'pointer' op knoppen,
// 'crosshair' op grip, 'move' op nodes, null voor-val-durch.
export function cmapCursorAt(ov, sx, sy) {
  const st = ov._cmap
  const page = ov.hooks.getPage?.()
  const maps = page?.extensions?.conceptmap?.maps
  if (!st || !maps?.length) return null
  const ed = ov.hooks.getEditor?.()
  if (!ed?.screenToPage) return null
  const p = ed.screenToPage(sx, sy)

  // 1) plusknoppen & grip van geselecteerde nodes (screen-space hit)
  for (const [mapId, ids] of st.sel || []) {
    const map = maps.find((m) => m.id === mapId)
    if (!map) continue
    for (const nodeId of ids) {
      const node = (map.nodes || []).find((n) => n.id === nodeId)
      if (!node) continue
      const cp = cmapChromePoints(ov, node)
      if (!cp) continue
      for (const dir of CM_PLUS_DIRS) {
        const bp = cp.plus[dir]
        if (Math.hypot(sx - bp.x, sy - bp.y) <= PLUS_R + 4) {
          st.hover = { kind: 'plus', mapId, nodeId, dir }
          return 'pointer'
        }
      }
      if (Math.hypot(sx - cp.grip.x, sy - cp.grip.y) <= GRIP_R + 5) {
        st.hover = { kind: 'grip', mapId, nodeId }
        return 'crosshair'
      }
      for (const [dir, hp] of Object.entries(cp.handles)) {
        if (Math.hypot(sx - hp.x, sy - hp.y) <= 6) {
          st.hover = { kind: 'resize', mapId, nodeId, dir }
          return cmapResizeCursor(dir)
        }
      }
    }
  }
  // 2) node-hit (page-space rect)
  const hit = cmapNodeAtPage(maps, p.x, p.y)
  if (hit) {
    st.hover = { kind: 'node', mapId: hit.map.id, nodeId: hit.node.id }
    return 'move'
  }
  st.hover = null
  return null
}

// Node op page-positie (topmost = laatste map, laatste node in array).
export function cmapNodeAtPage(maps, x, y) {
  for (let mi = maps.length - 1; mi >= 0; mi--) {
    const map = maps[mi]
    const nodes = map.nodes || []
    for (let ni = nodes.length - 1; ni >= 0; ni--) {
      const n = nodes[ni]
      if (x >= n.x && x <= n.x + n.w && y >= n.y && y <= n.y + n.h) {
        return { map, node: n }
      }
    }
  }
  return null
}

// ---------- universele select-weergave (WP-TOUCH-AND-UNIVERSAL-SELECTION-01)
// In de unified 'select'-modus tekent de overlay de cmap-selectie als
// eigen domein: selectierand + resize-handles per geselecteerde node.
// Plusknoppen/verbindingsgreep blijven 'cmap'-modus-affordances —
// selecteren is manipulatie, niet contentsbewerking.
export function renderCmapSelection(ctx, ov) {
  const st = ov._cmap
  if (!st?.sel?.size) return
  const page = ov.hooks.getPage?.()
  const maps = page?.extensions?.conceptmap?.maps
  if (!maps?.length) return
  const ed = ov.hooks.getEditor?.()
  if (!ed?.pageToScreen) return
  const cam = ed.camera || { z: 1 }
  const findNode = (mapId, nodeId) => {
    const m = maps.find((x) => x.id === mapId)
    return m ? (m.nodes || []).find((n) => n.id === nodeId) : null
  }
  for (const [mapId, ids] of st.sel) {
    for (const nodeId of ids) {
      const node = findNode(mapId, nodeId)
      if (!node) continue
      const cp = cmapChromePoints(ov, node)
      if (!cp) continue
      const { rect } = cp
      const rr = Math.min(NODE_RADIUS * (cam.z || 1), 14)
      ctx.save()
      ctx.strokeStyle = CM_SELECTED
      ctx.lineWidth = 2
      roundedRectPath(ctx, rect.x - 3, rect.y - 3,
        rect.x2 - rect.x + 6, rect.y2 - rect.y + 6, rr + 3)
      ctx.stroke()
      // resize-handles: vierkantjes op randen/hoeken, hover-markering
      // via st.hover (zelfde conventie als cmapHover in cmap-modus)
      const HR = 4
      const hov = st.hover
      for (const [dir, hp] of Object.entries(cp.handles)) {
        const hOv = hov?.kind === 'resize' && hov.nodeId === node.id &&
                    hov.mapId === mapId && hov.dir === dir
        ctx.fillStyle = hOv ? CM_SELECTED : '#FFFFFF'
        ctx.strokeStyle = hOv ? CM_SELECTED : CM_PLUS_BORDER
        ctx.lineWidth = 1
        ctx.fillRect(hp.x - HR, hp.y - HR, HR * 2, HR * 2)
        ctx.strokeRect(hp.x - HR, hp.y - HR, HR * 2, HR * 2)
      }
      ctx.restore()
    }
  }
}
