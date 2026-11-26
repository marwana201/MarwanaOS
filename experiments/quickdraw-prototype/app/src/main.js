// MarwanaOS Whiteboard 3.0 — multi-page prototype (Fase 3A).
// App-laag bovenop de Quickdraw-engine: document/pagina's/opslag/sidebar.
// De Quickdraw Editor wordt per pagina (her)gecreëerd; de Store blijft
// bestaan zodat undo/redo per pagina behouden blijft.

import { createQuickdraw } from '../../quickdraw/packages/core/src/index.js'
import {
  WhiteboardDocument, Page,
  addPage, duplicatePage, duplicateDocument, renamePage, removePage, movePage, defaultPageName, navTarget,
} from './document.js'
import { DocumentStore, WebStorageBackend } from './persistence.js'
import { ThumbnailRenderer, fitCameraBounds } from './thumbnails.js'
import { Sidebar } from './sidebar.js'
import { installBackground, BG_PATTERNS, patternInfo } from './backgrounds.js'
import {
  mathConfig, setMathConfig, patternConflicts, mathObjects, mutateMath, mathUndo, mathRedo, mathCanUndo, mathCanRedo, MathOverlay, OBJECT_TYPES, INSERT_LIBRARY, parseExpr,
  ensureFormulaImage, pageToMath, mathViewportBounds, compileFunc, funcY, funcRoots, funcYAxisHit, createObject,
} from './math/index.js'
import { openFormulaEditor } from './math/formulaEditor.js'
import {
  ExportRenderer, contentBounds, viewportRegion, exportPixels, printPages,
} from './export.js'
import { cloneDocumentForLesson } from './lesson.js'
import { importPdfFile, PdfImportError } from './pdf/import.js'
import { pdfLayerFor, prefetchPdfImages, gcImageArchive, imageRefsInPages, decodedImage, storeImageBlob } from './pdf/images.js'
import { buildMwbdArchive, readMwbdArchive } from './archive.js'

const $ = (sel) => document.querySelector(sel)

const SAVE_LABEL = {
  empty: 'Geen document', saved: 'Opgeslagen', dirty: 'Niet-opgeslagen wijzigingen',
  saving: 'Opslaan…', error: 'Opslaan mislukt',
}
const isEditable = (t) => !!t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' || t.isContentEditable)

class App {
  constructor(docStore, boardEl) {
    this.docStore = docStore
    this.boardEl = boardEl
    this.doc = docStore.doc
    this.active = null
    this.qd = null // { editor, ui, destroy } van de actieve pagina
    this._wired = new Set() // page_id's met store-listener
    this._thumbTimers = new Map() // page_id -> timeout
    this._thumbCache = new Map() // page_id -> { v, canvas }
    this.thumbs = new ThumbnailRenderer({ theme: this.doc.settings.theme, grid: this.doc.settings.grid })
    this._buildChrome()
    this._buildDocMenu()
    this._buildToolbar()
    this._exporter = null // lazy ExportRenderer
    this._exportRect = null // custom exportgebied in paginacoördinaten
    this._areaPick = null // actieve "sleepgebied"-sessie
    this.lesson = null // { backup } tijdens lesmodus; null = normale modus
    // math-interactielaag: één overlay voor alle pagina's; hooks lezen
    // de actieve pagina live, zodat paginawissels geen rebuild nodig hebben
    // modusindicator-chip: continue weergave van de actieve
    // math-overlay-modus (insert/select) — pointer-events:none
    this.modeChip = document.createElement('div')
    this.modeChip.id = 'math-mode-chip'
    this.modeChip.className = 'math-mode-chip'
    this.modeChip.hidden = true
    boardEl.appendChild(this.modeChip)
    this.mathOverlay = new MathOverlay(boardEl, {
      getEditor: () => this.qd?.editor || null,
      getPage: () => this.active,
      getCfg: () => mathConfig(this.active || {}),
      onSceneChanged: () => this._mathSceneChanged(),
      onSelectionChange: () => this._renderMathProps(),
      onStateChange: () => this._updateModeChip(),
      onEditObject: (o) => this._editFormula(o),
      onFuncPick: (o, pt) => this._onFuncPick(o, pt),
      onFuncMenu: (e, o, m) => this._openFuncMenu(e, o, m),
    })
    this.sidebar = new Sidebar($('#sidebar-body'), {
      select: (p) => this.activatePage(p),
      add: () => this.addPage(),
      duplicate: (p) => this.duplicate(p),
      remove: (p) => this.remove(p),
      rename: (p, name) => { renamePage(p, name); this.docStore.scheduleSave(); this.renderSidebar() },
      reorder: (from, to) => { movePage(this.doc, from, to); this.docStore.scheduleSave(); this.renderSidebar() },
      move: (p, d) => this.moveActive(p, d),
    }, { onThumb: (page, canvas, opts) => this.thumbFor(page, canvas, opts) })

    // zijpaneel-toestand (persistente UI-voorkeur, geen documentdata)
    this.sbCollapsed = localStorage.getItem('marwanaos.whiteboard.sidebar') === 'collapsed'
    document.getElementById('app').classList.toggle('sb-collapsed', this.sbCollapsed)
    $('#side-collapse')?.addEventListener('click', () => this._setSidebarCollapsed(!this.sbCollapsed))
    $('#side-rail')?.addEventListener('click', () => this._setSidebarCollapsed(false))
    $('#nav-prev')?.addEventListener('click', () => this.stepPage(-1))
    $('#nav-next')?.addEventListener('click', () => this.stepPage(+1))

    // lesmodus-balk (alleen actief als this.lesson gezet is)
    this._lbTimer = null
    this._lbPointers = 0
    $('#lb-prev')?.addEventListener('click', () => this.stepPage(-1))
    $('#lb-next')?.addEventListener('click', () => this.stepPage(+1))
    $('#lb-overview')?.addEventListener('click', () => this._openPageOverview())
    $('#lb-math')?.addEventListener('click', (e) => {
      e.stopPropagation(); this._lbWake(); this._openMathHub(e.currentTarget)
    })
    $('#lb-full')?.addEventListener('click', () => this._toggleFullscreen())
    $('#lb-exit')?.addEventListener('click', (e) => {
      e.stopPropagation(); this._lbWake(); this._promptLessonExit()
    })
    window.addEventListener('pointermove', () => this._lbWake(), { passive: true })
    window.addEventListener('keydown', () => this._lbWake(), { passive: true })
    // pointer-events dekken muis/stylus/touchuniform; alleen tellen, geen
    // touchstart-luisteraar (zou pointerdown dupliceren)
    window.addEventListener('pointerdown', () => { this._lbPointers++; this._lbWake() }, { passive: true })
    const lbUp = () => { this._lbPointers = Math.max(0, this._lbPointers - 1); this._lbWake() }
    window.addEventListener('pointerup', lbUp, { passive: true })
    window.addEventListener('pointercancel', lbUp, { passive: true })
    document.addEventListener('fullscreenchange', () => this._syncFullscreenBtn())

    docStore.onState((s) => this._setSaveState(s))
    window.addEventListener('beforeunload', () => { if (!this.lesson) this.docStore.flush() })
    // capture-fase: onze paginatoetsen mogen de Quickdraw-editor nooit
    // bereiken (bv. Alt+↑ would anders óók een selectie nudgen)
    window.addEventListener('keydown', (e) => this._onGlobalKey(e), true)
  }

  // ---------- chrome ----------
  _buildChrome() {
    this.docNameEl = $('#doc-name')
    this.pagePosEl = $('#page-pos')
    this.saveEl = $('#save-state')
    this.docNameEl.textContent = this.doc.document_name
    this.docNameEl.addEventListener('dblclick', () => this._renameDocument())
    this.docNameEl.title = 'Dubbelklik om te hernoemen'
    this._syncDocChrome()
  }

  _syncDocChrome() {
    this.docNameEl.textContent = this.doc.document_name
    this.thumbs.setDefaults({ theme: this.doc.settings.theme, pattern: this.doc.settings.grid })
  }

  // ---------- achtergrond per pagina ----------
  _bgFor(page) {
    // coördinatenstelsel-config (page.extensions.math); conflicterende
    // achtergrondpatronen (dubbele raster/assen) worden onderdrukt
    const mc = mathConfig(page)
    let pattern = page.effectivePattern(this.doc.settings.grid)
    if (mc.enabled && patternConflicts(pattern, mc)) pattern = 'blank'
    return {
      pattern,
      spacing: page.background?.spacing,
      math: { cfg: mc, objects: mathObjects(page) },
      pdf: pdfLayerFor(page) || undefined,
    }
  }

  // ---------- PDF-achtergronden ----------
  // Gedecodeerde PDF-bitmaps uit IndexedDB prefetchen; herteken + thumbs
  // verversen zodra ze er zijn (de hook tekent synchron, vandaar async).
  _prefetchPdfImages(pages = this.doc?.pages || []) {
    prefetchPdfImages(pages).then(() => {
      if (!this.qd) return
      this.qd.editor.requestRender?.()
      for (const p of pages) {
        if (p.extensions?.pdf) this.sidebar.refreshThumb(p)
      }
      // formule-cache's: decode pads + dode/missende refs her-stellen
      this._ensureFormulaCaches(pages)
    }).catch((e) => console.warn('PDF-prefetch mislukt:', e))
  }

  // "PDF openen": importeert elke PDF-pagina als whiteboard-pagina met de
  // gerenderde pagina als achtergrondlaag. Werkt in normale én lesmodus —
  // in lesmodus landt alles in de temporäre werkkopie.
  openPdf() {
    if (this._pdfImporting) return
    const input = document.createElement('input')
    input.type = 'file'
    input.accept = 'application/pdf,.pdf'
    input.onchange = async () => {
      const file = input.files?.[0]
      if (!file) return
      await this._importPdf(file)
    }
    input.click()
  }

  async _importPdf(file) {
    this._pdfImporting = true
    try {
      const pages = await importPdfFile(file, {
        onProgress: (d, t) => { if (this.saveEl) this.saveEl.textContent = `PDF importeren… ${d}/${t}` },
      })
      if (!pages.length) throw new PdfImportError('PDF bevat geen pagina\'s')
      // invoegen ná de actieve pagina, volgorde behouden
      const idx = this.active ? this.doc.pages.indexOf(this.active) : -1
      const created = []
      for (const p of pages) {
        const page = new Page({
          page_name: pages.length > 1 ? `PDF ${p.pageNumber}` : (file.name.replace(/\.pdf$/i, '') || 'PDF-pagina'),
          format: { preset: 'free', width: p.w, height: p.h },
          extensions: { pdf: { ref: p.ref, w: p.w, h: p.h, fitted: false } },
        })
        const at = idx < 0 ? this.doc.pages.length : Math.min(idx + 1 + created.length, this.doc.pages.length)
        this.doc.pages.splice(at, 0, page)
        created.push(page)
        this._wire(page)
      }
      this.renderSidebar()
      this.docStore.scheduleSave()
      await prefetchPdfImages(created)
      if (created[0]) this.activatePage(created[0])
      this._toast(`PDF geïmporteerd: ${created.length} pagina${created.length === 1 ? '' : "'s"}`)
    } catch (e) {
      console.error('PDF-import mislukt:', e)
      this._toast(e instanceof PdfImportError ? e.message : `PDF-import mislukt: ${e?.message || e}`)
    } finally {
      this._pdfImporting = false
      this._setSaveState(this.docStore.state)
    }
  }

  // ---------- wiskundelaag (coördinatenstelsel) ----------
  _setMath(patch) {
    const page = this.active
    if (!page) return
    setMathConfig(page, patch)
    page._contentV++
    this.qd?.editor.requestRender()
    this.sidebar.refreshThumb(page)
    this.docStore.scheduleSave()
  }

  _setPageBackground(patch) {
    const page = this.active
    if (!page) return
    Object.assign(page.background, patch)
    page._contentV++
    this.qd?.editor.requestRender()
    this.sidebar.refreshThumb(page)
    this.docStore.scheduleSave()
  }

  _setSaveState(s) {
    this.saveEl.textContent = SAVE_LABEL[s] || s
    this.saveEl.className = 'save-state ' + s
  }

  _renameDocument() {
    const input = document.createElement('input')
    input.className = 'doc-rename'
    input.value = this.doc.document_name
    this.docNameEl.replaceWith(input)
    input.focus(); input.select()
    let done = false
    const commit = (save) => {
      if (done) return
      done = true
      if (save) {
        const v = input.value.trim()
        if (v) this.doc.document_name = v
      }
      input.replaceWith(this.docNameEl)
      this.docNameEl.textContent = this.doc.document_name
      this.docStore.scheduleSave()
      this._buildDocMenu() // namen in "Recente documenten" verversen
    }
    input.addEventListener('keydown', (e) => {
      e.stopPropagation()
      if (e.key === 'Enter') commit(true)
      else if (e.key === 'Escape') commit(false)
    })
    input.addEventListener('blur', () => commit(true))
  }

  // ---------- toolbar ----------
  _buildToolbar() {
    const bg = $('#tb-bg')
    if (bg) bg.addEventListener('click', (e) => {
      e.stopPropagation()
      this._openBgPopover(bg)
    })
    const lessonBtn = $('#tb-lesson')
    if (lessonBtn) lessonBtn.addEventListener('click', (e) => {
      e.stopPropagation()
      // één modusknop: togglet tussen Lesmodus en Normale modus
      this.lesson ? this._promptLessonExit() : this._enterLessonMode()
    })
    const math = $('#tb-math')
    if (math) math.addEventListener('click', (e) => {
      e.stopPropagation()
      this._openMathHub(math)
    })
    // statusbalk-paginanavigatie (altijd zichtbaar, ook zonder sidebar)
    $('#st-prev')?.addEventListener('click', () => this.stepPage(-1))
    $('#st-next')?.addEventListener('click', () => this.stepPage(+1))
    $('#st-pos')?.addEventListener('click', () => this._openPageOverview())
    // statusbar-coördinatenuitlezing (math-eenheden, geen pixels)
    const coordEl = $('#st-coord')
    const board = this.boardEl
    if (coordEl && board) {
      const f2 = (v) => (Math.round(v * 100) / 100).toFixed(2).replace('.', ',')
      board.addEventListener('pointermove', (e) => {
        const page = this.active
        if (!page || !mathConfig(page).enabled || !this.qd?.editor) { coordEl.textContent = ''; return }
        const r = this.mathOverlay.canvas.getBoundingClientRect()
        const p = this.qd.editor.screenToPage(e.clientX - r.left, e.clientY - r.top)
        const m = pageToMath(p.x, p.y, mathConfig(page))
        coordEl.textContent = `x: ${f2(m.x)}  |  y: ${f2(m.y)}`
      })
      board.addEventListener('pointerleave', () => { coordEl.textContent = '' })
    }
  }

  // ---------- documentmenu ----------
  _buildDocMenu() {
    const btn = $('#doc-menu-btn')
    if (!btn) return
    btn.onclick = (e) => {
      e.stopPropagation()
      this._toggleDocMenu(btn)
    }
  }

  _toggleDocMenu(anchor) {
    const old = $('#doc-menu')
    if (old) { old.remove(); document.removeEventListener('pointerdown', this._docMenuCloser); return }
    const menu = document.createElement('div')
    menu.id = 'doc-menu'
    menu.className = 'doc-menu'
    const inLesson = !!this.lesson
    // PDF-acties zijn lesmodus-veilig: import landt in de temporäre
    // werkkopie, export is read-only. Document-mutaties blijven geblokkeerd.
    const item = (label, fn, hint) => {
      const b = document.createElement('button')
      b.className = 'doc-menu-item'
      const s = document.createElement('span'); s.textContent = label
      b.appendChild(s)
      if (hint) { const k = document.createElement('span'); k.className = 'doc-menu-key'; k.textContent = hint; b.appendChild(k) }
      b.addEventListener('click', () => { this._closeDocMenu(); fn() })
      menu.appendChild(b)
    }
    const cap = (text) => {
      const c = document.createElement('div')
      c.className = 'doc-menu-cap'
      c.textContent = text
      menu.appendChild(c)
    }
    const sep = () => menu.appendChild(document.createElement('i'))

    if (!inLesson) {
      cap('Document')
      item('Nieuw document', () => this.newDocument())
      item('Document dupliceren', () => this.duplicateDocument())
      item('Opslaan nu', () => this.docStore.flush())
      sep()
    }
    cap('Importeren')
    item('PDF openen…', () => this.openPdf())
    if (!inLesson) {
      item('Document importeren (.mwbd)…', () => this.importDocument())
      sep()
      cap('Exporteren')
      item('PDF exporteren…', () => this._openExportDialog())
      item('Document exporteren (.mwbd)', () => this.exportDocument())
      sep()
    } else {
      sep()
      cap('Exporteren')
      item('PDF exporteren…', () => this._openExportDialog())
      sep()
    }
    if (!inLesson) {
      const recent = this.docStore.backend.list().slice(0, 8)
      if (recent.length) {
        cap('Recente documenten')
        for (const r of recent) {
          const b = document.createElement('button')
          b.className = 'doc-menu-item' + (r.document_id === this.doc.document_id ? ' current' : '')
          const s = document.createElement('span')
          s.textContent = r.document_name
          s.className = 'doc-menu-name'
          b.appendChild(s)
          const d = document.createElement('span')
          d.className = 'doc-menu-date'
          d.textContent = (r.modified_at || '').slice(0, 10)
          b.appendChild(d)
          b.addEventListener('click', async () => {
            this._closeDocMenu()
            if (r.document_id !== this.doc.document_id) await this.openDocumentById(r.document_id)
          })
          menu.appendChild(b)
        }
      }
    }
    document.body.appendChild(menu)
    const r = anchor.getBoundingClientRect()
    menu.style.left = Math.min(r.right - menu.offsetWidth, window.innerWidth - menu.offsetWidth - 8) + 'px'
    menu.style.top = (r.bottom + 6) + 'px'
    setTimeout(() => {
      this._docMenuCloser = (e) => { if (!menu.contains(e.target)) this._closeDocMenu() }
      document.addEventListener('pointerdown', this._docMenuCloser)
    }, 0)
  }

  _closeDocMenu() {
    const m = $('#doc-menu')
    if (m) m.remove()
    if (this._docMenuCloser) document.removeEventListener('pointerdown', this._docMenuCloser)
    this._docMenuCloser = null
  }

  // ---------- documentacties ----------
  async loadDocument(doc) {
    // destroy actieve editor en alle page-state
    if (this.qd) { this.qd.destroy(); this.qd = null }
    this._wired.clear()
    this._thumbTimers.forEach((t) => clearTimeout(t))
    this._thumbTimers.clear()
    this._thumbCache.clear()
    this.active = null
    this.doc = doc
    this._syncDocChrome()
    this.docStore.doc = doc
    if (doc.pages.length) this.activatePage(doc.pages[0])
    else this.addPage()
    this.renderSidebar()
    this._prefetchPdfImages()
    this._gcImageArchive()
  }

  // Opschoning van het IndexedDB-afbeeldingsarchief: blobs zijn
  // content-addressed en kunnen door meerdere documenten gedeeld
  // worden, dus de keep-set komt uit álle opgeslagen docs plus de
  // actuele (eventueel nog niet geflusht). PDF-blobs hebben géén
  // her-renderpad — bij één onleesbaar document wordt de hele GC
  // geannuleerd i.p.v. blobs te riskeren.
  async _gcImageArchive() {
    const now = Date.now()
    if (now - (this._lastGc || 0) < 30000) return
    this._lastGc = now
    try {
      const keep = new Set()
      for (const r of imageRefsInPages(this.doc?.pages)) keep.add(r)
      for (const e of this.docStore.backend.list()) {
        let raw
        try { raw = this.docStore.backend.load(e.document_id) }
        catch { return } // onleesbaar doc → refs onbekend → niet opschonen
        if (!raw) continue
        const doc = WhiteboardDocument.fromJSON(raw)
        for (const r of imageRefsInPages(doc.pages)) keep.add(r)
      }
      const res = await gcImageArchive(keep)
      if (res.removed) console.info(`Afbeeldingsarchief: ${res.removed} ongebruikte blob(s) opgeruimd`)
    } catch (e) { console.warn('Afbeeldingsarchief-GC overgeslagen:', e) }
  }

  async newDocument() {
    await this.docStore.flush().catch(() => {}) // huidige versie is al autosaved
    const doc = WhiteboardDocument.create('Nieuw document')
    await this.docStore.replace(doc)
    await this.loadDocument(doc)
  }

  async duplicateDocument() {
    const copy = duplicateDocument(this.doc)
    await this.docStore.replace(copy)
    await this.loadDocument(copy)
  }

  async openDocumentById(id) {
    const doc = await this.docStore.openDocument(id)
    if (doc) await this.loadDocument(doc)
  }

  // .mwbd-export (3C.6.5): standalone ZIP-archief met document.json +
  // manifest + alle benodigde archiefafbeeldingen. Strikt: bij één
  // ontbrekende/corrupte blob wordt er géén download gestart.
  async exportDocument() {
    if (!this.docStore.serialize()) return // bump modified_at + null-check
    try {
      const blob = await buildMwbdArchive(this.doc)
      const a = document.createElement('a')
      a.href = URL.createObjectURL(blob)
      a.download = this.doc.document_name.replace(/[^\w\- ]+/g, '').trim().replace(/\s+/g, '-').toLowerCase() + '.mwbd'
      a.click()
      setTimeout(() => URL.revokeObjectURL(a.href), 5000)
    } catch (e) {
      alert('Export mislukt: ' + (e.message || e))
    }
  }

  // .mwbd-import: readMwbdArchive valideert het volledige archief vóór
  // er iets wordt weggeschreven; imágenes komen additief in IDB en de
  // documentstore.replace gebeurt als laatste stap.
  importDocument() {
    const input = document.createElement('input')
    input.type = 'file'
    input.accept = '.mwbd,.json,.zip,application/json,application/zip,application/vnd.marwanaos.mwbd+zip'
    input.onchange = async () => {
      const file = input.files?.[0]
      if (!file) return
      try {
        const result = await readMwbdArchive(file)
        for (const img of result.images) {
          await storeImageBlob(img.hash, img.blob)
        }
        await this.docStore.flush().catch(() => {})
        await this.docStore.replace(result.doc)
        await this.loadDocument(result.doc)
        for (const w of result.warnings || []) this._toast(w)
      } catch (e) {
        alert('Document kon niet worden geopend: ' + (e.message || e))
      }
    }
    input.click()
  }

  // ---------- lesmodus ----------
  // Werkt op een geïsoleerde werkkopie (eigen document_id 'les-…').
  // Het origineel blijft in geheugen én backend onaangeroerd; autosave
  // is gesuspend tot. Exit-keuzes: bewaren-als-nieuw of weggooien.
  async _enterLessonMode() {
    if (this.lesson || this._lessonBusy || !this.doc) return
    this._lessonBusy = true
    try {
      const curPageId = this.active?.page_id || null
      // sla de huidige staat eerst op: het origineel is dan crash-bestendig
      await this.docStore.flush().catch(() => {})
      const backup = this.docStore.doc
      const work = cloneDocumentForLesson(backup)
      if (!work?.pages?.length) throw new Error('leskopie kon niet worden gemaakt')
      this.lesson = { backup, curPageId }
      this.docStore.suspend()
      this._swapLiveDocument(work, curPageId)
      this._setLessonBadge(true)
      this._toast('Lesmodus actief — wijzigingen worden niet automatisch opgeslagen')
    } catch (e) {
      // falen moet zichtbaar zijn: zonder badge/modus blijft de
      // autosave gewoon doorlopen en lijkt lesmodus "niet te werken"
      console.error('Lesmodus kon niet worden gestart:', e)
      this._toast('Lesmodus kon niet worden gestart — zie console')
    } finally { this._lessonBusy = false }
  }

  // verwisselt de live documentreferenties zonder persistente write
  // (spiegelbeeld van loadDocument, maar zonder docStore.replace)
  _swapLiveDocument(doc, preferPageId = null) {
    if (this.qd) { this.qd.destroy(); this.qd = null }
    this._wired.clear()
    this._thumbTimers.forEach((t) => clearTimeout(t))
    this._thumbTimers.clear()
    this._thumbCache.clear()
    this.mathOverlay.setMode('none')
    this.active = null
    this.doc = doc
    this.docStore.doc = doc
    this._syncDocChrome()
    const target = (preferPageId && doc.pages.find((p) => p.page_id === preferPageId)) || doc.pages[0]
    if (target) this.activatePage(target)
    else this.addPage()
    this.renderSidebar()
  }

  _setLessonBadge(on) {
    const b = $('#lesson-badge'), tb = $('#tb-lesson')
    if (b) b.hidden = !on
    if (tb) {
      tb.classList.toggle('on', !!on)
      // één knop, twee toestanden: tekst én icoon wisselen mee
      tb.innerHTML = on
        ? '<svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.6"><rect x="1.5" y="2.5" width="13" height="9" rx="1.5"/><path d="M5.5 14h5"/></svg> Normale modus'
        : '<svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M4 2.5v11l9-5.5z"/></svg> Lesmodus'
    }
    document.body.classList.toggle('lesson-mode', !!on)
    // lesbalk + auto-hide lifecycle
    const bar = $('#lesson-bar')
    if (bar) bar.hidden = !on
    if (on) { this._lbPointers = 0; this._updateLessonBar(); this._lbWake() }
    else {
      clearTimeout(this._lbTimer); this._lbTimer = null
      // terugkeer uit lesmodus mag niet in fullscreen vastlopen
      if (document.fullscreenElement) document.exitFullscreen().catch(() => {})
    }
    // opslagsstatus consistent houden met de modus
    if (on) {
      this.saveEl.textContent = 'Lesmodus — niet opgeslagen'
      this.saveEl.className = 'save-state dirty'
    } else {
      this._setSaveState(this.docStore.state)
    }
  }

  // ---------- lesmodus autobalk ----------
  // Verschijnt bij elke input (pointer/toets), verdwijnt na 2.6s
  // inactiviteit. Nooit tijdens een-active pointer ( tekenen) of open
  // popover/paneel.
  _lbWake() {
    if (!this.lesson) return
    const bar = $('#lesson-bar')
    if (!bar || bar.hidden) return
    bar.classList.remove('idle')
    clearTimeout(this._lbTimer)
    this._lbTimer = setTimeout(() => this._lbMaybeHide(), 2600)
  }

  _lbMaybeHide() {
    if (!this.lesson) return
    const busy = this._lbPointers > 0 ||
      !!document.querySelector('#math-pop, #insert-pop, #math-set, .modal-backdrop')
    if (busy) { this._lbWake(); return }
    const bar = $('#lesson-bar')
    if (bar) bar.classList.add('idle')
  }

  _updateLessonBar() {
    const bar = $('#lesson-bar')
    if (!bar || bar.hidden) return
    const i = this.doc.pages.indexOf(this.active)
    const pos = $('#lb-pos'), prev = $('#lb-prev'), next = $('#lb-next')
    if (pos) pos.textContent = i < 0 ? '' : `${i + 1} / ${this.doc.pages.length}`
    if (prev) prev.disabled = navTarget(i, -1, this.doc.pages.length) === null
    if (next) next.disabled = navTarget(i, +1, this.doc.pages.length) === null
  }

  // ---------- paginsoverzicht (normaal én lesmodus) ----------
  // Grid met thumbnails: klik = openen, icoonknoppen = dupliceren/
  // verwijderen, slepen = herschikken, onderaan "Pagina toevoegen".
  _openPageOverview() {
    const old = $('#page-overview')
    if (old) { old.remove(); return }
    const wrap = document.createElement('div')
    wrap.id = 'page-overview'
    wrap.className = 'modal-backdrop'
    const dlg = document.createElement('div')
    dlg.className = 'modal export-modal po-modal'
    const h = document.createElement('div'); h.className = 'modal-title'; h.textContent = 'Paginaoverzicht'
    dlg.appendChild(h)
    const grid = document.createElement('div'); grid.className = 'po-grid'
    dlg.appendChild(grid)
    const foot = document.createElement('div'); foot.className = 'po-foot'
    const addBtn = document.createElement('button')
    addBtn.className = 'btn ghost'; addBtn.textContent = '+ Pagina toevoegen'
    addBtn.addEventListener('click', () => { this.addPage(); this._ovRender(grid) })
    foot.appendChild(addBtn)
    dlg.appendChild(foot)
    wrap.appendChild(dlg)
    wrap.addEventListener('pointerdown', (e) => { if (e.target === wrap) wrap.remove() })
    document.body.appendChild(wrap)
    this._ovDrag = null
    this._ovRender(grid)
    this._lbWake() // open-paneel houdt de balk zichtbaar
  }

  _ovRender(grid) {
    grid.innerHTML = ''
    this.doc.pages.forEach((p, i) => {
      const card = document.createElement('div')
      card.className = 'po-card' + (p === this.active ? ' current' : '')
      card.draggable = true
      card.dataset.pid = p.page_id

      const thumb = document.createElement('div'); thumb.className = 'po-thumb'
      const canvas = document.createElement('canvas'); canvas.width = 300; canvas.height = 170
      const num = document.createElement('span'); num.className = 'pg-num'; num.textContent = String(i + 1)
      thumb.append(canvas, num)

      const meta = document.createElement('div'); meta.className = 'po-meta'
      const name = document.createElement('span'); name.className = 'po-name'
      name.textContent = p.page_name || `Pagina ${i + 1}`
      const acts = document.createElement('span'); acts.className = 'po-acts'
      const bDup = document.createElement('button')
      bDup.className = 'po-act'; bDup.innerHTML = '⧉'; bDup.title = 'Dupliceren'
      const bDel = document.createElement('button')
      bDel.className = 'po-act danger'; bDel.innerHTML = '✕'; bDel.title = 'Verwijderen'
      acts.append(bDup, bDel)
      meta.append(name, acts)
      card.append(thumb, meta)

      card.addEventListener('click', (e) => {
        if (e.target.closest('.po-act')) return
        const w = document.getElementById('page-overview')
        if (w) w.remove()
        this.activatePage(p)
      })
      bDup.addEventListener('click', (e) => {
        e.stopPropagation()
        this.duplicate(p)
        this._ovRender(grid)
      })
      bDel.addEventListener('click', async (e) => {
        e.stopPropagation()
        await this.remove(p)
        if (document.getElementById('page-overview')) this._ovRender(grid)
      })

      // slepen = herschikken (zelfde patroon als de sidebar)
      card.addEventListener('dragstart', (e) => {
        this._ovDrag = i
        card.classList.add('dragging')
        e.dataTransfer.effectAllowed = 'move'
        e.dataTransfer.setData('text/plain', String(i))
      })
      card.addEventListener('dragend', () => {
        this._ovDrag = null
        grid.querySelectorAll('.dragging, .drop-before, .drop-after')
          .forEach((n) => n.classList.remove('dragging', 'drop-before', 'drop-after'))
      })
      card.addEventListener('dragover', (e) => {
        e.preventDefault()
        e.dataTransfer.dropEffect = 'move'
        const r = card.getBoundingClientRect()
        const before = e.clientY < r.top + r.height / 2
        grid.querySelectorAll('.drop-before, .drop-after')
          .forEach((n) => n.classList.remove('drop-before', 'drop-after'))
        card.classList.add(before ? 'drop-before' : 'drop-after')
      })
      card.addEventListener('drop', (e) => {
        e.preventDefault()
        if (this._ovDrag == null) return
        const r = card.getBoundingClientRect()
        const before = e.clientY < r.top + r.height / 2
        const ti = this.doc.pages.indexOf(p)
        let to = ti + (before ? 0 : 1)
        const from = this._ovDrag
        if (from < to) to -= 1
        if (from !== to && movePage(this.doc, from, to)) {
          this.docStore.scheduleSave()
          this.renderSidebar()
          this._ovRender(grid)
        }
      })
      grid.appendChild(card)
    })
    // thumbnails via de bestaande gedebounceerde cache-pipeline
    requestAnimationFrame(() => {
      if (!grid.isConnected) return
      for (const p of this.doc.pages) {
        const c = grid.querySelector(`.po-card[data-pid="${CSS.escape(p.page_id)}"] canvas`)
        if (c) this.thumbFor(p, c)
      }
    })
  }

  // ---------- fullscreen (lesmodus) ----------
  async _toggleFullscreen() {
    try {
      if (document.fullscreenElement) await document.exitFullscreen()
      else await document.documentElement.requestFullscreen()
    } catch (e) {
      console.warn('Fullscreen niet beschikbaar:', e)
      this._toast('Fullscreen is niet beschikbaar in deze browser')
    }
  }

  _syncFullscreenBtn() {
    const b = $('#lb-full')
    if (b) b.innerHTML = document.fullscreenElement ? '&#x274C;' : '&#x26F6;'
  }

  _promptLessonExit() {
    const old = $('#lesson-exit-modal')
    if (old) old.remove()
    const wrap = document.createElement('div')
    wrap.id = 'lesson-exit-modal'
    wrap.className = 'modal-backdrop'
    const dlg = document.createElement('div')
    dlg.className = 'modal export-modal'
    const h = document.createElement('div'); h.className = 'modal-title'; h.textContent = 'Lesmodus beëindigen'
    dlg.appendChild(h)
    const body = document.createElement('div'); body.className = 'modal-body'
    body.textContent = 'Wil je de lesnotities bewaren? Bij bewaren wordt er een nieuw document aangemaakt — het oorspronkelijke document blijft ongemoeid.'
    dlg.appendChild(body)
    const btns = document.createElement('div'); btns.className = 'modal-actions'
    const mk = (label, cls, fn) => {
      const b = document.createElement('button'); b.className = 'btn ' + cls; b.textContent = label
      b.onclick = () => { wrap.remove(); fn() }
      return b
    }
    btns.append(
      mk('Annuleren', 'ghost', () => {}),
      mk('Weggooien', '', () => this._exitLessonDiscard()),
      mk('Bewaren als nieuw document', '', () => this._exitLessonSave()),
    )
    dlg.appendChild(btns)
    wrap.appendChild(dlg)
    wrap.addEventListener('pointerdown', (e) => { if (e.target === wrap) wrap.remove() })
    document.body.appendChild(wrap)
  }

  // Alle tijdelijke math-UI sluiten: overlay-modus, selectie,
  // popovers en het eigenschappenpaneel. Wordt aangeroepen bij
  // lesmodus-afsluiting zodat er geen besturing op het (verworpen of
  // vervangen) lesdocument achterblijft.
  _closeTransientMathUI() {
    this.mathOverlay.setMode('none')
    this.mathOverlay.cancelFuncPick()
    this._closeFuncMenu()
    this._closeMathPopover()
    this._closeMathSettings()
    this._closeBgPopover()
    this._closeExportDialog()
    this._renderMathProps()
  }

  async _exitLessonDiscard() {
    if (!this.lesson) return
    this._closeTransientMathUI()
    const { backup, curPageId } = this.lesson
    // bij voorkeur de op dit moment bekeken pagina (page_id's van
    // bestaande pagina's zijn identiek in backup en werkkopie)
    const prefer = this.active?.page_id || curPageId
    // werkdocument wordt losgelaten — het is nooit opgeslagen
    this.lesson = null
    this.docStore.resume()
    this._swapLiveDocument(backup, prefer)
    this._setLessonBadge(false)
    this._toast('Lesmodus beëindigd — wijzigingen verworpen')
  }

  async _exitLessonSave() {
    if (!this.lesson) return
    this._closeTransientMathUI()
    const work = this.doc // de les-WERKKOPIE (eigen 'les-…'-id)
    this.lesson = null
    this.docStore.resume()
    // flush() slaat onder de 'les-…'-sleutel op: een NIEUW bibliotheek-
    // document; origin wordt niet aangeraakt
    await this.docStore.replace(work)
    this._setLessonBadge(false)
    const newId = work.document_id
    this._toast(`Lesnotities opgeslagen als nieuw document: ${work.document_name}`,
      { label: 'Openen', fn: () => this.openDocumentById(newId) })
  }

  // ---------- globale toetsenbordnavigatie ----------
  _onGlobalKey(e) {
    if (this._areaPick) return // sleep-selectie Captureert alle toetsen
    if (isEditable(e.target)) return
    const meta = e.ctrlKey || e.metaKey
    if (meta && e.altKey) return // browser/OS-reserved combinaties
    const handled = (fn) => { e.preventDefault(); e.stopPropagation(); fn() }
    if (e.key === 'PageDown') return handled(() => this.stepPage(+1))
    if (e.key === 'PageUp') return handled(() => this.stepPage(-1))
    if (e.altKey && e.key === 'ArrowDown') return handled(() => this.moveActive(this.active, +1))
    if (e.altKey && e.key === 'ArrowUp') return handled(() => this.moveActive(this.active, -1))
    if (e.key === 'Home' && !meta) return handled(() => this.jumpPage(0))
    if (e.key === 'End' && !meta) return handled(() => this.jumpPage(this.doc.pages.length - 1))
  }

  stepPage(d) {
    const i = this.doc.pages.indexOf(this.active)
    const j = navTarget(i, d, this.doc.pages.length)
    if (j !== null) this.activatePage(this.doc.pages[j])
  }
  jumpPage(i) { if (this.doc.pages[i]) this.activatePage(this.doc.pages[i]) }

  // ---------- inklapbare paginazijbalk ----------
  _setSidebarCollapsed(v) {
    this.sbCollapsed = !!v
    document.getElementById('app').classList.toggle('sb-collapsed', this.sbCollapsed)
    try { localStorage.setItem('marwanaos.whiteboard.sidebar', this.sbCollapsed ? 'collapsed' : 'open') } catch {}
    this._updatePageNav()
  }

  _updatePageNav() {
    const nav = $('#page-nav')
    if (!nav) return
    nav.hidden = !this.sbCollapsed
    const i = this.doc.pages.indexOf(this.active)
    const n = this.doc.pages.length
    const pos = $('#nav-pos')
    if (pos) pos.textContent = i >= 0 ? `${i + 1} / ${n}` : `– / ${n}`
    const prev = $('#nav-prev'), next = $('#nav-next')
    if (prev) prev.disabled = i <= 0
    if (next) next.disabled = i < 0 || i >= n - 1
  }
  moveActive(page, d) {
    const i = this.doc.pages.indexOf(page)
    if (i < 0) return
    if (movePage(this.doc, i, i + d)) {
      this.docStore.scheduleSave()
      this.renderSidebar()
    }
  }

  // ---------- pagina lifecycle ----------
  _wire(page) {
    if (this._wired.has(page.page_id)) return
    this._wired.add(page.page_id)
    page.store.listen(() => {
      page._contentV++
      // content wijzigde: thumbnail verversen (gedebounced — een streken
      // levert tientallen diffs per seconde op) + document opslaan
      clearTimeout(this._thumbTimers.get(page.page_id))
      this._thumbTimers.set(page.page_id, setTimeout(() => {
        this._thumbTimers.delete(page.page_id)
        this.sidebar.refreshThumb(page)
      }, 300))
      this.docStore.scheduleSave()
    })
  }

  activatePage(page) {
    if (this.active === page) { this.sidebar.setActive(page.page_id); this._updatePagePos(); return }
    this.mathOverlay.setMode('none') // math-interactie stopt bij paginawissel
    // bewaar de live camera van de vertrekkende editor
    if (this.qd && this.active) {
      this.active.camera = { ...this.qd.editor.camera }
      this.qd.destroy()
      this.qd = null
    }
    this._wire(page)
    this.active = page
    const theme = page.effectiveTheme(this.doc.settings.theme)
    this.qd = createQuickdraw({
      container: this.boardEl,
      store: page.store,
      theme,
      grid: 'none', // raster komt van onze backgrounds-laag
      gridControl: false, // Quickdraw-gridmenu verbergen; wij hebben eigen selector
      camera: { ...page.camera },
      watermark: false,
    })
    // custom wiskunde-achtergrond: patch _drawGrid van deze editor-instantie
    installBackground(this.qd.editor, () => this._bgFor(page))
    this.qd.editor.on('camera', () => {
      page.camera = { ...this.qd.editor.camera }
      this.docStore.scheduleSave()
    })
    this.qd.editor.on('theme', () => {
      // de thema-keuze in het Quickdraw-menu wordt de pagina-achtergrond
      page.background.theme = this.qd.editor.theme.id
      page._contentV++ // thema zit in de thumbnail
      this.docStore.scheduleSave()
      this.sidebar.refreshThumb(page)
    })
    this.sidebar.setActive(page.page_id)
    this.sidebar.refreshThumb(page)
    this._updatePagePos()
    // PDF-pagina: eerste keer passeren → camera fitten over de PDF-rect
    const pdf = page.extensions?.pdf
    if (pdf?.w > 0 && pdf?.h > 0 && !pdf.fitted) {
      pdf.fitted = true
      const vw = this.boardEl.clientWidth || 1200
      const vh = this.boardEl.clientHeight || 800
      const cam = fitCameraBounds({ x: 0, y: 0, x2: pdf.w, y2: pdf.h }, vw, vh)
      if (this.qd.editor.setCamera) this.qd.editor.setCamera(cam)
      else this.qd.editor.camera = cam
      page.camera = { ...cam }
      this.docStore.scheduleSave()
    }
  }

  _updatePagePos() {
    const i = this.doc.pages.indexOf(this.active)
    this.pagePosEl.textContent = i < 0 ? '' : `Pagina ${i + 1} van ${this.doc.pages.length}`
    // statusbalk-mini-navigatie (altijd zichtbaar, touch-vriendelijk)
    const pos = $('#st-pos'), prev = $('#st-prev'), next = $('#st-next')
    if (pos) pos.textContent = i < 0 ? '– / –' : `${i + 1} / ${this.doc.pages.length}`
    if (prev) prev.disabled = navTarget(i, -1, this.doc.pages.length) === null
    if (next) next.disabled = navTarget(i, +1, this.doc.pages.length) === null
    this._updatePageNav()
    this._updateLessonBar()
  }

  renderSidebar() {
    this.sidebar.render(this.doc.pages, this.active?.page_id ?? null)
    const c = $('#page-count')
    if (c) c.textContent = `${this.doc.pages.length}`
    this._updatePagePos()
    this._syncDocChrome()
  }

  // Gerichte thumbnail-render met cache: sla over als inhoud én canvas
  // ongewijzigd zijn — sidebar-render of camera-wijziging triggert niets.
  thumbFor(page, canvas) {
    const key = page.page_id
    const entry = this._thumbCache.get(key)
    if (entry && entry.v === page._contentV && entry.canvas === canvas) return
    this.thumbs.render(page, canvas, {
      docTheme: this.doc.settings.theme,
      docPattern: this.doc.settings.grid,
    })
    this._thumbCache.set(key, { v: page._contentV, canvas })
  }

  // ---------- achtergrond-selector ----------
  _openBgPopover(anchor) {
    this._closeBgPopover()
    const page = this.active
    if (!page) return
    const pop = document.createElement('div')
    pop.id = 'bg-pop'
    pop.className = 'bg-pop'
    const curPattern = page.background.pattern // null = documentdefault
    const head = document.createElement('div')
    head.className = 'bg-pop-head'
    head.textContent = 'Achtergrond — alleen deze pagina'
    pop.appendChild(head)

    const mkBtn = (id, label, sub) => {
      const b = document.createElement('button')
      b.className = 'bg-opt' + (curPattern === id ? ' on' : '')
      const t = document.createElement('span'); t.className = 'bg-opt-label'; t.textContent = label
      b.appendChild(t)
      if (sub) { const s = document.createElement('span'); s.className = 'bg-opt-sub'; s.textContent = sub; b.appendChild(s) }
      b.addEventListener('click', () => {
        this._setPageBackground({ pattern: id })
        pop.querySelectorAll('.bg-opt').forEach((x) => x.classList.remove('on'))
        b.classList.add('on')
      })
      return b
    }
    // "documentdefault"-optie
    const def = mkBtn(null, 'Documentstandaard', this.doc.settings.grid)
    def.querySelector('.bg-opt-sub').textContent = patternInfo(this.doc.settings.grid).label
    pop.appendChild(def)
    for (const p of BG_PATTERNS) pop.appendChild(mkBtn(p.id, p.label))

    // rasterafstand (alleen zinvol voor raster-patronen)
    const info = patternInfo(curPattern || this.doc.settings.grid)
    if (['grid', 'dots', 'iso'].includes(info.kind)) {
      const row = document.createElement('div')
      row.className = 'bg-spacing'
      const lab = document.createElement('label')
      lab.textContent = 'Rasterafstand (px)'
      const inp = document.createElement('input')
      inp.type = 'number'
      inp.min = '4'; inp.max = '400'; inp.step = '4'
      inp.value = page.background.spacing || info.spacing || 40
      inp.addEventListener('change', () => {
        const v = Number(inp.value)
        this._setPageBackground({ spacing: Number.isFinite(v) && v > 0 ? v : null })
      })
      row.appendChild(lab); row.appendChild(inp)
      pop.appendChild(row)
    }

    // thema-keuze (wordt via editor.on('theme') per pagina bewaard)
    const trow = document.createElement('div')
    trow.className = 'bg-theme'
    for (const t of ['light', 'dark']) {
      const b = document.createElement('button')
      b.className = 'bg-opt' + ((page.background.theme || this.doc.settings.theme) === t ? ' on' : '')
      b.textContent = t === 'light' ? 'Licht' : 'Donker'
      b.addEventListener('click', () => this.qd?.editor.setTheme(t))
      trow.appendChild(b)
    }
    pop.appendChild(trow)

    document.body.appendChild(pop)
    const r = anchor.getBoundingClientRect()
    pop.style.left = Math.min(r.left, window.innerWidth - pop.offsetWidth - 8) + 'px'
    pop.style.top = (r.bottom + 6) + 'px'
    this._bgCloser = (e) => { if (!pop.contains(e.target)) this._closeBgPopover() }
    setTimeout(() => document.addEventListener('pointerdown', this._bgCloser), 0)
  }

  _closeBgPopover() {
    const p = $('#bg-pop')
    if (p) p.remove()
    if (this._bgCloser) document.removeEventListener('pointerdown', this._bgCloser)
    this._bgCloser = null
  }

  // ---------- wiskundelaag-popover ----------
  _mathToggleRow(pop, label, key) {
    const page = this.active
    const cur = mathConfig(page)[key]
    const row = document.createElement('label')
    row.className = 'bg-opt bg-math-toggle'
    const cb = document.createElement('input')
    cb.type = 'checkbox'; cb.checked = !!cur
    cb.addEventListener('change', () => this._setMath({ [key]: cb.checked }))
    const t = document.createElement('span'); t.textContent = label
    row.appendChild(cb); row.appendChild(t)
    pop.appendChild(row)
    return cb
  }

  // ---------- verenigde wiskundewerkplek ----------
  // Eén popover voor alle wiskundige functies: objecten, algebra &
  // functies, en coördinaten/instellingen. Vervangt de vroegere
  // gescheiden 'Math'- en 'Invoegen'-menu's. Tekenen (Quickdraw)
  // blijft apart via de Quickdraw-dock.
  _openMathHub(anchor) {
    this._closeMathPopover()
    const page = this.active
    if (!page) return
    const pop = document.createElement('div')
    pop.id = 'math-pop'
    pop.className = 'bg-pop math-pop'
    const head = document.createElement('div')
    head.className = 'bg-pop-head'
    head.textContent = 'Wiskunde — alleen deze pagina'
    pop.appendChild(head)

    const cap = (text) => {
      const c = document.createElement('div')
      c.className = 'ins-cat'
      c.textContent = text
      pop.appendChild(c)
    }
    const item = (id, label, sub) => {
      const def = OBJECT_TYPES[id]
      const b = document.createElement('button')
      b.className = 'bg-opt'
      const t = document.createElement('span'); t.className = 'bg-opt-label'
      t.textContent = label || def?.label || id
      const s = document.createElement('span'); s.className = 'bg-opt-sub'
      s.textContent = sub ?? (def && def.clicks > 0 ? `${def.clicks}× klikken` : 'invoeren')
      b.append(t, s)
      b.addEventListener('click', () => { this._closeMathPopover(); this._insertItem(id) })
      pop.appendChild(b)
    }

    // --- wiskundige objecten ---
    cap('Wiskundige objecten')
    for (const id of ['point', 'segment', 'line', 'ray', 'vector', 'circle', 'triangle', 'polygon', 'angle'])
      item(id)
    cap('Coördinaten')
    for (const id of ['coordinatenpunt', 'vectorOrigin', 'numberline'])
      item(id)

    // --- algebra & functies ---
    cap('Algebra & functies')
    item('formule', 'Formule invoegen')
    item('function', 'Functie / grafiek')
    item('expressie', 'Wiskundige tekst')

    // --- coördinaten & instellingen ---
    cap('Coördinaten & instellingen')
    this._mathToggleRow(pop, 'Coördinatenstelsel', 'enabled')
    this._mathToggleRow(pop, 'Raster', 'showGrid')
    this._mathToggleRow(pop, 'X-as', 'showAxesX')
    this._mathToggleRow(pop, 'Y-as', 'showAxesY')
    this._mathToggleRow(pop, 'Snapping', 'snap')

    // object-interactie: selecteren/verplaatsen + eigen undo/redo
    const selRow = document.createElement('label')
    selRow.className = 'bg-opt bg-math-toggle'
    const selCb = document.createElement('input')
    selCb.type = 'checkbox'
    selCb.checked = this.mathOverlay.mode === 'select'
    selCb.addEventListener('change', () => {
      this.mathOverlay.setMode(selCb.checked ? 'select' : 'none')
      if (!selCb.checked) this._renderMathProps()
    })
    const selT = document.createElement('span'); selT.textContent = 'Objecten selecteren/verplaatsen'
    selRow.append(selCb, selT)
    pop.appendChild(selRow)

    const hist = document.createElement('div')
    hist.className = 'bg-theme'
    const mkH = (label, fn, enabled) => {
      const b = document.createElement('button')
      b.className = 'bg-opt'; b.textContent = label; b.disabled = !enabled
      b.style.opacity = enabled ? 1 : 0.4
      b.addEventListener('click', fn)
      return b
    }
    hist.append(
      mkH('↶ Ongedaan', () => this._mathUndo(), mathCanUndo(page)),
      mkH('↷ Opnieuw', () => this._mathRedo(), mathCanRedo(page)),
    )
    pop.appendChild(hist)

    const gear = document.createElement('button')
    gear.className = 'bg-opt'
    gear.innerHTML = '<span class="bg-opt-label">Instellingen…</span>'
    gear.addEventListener('click', () => this._openMathSettings(anchor))
    pop.appendChild(gear)

    document.body.appendChild(pop)
    const r = anchor.getBoundingClientRect()
    pop.style.left = Math.min(r.left, window.innerWidth - pop.offsetWidth - 8) + 'px'
    // onder de anker, maar nooit buiten het venster (lesbalk zit onderaan)
    pop.style.top = Math.min(r.bottom + 6, Math.max(8, window.innerHeight - pop.offsetHeight - 8)) + 'px'
    this._mathCloser = (e) => { if (!pop.contains(e.target) && !$('#math-set')) this._closeMathPopover() }
    setTimeout(() => document.addEventListener('pointerdown', this._mathCloser), 0)
  }

  // legacy-naam: alle math-popover-openers landen nu in de hub
  _openMathPopover(anchor) { this._openMathHub(anchor) }

  _openMathSettings(anchor) {
    this._closeMathSettings()
    const page = this.active
    if (!page) return
    const cfg = mathConfig(page)
    const pop = document.createElement('div')
    pop.id = 'math-set'
    pop.className = 'bg-pop'
    const head = document.createElement('div')
    head.className = 'bg-pop-head'
    head.textContent = 'Coördinatenstelsel — geometrie'
    pop.appendChild(head)

    const field = (label, get, set) => {
      const row = document.createElement('div')
      row.className = 'bg-spacing'
      const lab = document.createElement('label'); lab.textContent = label
      const inp = document.createElement('input')
      inp.type = 'number'; inp.step = 'any'
      inp.value = get()
      inp.addEventListener('change', () => {
        const v = Number(inp.value)
        if (Number.isFinite(v)) set(v)
      })
      row.appendChild(lab); row.appendChild(inp)
      pop.appendChild(row)
    }
    field('Oorsprong X (pagina-px)', () => cfg.origin.x, (v) => this._setMath({ origin: { x: v } }))
    field('Oorsprong Y (pagina-px)', () => cfg.origin.y, (v) => this._setMath({ origin: { y: v } }))
    field('Schaal X (px/eenh.)', () => cfg.scale.x, (v) => this._setMath({ scale: { x: Math.max(1, v) } }))
    field('Schaal Y (px/eenh.)', () => cfg.scale.y, (v) => this._setMath({ scale: { y: Math.max(1, v) } }))
    field('Rasterafstand (wiskundig)', () => cfg.gridStep, (v) => this._setMath({ gridStep: Math.max(0.001, v) }))
    const note = document.createElement('div')
    note.className = 'bg-pop-note'
    note.textContent = 'Y-as wijst omhoog; 1 wiskundige eenheid = schaal px op het canvas.'
    pop.appendChild(note)

    document.body.appendChild(pop)
    const r = anchor.getBoundingClientRect()
    pop.style.left = Math.min(r.left + 8, window.innerWidth - pop.offsetWidth - 8) + 'px'
    pop.style.top = Math.min(r.bottom + 6, Math.max(8, window.innerHeight - pop.offsetHeight - 8)) + 'px'
    this._mathSetCloser = (e) => { if (!pop.contains(e.target)) this._closeMathSettings() }
    setTimeout(() => document.addEventListener('pointerdown', this._mathSetCloser), 0)
  }

  _closeMathPopover() {
    const p = $('#math-pop')
    if (p) p.remove()
    if (this._mathCloser) document.removeEventListener('pointerdown', this._mathCloser)
    this._mathCloser = null
  }

  _closeMathSettings() {
    const p = $('#math-set')
    if (p) p.remove()
    if (this._mathSetCloser) document.removeEventListener('pointerdown', this._mathSetCloser)
    this._mathSetCloser = null
  }

  // ---------- math-objecten: scene-wijziging ----------
  _mathSceneChanged() {
    const p = this.active
    if (!p) return
    p._contentV++
    this.qd?.editor.requestRender()
    this.sidebar.refreshThumb(p)
    this.docStore.scheduleSave()
    // nieuwe formules zonder rendercache → async her-renderen
    this._ensureFormulaCaches([p], { missingOnly: true })
  }

  // Formule-rendercache's herstel: objecten zonder imgRef (of met dode
  // ref) worden async opnieuw gerasterd. De formuledata is de bron van
  // waarheid; de PNG is vervangbare cache.
  _ensureFormulaCaches(pages, { missingOnly = false } = {}) {
    const jobs = []
    for (const page of pages) {
      for (const o of mathObjects(page)) {
        if (o.type !== 'formule') continue
        if (!o.props?.mathjson && !o.props?.latex) continue
        // missingOnly: object_met imgRef overslaan als de bitmap al
        // gedecodeerd is; een dode/niet-gedecodeerde ref gaat wél mee
        // (ensureFormulaImage herstelt die billijk zonder te her-renderen)
        if (missingOnly && o.props.imgRef && decodedImage(o.props.imgRef)) continue
        jobs.push(o)
      }
    }
    if (!jobs.length) return
    ;(async () => {
      let changed = false
      for (const o of jobs) {
        const before = o.props.imgRef
        try {
          await ensureFormulaImage(o)
          if (o.props.imgRef !== before) changed = true
        } catch (e) { console.warn('formule-render mislukt:', e) }
      }
      if (changed) {
        this.qd?.editor.requestRender()
        if (this.active) this.sidebar.refreshThumb(this.active)
        this.docStore.scheduleSave()
      }
    })()
  }

  _mathUndo() {
    if (this.active && mathUndo(this.active)) this._mathSceneChanged()
  }
  _mathRedo() {
    if (this.active && mathRedo(this.active)) this._mathSceneChanged()
  }

  // ---------- invoegbibliotheek ----------
  // De aparte "Invoegen"-popover is opgegaan in de verenigde
  // wiskundewerkplek (_openMathHub); deze naam blijft als alias voor
  // eventuele externe callers.
  _openInsertPopover(anchor) { this._openMathHub(anchor) }

  _insertItem(type) {
    const def = OBJECT_TYPES[type]
    if (!def || !this.active) return
    if (type === 'function') {
      this._mathPrompt('Functie', [{ key: 'expr', label: 'f(x) =', value: 'x^2', placeholder: 'bv. x^2 + sin(x)' }],
        (v) => {
          try { parseExpr(v.expr) } catch (e) { this._toast('Ongeldige expressie: ' + e.message); return }
          this.mathOverlay.createViaDialog('function', { expr: v.expr })
          this._mathSceneChanged()
        })
      return
    }
    if (type === 'expressie') {
      this._mathPrompt('Wiskundige tekst', [{ key: 'text', label: 'Tekst', value: '', placeholder: 'bv. E = mc²' }],
        (v) => {
          if (!v.text.trim()) return
          // plaats-object: eerst tekst vragen, dan klik op canvas
          this.mathOverlay.armInsert('expressie', { text: v.text.trim(), label: '' })
        })
      return
    }
    if (type === 'numberline') {
      this._mathPrompt('Getallenlijn', [
        { key: 'min', label: 'Minimum', value: '-10' },
        { key: 'max', label: 'Maximum', value: '10' },
        { key: 'step', label: 'Stap', value: '1' },
      ], (v) => {
        this.mathOverlay.createViaDialog('numberline', {
          min: Number(v.min), max: Number(v.max), step: Number(v.step) || 1,
        })
        this._mathSceneChanged()
      })
      return
    }
    if (type === 'formule') {
      this._insertFormula()
      return
    }
    if (type === 'coordinatenpunt') {
      this._mathPrompt('Coördinatenpunt', [
        { key: 'x', label: 'x', value: '0' },
        { key: 'y', label: 'y', value: '0' },
        { key: 'label', label: 'Label', value: 'P' },
      ], (v) => {
        this.mathOverlay.createViaDialog('point', { pts: [{ x: Number(v.x), y: Number(v.y) }], label: v.label })
        this._mathSceneChanged()
      })
      return
    }
    if (def.clicks > 0 || def.freehand) {
      this.mathOverlay.armInsert(type)
      this._toast(`${def.label}: klik op het canvas (${def.clicks || '≥3'} punten, Esc = annuleren)`)
    }
  }

  // ---------- formule-editor (MathLive, 3C.6.3b.2) ----------
  // Creatie: editor → OK → object in het midden van de viewport.
  // Bewerkingen: dblclick in select-modus of via eigenschappenpaneel.
  async _insertFormula() {
    const page = this.active
    if (!page) return
    const res = await openFormulaEditor()
    if (!res) return
    // plaats in het midden van de huidige viewport (math-coördinaten)
    const ed = this.qd?.editor
    const cfg = mathConfig(page)
    let m = { x: 0, y: 0 }
    if (ed) {
      const vw = this.boardEl.clientWidth || 800, vh = this.boardEl.clientHeight || 600
      const sp = ed.screenToPage(vw / 2, vh / 2)
      m = pageToMath(sp.x, sp.y, cfg)
    }
    const o = this.mathOverlay.createViaDialog('formule', {
      pts: [m], latex: res.latex, mathjson: res.mathjson,
    })
    if (o) {
      this.mathOverlay.selection.clear()
      this.mathOverlay.selection.add(o.id)
      this._renderMathProps()
      this._toast('Formule geplaatst — sleep om te verplaatsen, dubbelklik om te bewerken')
    }
  }

  async _editFormula(o) {
    if (!o || o.type !== 'formule' || !this.active) return
    const res = await openFormulaEditor({ latex: o.props.latex, mathjson: o.props.mathjson })
    if (!res) return
    const id = o.id
    mutateMath(this.active, (objs) => {
      const t = objs.find((x) => x.id === id)
      if (!t) return
      t.props.latex = res.latex
      t.props.mathjson = res.mathjson
      // forceer her-render: cache-img en aspect opnieuw bepalen
      t.props.imgRef = null
      t.props.pxW = null; t.props.pxH = null
    })
    this._mathSceneChanged() // triggert _ensureFormulaCaches → her-raster
    this._renderMathProps()
  }

  // ---------- math prompt-dialog ----------
  _mathPrompt(title, fields, cb) {
    const old = $('#math-prompt')
    if (old) old.remove()
    const wrap = document.createElement('div')
    wrap.id = 'math-prompt'
    wrap.className = 'modal-backdrop'
    const dlg = document.createElement('div')
    dlg.className = 'modal export-modal'
    const h = document.createElement('div'); h.className = 'modal-title'; h.textContent = title
    dlg.appendChild(h)
    const inputs = {}
    for (const f of fields) {
      const row = document.createElement('label')
      row.className = 'mp-field'
      const lab = document.createElement('span'); lab.textContent = f.label
      const inp = document.createElement('input')
      inp.type = 'text'; inp.value = f.value ?? ''
      if (f.placeholder) inp.placeholder = f.placeholder
      row.append(lab, inp)
      dlg.appendChild(row)
      inputs[f.key] = inp
    }
    const btns = document.createElement('div'); btns.className = 'modal-actions'
    const ok = document.createElement('button'); ok.className = 'btn'; ok.textContent = 'OK'
    const cancel = document.createElement('button'); cancel.className = 'btn ghost'; cancel.textContent = 'Annuleren'
    btns.append(cancel, ok)
    dlg.appendChild(btns)
    wrap.appendChild(dlg)
    document.body.appendChild(wrap)
    const done = (save) => {
      if (!wrap.isConnected) return
      wrap.remove()
      if (save) {
        const vals = {}
        for (const f of fields) vals[f.key] = inputs[f.key].value
        cb(vals)
      }
    }
    ok.onclick = () => done(true)
    cancel.onclick = () => done(false)
    wrap.addEventListener('pointerdown', (e) => { if (e.target === wrap) done(false) })
    dlg.addEventListener('keydown', (e) => {
      e.stopPropagation()
      if (e.key === 'Enter') done(true)
      if (e.key === 'Escape') done(false)
    })
    inputs[fields[0].key]?.focus()
  }

  _toast(msg, action = null) {
    const old = $('#wb-toast')
    if (old) old.remove()
    const t = document.createElement('div')
    t.id = 'wb-toast'
    const txt = document.createElement('span')
    txt.textContent = msg
    t.appendChild(txt)
    if (action?.label && action?.fn) {
      const b = document.createElement('button')
      b.className = 'toast-act'
      b.textContent = action.label
      b.addEventListener('click', () => { t.remove(); action.fn() })
      t.appendChild(b)
    }
    document.body.appendChild(t)
    setTimeout(() => t.remove(), action ? 8000 : 3500)
  }

  // ---------- math-overlay modusindicator ----------
  // Chip op het canvas die de actieve overlay-modus permanent toont
  // (insertvoortgang, selectiemodus). Verbergt automatisch bij
  // mode 'none'; pointer-events:none via CSS.
  _updateModeChip() {
    const chip = this.modeChip
    if (!chip) return
    const mo = this.mathOverlay
    let text = ''
    if (mo._pickId) {
      // 'punt op grafiek'-modus: live x- en f(x)-waarde
      const f = (v) => this._fmtMath(v)
      text = mo._pickInfo
        ? `Punt op grafiek · x=${f(mo._pickInfo.x)} · f(x)=${f(mo._pickInfo.fy)} · Esc annuleert`
        : 'Punt op grafiek · beweeg over de curve · Esc annuleert'
    } else if (mo.vdrag && this.active) {
      // vertex-sleep: objectlabel · puntlabel · live math-coördinaten
      const o = mathObjects(this.active).find((x) => x.id === mo.vdrag.id)
      const p = o?.pts?.[mo.vdrag.idx]
      if (o && p) {
        const def = OBJECT_TYPES[o.type]
        const idx = mo.vdrag.idx
        const pn = o.pts.length === 1 ? '' : `Punt ${'ABC'[idx] || `P${idx + 1}`} · `
        const f = (v) => String(Math.round(v * 10) / 10).replace('.', ',')
        text = `${def?.label || o.type} · ${pn}(${f(p.x)}; ${f(p.y)})`
      }
    } else if (mo.mode === 'insert' && mo.armed) {
      const def = OBJECT_TYPES[mo.armed.type]
      const label = def?.label || mo.armed.type
      const n = mo.armed.pts.length + 1
      const need = mo.armed.need
      if (mo.armed.type === 'polygon') {
        text = `Invoegen · ${label} · Punt ${n} · Esc annuleert`
      } else if (need > 1) {
        text = n === 1
          ? `Invoegen · ${label} · Kies beginpunt · Esc annuleert`
          : `Invoegen · ${label} · Punt ${n} van ${need} · Esc annuleert`
      } else {
        text = `Invoegen · ${label} · Klik op canvas · Esc annuleert`
      }
    } else if (mo.mode === 'select') {
      text = mo.selection.size
        ? `Selecteren · ${mo.selection.size} object${mo.selection.size > 1 ? 'en' : ''}`
        : 'Selecteren · Wiskundig object'
    }
    if (!text) { chip.hidden = true; chip.textContent = ''; return }
    chip.hidden = false
    chip.textContent = text
  }

  // ----------(math-)selectie + eigenschappenpaneel ----------
  _renderMathProps() {
    let panel = $('#math-props')
    const sel = this.mathOverlay.selection
    const page = this.active
    // signature-guard: herbouw alleen bij echte wijziging van modus,
    // selectie of objectinhoud — niet bij hover of herhaalde calls
    const sig = page
      ? `${this.mathOverlay.mode}|${[...sel].sort().join(',')}|${page._contentV}`
      : `${this.mathOverlay.mode}|${[...sel].sort().join(',')}|`
    if (panel && this._propsSig === sig) return
    this._propsSig = sig
    if (!panel) {
      panel = document.createElement('div')
      panel.id = 'math-props'
      panel.className = 'math-props'
      this.boardEl.appendChild(panel)
    }
    panel.innerHTML = ''
    if (this.mathOverlay.mode !== 'select' || !sel.size || !page) { panel.style.display = 'none'; return }
    panel.style.display = 'block'

    const objs = mathObjects(page).filter((o) => sel.has(o.id))
    const head = document.createElement('div')
    head.className = 'mp-head'
    head.textContent = sel.size === 1 ? OBJECT_TYPES[objs[0]?.type]?.label || objs[0]?.type : `${sel.size} objecten`
    panel.appendChild(head)

    const btnRow = document.createElement('div')
    btnRow.className = 'mp-btns'
    if (sel.size === 1) {
      const dup = document.createElement('button'); dup.textContent = 'Dupliceren'
      dup.onclick = () => this._mathDuplicate(objs[0])
      btnRow.appendChild(dup)
      if (objs[0].type === 'formule') {
        const ed = document.createElement('button'); ed.textContent = 'Bewerken'
        ed.onclick = () => this._editFormula(objs[0])
        btnRow.appendChild(ed)
      }
    }
    const del = document.createElement('button'); del.textContent = 'Verwijderen'
    del.onclick = () => this._mathDeleteSelected()
    const close = document.createElement('button'); close.textContent = '✕'
    close.onclick = () => { this.mathOverlay.setMode('none'); this._renderMathProps() }
    btnRow.append(del, close)
    panel.appendChild(btnRow)

    if (sel.size === 1 && objs[0]) this._fillMathProps(panel, objs[0])
  }

  _fillMathProps(panel, o) {
    const page = this.active
    const fmt = (v, d = 2) => (Number.isFinite(v) ? v.toFixed(d) : '—')
    const addField = (label, get, set, opts = {}) => {
      const row = document.createElement('label')
      row.className = 'mp-field'
      const lab = document.createElement('span'); lab.textContent = label
      let inp
      if (opts.check) {
        inp = document.createElement('input'); inp.type = 'checkbox'; inp.checked = !!get()
        inp.addEventListener('change', () => this._editMathObject(o.id, (t) => set(t, inp.checked)))
      } else if (opts.area) {
        inp = document.createElement('textarea'); inp.rows = 2; inp.value = get() ?? ''
        inp.addEventListener('change', () => this._editMathObject(o.id, (t) => set(t, inp.value)))
      } else {
        inp = document.createElement('input')
        inp.type = opts.expr ? 'text' : 'number'
        inp.step = opts.step || 'any'
        inp.value = get() ?? ''
        inp.addEventListener('change', () => {
          const v = opts.expr ? inp.value : Number(inp.value)
          if (!opts.expr && !Number.isFinite(v)) return
          this._editMathObject(o.id, (t) => set(t, v))
        })
      }
      row.append(lab, inp)
      panel.appendChild(row)
      return inp
    }
    // afgeleide meetwaarde — read-only, altijd uit props (recomputeDerived)
    const ro = (label, get) => {
      const row = document.createElement('div')
      row.className = 'mp-field mp-ro'
      const lab = document.createElement('span'); lab.textContent = label
      const val = document.createElement('span'); val.className = 'mp-val'
      val.textContent = get()
      row.append(lab, val)
      panel.appendChild(row)
    }
    const coordFields = (indices, names) => {
      for (const [i, nm] of indices.map((ix, k) => [ix, names[k]])) {
        addField(`${nm}.x`, () => fmt(o.pts[i]?.x, 3), (t, v) => { t.pts[i].x = v }, { step: '0.01' })
        addField(`${nm}.y`, () => fmt(o.pts[i]?.y, 3), (t, v) => { t.pts[i].y = v }, { step: '0.01' })
      }
    }

    addField('Zichtbaar', () => o.visible, (t, v) => { t.visible = v }, { check: true })
    addField('Vergrendeld', () => o.locked, (t, v) => { t.locked = v }, { check: true })
    addField('Label', () => o.label, (t, v) => { t.label = String(v).slice(0, 40) })
    addField('Kleur', () => o.color || '', (t, v) => { t.color = v || null }, { expr: true })
    // optionele meetwaarde-labels op het canvas (alleen typen met
    // drawObjectMeasures-ondersteuning)
    if (['segment', 'vector', 'vectorOrigin', 'triangle', 'polygon'].includes(o.type)) {
      addField('Meetwaarden tonen', () => !!o.props.showMeasures, (t, v) => { t.props.showMeasures = !!v }, { check: true })
    }

    const P = o.pts
    const pr = o.props || {}
    if (P[0] && ['point', 'coordinatenpunt'].includes(o.type)) {
      coordFields([0], ['P'])
      ro('Afstand tot oorsprong', () => fmt(pr.distO))
    } else if (P[0] && o.type === 'expressie') {
      coordFields([0], ['P'])
      addField('Tekst', () => o.props.text, (t, v) => { t.props.text = String(v).slice(0, 300) }, { area: true })
    } else if (['segment', 'line', 'ray'].includes(o.type) && P[1]) {
      coordFields([0, 1], ['A', 'B'])
      ro('Δx', () => fmt(pr.dx, 3)); ro('Δy', () => fmt(pr.dy, 3))
      ro('Richting', () => `${fmt(pr.angleDeg, 1)}°`)
      if (o.type === 'segment') {
        // lengte instelbaar: B schuift langs de huidige richting
        addField('Lengte', () => fmt(pr.length, 3), (t, v) => {
          if (!(v > 0)) return
          const a = t.pts[0], b = t.pts[1]
          const dx = b.x - a.x, dy = b.y - a.y
          const len = Math.hypot(dx, dy)
          const ux = len > 1e-9 ? dx / len : 1, uy = len > 1e-9 ? dy / len : 0
          b.x = a.x + ux * v; b.y = a.y + uy * v
        }, { step: '0.01' })
      }
      // richting instelbaar: B roteert rond A met constante afstand
      // (segment/line/ray — pts[0] blijft exact behouden)
      addField('Richting (°)', () => fmt(pr.angleDeg, 1), (t, v) => {
        const a = t.pts[0], b = t.pts[1]
        const dx = b.x - a.x, dy = b.y - a.y
        const len = Math.hypot(dx, dy)
        if (!(len > 1e-9)) return
        const rad = v * Math.PI / 180
        b.x = a.x + Math.cos(rad) * len
        b.y = a.y + Math.sin(rad) * len
      }, { step: '1' })
    } else if (['vector', 'vectorOrigin'].includes(o.type) && P[1]) {
      if (o.type === 'vector') coordFields([0, 1], ['A', 'B'])
      else coordFields([1], ['Punt']) // vectorOrigin: oorsprong is impliciet
      // componenten instelbaar: punt-verschuiving t.o.v. staart/oorsprong
      addField('Component x', () => fmt(pr.x1, 3), (t, v) => {
        const a = t.type === 'vectorOrigin' ? { x: 0, y: 0 } : t.pts[0]
        t.pts[1].x = a.x + v
      }, { step: '0.01' })
      addField('Component y', () => fmt(pr.y1, 3), (t, v) => {
        const a = t.type === 'vectorOrigin' ? { x: 0, y: 0 } : t.pts[0]
        t.pts[1].y = a.y + v
      }, { step: '0.01' })
      ro('|v|', () => fmt(pr.len, 3))
      ro('Richting', () => `${fmt(pr.angDeg, 1)}°`)
    } else if (o.type === 'circle' && P[0]) {
      coordFields([0], ['Midden'])
      // straal instelbaar met behoud van de CURRENTE richtring
      addField('Straal r', () => fmt(pr.r, 3), (t, v) => {
        if (!(v > 0)) return
        const c = t.pts[0], e = t.pts[1]
        const dx = e.x - c.x, dy = e.y - c.y
        const l = Math.hypot(dx, dy)
        const ux = l > 1e-9 ? dx / l : 1, uy = l > 1e-9 ? dy / l : 0
        e.x = c.x + ux * v; e.y = c.y + uy * v
      }, { step: '0.01' })
      ro('Diameter', () => fmt(pr.diameter, 3))
      ro('Omtrek', () => fmt(pr.circumference, 3))
      ro('Oppervlakte', () => fmt(pr.area, 3))
    } else if (['triangle', 'polygon'].includes(o.type)) {
      coordFields(P.map((_, i) => i), P.map((_, i) => `P${i + 1}`))
      if (o.type === 'triangle') {
        ro('Zijde AB', () => fmt(pr.ab, 3)); ro('Zijde BC', () => fmt(pr.bc, 3)); ro('Zijde CA', () => fmt(pr.ca, 3))
        ro('∠A', () => `${fmt(pr.angA, 1)}°`); ro('∠B', () => `${fmt(pr.angB, 1)}°`); ro('∠C', () => `${fmt(pr.angC, 1)}°`)
      }
      ro('Omtrek', () => fmt(pr.perimeter, 3))
      ro('Oppervlakte', () => fmt(pr.area, 3))
      if (o.type === 'polygon') ro('Hoekpunten', () => String(pr.vertices ?? P.length))
    } else if (o.type === 'angle' && P[2]) {
      coordFields([0, 1, 2], ['Hoekpunt', 'Punt 1', 'Punt 2'])
      // hoekgrootte instelbaar: Punt 2 roteert rond het hoekpunt met
      // behoud van beenlengte én kant (constructie blijft geometrisch
      // correct — gelijke beenlengtes, zelfde oriëntatie)
      addField('Grootte (°)', () => fmt(pr.degrees, 1), (t, v) => {
        const V = t.pts[0], P1 = t.pts[1], P2 = t.pts[2]
        const ux = P1.x - V.x, uy = P1.y - V.y
        const wx = P2.x - V.x, wy = P2.y - V.y
        const lu = Math.hypot(ux, uy), lw = Math.hypot(wx, wy)
        if (!(lu > 1e-9) || !(lw > 1e-9)) return
        const cross = ux * wy - uy * wx, dot = ux * wx + uy * wy
        const cur = Math.atan2(cross, dot) // gesigneerde hoek been1→been2
        const target = Math.abs(v) * Math.PI / 180 * (cross < 0 ? -1 : 1)
        const delta = target - cur
        const c = Math.cos(delta), s = Math.sin(delta)
        P2.x = V.x + wx * c - wy * s
        P2.y = V.y + wx * s + wy * c
      }, { step: '1' })
    } else if (o.type === 'function') {
      addField('f(x)', () => o.props.expr, (t, v) => {
        try { parseExpr(v); t.props.expr = String(v).slice(0, 200) } catch { /* behoud oud */ }
      }, { expr: true })
      // grafiek-acties (B4): contextueel, alleen bij geselecteerde functie
      const acts = document.createElement('div')
      acts.className = 'mp-actions'
      const mkBtn = (label, fn, title) => {
        const b = document.createElement('button')
        b.className = 'btn ghost mp-act'; b.textContent = label
        if (title) b.title = title
        b.addEventListener('click', fn)
        acts.appendChild(b)
      }
      mkBtn('Punt op grafiek…', () => this._funcPickStart(o), 'volgende canvas-klik plaatst een punt op de curve')
      mkBtn('Nulpunten', () => this._funcRootsToast(o), 'numerieke benadering (≈)')
      mkBtn('Snĳpunten', () => this._funcMarkHits(o), 'nulpunten + y-as-snĳpunt markeren')
      panel.appendChild(acts)
    } else if (o.type === 'formule') {
      coordFields([0], ['Midden'])
      addField('Breedte', () => fmt(o.props.w, 2), (t, v) => { if (v > 0) t.props.w = v }, { step: '0.1' })
      addField('Hoogte', () => fmt(o.props.h, 2), (t, v) => { if (v > 0) t.props.h = v }, { step: '0.1' })
    } else if (o.type === 'numberline') {
      addField('Minimum', () => o.props.min, (t, v) => { t.props.min = v })
      addField('Maximum', () => o.props.max, (t, v) => { t.props.max = v })
      addField('Stap', () => o.props.step, (t, v) => { if (v > 0) t.props.step = v })
    }
    void page
  }

  _editMathObject(id, fn) {
    const page = this.active
    if (!page) return
    mutateMath(page, (objs) => {
      const t = objs.find((x) => x.id === id)
      if (t) fn(t)
    })
    this._mathSceneChanged()
  }

  _mathDeleteSelected() {
    const page = this.active
    const sel = this.mathOverlay.selection
    if (!page || !sel.size) return
    mutateMath(page, (objs) => {
      for (let i = objs.length - 1; i >= 0; i--)
        if (sel.has(objs[i].id)) objs.splice(i, 1)
    })
    sel.clear()
    this._mathSceneChanged()
    this._renderMathProps()
  }

  _mathDuplicate(o) {
    const page = this.active
    if (!page || !o) return
    const copy = JSON.parse(JSON.stringify(o))
    copy.id = 'm' + Math.random().toString(36).slice(2, 10)
    for (const p of copy.pts || []) { p.x += 0.5; p.y += 0.5 }
    mutateMath(page, (objs) => objs.push(copy))
    this.mathOverlay.selection.clear()
    this.mathOverlay.selection.add(copy.id)
    this._mathSceneChanged()
    this._renderMathProps()
  }

  // ---------- functiegrafiek-analyse (B4) ----------
  // Alles numeriek via de veilige parser; nulpunten zijn
  // sign-change-benaderingen (≈) — nooit als exacte oplossing
  // gepresenteerd.Markers zijn gewone point-objecten (undobaar).

  // zichtbare math-x-range van het canvas (zelfde als renderer)
  _funcViewRange() {
    const page = this.active
    const ed = this.qd?.editor
    if (!page || !ed) return null
    const r = this.boardEl.getBoundingClientRect()
    const cam = ed.camera, z = cam.z || 1
    const mb = mathViewportBounds(-cam.x, -cam.y, r.width / z - cam.x, r.height / z - cam.y, mathConfig(page))
    return mb.maxX > mb.minX ? mb : null
  }

  _funcRoots(o) {
    const c = compileFunc(o)
    const mb = this._funcViewRange()
    if (!c || !mb) return { roots: [], yaxis: null, capped: false }
    const span = mb.maxX - mb.minX
    const pad = span * 0.5 // nulpunten net buiten beeld meetellen
    const range = span + 2 * pad
    const n = Math.min(5000, Math.max(480, Math.round(480 * range / span)))
    const roots = funcRoots(c, mb.minX - pad, mb.maxX + pad, n, 24)
    return { roots, yaxis: funcYAxisHit(c), capped: roots.length >= 24 }
  }

  _fmtMath(v, d = 2) {
    return Number.isFinite(v) ? String(Math.round(v * 10 ** d) / 10 ** d).replace('.', ',') : '—'
  }

  // 'Punt op grafiek': clicking plaatst direct een punt op de curve
  _funcPlacePoint(o, m) {
    const c = compileFunc(o)
    const y = c ? funcY(c, m.x) : null
    if (y === null) { this._toast('Geen grafiekwaarde op deze x'); return }
    const page = this.active
    if (!page) return
    mutateMath(page, (objs) => { objs.push(createObject('point', [{ x: m.x, y }])) })
    this._mathSceneChanged()
    this._toast(`Punt op grafiek: (${this._fmtMath(m.x)}; ${this._fmtMath(y)})`)
  }

  // pick-modus (panelknop): overlay Casper volgende klik
  _funcPickStart(o) {
    this._closeFuncMenu()
    this.mathOverlay.startFuncPick(o.id)
  }

  _onFuncPick(o, pt) {
    const page = this.active
    if (!page) return
    mutateMath(page, (objs) => { objs.push(createObject('point', [{ x: pt.x, y: pt.y }])) })
    this._mathSceneChanged()
    this._toast(`Punt op grafiek: (${this._fmtMath(pt.x)}; ${this._fmtMath(pt.y)})`)
  }

  _funcRootsToast(o) {
    const { roots, yaxis, capped } = this._funcRoots(o)
    if (!roots.length && !yaxis) { this._toast('Geen snĳpunten gevonden in beeld'); return }
    const parts = []
    if (roots.length) {
      const shown = roots.slice(0, 6).map((r) => `x≈${this._fmtMath(r.x)}`).join('  ')
      parts.push(`Nulpunten (benadering): ${shown}${roots.length > 6 ? '  …' : ''}`)
    }
    if (yaxis) parts.push(`y-as: (0; ${this._fmtMath(yaxis.y)})`)
    if (capped) parts.push('… (meer buiten beeld/detail)')
    this._toast(parts.join('   |   '), { label: 'Markeren', fn: () => this._funcMarkHits(o) })
  }

  // nulpunten + y-as-snĳpunt als echte punt-objecten markeren
  _funcMarkHits(o) {
    const page = this.active
    if (!page) return
    const { roots, yaxis } = this._funcRoots(o)
    const pts = []
    for (const r of roots.slice(0, 12)) pts.push({ x: r.x, y: r.y, label: '≈' })
    if (yaxis) pts.push({ x: yaxis.x, y: yaxis.y, label: '' })
    if (!pts.length) { this._toast('Niets te markeren'); return }
    mutateMath(page, (objs) => {
      for (const p of pts) objs.push(createObject('point', [{ x: p.x, y: p.y }], { label: p.label }))
    })
    this._mathSceneChanged()
    this._toast(`${pts.length} snĳpunt(en) gemarkeerd (nulpunten = benadering ≈)`)
  }

  // ---------- functiegrafiek contextmenu ----------
  _openFuncMenu(e, o, m) {
    this._closeFuncMenu()
    const pop = document.createElement('div')
    pop.id = 'fn-ctx'
    pop.className = 'bg-pop fn-ctx'
    const head = document.createElement('div')
    head.className = 'bg-pop-head'
    head.textContent = `f(x) = ${String(o.props.expr || '').slice(0, 24)}`
    pop.appendChild(head)
    const mk = (label, fn, sub) => {
      const b = document.createElement('button')
      b.className = 'bg-opt'
      const t = document.createElement('span'); t.className = 'bg-opt-label'; t.textContent = label
      if (sub) { const s = document.createElement('span'); s.className = 'bg-opt-sub'; s.textContent = sub; b.append(t, s) } else b.appendChild(t)
      b.addEventListener('click', () => { this._closeFuncMenu(); fn() })
      pop.appendChild(b)
    }
    mk('Punt op grafiek', () => this._funcPlacePoint(o, m), 'op cursor-x')
    mk('Punt op grafiek plaatsen…', () => this._funcPickStart(o), 'volgende klik')
    mk('Nulpunten benaderen', () => this._funcRootsToast(o), '≈ benadering')
    mk('Snĳpunten markeren', () => this._funcMarkHits(o), 'punten op canvas')
    if (!o.locked) {
      mk('Functie bewerken…', () => {
        this._mathPrompt('Functie', [{ key: 'expr', label: 'f(x) =', value: o.props.expr || 'x', placeholder: 'bv. x^2 + sin(x)' }],
          (v) => {
            try { parseExpr(v.expr); this._editMathObject(o.id, (t) => { t.props.expr = String(v.expr).slice(0, 200) }) }
            catch (err) { this._toast('Ongeldige expressie: ' + err.message) }
          })
      })
    }
    document.body.appendChild(pop)
    const w = pop.offsetWidth, h = pop.offsetHeight
    pop.style.left = Math.min(e.clientX, window.innerWidth - w - 8) + 'px'
    pop.style.top = Math.min(e.clientY, window.innerHeight - h - 8) + 'px'
    this._fnCloser = (ev) => { if (!pop.contains(ev.target)) this._closeFuncMenu() }
    this._fnKey = (ev) => { if (ev.key === 'Escape') this._closeFuncMenu() }
    setTimeout(() => {
      document.addEventListener('pointerdown', this._fnCloser)
      document.addEventListener('keydown', this._fnKey)
    }, 0)
  }

  _closeFuncMenu() {
    const p = $('#fn-ctx')
    if (p) p.remove()
    if (this._fnCloser) document.removeEventListener('pointerdown', this._fnCloser)
    if (this._fnKey) document.removeEventListener('keydown', this._fnKey)
    this._fnCloser = this._fnKey = null
  }

  // ---------- PDF-export ----------
  _openExportDialog() {
    this._closeExportDialog()
    const dlg = document.createElement('div')
    dlg.id = 'export-dlg'
    dlg.className = 'modal-backdrop'
    dlg.innerHTML = `
      <div class="modal export-modal">
        <div class="modal-title">PDF exporteren</div>
        <div class="exp-section"><div class="exp-cap">Bereik</div>
          <label class="exp-radio"><input type="radio" name="ex-scope" value="all" checked> Alle pagina's (${this.doc.pages.length})</label>
          <label class="exp-radio"><input type="radio" name="ex-scope" value="current"> Alleen deze pagina</label>
          <label class="exp-radio"><input type="radio" name="ex-scope" value="selected"> Aangevinkte pagina's</label>
          <div id="ex-pagelist" class="ex-pagelist"></div>
        </div>
        <div class="exp-section"><div class="exp-cap">Gebied</div>
          <label class="exp-radio"><input type="radio" name="ex-area" value="content" checked> Automatisch — inhouduitsnede</label>
          <label class="exp-radio"><input type="radio" name="ex-area" value="viewport"> Huidig scherm</label>
          <label class="exp-radio"><input type="radio" name="ex-area" value="custom"> Aangepast gebied</label>
          <div class="ex-area-row">
            <button class="btn ghost" id="ex-pick">Op canvas selecteren…</button>
            <span id="ex-rect-info" class="ex-rect-info"></span>
          </div>
        </div>
        <div class="exp-section"><div class="exp-cap">Paginaformaat</div>
          <select id="ex-format" class="exp-select">
            <option value="a4-portrait">A4 — staand</option>
            <option value="a4-landscape">A4 — liggend</option>
            <option value="a3-portrait">A3 — staand</option>
            <option value="a3-landscape">A3 — liggend</option>
            <option value="auto">Automatisch (inhoudsgrootte)</option>
          </select>
        </div>
        <div class="modal-actions">
          <button class="btn ghost" data-a="cancel">Annuleren</button>
          <button class="btn" data-a="go">Exporteren</button>
        </div>
      </div>`
    document.body.appendChild(dlg)

    // paginachecklist voor 'selected'
    const list = dlg.querySelector('#ex-pagelist')
    this.doc.pages.forEach((p, i) => {
      const lab = document.createElement('label')
      lab.className = 'exp-check'
      const cb = document.createElement('input')
      cb.type = 'checkbox'
      cb.checked = p === this.active
      cb.dataset.pid = p.page_id
      lab.appendChild(cb)
      const s = document.createElement('span')
      s.textContent = `${i + 1}. ${p.page_name}`
      lab.appendChild(s)
      list.appendChild(lab)
    })
    const syncList = () => {
      const scope = dlg.querySelector('input[name="ex-scope"]:checked').value
      list.style.display = scope === 'selected' ? '' : 'none'
    }
    dlg.querySelectorAll('input[name="ex-scope"]').forEach((r) => r.addEventListener('change', syncList))
    syncList()

    // custom-gebied info
    const rectInfo = dlg.querySelector('#ex-rect-info')
    const syncRect = () => {
      rectInfo.textContent = this._exportRect
        ? `x ${Math.round(this._exportRect.x)} · y ${Math.round(this._exportRect.y)} · ${Math.round(this._exportRect.w)}×${Math.round(this._exportRect.h)}`
        : 'geen gebied gekozen'
    }
    syncRect()
    dlg.querySelector('#ex-pick').addEventListener('click', () => {
      const area = dlg.querySelector('input[name="ex-area"]:checked')
      area.value = 'custom'; area.checked = true
      this._closeExportDialog()
      this._startAreaPick(() => this._openExportDialog())
    })

    dlg.querySelector('[data-a="cancel"]').addEventListener('click', () => { dlg.remove() })
    dlg.querySelector('[data-a="go"]').addEventListener('click', () => {
      const scope = dlg.querySelector('input[name="ex-scope"]:checked').value
      const area = dlg.querySelector('input[name="ex-area"]:checked').value
      const format = dlg.querySelector('#ex-format').value
      if (area === 'custom' && !this._exportRect) {
        rectInfo.textContent = 'Selecteer eerst een gebied op het canvas.'
        rectInfo.classList.add('warn')
        return // dialoog blijft open
      }
      let pages = this.doc.pages
      if (scope === 'current') pages = [this.active]
      else if (scope === 'selected') {
        const ids = new Set([...dlg.querySelectorAll('#ex-pagelist input:checked')].map((c) => c.dataset.pid))
        pages = this.doc.pages.filter((p) => ids.has(p.page_id))
      }
      dlg.remove()
      if (!pages.length) return
      this._runExport(pages, area, format)
    })
    dlg.addEventListener('pointerdown', (e) => { if (e.target === dlg) dlg.remove() })
    this._exportDlg = dlg
  }

  _closeExportDialog() {
    const d = $('#export-dlg')
    if (d) d.remove()
    this._exportDlg = null
  }

  // sleep-selectie van een exportgebied op het canvas (pagina-coördinaten)
  _startAreaPick(onDone) {
    const ed = this.qd?.editor
    if (!ed) { onDone?.(); return }
    const board = this.boardEl
    const hint = document.createElement('div')
    hint.className = 'area-hint'
    hint.textContent = 'Sleep een gebied op het canvas — Esc annuleert'
    document.body.appendChild(hint)
    const rectEl = document.createElement('div')
    rectEl.className = 'area-rect'
    document.body.appendChild(rectEl)
    let start = null, cur = null
    const toPage = (e) => {
      const r = board.getBoundingClientRect()
      return ed.screenToPage(e.clientX - r.left, e.clientY - r.top)
    }
    const onDown = (e) => {
      if (e.button !== 0) return
      e.preventDefault(); e.stopPropagation()
      start = toPage(e); cur = start
      rectEl.style.display = 'block'
    }
    const onMove = (e) => {
      if (!start) return
      cur = toPage(e)
      const a = board.getBoundingClientRect()
      const x0 = Math.min(start.x, cur.x), y0 = Math.min(start.y, cur.y)
      // paginacoördinaten → scherm via editor.pageToScreen
      const s0 = ed.pageToScreen(x0, y0)
      const s1 = ed.pageToScreen(cur.x, cur.y)
      rectEl.style.left = (a.left + Math.min(s0.x, s1.x)) + 'px'
      rectEl.style.top = (a.top + Math.min(s0.y, s1.y)) + 'px'
      rectEl.style.width = Math.abs(s1.x - s0.x) + 'px'
      rectEl.style.height = Math.abs(s1.y - s0.y) + 'px'
    }
    const onUp = (e) => {
      if (!start) return
      cur = toPage(e)
      const x = Math.min(start.x, cur.x), y = Math.min(start.y, cur.y)
      const w = Math.abs(cur.x - start.x), h = Math.abs(cur.y - start.y)
      cleanup()
      if (w > 2 && h > 2) this._exportRect = { x, y, w, h }
      onDone?.()
    }
    const onKey = (e) => {
      if (e.key === 'Escape') { cleanup(); onDone?.() }
    }
    const cleanup = () => {
      board.removeEventListener('pointerdown', onDown, true)
      window.removeEventListener('pointermove', onMove, true)
      window.removeEventListener('pointerup', onUp, true)
      window.removeEventListener('keydown', onKey, true)
      hint.remove(); rectEl.remove()
      this._areaPick = null
    }
    this._areaPick = cleanup
    board.addEventListener('pointerdown', onDown, true)
    window.addEventListener('pointermove', onMove, true)
    window.addEventListener('pointerup', onUp, true)
    window.addEventListener('keydown', onKey, true)
  }

  async _runExport(pages, areaMode, format) {
    if (!this._exporter) this._exporter = new ExportRenderer()
    const ex = this._exporter
    const vw = this.boardEl.clientWidth || 800
    const vh = this.boardEl.clientHeight || 600
    const images = []
    try {
      // PDF-lagen moeten gedecodeerd zijn voor de render-pass
      await prefetchPdfImages(pages)
      for (let i = 0; i < pages.length; i++) {
        const page = pages[i]
        this.saveEl.textContent = `PDF maken… ${i + 1}/${pages.length}`
        // regio per modus
        let region
        if (areaMode === 'custom' && this._exportRect) {
          region = { ...this._exportRect }
        } else if (areaMode === 'viewport') {
          const cam = page === this.active ? this.qd.editor.camera : page.camera
          region = viewportRegion(cam, vw, vh)
        } else {
          const b = contentBounds(page.store)
          const pdf = page.extensions?.pdf
          // union van ink-bounds en de PDF-rect [0,0,w,h] (pt = pagina-px)
          let x0 = b?.x, y0 = b?.y, x2 = b?.x2, y2 = b?.y2
          if (pdf?.w > 0 && pdf?.h > 0) {
            x0 = x0 == null ? 0 : Math.min(x0, 0)
            y0 = y0 == null ? 0 : Math.min(y0, 0)
            x2 = x2 == null ? pdf.w : Math.max(x2, pdf.w)
            y2 = y2 == null ? pdf.h : Math.max(y2, pdf.h)
          }
          region = (x0 != null)
            ? { x: x0 - 24, y: y0 - 24, w: x2 - x0 + 48, h: y2 - y0 + 48 }
            : { x: -200, y: -200, w: 400, h: 400 } // lege pagina → nette standaarduitsnede
        }
        const [pxW, pxH] = exportPixels(region, format)
        const canvas = await ex.renderRegion(page, region, pxW, pxH, {
          docTheme: this.doc.settings.theme,
          docPattern: this.doc.settings.grid,
        })
        images.push({ dataUrl: canvas.toDataURL('image/png'), pxW, pxH })
      }
      await printPages(images, format, this.doc.document_name)
    } catch (e) {
      console.error('PDF-export mislukt:', e)
      alert('PDF-export is mislukt: ' + (e.message || e))
    } finally {
      this._setSaveState(this.docStore.state)
    }
  }

  // ---------- paginabewerkingen ----------
  addPage() {
    const idx = this.active ? this.doc.pages.indexOf(this.active) : -1
    const page = addPage(this.doc, { afterIndex: idx })
    page.page_name = defaultPageName(this.doc.pages.length - 1)
    this._wire(page)
    this.activatePage(page)
    this.docStore.scheduleSave()
  }

  duplicate(page) {
    const copy = duplicatePage(this.doc, page)
    this._wire(copy)
    this.docStore.scheduleSave()
    this.renderSidebar()
  }

  async remove(page) {
    if (!page) return
    if (!page.isEmpty) {
      const ok = await confirmDialog(
        `Pagina '${page.page_name}' bevat inhoud.`,
        'Weet je zeker dat je deze pagina wilt verwijderen? Deze actie kan niet ongedaan worden gemaakt.'
      )
      if (!ok) return
    }
    const idx = this.doc.pages.indexOf(page)
    removePage(this.doc, page)
    this._thumbCache.delete(page.page_id)
    if (this.active === page) {
      const next = this.doc.pages[Math.min(idx, this.doc.pages.length - 1)]
      if (next) this.activatePage(next)
      else this.addPage() // nooit een leeg document
    } else {
      this.renderSidebar()
    }
    this.docStore.scheduleSave()
  }
}

// ---------- modal -------------------------------------------------------------

function confirmDialog(title, body) {
  return new Promise((resolve) => {
    const wrap = document.createElement('div')
    wrap.className = 'modal-backdrop'
    wrap.innerHTML = `
      <div class="modal">
        <div class="modal-title"></div>
        <div class="modal-body"></div>
        <div class="modal-actions">
          <button class="btn ghost" data-a="cancel">Annuleren</button>
          <button class="btn danger" data-a="ok">Verwijderen</button>
        </div>
      </div>`
    wrap.querySelector('.modal-title').textContent = title
    wrap.querySelector('.modal-body').textContent = body
    const done = (v) => { wrap.remove(); resolve(v) }
    wrap.querySelector('[data-a="cancel"]').addEventListener('click', () => done(false))
    wrap.querySelector('[data-a="ok"]').addEventListener('click', () => done(true))
    wrap.addEventListener('pointerdown', (e) => { if (e.target === wrap) done(false) })
    document.body.appendChild(wrap)
    wrap.querySelector('[data-a="ok"]').focus()
  })
}

// ---------- boot ----------------------------------------------------------------

export async function boot() {
  const docStore = new DocumentStore(new WebStorageBackend())
  const doc = await docStore.open()
  const app = new App(docStore, $('#board'))
  if (doc.pages.length) app.activatePage(doc.pages[0])
  else app.addPage()
  app.renderSidebar() // boot pad passeerde loadDocument niet: zonder dit
                      // blijft de paginazijbalk leeg tot de eerste mutatie
  app._gcImageArchive() // eenmalige opschoning bij opstarten
  window.__wb = app // debug/toegang voor tests
  return app
}

boot().catch((e) => {
  console.error('Opstarten mislukt:', e)
  $('#save-state').textContent = 'Opstartfout: ' + e.message
})
