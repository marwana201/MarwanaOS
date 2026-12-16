// MarwanaOS Whiteboard 3.0 — multi-page prototype (Fase 3A).
// App-laag bovenop de Quickdraw-engine: document/pagina's/opslag/sidebar.
// De Quickdraw Editor wordt per pagina (her)gecreëerd; de Store blijft
// bestaan zodat undo/redo per pagina behouden blijft.

import { createQuickdraw, newId, themeOf, THEME_IDS, COLOR_IDS, SIZE_IDS, setAssetSrcResolver } from '../../quickdraw/packages/core/src/index.js'
import {
  WhiteboardDocument, Page,
  addPage, duplicatePage, duplicateDocument, renamePage, removePage, movePage, defaultPageName, navTarget,
  normalizeFormat,
} from './document.js'
import { DocumentStore, createPersistentBackend,
         STORAGE_WARN_BYTES, ORIGIN_WARN_BYTES } from './persistence.js'
import { ThumbnailRenderer, fitCameraBounds } from './thumbnails.js'
import { Sidebar } from './sidebar.js'
import { installBackground, BG_PATTERNS, patternInfo } from './backgrounds.js'
import {
  mathConfig, setMathConfig, patternConflicts, mathObjects, mutateMath, restoreMathObjects, mathUndo, mathRedo, mathCanUndo, mathCanRedo, MathOverlay, OBJECT_TYPES, INSERT_LIBRARY, parseExpr,
  mathPageBounds, createAnimationObject,
  ensureFormulaImage, pageToMath, mathViewportBounds, compileFunc, funcY, funcRoots, funcYAxisHit, createObject,
  isDerivedObject, GEO_STATUS_LABEL, resolveDependencies,
  pruneAnimationSessions, playAnimationObject, pauseAnimationObject, stopAnimationObject, seekAnimationObject, tickAnimationObjects, hasPlayingAnimationObjects, animationPlaying,
} from './math/index.js'
import { openFormulaEditor } from './math/formulaEditor.js'
import {
  ExportRenderer, contentBounds, viewportRegion, exportPixels,
} from './export.js'
import { buildPdf, pdfBlob, dataUrlBytes } from './pdfDocument.js'
import { cloneDocumentForLesson } from './lesson.js'
import { SnapBridge } from './snap-bridge.js'
import { SelectionCoordinator } from './selection.js'
import { importPdfFile, PdfImportError } from './pdf/import.js'
import { pdfLayerFor, prefetchPdfImages, gcImageArchive, imageRefsInPages, decodedImage, storeImageBlob, offloadStoreAssets, ensureAssetObjectUrl } from './pdf/images.js'
import { buildMwbdArchive, readMwbdArchive } from './archive.js'
import { isEditable } from './dom.js'
import { uniPush } from './history.js'
import { InstrumentLayer } from './instruments.js'
import { LibraryStore, LibraryView } from './library.js'
import { TemplateStore, documentFromTemplate } from './templates.js'
import { LessonTimer } from './timer.js'
import { Calculator } from './calculator.js'
import { ImageTools } from './images.js'
import { conceptMaps, conceptPageBounds } from './conceptmap/model.js'
import { insertConceptMapAtViewCenter } from './conceptmap/interact.js'
import { ContextMenu, buildBoardItems, openMathObjectMenu } from './contextmenu.js'
import { ShareUI } from './share/shareui.js'
import { t as shareT } from './share/i18n.js'
import { t } from './i18n.js'
import { docMenuModel } from './docmenu.js'
import {
  geoBindPage, geoOverlay, geoOnWindowFocus,
  geoPickExisting, geoNewInStudio,
  geoPendingInsert as geoPendingInsertMod,
  geoExportPayload, geoImportFiles,
} from './geogebra.js'

// Hex/naam → dichtstbijzijnde QD-palette-naam. De renderer crast op
// onbekende kleur-id's (theme.colors[id] is undefined), dus QD-records
// krijgen hier altijd een valide COLOR_ID.
function qdColorName(v) {
  if (!v) return null
  const s = String(v).trim()
  if (COLOR_IDS.includes(s)) return s
  const m = /^#?([0-9a-f]{6})$/i.exec(s)
  if (!m) return null
  const n = parseInt(m[1], 16)
  const r = (n >> 16) & 255, g = (n >> 8) & 255, b = n & 255
  let best = null, bd = Infinity
  for (const id of COLOR_IDS) {
    const mm = /^#?([0-9a-f]{6})$/i.exec(themeOf('light').colors[id].stroke)
    if (!mm) continue
    const v2 = parseInt(mm[1], 16)
    const dr = ((v2 >> 16) & 255) - r, dg = ((v2 >> 8) & 255) - g, db = (v2 & 255) - b
    const d = dr * dr + dg * dg + db * db
    if (d < bd) { bd = d; best = id }
  }
  return best
}

const $ = (sel) => document.querySelector(sel)

const SAVE_LABEL = {
  empty: 'Geen document', saved: 'Opgeslagen', dirty: 'Niet-opgeslagen wijzigingen',
  saving: 'Opslaan…', error: 'Opslaan mislukt',
}

class App {
  constructor(docStore, boardEl) {
    this.docStore = docStore
    this.boardEl = boardEl
    this.doc = docStore.doc
    this.active = null
    this.qd = null // { editor, ui, destroy } van de actieve pagina
    this._wired = new Set() // page_id's met store-listener
    this._thumbTimers = new Map() // page_id -> timeout
    this._assetTimers = new Map() // page_id -> asset-offload-timeout
    this._thumbCache = new Map() // page_id -> { v, canvas }
    this.thumbs = new ThumbnailRenderer({ theme: this.doc.settings.theme, grid: this.doc.settings.grid })
    this._buildChrome()
    this._buildDocMenu()
    this._buildToolbar()
    this._exporter = null // lazy ExportRenderer
    this.ctxMenu = new ContextMenu() // gedeelde rechtermuisklik-laag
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
      // unified select (3C.9U2-A): blocker voor domein-partiële
      // sleeps/verwijderingen zolang QD én math geselecteerd zijn
      isMixedSelection: () => {
        // ≥2 domeinen = gemengde selectie (q/m/c; WP-UNIVERSAL-
        // SELECTION-01 voegde 'c' toe — cmap+math is ook gemengd)
        const r = this.selCoord?.refs() || []
        return new Set(r.map((x) => x.d)).size > 1
      },
      // mixed translate (U3-C): de coordinator-refs voor de
      // gezamenlijke sleep (live, geprund op bestaande objecten)
      getRefs: () => this.selCoord?.refs() || [],
      // Escape-hiërarchie (U3-E): overlay yield bij open transient UI
      // of actieve area-pick; de Lag zelf closet via _onGlobalKey
      hasTransientUI: () => !!this._areaPick || !!this._exportDlg ||
        !!document.querySelector('#fn-ctx,#math-pop,#math-set,#bg-pop'),
      onStateChange: () => this._updateModeChip(),
      onEditObject: (o) => this._editFormula(o),
      onFuncPick: (o, pt) => this._onFuncPick(o, pt),
      onFuncMenu: (e, o, m) => this._openFuncMenu(e, o, m),
      // generiek math-objectmenu (contextmenu.js); functies houden
      // hun eigen:onFuncMenu-pad, conceptmaps onCmapMenu
      onObjectMenu: (e, o) => openMathObjectMenu(this, e, o),
      // conceptmap-rechtermuisklik: items komen uit cmapContextItems
      // (conceptmap/interact.js); hier alleen de DOM-laag.
      onCmapMenu: (e, items) => this._openCmapMenu(e, items),
    })
    // unified scene-snapping (3C.9S2-B): één bridge voor alle
    // pagina-editors; hooks lezen live state, injectie per editor in
    // _activatePage. Visuals lopen via de math-overlay (optie A).
    this.snapBridge = new SnapBridge({
      getPage: () => this.active,
      getEditor: () => this.qd?.editor || null,
      getCfg: () => mathConfig(this.active || {}),
      getDocSettings: () => this.doc?.settings || null,
      onVisuals: (v) => {
        this.mathOverlay._qdSnap = v
        this.mathOverlay.queueRender()
      },
    })
    // universal selection foundation (3C.9U1-B): app-side facade die
    // de native QD- en math-selecties uniteert; observeert alleen,
    // muteert niets. notify() vuurt via editor-'selection', math-
    // onSelectionChange→_renderMathProps en store.listen.
    this.selCoord = new SelectionCoordinator({
      getPage: () => this.active,
      getEditor: () => this.qd?.editor || null,
      getOverlay: () => this.mathOverlay,
    })
    // Meetinstrumenten (G0-E2): geodriehoek + passer als tijdelijk
    // overlay. Geen documentobjecten; commits landen als gewone
    // QD-shapes via page.store → unified history/save/thumbs.
    this.instruments = new InstrumentLayer(boardEl, {
      getEditor: () => this.qd?.editor || null,
      forward: (e, t) => this.mathOverlay._forward(e, t),
      forwardDom: (e) => {
        const ed = this.qd?.editor
        if (!ed?.canvas) return
        const Ctor = e.constructor
        ed.canvas.dispatchEvent(new Ctor(e.type, {
          bubbles: true, cancelable: true,
          ...(e instanceof PointerEvent || e instanceof MouseEvent
            ? { clientX: e.clientX, clientY: e.clientY, button: e.button, buttons: e.buttons,
                pointerId: e.pointerId, pointerType: e.pointerType }
            : {}),
          deltaX: e.deltaX, deltaY: e.deltaY, deltaZ: e.deltaZ, deltaMode: e.deltaMode,
          ctrlKey: !!e.ctrlKey, shiftKey: !!e.shiftKey, altKey: !!e.altKey, metaKey: !!e.metaKey,
        }))
      },
      onLine: (a, b) => this._instrumentCommit('line', a, b),
      onStroke: (pts) => this._instrumentCommit('stroke', pts),
      onCircle: (c, r) => this._instrumentCommit('circle', c, r),
      onChange: () => this._updateModeChip(),
    })
    // Lessenbibliotheek (WP-Library): organiserende laag boven de
    // documentbibliotheek. Boeken/hoofdstukken leven in een eigen
    // localStorage-model; lessen zijn gewone document_id's.
    this.libraryStore = new LibraryStore()
    // Les-sjablonen (WP-tools): documentsnapshots als startpunt voor
    // nieuwe lessen — eigen localStorage-model, geen .mwbd-wijziging.
    this.templateStore = new TemplateStore()
    this.library = new LibraryView({
      store: this.libraryStore,
      getDocs: () => this.docStore.backend.list(),
      templates: this.templateStore,
      root: document.body,
      actions: {
        openLesson: (id) => this._libraryOpenLesson(id),
        newLesson: (target) => this._libraryNewLesson(target),
        renameLesson: (id, name) => this._renameDocById(id, name),
        deleteLesson: (id) => this._libraryDeleteLesson(id),
        isCurrent: (id) => id === this.doc?.document_id,
        newFromTemplate: (tplId, target) => this._libraryNewFromTemplate(tplId, target),
        saveLessonAsTemplate: (id) => this._librarySaveLessonAsTemplate(id),
      },
    })
    // Lesklok + rekenmachine (WP-tools): zwevende overlays, geen
    // documentdata. Lesmodus-veilig: pure presentatielaag.
    this.lessonTimer = new LessonTimer({ root: document.body, boardEl })
    this.calculator = new Calculator({ root: document.body })
    // Afbeeldingstools (WP-tools): bijsnijden/draaien/spiegelen/
    // vervangen van image-shapes; actiebalk volgt de selectie.
    this.imageTools = new ImageTools({
      getEditor: () => this.qd?.editor || null,
      getBoard: () => this.boardEl,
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
    $('#lb-menu')?.addEventListener('click', (e) => {
      e.stopPropagation(); this._lbWake(); this._toggleDocMenu(e.currentTarget)
    })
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
    // board-rechtermuisklik → contextmenu.js. De math-overlay opent
    // z'n eigen menu's en stopt de propagatie; lopende
    // tekstbewerking behoudt het native menu.
    boardEl.addEventListener('contextmenu', (e) => {
      if (this.qd?.editor?.editing) return
      const items = buildBoardItems(this, e)
      if (!items) return
      e.preventDefault()
      this.ctxMenu.open(e.clientX, e.clientY, items)
    })
  }

  // ---------- chrome ----------
  _buildChrome() {
    this.docNameEl = $('#doc-name')
    this.pagePosEl = $('#page-pos')
    this.saveEl = $('#save-state')
    this._storageWarnEl = $('#storage-warn')
    if (this._storageWarnEl) {
      // BQ-1: de waarschuwing is de snelste weg naar de veilige
      // .mwbd-export — klik opent die direct.
      this._storageWarnEl.addEventListener('click', () => this.exportDocument())
    }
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
      // page-afstand wint; doc-settings.gridSpacing is de default
      // (null = patron-default uit BG_PATTERNS)
      spacing: page.background?.spacing ?? this.doc.settings.gridSpacing ?? undefined,
      math: { cfg: mc, objects: mathObjects(page) },
      conceptmaps: conceptMaps(page),
      // GeoGebra-objecten (WP-GEOGEBRA-02): overlay-data voor de
      // _drawGrid-hook (titel + badge; preview is een image-shape)
      geogebra: geoOverlay(page, page.store) || undefined,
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
    // beeldassets: inline dataURL's in élke paginastore (actief én
    // inactief — document-JSON bevat alle pagina's) naar het archief
    Promise.all((pages || []).map((p) =>
      p?.store ? offloadStoreAssets(p.store).catch(() => 0) : 0))
      .then((rs) => { if (rs.some(Boolean)) this.docStore?.scheduleSave() })
      .catch(() => {})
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
    this._updateStorageWarning()
    this._reportState()
  }

  // BQ-1/BQ-3 (4D.9): compacte, persistente waarschuwing wanneer het
  // document de opslagschijf-grens nadert of de laatste save faalde.
  // Klik opent de bestaande .mwbd-export — het veilige exitscenario.
  _updateStorageWarning() {
    const el = this._storageWarnEl ||
      (this._storageWarnEl = $('#storage-warn'))
    if (!el || !this.docStore) return
    const info = this.docStore.storageInfo()
    const failed = this.docStore.state === 'error'
    if (!failed && !info.storage_warning) {
      el.hidden = true
      el.textContent = ''
      return
    }
    el.hidden = false
    const errName = String(this.docStore.lastError?.name || '')
    const isQuota = /quota/i.test(errName) ||
      /quota/i.test(String(this.docStore.lastError?.message || ''))
    if (failed) {
      el.textContent = isQuota
        ? 'Opslag vol — opslaan mislukt; exporteer of verwijder oude documenten'
        : 'Opslaan mislukt — wijzigingen niet veilig opgeslagen'
      el.title = (isQuota
        ? 'De browseropslag zit vol (meerdere documenten delen één limiet). ' +
          'Verwijder of exporteer een oud document (.mwbd) via de bibliotheek, ' +
          'of exporteer dit document. Klik om te exporteren.'
        : 'De laatste wijzigingen konden niet worden opgeslagen. ' +
          'Exporteer het document (.mwbd) om ze te behouden. Klik om te exporteren.')
    } else {
      const orgFull = info.origin_bytes != null &&
        info.origin_bytes >= ORIGIN_WARN_BYTES &&
        info.doc_bytes < STORAGE_WARN_BYTES
      if (orgFull) {
        const mb = (info.origin_bytes / 1048576).toFixed(1)
        el.textContent = `Browseropslag ~${mb} MB — opslaan kan mislukken`
        el.title = 'De browseropslag is bijna vol door meerdere documenten ' +
          'samen; opslaan van élk document kan binnenkort mislukken. ' +
          'Verwijder of exporteer oude documenten. Klik om te exporteren.'
      } else {
        const mb = (info.doc_bytes / 1048576).toFixed(1)
        el.textContent = `Document ~${mb} MB — nadert opslaglimiet`
        el.title = 'Dit document nadert de browser-opslaglimiet; opslaan ' +
          'kan binnenkort mislukken. Overweeg een .mwbd-export. ' +
          'Klik om te exporteren.'
      }
    }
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
      this._buildDocMenu() // open menunaam verversen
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
    const animlib = $('#tb-animlib')
    if (animlib) {
      animlib.title = t('whiteboard.animlib.toolbar')
      animlib.addEventListener('click', (e) => {
        e.stopPropagation()
        this._openAnimLibrary(animlib)
      })
    }
    const fs = $('#tb-fs')
    if (fs) fs.addEventListener('click', (e) => {
      e.stopPropagation()
      this._toggleFullscreen()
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
    if (old) { this._closeDocMenu(); return }
    const inLesson = !!this.lesson
    const menu = document.createElement('div')
    menu.id = 'doc-menu'
    menu.className = 'doc-menu'
    // WP-MENU-OPTIMIZATION-01: item-boom komt uit docmenu.js (pure
    // model — ook door node-tests gevalideerd); hier alleen de DOM-laag
    // plus submenu-flyouts (Delen / Importeren / Exporteren).
    const nodes = docMenuModel(this, {
      inLesson, t, shareT, geoPickExisting, geoNewInStudio,
    })

    const closeAll = () => {
      // flyouts leven als siblings van #doc-menu in document.body —
      // querySelectorAll op menu zelf zou ze nooit vinden.
      document.querySelectorAll('.doc-sub-fly').forEach((s) => s.remove())
      document.querySelectorAll('#doc-menu .doc-sub-btn.open')
        .forEach((b) => b.classList.remove('open'))
    }
    const openSub = (btn, children) => {
      closeAll()
      btn.classList.add('open')
      const fly = document.createElement('div')
      fly.className = 'doc-menu doc-sub doc-sub-fly'
      renderNodes(fly, children)
      document.body.appendChild(fly)
      // positie: rechts van de knop; valt de submenu over de rechtrand,
      // dan links_openen. Verticaal geklemd in het viewport.
      const r = btn.getBoundingClientRect()
      const fw = fly.offsetWidth, fh = fly.offsetHeight
      let left = r.right + 4
      if (left + fw > window.innerWidth - 8) left = Math.max(8, r.left - fw - 4)
      const top = Math.max(8, Math.min(r.top, window.innerHeight - fh - 8))
      fly.style.left = left + 'px'
      fly.style.top = top + 'px'
      // submenu items sluiten het hoofmenu óók
      fly.addEventListener('pointerdown', (e) => e.stopPropagation())
    }
    const renderNodes = (host, list) => {
      for (const n of list) {
        if (n.type === 'cap') {
          const c = document.createElement('div')
          c.className = 'doc-menu-cap'
          c.textContent = n.text
          host.appendChild(c)
        } else if (n.type === 'sep') {
          host.appendChild(document.createElement('i'))
        } else if (n.type === 'sub') {
          const b = document.createElement('button')
          b.className = 'doc-menu-item doc-sub-btn'
          b.setAttribute('aria-haspopup', 'menu')
          const s = document.createElement('span'); s.textContent = n.text
          const chev = document.createElement('span')
          chev.className = 'doc-menu-key'; chev.textContent = '›'
          b.append(s, chev)
          // pointerenter opent direct (geen hover-media-check:
          // WebView2 rapporteert (hover:hover) onbetrouwbaar). Op touch
          // vuurt pointerenter bij touchdown — de open-only-bewaking
          // maakt click tap-idempotent, dus geen dubbele toggles.
          // Sluiten gebeurt via open submenu, Escape of klik buiten.
          b.addEventListener('pointerenter', () => {
            if (!b.classList.contains('open')) openSub(b, n.children)
          })
          b.addEventListener('click', (e) => {
            e.stopPropagation()
            if (!b.classList.contains('open')) openSub(b, n.children)
          })
          // Geen focus-auto-open: focus vuurt óók bij muis-klik (vóór
          // click) en zou de toggle verachten. Toetsenbord opent via
          // Enter/Space → click → toggle; Escape sluit via _docMenuKeyCloser.
          host.appendChild(b)
        } else {
          const b = document.createElement('button')
          b.className = 'doc-menu-item'
          const s = document.createElement('span'); s.textContent = n.text
          b.appendChild(s)
          if (n.hint) { const k = document.createElement('span'); k.className = 'doc-menu-key'; k.textContent = n.hint; b.appendChild(k) }
          b.addEventListener('click', () => { this._closeDocMenu(); n.run?.() })
          host.appendChild(b)
        }
      }
    }
    renderNodes(menu, nodes)
    document.body.appendChild(menu)
    const r = anchor.getBoundingClientRect()
    const mw = menu.offsetWidth, mh = menu.offsetHeight
    menu.style.left = Math.max(8, Math.min(r.right - mw, window.innerWidth - mw - 8)) + 'px'
    menu.style.top = Math.max(8, Math.min(r.bottom + 6, window.innerHeight - mh - 8)) + 'px'
    setTimeout(() => {
      this._docMenuCloser = (e) => { if (!menu.contains(e.target)) this._closeDocMenu() }
      document.addEventListener('pointerdown', this._docMenuCloser)
      this._docMenuKeyCloser = (e) => {
        if (e.key === 'Escape') this._closeDocMenu()
      }
      document.addEventListener('keydown', this._docMenuKeyCloser)
    }, 0)
  }

  _closeDocMenu() {
    const m = $('#doc-menu')
    if (m) m.remove()
    // flyouts leven buiten #doc-menu in de DOM — altijd opruimen
    document.querySelectorAll('.doc-sub-fly').forEach((s) => s.remove())
    if (this._docMenuCloser) document.removeEventListener('pointerdown', this._docMenuCloser)
    this._docMenuCloser = null
    if (this._docMenuKeyCloser) document.removeEventListener('keydown', this._docMenuKeyCloser)
    this._docMenuKeyCloser = null
  }

  // Documentthema: documentbrede keuze — wist page-level theme-overrides
  // zodat álle pagina's de nieuwe default volgen. Daarna is per pagina
  // alsnog een eigen thema mogelijk via het achtergrond-menu.
  _setDocTheme(theme) {
    if (this.doc.settings.theme === theme) return
    this.doc.settings.theme = theme
    for (const p of this.doc.pages) p.background.theme = null
    this.docStore.scheduleSave()
    this.thumbs.setDefaults({ theme, pattern: this.doc.settings.grid })
    const page = this.active
    if (page && this.qd) {
      page.camera = { ...this.qd.editor.camera }
      this.qd.destroy()
      this.qd = null
      this.active = null // activatePage early-return omzeilen
      this.activatePage(page)
    }
    for (const p of this.doc.pages) this.sidebar.refreshThumb(p)
  }

  // Documentraster (Instellingen-dialog): wist page-level
  // pattern-overrides; requestRender volstaat (render-state, geen
  // editor-heropbouw zoals bij thema).
  _setDocGrid(pattern) {
    if (this.doc.settings.grid === pattern) return
    this.doc.settings.grid = pattern
    for (const p of this.doc.pages) p.background.pattern = null
    this.docStore.scheduleSave()
    this.thumbs.setDefaults({ theme: this.doc.settings.theme, pattern })
    this.qd?.editor.requestRender?.()
    for (const p of this.doc.pages) this.sidebar.refreshThumb(p)
  }

  // Document-rasterafstand: null = patron-default, anders vaste
  // spacing in pagina-px. Pagina-level spacing wint.
  _setDocGridSpacing(spacing) {
    if ((this.doc.settings.gridSpacing ?? null) === (spacing ?? null)) return
    this.doc.settings.gridSpacing = spacing
    this.docStore.scheduleSave()
    this.qd?.editor.requestRender?.()
    for (const p of this.doc.pages) this.sidebar.refreshThumb(p)
  }

  // Document-pen defaults (Instellingen-dialog): directe styles op de
  // editor — zonder selectie's meetypen.
  _setDocPen(key, value) {
    if (this.doc.settings[key] === value) return
    this.doc.settings[key] = value
    this.docStore.scheduleSave()
    this._applyPenDefaults()
  }

  _applyPenDefaults() {
    const ed = this.qd?.editor
    if (!ed) return
    const st = this.doc.settings
    ed.styles = {
      ...ed.styles,
      color: st.penColor || ed.styles.color,
      size: st.penSize || ed.styles.size,
      dash: st.penDash || ed.styles.dash,
    }
    ed.emit?.('styles')
  }

  // ---------- instellingen-dialog (⋮-menu) ----------
  // Documentbrede defaults met directe preview: elke wijziging wordt
  // direct op document én editor toegepast en autosaved.
  _openSettings() {
    this._closeSettings()
    const st = this.doc.settings
    const wrap = document.createElement('div')
    wrap.className = 'modal-backdrop'
    const dlg = document.createElement('div')
    dlg.className = 'modal settings-modal'

    const head = document.createElement('div')
    head.className = 'set-head'
    const title = document.createElement('span')
    title.className = 'modal-title'; title.textContent = 'Instellingen'
    const x = document.createElement('button')
    x.className = 'set-close'; x.textContent = '✕'; x.title = 'Sluiten'
    head.appendChild(title); head.appendChild(x)
    dlg.appendChild(head)

    const sec = (t) => {
      const s = document.createElement('div'); s.className = 'set-sec'
      const h = document.createElement('div'); h.className = 'set-sec-title'; h.textContent = t
      s.appendChild(h); dlg.appendChild(s); return s
    }
    const row = (parent, label) => {
      const r = document.createElement('div'); r.className = 'set-row'
      const l = document.createElement('span'); l.className = 'set-label'; l.textContent = label
      const c = document.createElement('div'); c.className = 'set-ctrl'
      r.appendChild(l); r.appendChild(c); parent.appendChild(r); return c
    }
    const seg = (parent, key, label, options, current, onPick) => {
      const c = row(parent, label)
      c.classList.add('set-seg-row')
      c.dataset.key = key
      for (const [v, text] of options) {
        const b = document.createElement('button')
        b.className = 'set-seg' + (v === current ? ' on' : '')
        b.dataset.v = String(v)
        b.textContent = text
        b.addEventListener('click', () => { onPick(v); this._settingsSync() })
        c.appendChild(b)
      }
      return c
    }

    // ---- Weergave ----
    const sView = sec('Weergave')
    seg(sView, 'theme', 'Thema', [['dark', 'Donker'], ['light', 'Licht']], st.theme,
        (v) => this._setDocTheme(v))
    // raster: nette dropdown i.p.v. cyclet
    {
      const c = row(sView, 'Raster')
      const sel = document.createElement('select'); sel.className = 'set-select'
      for (const p of BG_PATTERNS) {
        const o = document.createElement('option')
        o.value = p.id; o.textContent = p.label
        if ((st.grid || 'blank') === p.id) o.selected = true
        sel.appendChild(o)
      }
      sel.addEventListener('change', () => { this._setDocGrid(sel.value); this._settingsSync() })
      c.appendChild(sel)
    }
    seg(sView, 'gridSpacing', 'Rasterafstand',
        [[null, 'Auto'], [20, '20 px'], [40, '40 px'], [80, '80 px']],
        st.gridSpacing ?? null, (v) => this._setDocGridSpacing(v))

    // ---- Tekenen ----
    const sPen = sec('Tekenen')
    // kleur-swatches (theme-aware stroke-kleur)
    {
      const c = row(sPen, 'Kleur')
      c.classList.add('set-sw-row')
      const theme = themeOf(st.theme)
      for (const id of COLOR_IDS) {
        const b = document.createElement('button')
        b.className = 'set-sw' + (id === (st.penColor || 'blue') ? ' on' : '')
        b.dataset.cid = id
        b.title = id
        b.style.background = theme.colors[id].stroke
        b.addEventListener('click', () => { this._setDocPen('penColor', id); this._settingsSync() })
        c.appendChild(b)
      }
    }
    seg(sPen, 'penSize', 'Lijndikte', [['s', 'S'], ['m', 'M'], ['l', 'L'], ['xl', 'XL']],
        st.penSize || 'm', (v) => this._setDocPen('penSize', v))
    seg(sPen, 'penDash', 'Lijnstijl', [['draw', 'Potlood'], ['solid', 'Doorgetrokken'],
               ['dashed', 'Stippels'], ['dotted', 'Gestippeld']],
        st.penDash || 'draw', (v) => this._setDocPen('penDash', v))

    wrap.appendChild(dlg)
    wrap.addEventListener('pointerdown', (e) => { if (e.target === wrap) this._closeSettings() })
    this._settingsEsc = (e) => {
      if (e.key === 'Escape') { e.stopImmediatePropagation(); e.preventDefault(); this._closeSettings() }
    }
    window.addEventListener('keydown', this._settingsEsc, true)
    x.addEventListener('click', () => this._closeSettings())
    document.body.appendChild(wrap)
    this._settingsDlg = wrap
    this._lbWake?.()
  }

  // Ververs selection-state van alle controls na een wijziging.
  // Elke seg-rij heeft een data-key op de container; knoppen draggable
  // hun data-v met de actuele settings-waarde.
  _settingsSync() {
    const dlg = this._settingsDlg
    if (!dlg) return
    const st = this.doc.settings
    const want = {
      theme: st.theme,
      gridSpacing: String(st.gridSpacing ?? null),
      penSize: st.penSize || 'm',
      penDash: st.penDash || 'draw',
    }
    dlg.querySelectorAll('.set-seg-row').forEach((rowEl) => {
      const key = rowEl.dataset.key
      if (!key) return
      rowEl.querySelectorAll('.set-seg').forEach((b) => {
        b.classList.toggle('on', b.dataset.v === want[key])
      })
    })
    // kleur-swatches: stroke opnieuw afleiden uit het (eventueel net
    // gewisselde) thema
    const theme = themeOf(st.theme)
    dlg.querySelectorAll('.set-sw').forEach((b) => {
      b.style.background = theme.colors[b.dataset.cid].stroke
      b.classList.toggle('on', b.dataset.cid === (st.penColor || 'blue'))
    })
    const sel = dlg.querySelector('.set-select')
    if (sel) sel.value = st.grid || 'blank'
  }

  _closeSettings() {
    if (this._settingsDlg) { this._settingsDlg.remove(); this._settingsDlg = null }
    if (this._settingsEsc) { window.removeEventListener('keydown', this._settingsEsc, true); this._settingsEsc = null }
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
    this._reportState()
    // WP-Library: elk geopende document telt als "recent geopend";
    // de bibliotheek sluit als het document echt geladen is.
    try { this.libraryStore.recordOpen(this.doc.document_id) } catch {}
    if (this.library?.visible) this.library.hide()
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
      for (const e of await this.docStore.backend.list()) {
        let raw
        try { raw = await this.docStore.backend.load(e.document_id) }
        catch { return } // onleesbaar doc → refs onbekend → niet opschonen
        if (!raw) continue
        const doc = WhiteboardDocument.fromJSON(raw)
        for (const r of imageRefsInPages(doc.pages)) keep.add(r)
      }
      const res = await gcImageArchive(keep)
      if (res.removed) console.info(`Afbeeldingsarchief: ${res.removed} ongebruikte blob(s) opgeruimd`)
    } catch (e) { console.warn('Afbeeldingsarchief-GC overgeslagen:', e) }
  }

  async newDocument(name) {
    await this.docStore.flush().catch(() => {}) // huidige versie is al autosaved
    const doc = WhiteboardDocument.create(name || 'Nieuw document')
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

  // ---------- lessenbibliotheek-acties (WP-Library) ----------
  async _libraryOpenLesson(id) {
    if (!id) return
    if (id === this.doc?.document_id) return // staat al open
    await this.openDocumentById(id)
  }

  async _libraryNewLesson(target) {
    const name = await this.library._prompt('Naam van de nieuwe les', '', 'Bijv. 1.1 Getallen')
    if (!name) return
    await this.docStore.flush().catch(() => {})
    const doc = WhiteboardDocument.create(name)
    await this.docStore.replace(doc)
    await this.loadDocument(doc)
    // les direct in het gevraagde hoofdstuk plaatsen
    if (target?.chapter) {
      const ch = this.libraryStore.chapterById(target.chapter.bookId, target.chapter.chapterId)
      if (ch) this.libraryStore.moveLesson(doc.document_id, { chapter: ch })
    }
  }

  async _renameDocById(id, name) {
    if (!id || !name) return
    if (id === this.doc?.document_id) {
      this.doc.document_name = name
      this.docStore.scheduleSave()
      this._syncDocChrome()
      return
    }
    try { await this.docStore.backend.rename?.(id, name) } catch (e) { console.warn('Hernoemen mislukt:', e) }
  }

  // ---------- les-sjablonen (WP-tools) ----------
  async _saveCurrentAsTemplate() {
    await this._librarySaveLessonAsTemplate(this.doc?.document_id)
  }

  async _librarySaveLessonAsTemplate(id) {
    if (!id) return
    let docJson
    if (id === this.doc?.document_id) {
      docJson = this.doc.toJSON()
    } else {
      const raw = await this.docStore.backend.load(id)
      if (!raw) { this._toast('Document niet gevonden'); return }
      try { docJson = WhiteboardDocument.fromJSON(raw).toJSON() }
      catch (e) { this._toast(`Document kon niet gelezen worden: ${e.message}`); return }
    }
    const name = await this.library._prompt(
      'Naam van het sjabloon', docJson.document_name, 'Bijv. Lesopbouw kwadraat')
    if (!name) return
    this.templateStore.add({ name, doc: docJson, source_name: docJson.document_name })
    this._toast(`Sjabloon “${name}” opgeslagen`)
  }

  async _libraryNewFromTemplate(tplId, target) {
    const tpl = this.templateStore.get(tplId)
    if (!tpl) { this._toast('Sjabloon niet gevonden'); return }
    let doc
    try { doc = documentFromTemplate(tpl) }
    catch (e) { this._toast(`Sjabloon kon niet laden: ${e.message}`); return }
    await this.docStore.flush().catch(() => {})
    await this.docStore.replace(doc)
    await this.loadDocument(doc)
    if (target?.chapter) {
      const ch = this.libraryStore.chapterById(target.chapter.bookId, target.chapter.chapterId)
      if (ch) this.libraryStore.moveLesson(doc.document_id, { chapter: ch })
    }
    this._toast(`Les aangemaakt vanaf “${tpl.name}”`)
  }

  async _libraryDeleteLesson(id) {
    if (!id) return
    const wasCurrent = id === this.doc?.document_id
    const res = await this.docStore.removeDocument(id)
    if (wasCurrent && res) await this.loadDocument(res)
    this.library?.render?.()
  }

  // Sla een blob op. In de pywebview-host levert WebView2
  // anchor-downloads niet betrouwbaar af; die host heeft /__wb_save
  // die de bytes naar de Downloads-map schrijft en het pad teruggeeft.
  // Zonder endpoint (browser/dev-server) → gewone download.
  // Retour: 'host' | 'browser'
  async _saveBlob(blob, filename) {
    try {
      const b64 = await new Promise((res, rej) => {
        const fr = new FileReader()
        fr.onload = () => res(String(fr.result).split(',')[1] || '')
        fr.onerror = rej
        fr.readAsDataURL(blob)
      })
      const r = await fetch('/__wb_save', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: filename, data: b64 }),
      })
      if (r.ok) {
        const j = await r.json().catch(() => ({}))
        if (j.ok) {
          this._toast(`Opgeslagen: ${j.path}`)
          return 'host'
        }
      }
    } catch { /* geen host-endpoint → browser-pad */ }
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = filename
    document.body.appendChild(a); a.click(); a.remove()
    setTimeout(() => URL.revokeObjectURL(a.href), 10000)
    return 'browser'
  }

  // F11 of de ⛶-knop: in de pywebview-host togglet de host het
  // OS-venster (endpoint /__wb_fullscreen); in een gewone browser
  // valt dit terug op de Fullscreen API van het document.
  async _toggleFullscreen() {
    try {
      const r = await fetch('/__wb_fullscreen', { method: 'POST' })
      if (r.ok) return
    } catch { /* geen host → browser-pad */ }
    try {
      if (document.fullscreenElement) await document.exitFullscreen()
      else await document.documentElement.requestFullscreen()
    } catch { /* fullscreen niet toegestaan → negeer */ }
  }

  // ---------- GeoGebra (WP-GEOGEBRA-02) ----------
  // status-toast voor geo-flows (contextmenu, sync, picker)
  _geoStatus(msg) { this._toast(msg) }
  // na geo-wijzigingen: document opslaan + canvas hertekenen
  _geoChanged({ save = true } = {}) {
    if (save !== false) this.docStore?.scheduleSave?.()
    this.qd?.editor?.requestRender?.()
  }
  // notify vanuit GeoGebra Studio (via host-queue → drainQueue)
  async geoPendingInsert(item) { return geoPendingInsertMod(this, item) }

  // .mwbd-export (3C.6.5): standalone ZIP-archief met document.json +
  // manifest + alle benodigde archiefafbeeldingen. Strikt: bij één
  // ontbrekende/corrupte blob wordt er géén download gestart.
  async exportDocument() {
    if (!this.docStore.serialize()) return // bump modified_at + null-check
    try {
      // WP-GEOGEBRA-03: gebruikte .ggb's mee in het archief. Ontbreekt
      // een file op de host of is de host onbereikbaar, dan DEGELIJK
      // exporteren met expliciete waarschuwing — nooit stil weglaten.
      let geoFiles = [], geoWarn = null
      try {
        const gp = await geoExportPayload(this.doc)
        geoFiles = gp.files
        if (gp.missing?.length) {
          geoWarn = `${gp.missing.length} GeoGebra-bestand(en) ontbraken op de host — objecten worden na import als missing gemarkeerd`
        }
      } catch {
        geoWarn = 'GeoGebra-bestanden konden niet worden opgehaald — constructies reizen niet mee in dit archief'
      }
      const blob = await buildMwbdArchive(this.doc, { geogebra: geoFiles })
      const fname = (this.doc.document_name.replace(/[^\w\- ]+/g, '').trim().replace(/\s+/g, '-').toLowerCase() || 'document') + '.mwbd'
      const how = await this._saveBlob(blob, fname)
      if (how === 'browser') this._toast(`Document geëxporteerd: ${fname}`)
      if (geoWarn) this._toast(geoWarn)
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
        // WP-GEOGEBRA-03: .ggb's additief terugzetten in de lokale
        // GeoGebra-opslag (bestaande files worden niet overschreven);
        // mislukkingen per-file als toast, document opent altijd.
        if (Array.isArray(result.geogebra) && result.geogebra.length) {
          const gi = await geoImportFiles(result.geogebra)
          if (gi.restored) this._toast(`${gi.restored} GeoGebra-bestand(en) hersteld`)
          for (const f of gi.failed || []) {
            this._toast(`GeoGebra-bestand kon niet hersteld worden: ${f.fileId}`)
          }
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
      !!document.querySelector('#math-pop, #insert-pop, #math-set, #doc-menu, #wb-spot, .modal-backdrop')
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

  _syncFullscreenBtn() {
    const b = $('#lb-full')
    if (b) b.innerHTML = document.fullscreenElement ? '&#x274C;' : '&#x26F6;'
  }

  // ---------- aandacht/spotlight ----------
  // X of het menu-item dimt het hele scherm en laat alleen een
  // lichtvlek rond de cursor zien — klassiek "let op hier"-signaal
  // voor de klas. Esc, X of een klik sluit het weer.
  _toggleSpotlight() {
    const old = $('#wb-spot')
    if (old) { old.remove(); return }
    const ov = document.createElement('div')
    ov.id = 'wb-spot'
    ov.className = 'wb-spot'
    document.body.appendChild(ov)
    const move = (e) => {
      ov.style.setProperty('--mx', (e.clientX ?? innerWidth / 2) + 'px')
      ov.style.setProperty('--my', (e.clientY ?? innerHeight / 2) + 'px')
    }
    move({})
    ov.addEventListener('pointermove', move)
    ov.addEventListener('pointerdown', () => this._toggleSpotlight())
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
    // F11 → fullscreen (pywebview-host of browser-API)
    if (e.key === 'F11') {
      e.preventDefault(); e.stopPropagation()
      this._toggleFullscreen()
      return
    }
    if (isEditable(e.target)) return
    const meta = e.ctrlKey || e.metaKey
    if (meta && e.altKey) return // browser/OS-reserved combinaties
    const handled = (fn) => { e.preventDefault(); e.stopPropagation(); fn() }
    // Escape-hiërarchie laag 1 (U3-E): open transient UI closen —
    // deeplaceren/sluiten gebeurt hier (capture), de overlay yieldt
    // dan via hasTransientUI. Modalen haben hun eigen Escape-handlers.
    if (e.key === 'Escape') {
      if (document.querySelector('.modal-backdrop')) return
      // stopImmediatePropagation: de overlay-_key hangt óók aan
      // window-capture; zonder immediate zou die de Escape zien nádat
      // de popover al dicht is en alsnog de selectie wissen.
      const esc = (fn) => { e.preventDefault(); e.stopImmediatePropagation(); fn() }
      // WP-24B-FIX: een open animatie-presentatie is de bovenste
      // transient-laag — Escape sluit 'm vóór instruments/popovers.
      if (this._animPresent) return esc(() => this.closeAnimationPresentation())
      if (document.querySelector('#wb-spot')) return esc(() => this._toggleSpotlight())
      if (document.querySelector('#math-set')) return esc(() => this._closeMathSettings())
      if (document.querySelector('#fn-ctx')) return esc(() => this._closeFuncMenu())
      if (document.querySelector('#math-pop')) return esc(() => this._closeMathPopover())
      if (document.querySelector('#bg-pop')) return esc(() => this._closeBgPopover())
      if (this._blockArm) return esc(() => this._cancelBlock())
      // G0-E2: Escape annuleert eerst een instrument-handeling, dan
      // verbergt het het instrument (laag 2 van de Escape-hiërarchie)
      if (this.instruments?.active) {
        this.instruments.escape()
        this._updateModeChip()
        return esc(() => {})
      }
      return
    }
    // G0-E2: Delete/Backspace verwijdert het actieve meetinstrument
    // (de ✕-greep bestaat ook, maar Delete is de natuurlijke reflex)
    if ((e.key === 'Delete' || e.key === 'Backspace') && this.instruments?.active) {
      return handled(() => { this.instruments.deactivate(); this._updateModeChip() })
    }
    // Media-/KDE-Connect-toetsen: "volgende/vorige nummer" op de
    // telefoon of klikker stuurt MediaTrack*-events — map die op
    // paginanavigatie; play/pause bedient de lesklok.
    if (e.key === 'MediaTrackNext') return handled(() => this.stepPage(+1))
    if (e.key === 'MediaTrackPrevious') return handled(() => this.stepPage(-1))
    if (e.key === 'MediaPlayPause' || e.key === 'MediaPause' || e.key === 'MediaPlay') {
      if (this.lessonTimer?.visible) return handled(() => this.lessonTimer.toggleRun())
    }
    // Cijferstoetsen 1-9 (klikkers): direct naar paginanummer.
    // '1' was voorheen QD's select-sneltoets — 'v' blijft die .
    if (/^[1-9]$/.test(e.key) && !meta && !e.altKey) {
      const n = Number(e.key)
      if (n <= this.doc.pages.length) return handled(() => this.jumpPage(n - 1))
    }
    // X → aandacht/spotlight: scherm dimmen met een lichtvlek-volger
    if ((e.key === 'x' || e.key === 'X') && !meta && !e.altKey) {
      return handled(() => this._toggleSpotlight())
    }
    if (e.key === 'PageDown') return handled(() => this.stepPage(+1))
    if (e.key === 'PageUp') return handled(() => this.stepPage(-1))
    // Klikkers/afstandsbediening: ←/→ = vorige/volgende pagina. Alleen
    // als er géén objectselectie is — met een selectie is een pijltje
    // de QD-nudge (object vers CLOCKZWAAR). PageUp/Down blijft de
    // selector-onafhankelijke variant.
    if ((e.key === 'ArrowLeft' || e.key === 'ArrowRight') &&
        !e.altKey && !e.ctrlKey && !e.metaKey && !e.shiftKey) {
      const qdSel = this.qd?.editor?.selection
      const hasQd = !!(qdSel && (qdSel.size > 0))
      const hasMath = !!(this.mathOverlay?.selection?.size > 0)
      if (!hasQd && !hasMath) {
        return handled(() => this.stepPage(e.key === 'ArrowRight' ? +1 : -1))
      }
    }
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
      // beeldasset-archivering: inline dataURL's in asset-records worden
      // async naar het IDB-archief geoffload (src → 'wb-asset:<hash>')
      // zodat het document-JSON klein blijft. Gedebounced + idempotent.
      clearTimeout(this._assetTimers.get(page.page_id))
      this._assetTimers.set(page.page_id, setTimeout(() => {
        this._assetTimers.delete(page.page_id)
        offloadStoreAssets(page.store)
          .then((n) => {
            if (!n) return
            this.qd?.editor?.requestRender?.()
            this.docStore.scheduleSave()
          })
          .catch(() => {})
      }, 400))
    })
    // vang-alles voor QD-mutaties die de selectie stilletjes wijzigen
    // (bv. lege-tekst verwijdering); notify() is change-gedetecteerd
    this.selCoord?.notify()
    // eenmalige sweep: reeds geladen inline-dataURL-assets (oudere
    // documents) alsnog naar het archief tillen; een geslaagde sweep
    // verandert de src's → opslaan zodat de IDB-doc de refs krijgt
    offloadStoreAssets(page.store)
      .then((n) => { if (n) this.docStore.scheduleSave() })
      .catch(() => {})
    // unified action history (U3-B): math-wijzigingen emitten geen
    // store-diff → scene-refresh loopt via deze hook
    page._onHistApplied = () => this._pageHistoryApplied(page)
  }

  activatePage(page) {
    if (this.active === page) { this.sidebar.setActive(page.page_id); this._updatePagePos(); return }
    this.mathOverlay.setMode('none') // math-interactie stopt bij paginawissel
    // WP-24B-FIX: de presentie-overlay hangt aan boardEl (gedeeld over
    // alle dia's) — zonder expliciete sluiting bleef hij op iedere
    // volgende dia staan. Presentatie is pagina-gebonden.
    this.closeAnimationPresentation?.()
    // bewaar de live camera van de vertrekkende editor
    if (this.qd && this.active) {
      this.active.camera = { ...this.qd.editor.camera }
      this.qd.destroy()
      this.qd = null
    }
    this._wire(page)
    this.active = page
    // Alleen de actieve pagina bezit live playback-sessies; zo blijft een
    // documentwissel vrij van achtergebleven rAF- of runtime-resources.
    pruneAnimationSessions(mathObjects(page))
    const theme = page.effectiveTheme(this.doc.settings.theme)
    this.qd = createQuickdraw({
      container: this.boardEl,
      store: page.store,
      theme,
      grid: 'none', // raster komt van onze backgrounds-laag
      gridControl: false, // Quickdraw-gridmenu verbergen; wij hebben eigen selector
      camera: { ...page.camera },
      watermark: false,
      geoExtras: [
        {
          label: 'Conceptmap',
          title: 'Conceptmap: begrippenblokken met onderlinge verbindingen',
          onSelect: () => {
            // conceptmap: klik = nieuwe kaart centreren + direct typen;
            // in cmap-modus = modus togglen (zelfde aanvoeling als Math)
            if (this.mathOverlay.mode === 'cmap') this.mathOverlay.setMode('none')
            else insertConceptMapAtViewCenter(this.mathOverlay)
          },
        },
      ],
    })
    // document-pen defaults (⋮-menu): directe styles-toewijzing —
    // setStyle() zou een eventuele selectie ook meetypen.
    this._applyPenDefaults()
    // magnetisch snakes/en verplaatsen (3C.9S2-B); destroy() van de
    // editor ruimt de snap-state al op bij paginawissel
    this.qd.editor.snap = this.snapBridge
    // selection-observatie (3C.9U1-B): QD select-mutaties emitten
    // 'selection'; de listener sterft mee met de editor-instantie
    this.qd.editor.on('selection', () => { this.selCoord.notify(); this.imageTools.sync() })
    this.qd.editor.on('camera', () => this.imageTools.sync())
    // Wiskundige objecten phản như gewone canvas-objecten: de QD
    // 'select'-tool (ruststand) activeert de unified select-modus van
    // de math-overlay — klik/versleep/marquee werken dan direct, zonder
    // het "Objecten selecteren"-vinkje. Omgekeerd: verlaat de
    // gebruiker de selecttool, dan verlaat de overlay mee (anders
    // blijft z'n canvas de pointer-events onderscheppen en "zit" de
    // pen vast). _prevQdTool=null voorkomt dat setMode de stale tool
    // terugzet.
    this.qd.editor.on('tool', () => this._syncMathSelectMode())
    // custom wiskunde-achtergrond: patch _drawGrid van deze editor-instantie
    installBackground(this.qd.editor, () => this._bgFor(page))
    // GeoGebra-koppeling (WP-GEOGEBRA-02): store-listener voor
    // duplicaat-detectie + dblclick→Studio + lazy missing/thumb-sync
    geoBindPage(this, page)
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
    // selection-coordinator convergeren naar de schone state van de
    // nieuwe pagina (beide native selecties zijn hier leeg)
    this.selCoord.notify()
    this._syncMathSelectMode()
    this._reportState()
  }

  // QD-'select'-tool ⇄ math-overlay 'select'-modus (de unified
  // selectielaag). De tool is de ruststand van elke nieuwe editor;
  // de modus betreedt alleen als de pagina wiskundige objecten heeft —
  // een kale pagina houdt het native QD-selectiepad ongemoeid.
  _syncMathSelectMode() {
    const mo = this.mathOverlay
    const ed = this.qd?.editor
    const page = this.active
    if (!mo || !ed || !page) return
    if (mo.mode === 'select' && ed.tool !== 'select') {
      mo._prevQdTool = null
      mo.setMode('none')
    } else if (mo.mode === 'none' && ed.tool === 'select' &&
               mathObjects(page).length > 0) {
      mo.setMode('select')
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
    this._reportState()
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

    // thema-keuze (wordt via editor.on('theme') per pagina bewaard);
    // elke id is een volwaardig paper-thema — zelfde setTheme-pad,
    // zelfde crossfade-animatie, eigen page.background.theme.
    const THEME_LABELS = {
      light: 'Licht', dark: 'Donker', cream: 'Warm crème',
      sage: 'Zacht groen', aqua: 'Aqua',
    }
    const trow = document.createElement('div')
    trow.className = 'bg-theme'
    for (const t of THEME_IDS) {
      const b = document.createElement('button')
      b.className = 'bg-opt bg-swatch' + ((page.background.theme || this.doc.settings.theme) === t ? ' on' : '')
      const sw = document.createElement('span')
      sw.className = 'bg-swatch-chip'
      sw.style.background = themeOf(t).background
      b.appendChild(sw)
      const tx = document.createElement('span')
      tx.textContent = THEME_LABELS[t] || t
      b.appendChild(tx)
      b.title = themeOf(t).background
      b.addEventListener('click', () => this.qd?.editor.setTheme(t))
      trow.appendChild(b)
    }
    pop.appendChild(trow)

    document.body.appendChild(pop)
    this._placePopover(pop, anchor)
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

  // numeriek instelveld (origin/schaal/stap/aslengte); 'change' = bij blur/Enter
  _mathNumRow(pop, label, get, set) {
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
    return inp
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

    // secties zijn inklapbaar (<details>) en ALLES is standaard
    // ingeklapt — de popover is zo in één oogopslag te overzien
    let secBody = pop
    const cap = (text, open = false) => {
      const det = document.createElement('details')
      det.className = 'math-sec'
      det.open = open
      const sum = document.createElement('summary')
      sum.className = 'ins-cat math-sec-head'
      sum.textContent = text
      const body = document.createElement('div')
      body.className = 'math-sec-body'
      det.append(sum, body)
      pop.appendChild(det)
      secBody = body
    }
    const item = (id, label, sub, opts) => {
      const def = OBJECT_TYPES[id]
      const b = document.createElement('button')
      b.className = 'bg-opt'
      const t = document.createElement('span'); t.className = 'bg-opt-label'
      t.textContent = label || def?.label || id
      const s = document.createElement('span'); s.className = 'bg-opt-sub'
      s.textContent = sub ?? (def && def.clicks > 0 ? `${def.clicks}× klikken` : 'invoeren')
      b.append(t, s)
      b.addEventListener('click', () => { this._closeMathPopover(); this._insertItem(id, opts) })
      secBody.appendChild(b)
    }

    // --- veel gebruikt: directe les-items, open by default ---
    cap('Veel gebruikt', true)
    item('formule', 'Formule invoegen', 'MathLive — typ bijv. x^2 of \frac{a}{b}')
    item('function', 'Functie / grafiek')
    item('expressie', 'Wiskundige tekst')
    item('coordinatenpunt')
    item('numberline')

    // --- objecten & meetkunde ---
    cap('Objecten')
    for (const id of ['point', 'segment', 'line', 'ray', 'vector', 'vectorOrigin', 'circle', 'triangle', 'polygon', 'angle'])
      item(id)

    // --- constructiegeometrie: geavanceerd, eigen categorie ---
    cap('Constructies')
    item('midpoint', 'Middelpunt', '2 punten aanklikken')
    item('perpBisector', 'Middelloodlijn', '2 punten aanklikken')
    item('parLine', 'Evenwijdige lijn', 'lijn of 2 punten + punt')
    item('perpLine', 'Loodrechte lijn', 'lijn of 2 punten + punt')
    item('lineThrough', 'Lijn door twee punten', '2 punten aanklikken')
    item('lineIntersection', 'Snijpunt', '2 lijnen of puntenparen')
    item('perpFoot', 'Loodrechte projectie', 'punt + lijn of 2 punten')
    item('angleBisector', 'Interne bissectrice', '3 punten: A, V, B')
    item('angleBisector', 'Externe bissectrice', '3 punten: A, V, B', { branch: 'external' })
    item('lineCircleIntersection', 'Snijpunt met cirkel', 'lijn of 2 punten + cirkel')
    item('circle3pts', 'Cirkel door drie punten', '3 punten aanklikken')
    item('centroid', 'Zwaartepunt', '3 punten aanklikken')
    item('incenter', 'Incentrum', '3 punten aanklikken')
    item('circumcenter', 'Omcentrum', '3 punten aanklikken')
    item('tangentAt', 'Raaklijn in cirkelpunt', '1 cirkel aanklikken')
    item('tangentFromPoint', 'Raaklijnen vanuit punt', 'punt + cirkel aanklikken')

    // --- meetinstrumenten (G0-E2): temporary overlay, geen objecten ---
    cap('Meetinstrumenten')
    const instItem = (kind, label, sub) => {
      const b = document.createElement('button')
      b.className = 'bg-opt'
      const t = document.createElement('span'); t.className = 'bg-opt-label'
      t.textContent = label
      const s = document.createElement('span'); s.className = 'bg-opt-sub'
      s.textContent = sub
      b.append(t, s)
      const on = this.instruments.kind === kind
      b.style.opacity = on ? 1 : 0.85
      if (on) b.style.borderColor = 'var(--accent)'
      b.addEventListener('click', () => {
        this._closeMathPopover()
        this._toggleInstrument(kind)
      })
      secBody.appendChild(b)
    }
    instItem('setsquare', 'Geodriehoek', 'verplaatsen · draaien · langs zijden tekenen')
    instItem('compass', 'Passer', 'plaatsen · straal · cirkelbogen tekenen')

    // --- assen: alles op één plek (visibility, positief, maatvoering) ---
    cap('Assen')
    this._mathToggleRow(secBody, 'Coördinatenstelsel tonen', 'enabled')
    this._mathToggleRow(secBody, 'X-as', 'showAxesX')
    this._mathToggleRow(secBody, 'Y-as', 'showAxesY')
    this._mathToggleRow(secBody, 'Alleen positieve assen', 'positiveOnly')
    const mcfg = mathConfig(page)
    this._mathNumRow(secBody, 'Stap X-as (0 = auto)', () => mcfg.axisStepX, (v) => this._setMath({ axisStepX: v > 0 ? v : 0 }))
    this._mathNumRow(secBody, 'Stap Y-as (0 = auto)', () => mcfg.axisStepY, (v) => this._setMath({ axisStepY: v > 0 ? v : 0 }))
    this._mathNumRow(secBody, 'Aslengte X (0 = hele weergave)', () => mcfg.axisExtentX, (v) => this._setMath({ axisExtentX: v > 0 ? v : 0 }))
    this._mathNumRow(secBody, 'Aslengte Y (0 = hele weergave)', () => mcfg.axisExtentY, (v) => this._setMath({ axisExtentY: v > 0 ? v : 0 }))
    const axNote = document.createElement('div')
    axNote.className = 'bg-pop-note'
    axNote.textContent = 'Geldt ook voor assen uit Achtergrond ("Assen met getallen" e.d.). 0 = automatisch.'
    secBody.appendChild(axNote)

    // --- weergave & instellingen: raster, snapping, object-interactie ---
    cap('Weergave & instellingen')
    this._mathToggleRow(secBody, 'Raster', 'showGrid')
    this._mathToggleRow(secBody, 'Snapping', 'snap')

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
    secBody.appendChild(selRow)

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
    secBody.appendChild(hist)

    const gear = document.createElement('button')
    gear.className = 'bg-opt'
    gear.innerHTML = '<span class="bg-opt-label">Instellingen…</span>'
    gear.addEventListener('click', () => this._openMathSettings(anchor))
    secBody.appendChild(gear)

    document.body.appendChild(pop)
    this._placePopover(pop, anchor)
    this._mathCloser = (e) => { if (!pop.contains(e.target) && !$('#math-set')) this._closeMathPopover() }
    setTimeout(() => document.addEventListener('pointerdown', this._mathCloser), 0)
  }

  // Plaatst een popover bij een anker zonder dat hij onder het
  // scherm valt: opent omhoog als er onder te weinig ruimte is
  // (lesbalk/toolbar onderaan) en begrenst de hoogte tot de
  // resterende viewport — overtollige inhoud scrollt in de popover.
  _placePopover(pop, anchor) {
    const r = anchor.getBoundingClientRect()
    const vw = window.innerWidth, vh = window.innerHeight
    const w = pop.offsetWidth
    const natural = Math.min(pop.scrollHeight || 280, Math.round(vh * 0.92))
    const below = vh - r.bottom - 14
    const above = r.top - 14
    const down = below >= Math.min(natural, 320) || below >= above
    const avail = Math.max(160, down ? below : above)
    pop.style.left = Math.min(Math.max(8, r.left), Math.max(8, vw - w - 8)) + 'px'
    pop.style.overflowY = 'auto'
    if (down) {
      const top = Math.min(r.bottom + 6, Math.max(8, vh - Math.min(natural, avail) - 8))
      pop.style.top = top + 'px'
      pop.style.bottom = 'auto'
      pop.style.maxHeight = Math.max(140, vh - top - 8) + 'px'
    } else {
      // onderkant vast aan de anker: bij openklappen groeit de
      // popover omhoog i.p.v. over de knop/lesbalk heen
      pop.style.bottom = (vh - r.top + 6) + 'px'
      pop.style.top = 'auto'
      pop.style.maxHeight = Math.max(140, avail) + 'px'
    }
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

    // coördinatenstelsel: origin/schaal/raster (assen-instellingen
    // staan in de hub-sectie 'Assen' — daar is alles op één plek)
    this._mathNumRow(pop, 'Oorsprong X (pagina-px)', () => cfg.origin.x, (v) => this._setMath({ origin: { x: v } }))
    this._mathNumRow(pop, 'Oorsprong Y (pagina-px)', () => cfg.origin.y, (v) => this._setMath({ origin: { y: v } }))
    this._mathNumRow(pop, 'Schaal X (px/eenh.)', () => cfg.scale.x, (v) => this._setMath({ scale: { x: Math.max(1, v) } }))
    this._mathNumRow(pop, 'Schaal Y (px/eenh.)', () => cfg.scale.y, (v) => this._setMath({ scale: { y: Math.max(1, v) } }))
    this._mathNumRow(pop, 'Rasterafstand (wiskundig)', () => cfg.gridStep, (v) => this._setMath({ gridStep: Math.max(0.001, v) }))
    this._mathNumRow(pop, 'Snaptolerantie (px)', () => cfg.snapTolerance, (v) => this._setMath({ snapTolerance: v }))
    const note = document.createElement('div')
    note.className = 'bg-pop-note'
    note.textContent = 'Y-as wijst omhoog; 1 wiskundige eenheid = schaal px op het canvas. Assen (stap, lengte, positief) stel je in via Wiskunde → Assen.'
    pop.appendChild(note)

    document.body.appendChild(pop)
    this._placePopover(pop, anchor)
    this._mathSetCloser = (e) => { if (!pop.contains(e.target)) this._closeMathSettings() }
    setTimeout(() => document.addEventListener('pointerdown', this._mathSetCloser), 0)
  }

  _closeMathPopover() {
    const p = $('#math-pop')
    if (p) p.remove()
    if (this._mathCloser) document.removeEventListener('pointerdown', this._mathCloser)
    this._mathCloser = null
    this._animationRAF = 0
    this._animationLast = 0
  }

  _closeMathSettings() {
    const p = $('#math-set')
    if (p) p.remove()
    if (this._mathSetCloser) document.removeEventListener('pointerdown', this._mathSetCloser)
    this._mathSetCloser = null
  }

  // ---------- math-objecten: scene-wijziging ----------
  // Wordt ook door de unified action history aangeroepen
  // (page._onHistApplied) voor domeinen die geen store-diff emitten.
  _pageHistoryApplied(page) {
    if (!page) return
    page._contentV++
    this.qd?.editor.requestRender()
    this.sidebar.refreshThumb(page)
    this.docStore.scheduleSave()
    // nieuwe formules zonder rendercache → async her-renderen
    this._ensureFormulaCaches([page], { missingOnly: true })
  }

  _mathSceneChanged() {
    // Alleen daadwerkelijk verwijderde objecten verliezen hun runtime-session;
    // een gewone edit/undo mag lopende playback niet stopzetten.
    if (this.active) pruneAnimationSessions(mathObjects(this.active))
    // object-aantal gegroeid (nieuw object via dialoog/undo) terwijl de
    // QD-selecttool aanstaat → select-modus betreden zodat het object
    // direct versleepbaar is. Krimpen of gelijke telling blijft met rust:
    // een handmatige setMode('none') wordt nooit overruld.
    const n = this.active ? mathObjects(this.active).length : 0
    const grew = n > (this._lastMathCount ?? n)
    this._lastMathCount = n
    if (grew) this._syncMathSelectMode()
    this._pageHistoryApplied(this.active)
  }

  // Eén redraw-lus voor alle actieve objecten op de actieve pagina. De
  // runtime heeft geen DOM of netwerk; alleen Quickdraw wordt per frame gevraagd.
  _ensureAnimationFrame() {
    if (this._animationRAF || !this.active || !hasPlayingAnimationObjects(mathObjects(this.active))) return
    const frame = (now) => {
      const elapsed = this._animationLast ? Math.min(100, now - this._animationLast) : 0
      this._animationLast = now
      if (!this.active) { this._animationRAF = 0; this._animationLast = 0; return }
      const objects = mathObjects(this.active); tickAnimationObjects(objects, elapsed)
      this.qd?.editor.requestRender?.()
      if (hasPlayingAnimationObjects(objects)) this._animationRAF = requestAnimationFrame(frame)
      else { this._animationRAF = 0; this._animationLast = 0 }
    }
    this._animationRAF = requestAnimationFrame(frame)
  }
  playAnimation (id) { const o = mathObjects(this.active || {}).find((x) => x.id === id && x.type === 'animation'); if (o) { playAnimationObject(o); this._ensureAnimationFrame() } }
  pauseAnimation (id) { const o = mathObjects(this.active || {}).find((x) => x.id === id && x.type === 'animation'); if (o) pauseAnimationObject(o) }
  stopAnimation (id) { const o = mathObjects(this.active || {}).find((x) => x.id === id && x.type === 'animation'); if (o) { stopAnimationObject(o); this.qd?.editor.requestRender?.() } }
  seekAnimation (id, time) { const o = mathObjects(this.active || {}).find((x) => x.id === id && x.type === 'animation'); if (o) { seekAnimationObject(o, time); this.qd?.editor.requestRender?.() } }

  // WP-24B — volledige MarwanAI-presentatie in Whiteboard: de
  // declaratieve spec wordt in animation-embed.html geladen, die de
  // echte preview-runtime (PreviewDocumentStore + AnimationInteractions)
  // draait — identieke visuals, panelen en teacher-led bediening.
  // De spec blijft in o.props.spec (document-persistent); alleen de
  // playhead-positie wordt bij pauze/stop teruggeschreven.
  presentAnimation (id, specOverride = null) {
    // WP-24E: specOverride → preview van een bibliotheekitem zonder
    // object (o=null; position-sync slaat dan over).
    const o = specOverride ? null
      : mathObjects(this.active || {}).find((x) => x.id === id && x.type === 'animation')
    if (!o && !specOverride) return null
    this.closeAnimationPresentation?.()
    if (o && animationPlaying(o)) pauseAnimationObject(o)
    const spec = specOverride || o.props?.spec || o.props?.animation || null
    if (!spec) return null
    const overlay = document.createElement('div')
    overlay.className = 'wb-anim-present'
    overlay.style.cssText = 'position:absolute;inset:0;z-index:60;background:rgba(4,8,16,.82);display:flex;align-items:center;justify-content:center'
    const box = document.createElement('div')
    box.style.cssText = 'position:relative;width:min(1020px,94%);max-height:94%;display:flex;flex-direction:column'
    const close = document.createElement('button')
    close.type = 'button'
    close.textContent = '✕'
    close.style.cssText = 'position:absolute;top:-14px;right:0;z-index:2;width:34px;height:34px;border-radius:50%;border:1px solid #33507f;background:#1a2740;color:#e5eef8;font-size:15px;cursor:pointer'
    const frame = document.createElement('iframe')
    frame.src = '/app/animation-embed.html'
    frame.style.cssText = 'width:100%;height:min(86vh,860px);border:0;border-radius:14px;background:#0b1220;box-shadow:0 12px 40px rgba(0,0,0,.5)'
    frame.title = 'Animatie-presentatie'
    box.append(close, frame)
    overlay.appendChild(box)
    this.boardEl.appendChild(overlay)
    const onMsg = (ev) => {
      const d = ev?.data
      if (!d || d.type !== 'mwai-anim-state') return
      if (o && Number.isFinite(d.position_ms)) o.props.position_ms = Math.max(0, Math.round(d.position_ms))
      if (d.playing === false) this.qd?.editor.requestRender?.()
    }
    const onKey = (e) => { if (e.key === 'Escape') this.closeAnimationPresentation() }
    const cleanup = () => {
      window.removeEventListener('message', onMsg)
      window.removeEventListener('keydown', onKey, true)
      overlay.remove()
      this.qd?.editor.requestRender?.()
    }
    window.addEventListener('message', onMsg)
    window.addEventListener('keydown', onKey, true)
    close.addEventListener('click', () => this.closeAnimationPresentation())
    overlay.addEventListener('pointerdown', (e) => { if (e.target === overlay) this.closeAnimationPresentation() })
    frame.addEventListener('load', () => {
      frame.contentWindow?.postMessage({ type: 'mwai-anim', op: 'init', spec, position_ms: o?.props?.position_ms || 0 }, '*')
    })
    this._animPresent = { overlay, cleanup, objectId: o?.id || null }
    return { objectId: o?.id || null, spec }
  }
  closeAnimationPresentation () {
    const p = this._animPresent
    if (!p) return
    this._animPresent = null
    p.cleanup()
  }

  // ---------- ANIMATION_24D: standalone animatiebibliotheek ----
  // De bibliotheek is een JSON-store in MarwanaOS (AI_LAB_DIR);
  // de whiteboard-host proxyt die read-only via /__wb_animlib.
  // Invoegen = snapshot: de volledige spec wordt in props.spec van
  // het object gekopieerd — geen live link naar de bron.
  // WP-24E — Animatiebibliotheekbeheer: overzicht, zoeken,
  // onderwerp-filter, volledige preview, invoegen, hernoemen en
  // verwijderen (met bevestiging). Snapshots in documenten zijn
  // onaangeroerd door elke beheeractie.
  _animLibItems = []

  async _openAnimLibrary (anchor) {
    this._closeAnimLibrary?.()
    const pop = document.createElement('div')
    pop.id = 'animlib-pop'
    pop.style.cssText = 'position:fixed;z-index:80;min-width:320px;max-width:440px;max-height:70vh;overflow:auto;background:#111b2e;border:1px solid #22304d;border-radius:12px;padding:10px;box-shadow:0 12px 40px rgba(0,0,0,.5);color:#e5eef8;font:13px/1.4 "Segoe UI",system-ui,sans-serif;display:flex;flex-direction:column'
    const r = anchor?.getBoundingClientRect?.()
    if (r) { pop.style.top = `${r.bottom + 6}px`; pop.style.left = `${Math.max(8, r.left)}px` }
    document.body.appendChild(pop)
    this._animlibPop = pop
    const close = () => { pop.remove(); if (this._animlibPop === pop) this._animlibPop = null }
    this._closeAnimLibrary = close
    pop.addEventListener('pointerdown', (e) => { if (e.target === pop) close() })
    const onKey = (e) => { if (e.key === 'Escape') close() }
    window.addEventListener('keydown', onKey, true)
    const origClose = close
    this._closeAnimLibrary = () => { window.removeEventListener('keydown', onKey, true); origClose() }

    const head = document.createElement('div')
    head.style.cssText = 'font-weight:600;padding:4px 6px 4px'
    head.textContent = t('whiteboard.animlib.title')
    const bar = document.createElement('div')
    bar.style.cssText = 'display:flex;gap:6px;padding:2px 6px 8px'
    const search = document.createElement('input')
    search.type = 'search'
    search.placeholder = t('whiteboard.animlib.search')
    search.style.cssText = 'flex:1;min-width:0;background:#0d1526;border:1px solid #22304d;border-radius:7px;color:#e5eef8;padding:4px 8px;font-size:12px;outline:none'
    const topicSel = document.createElement('select')
    topicSel.style.cssText = 'background:#0d1526;border:1px solid #22304d;border-radius:7px;color:#e5eef8;padding:4px;font-size:12px;max-width:150px'
    bar.append(search, topicSel)
    const list = document.createElement('div')
    list.style.cssText = 'display:flex;flex-direction:column;gap:5px;overflow-y:auto'
    const empty = document.createElement('div')
    empty.style.cssText = 'color:#8fa3c4;padding:10px 6px;text-align:center;display:none'
    empty.textContent = t('whiteboard.animlib.empty')
    pop.append(head, bar, list, empty)

    const render = () => {
      list.innerHTML = ''
      const q = (search.value || '').toLowerCase()
      const tp = topicSel.value || ''
      const items = this._animLibItems.filter((it) =>
        (!q || String(it.name || '').toLowerCase().includes(q))
        && (!tp || it.topic === tp))
      empty.style.display = items.length ? 'none' : 'block'
      for (const it of items) {
        const row = document.createElement('div')
        row.className = 'animlib-row'
        row.style.cssText = 'background:#1a2740;border:1px solid #22304d;border-radius:9px;padding:7px 9px'
        const nm = document.createElement('div')
        nm.style.cssText = 'font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis'
        nm.textContent = it.name || t('whiteboard.animlib.untitled')
        const tp2 = document.createElement('div')
        tp2.style.cssText = 'color:#8fa3c4;font-size:11px;margin:1px 0 6px'
        tp2.textContent = it.topic
          ? t('whiteboard.animlib.topic', { topic: it.topic })
          : t('whiteboard.animlib.no_topic')
        const btns = document.createElement('div')
        btns.className = 'animlib-btns'
        btns.style.cssText = 'display:flex;gap:5px;flex-wrap:wrap'
        const mkBtn = (label, fn, danger) => {
          const b = document.createElement('button')
          b.type = 'button'
          b.textContent = label
          b.style.cssText = `background:${danger ? '#3a1d22' : '#22304d'};border:1px solid ${danger ? '#6b3a42' : '#33507f'};color:#e5eef8;border-radius:6px;padding:3px 8px;font-size:11px;cursor:pointer`
          b.addEventListener('click', fn)
          return b
        }
        btns.append(
          mkBtn(t('whiteboard.animlib.preview'), () => this._animLibPreview(it)),
          mkBtn(t('whiteboard.animlib.insert'), async () => {
            await this._insertLibraryAnimation(it.id)
            close()
          }),
          mkBtn(t('whiteboard.animlib.rename'), () => this._animLibRenameRow(row, it, render)),
          mkBtn(t('whiteboard.animlib.delete'), () => this._animLibDeleteRow(row, it, render), true))
        row.append(nm, tp2, btns)
        list.appendChild(row)
      }
    }
    const reload = async () => {
      try {
        const resp = await fetch('/__wb_animlib')
        const data = await resp.json()
        this._animLibItems = data?.items || []
        const topics = [...new Set(this._animLibItems.map((x) => x.topic).filter(Boolean))]
        const cur = topicSel.value
        topicSel.innerHTML = `<option value="">${t('whiteboard.animlib.all_topics')}</option>`
        for (const t of topics) {
          const op = document.createElement('option')
          op.value = t; op.textContent = t
          topicSel.appendChild(op)
        }
        topicSel.value = topics.includes(cur) ? cur : ''
        render()
      } catch (e) {
        empty.style.display = 'block'
        empty.textContent = t('whiteboard.animlib.unreachable')
      }
    }
    search.addEventListener('input', render)
    topicSel.addEventListener('change', render)
    await reload()
    if (!this._animLibItems.length) {
      empty.style.display = 'block'
      empty.textContent = t('whiteboard.animlib.empty_hint')
    }
  }

  async _animLibAction (body) {
    try {
      const resp = await fetch('/__wb_animlib', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body) })
      return (await resp.json())?.ok === true
    } catch (_) { return false }
  }

  async _animLibPreview (it) {
    const close = this._closeAnimLibrary
    close?.()
    try {
      const resp = await fetch(`/__wb_animlib?id=${encodeURIComponent(it.id)}`)
      const data = await resp.json()
      const spec = data?.entry?.spec || data?.item?.spec
      if (spec) { this.presentAnimation(null, spec); return }
      this._toast(t('whiteboard.animlib.not_found'))
    } catch (e) {
      this._toast(t('whiteboard.animlib.unreachable'))
    }
  }

  // WP-24E: hernoemen/verwijderen inline — geen window.prompt/confirm
  // (WebView2 ondersteunt die dialogs niet betrouwbaar).
  _animLibRenameRow (row, it, render) {
    if (row.querySelector('input[data-rename]')) return
    const input = document.createElement('input')
    input.type = 'text'
    input.dataset.rename = '1'
    input.value = it.name || ''
    input.style.cssText = 'flex:1;min-width:0;background:#0d1526;border:1px solid #33507f;border-radius:6px;color:#e5eef8;padding:4px 8px;font-size:12px;outline:none'
    input.placeholder = t('whiteboard.animlib.rename_title')
    const save = document.createElement('button')
    save.type = 'button'; save.textContent = t('whiteboard.animlib.ok')
    save.style.cssText = 'background:#22304d;border:1px solid #33507f;color:#e5eef8;border-radius:6px;padding:3px 8px;font-size:11px;cursor:pointer'
    const cancel = document.createElement('button')
    cancel.type = 'button'; cancel.textContent = t('whiteboard.animlib.cancel')
    cancel.style.cssText = save.style.cssText
    const done = async (commit) => {
      const name = input.value.trim()
      if (commit && name && name !== it.name) {
        if (await this._animLibAction({ action: 'rename', id: it.id, name })) {
          it.name = name
          render()
          return
        }
        this._toast(t('whiteboard.animlib.rename_failed'))
      }
      render()
    }
    save.addEventListener('click', () => done(true))
    cancel.addEventListener('click', () => done(false))
    input.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') done(true)
      if (e.key === 'Escape') done(false)
    })
    const nm = row.querySelector('div')
    nm.style.display = 'none'
    const btns = row.querySelector('.animlib-btns')
    if (btns) btns.style.display = 'none'
    const wrap = document.createElement('div')
    wrap.style.cssText = 'display:flex;gap:5px;margin-top:6px'
    wrap.append(input, save, cancel)
    row.appendChild(wrap)
    input.focus(); input.select()
  }

  _animLibDeleteRow (row, it, render) {
    if (row.querySelector('[data-confirm]')) return
    const wrap = document.createElement('div')
    wrap.dataset.confirm = '1'
    wrap.style.cssText = 'margin-top:6px;font-size:11px;color:#e0b0b0'
    wrap.textContent = t('whiteboard.animlib.delete_confirm',
      { name: it.name || t('whiteboard.animlib.untitled') })
    const yes = document.createElement('button')
    yes.type = 'button'; yes.textContent = t('whiteboard.animlib.delete_yes')
    yes.style.cssText = 'background:#3a1d22;border:1px solid #6b3a42;color:#e5eef8;border-radius:6px;padding:3px 8px;font-size:11px;cursor:pointer;margin-right:5px'
    const no = document.createElement('button')
    no.type = 'button'; no.textContent = t('whiteboard.animlib.cancel')
    no.style.cssText = 'background:#22304d;border:1px solid #33507f;color:#e5eef8;border-radius:6px;padding:3px 8px;font-size:11px;cursor:pointer'
    yes.addEventListener('click', async () => {
      if (await this._animLibAction({ action: 'delete', id: it.id })) {
        this._animLibItems = this._animLibItems.filter((x) => x.id !== it.id)
        render()
      } else this._toast(t('whiteboard.animlib.delete_failed'))
    })
    no.addEventListener('click', () => render())
    wrap.append(yes, no)
    row.appendChild(wrap)
  }

  async _insertLibraryAnimation (entryId) {
    try {
      const resp = await fetch(`/__wb_animlib?id=${encodeURIComponent(entryId)}`)
      const data = await resp.json()
      const spec = data?.entry?.spec
      if (!spec) return 0
      // Plaats linksboven op de actieve pagina — zelfde
      // paginacoördinaten als de les-placeholder (48,120,560x340).
      const page = this.active
      if (!page) return 0
      const items = [{ kind: 'animation', x: 48, y: 120,
                       width: 560, height: 340, spec }]
      return this.insertExternal(items)
    } catch (e) {
      console.warn('animlib insert:', e)
      return 0
    }
  }

  // ---------- externe invoeg-API (MarwanaOS-koppelingen) ----------
  // Neutrale items in PAGINA-coördinaten (y omlaag, QD-ruimte) —
  // aangemaakt door core/whiteboard_bridge.py. De commit volgt de
  // mixed-actie-discipline: prepare → één commit → precies één
  // history-item ('x' wanneer beide domeinen meedoen, anders 'q'/'m').
  // Bekende kinds: text, ellipse (QD-geo), formula, expressie, function,
  // segment, circle, triangle, polygon, animation.
  // G4.7.4: neutrale items → {qRecs, mObjs} voor één pagina. Pure
  // conversie — pagina's hoeven niet actief te zijn.
  _convertExternalItems(page, items) {
    const MATH_KINDS = new Set(['formula', 'expressie', 'function', 'segment', 'circle', 'triangle', 'polygon', 'point', 'animation'])
    if (items.some((i) => i && MATH_KINDS.has(i.kind)) && !mathConfig(page).enabled) {
      setMathConfig(page, { enabled: true })
    }
    const cfg = mathConfig(page)
    const P = (px, py) => pageToMath(Number(px) || 0, Number(py) || 0, cfg)
    const col = (v) => (typeof v === 'string' && v ? v : null)
    const store = page.store
    const qRecs = [], mObjs = []
    let z = typeof store.maxZ === 'function' ? store.maxZ() : 0
    for (const it of items) {
      if (!it || typeof it !== 'object') continue
      try {
        switch (it.kind) {
          case 'text': {
            const size = Number(it.size) || 16
            qRecs.push({
              id: newId(), typeName: 'shape', type: 'text',
              x: Number(it.x) || 0, y: Number(it.y) || 0, rot: 0, z: ++z,
              props: {
                text: String(it.text || ''), color: qdColorName(it.color) || 'black',
                size: size >= 20 ? 'l' : size < 12 ? 's' : 'm',
                font: 'draw', autosize: true, scale: 1,
              },
            })
            break
          }
          case 'ellipse': {
            const cx = Number(it.cx) || 0, cy = Number(it.cy) || 0
            const rx = Math.max(1, Number(it.rx) || 10), ry = Math.max(1, Number(it.ry) || 10)
            qRecs.push({
              id: newId(), typeName: 'shape', type: 'geo',
              x: cx - rx, y: cy - ry, rot: 0, z: ++z,
              props: {
                geo: 'ellipse', w: rx * 2, h: ry * 2,
                color: qdColorName(it.color) || 'blue', size: 'm', dash: 'solid', fill: 'none',
              },
            })
            break
          }
          case 'formula': {
            const o = createObject('formule', [P(it.x, it.y)], { latex: String(it.latex || '') })
            if (col(it.color)) o.color = it.color
            mObjs.push(o)
            break
          }
          case 'expressie': {
            const o = createObject('expressie', [P(it.x, it.y)], { text: String(it.text || it.latex || '') })
            if (col(it.color)) o.color = it.color
            mObjs.push(o)
            break
          }
          case 'function': {
            const expr = String(it.expr || 'x')
            const mp = P(it.x, it.y)
            let f0 = 0
            try { const v = parseExpr(expr).f(0); if (Number.isFinite(v)) f0 = v } catch { /* ongeldige expr → anker.origin */ }
            const o = createObject('function', [{ x: mp.x, y: mp.y - f0 }], { expr })
            if (it.label) o.label = String(it.label)
            if (col(it.color)) o.color = it.color
            mObjs.push(o)
            break
          }
          case 'animation': {
            const mp = P(it.x, it.y)
            const o = createAnimationObject(it.spec, {
              x: mp.x, y: mp.y,
              width: Math.max(80, Number(it.width) || 480),
              height: Math.max(60, Number(it.height) || 300),
            })
            mObjs.push(o)
            break
          }
          case 'circle': {
            // centrum + randpunt in pagina-coördinaten; pageToMath
            // careert de y-as om, de straal-scaling via scale.x
            const c = P(it.cx ?? it.x, it.cy ?? it.y)
            const rxPage = Number(it.rx ?? it.r ?? 10) || 10
            const o = createObject('circle', [c, { x: c.x + rxPage / (cfg.scale.x || 1), y: c.y }], {})
            if (it.label) o.label = String(it.label)
            if (col(it.color)) o.color = it.color
            mObjs.push(o)
            break
          }
          case 'segment':
          case 'triangle':
          case 'polygon':
          case 'point': {
            const pts = (Array.isArray(it.pts) ? it.pts : []).map((p) => P(p[0], p[1]))
            if (!pts.length) break
            const o = createObject(it.kind, pts, {})
            if (it.label) o.label = String(it.label)
            if (col(it.color)) o.color = it.color
            mObjs.push(o)
            break
          }
          default: break // onbekende kinds worden overgeslagen
        }
      } catch (err) {
        console.warn('insertExternal: item overgeslagen', it?.kind, err)
      }
    }
    return { qRecs, mObjs }
  }

  // G4.7.4: commit van geconverteerde parts op een willekeurige pagina
  // (hoeft niet actief te zijn). Zelfde undo/rollback-pad als de
  // early insertExternal-commit; selectie/render alleen als de pagina
  // live is.
  _commitExternalParts(page, qRecs, mObjs, { select = false } = {}) {
    if (!qRecs.length && !mObjs.length) return 0
    const store = page.store
    const isActive = page === this.active && !!this.qd?.editor
    const mBefore = JSON.stringify(mathObjects(page))
    let qDiff = null, ok = true
    const origPush = store._pushUndo
    try {
      store._pushUndo = (d) => { qDiff = d; return true }
      if (qRecs.length) store.transact(() => { for (const r of qRecs) store.put(r) })
      if (mObjs.length) {
        const objs = mathObjects(page)
        for (const o of mObjs) objs.push(o)
        // G0-C.1: externe objecten kunnen anchors bevatten — status
        // en pts healen vóór de mAfter-snapshot de history in gaat
        resolveDependencies(objs)
      }
    } catch (err) {
      ok = false
      console.error('insertExternal commit mislukt:', err)
    } finally {
      store._pushUndo = origPush
    }
    if (!ok) {
      try {
        store._pushUndo = () => true
        store.transact(() => { for (const r of qRecs) if (store.has(r.id)) store.remove([r.id]) })
      } catch (e2) { console.error('insertExternal qd-rollback:', e2) }
      try { store._pushUndo = origPush } catch { /* negeren */ }
      try { restoreMathObjects(page, mBefore) } catch (e3) { console.error('insertExternal math-rollback:', e3) }
      if (isActive) this._mathSceneChanged()
      return 0
    }
    const mAfter = JSON.stringify(mathObjects(page))
    const push = (en) => (typeof page._uniPush === 'function' ? page._uniPush(en) : uniPush(page, en))
    if (qRecs.length && mObjs.length) {
      push({ t: 'x', qDiff: qDiff || { added: {}, updated: {}, removed: {} }, mBefore, mAfter })
    } else if (qRecs.length) {
      push({ t: 'q', diff: qDiff || { added: {}, updated: {}, removed: {} } })
    } else {
      push({ t: 'm', before: mBefore, after: mAfter })
    }
    if (isActive) {
      const ed = this.qd.editor
      //eingangsobjecten selecteren + scene bijwerken
      if (select && qRecs.length) ed.setSelection(qRecs.map((r) => r.id))
      if (select && mObjs.length) {
        const mo = this.mathOverlay
        mo.selection.clear()
        for (const o of mObjs) mo.selection.add(o.id)
      }
      this._mathSceneChanged()
      this.mathOverlay?._flushRender?.()
      this._renderMathProps()
    }
    this.docStore.scheduleSave()
    return qRecs.length + mObjs.length
  }

  insertExternal(items) {
    const page = this.active
    if (!page || !page.store || !Array.isArray(items) || !items.length) return 0
    const { qRecs, mObjs } = this._convertExternalItems(page, items)
    return this._commitExternalParts(page, qRecs, mObjs, { select: true })
  }

  // ---------- G4.7.4: lesdocumenten via IPC ----------

  // Strikte payload-validatie — de IPC is transport, geen permissie;
  // ongeldige structs worden geweigerd voor ze de documentlaag raken.
  _validateLessonPayload(payload) {
    const MAX_PAGES = 30, MAX_ITEMS = 400, MAX_TEXT = 4000
    const KINDS = new Set(['text', 'formula', 'function', 'segment',
      'circle', 'triangle', 'polygon', 'ellipse', 'point', 'expressie',
      'animation'])
    const err = (m) => ({ ok: false, error: m })
    if (!payload || typeof payload !== 'object' || Array.isArray(payload))
      return err('payload_is_niet_een_object')
    const title = payload.title
    if (typeof title !== 'string' || !title.trim() || title.length > 200)
      return err('ongeldige_titel')
    // M6-5: optioneel documentthema voor lesprofielen (witte dia's).
    const THEMES = new Set(THEME_IDS)
    let docTheme = null
    if (payload.theme !== undefined && payload.theme !== null) {
      if (!THEMES.has(payload.theme)) return err('ongeldig_thema')
      docTheme = payload.theme
    }
    // M6-5: profiel-id wordt ge-echo'd in het resultaat zodat de
    // host kan verifiëren dat de webapp de profieldraagde payload
    // verwerkte (diagnostiek bij gemengde versies).
    let profile = null
    if (payload.profile !== undefined && payload.profile !== null) {
      if (typeof payload.profile !== 'string' || payload.profile.length > 60)
        return err('ongeldig_profiel')
      profile = payload.profile
    }
    // ANIMATION_08: optionele target — bij een bestaande les wordt de
    // payload als extra pagina's aan dat document toegevoegd i.p.v.
    // een nieuw document te maken. Onbekende ids worden geweigerd.
    let targetDocumentId = null
    if (payload.target_document_id !== undefined &&
        payload.target_document_id !== null) {
      if (typeof payload.target_document_id !== 'string' ||
          !payload.target_document_id.trim() ||
          payload.target_document_id.length > 80)
        return err('ongeldige_target_document')
      targetDocumentId = payload.target_document_id.trim()
    }
    const pages = payload.pages
    if (!Array.isArray(pages) || !pages.length || pages.length > MAX_PAGES)
      return err('ongeldig_aantal_pagina_s')
    const out = []
    for (let pi = 0; pi < pages.length; pi++) {
      const p = pages[pi]
      if (!p || typeof p !== 'object') return err(`pagina_${pi}_ongeldig`)
      const name = typeof p.name === 'string' && p.name.trim()
        ? p.name.slice(0, 80) : `Pagina ${pi + 1}`
      // M6-5: optionele dia-eigenschappen — achtergrond en format.
      // Onbekende velden worden geweigerd, geen stille mutatie.
      let background = null
      if (p.background !== undefined && p.background !== null) {
        const b = p.background
        if (typeof b !== 'object' || Array.isArray(b))
          return err(`pagina_${pi}_background_ongeldig`)
        if (b.theme !== undefined && b.theme !== null && !THEMES.has(b.theme))
          return err(`pagina_${pi}_background_theme_ongeldig`)
        if (b.pattern !== undefined && b.pattern !== null &&
            (typeof b.pattern !== 'string' || b.pattern.length > 40))
          return err(`pagina_${pi}_background_pattern_ongeldig`)
        if (b.spacing !== undefined && b.spacing !== null &&
            (!Number.isFinite(Number(b.spacing)) || Number(b.spacing) <= 0))
          return err(`pagina_${pi}_background_spacing_ongeldig`)
        background = {
          theme: THEMES.has(b.theme) ? b.theme : null,
          pattern: typeof b.pattern === 'string' ? b.pattern : null,
          spacing: Number.isFinite(Number(b.spacing)) && Number(b.spacing) > 0
            ? Number(b.spacing) : null,
        }
      }
      let format = null
      if (p.format !== undefined && p.format !== null) {
        const f = p.format
        if (typeof f !== 'object' || Array.isArray(f) ||
            typeof f.preset !== 'string' || !f.preset || f.preset.length > 40)
          return err(`pagina_${pi}_format_ongeldig`)
        format = { preset: f.preset }
        for (const dim of ['width', 'height']) {
          const v = f[dim]
          if (v !== undefined && v !== null) {
            if (!Number.isFinite(Number(v)) || Number(v) <= 0 ||
                Number(v) > 20000)
              return err(`pagina_${pi}_format_${dim}_ongeldig`)
            format[dim] = Number(v)
          }
        }
      }
      if (!Array.isArray(p.items)) return err(`pagina_${pi}_items_ontbreken`)
      if (p.items.length > MAX_ITEMS) return err(`pagina_${pi}_te_veel_items`)
      const clean = []
      for (let ii = 0; ii < p.items.length; ii++) {
        const it = p.items[ii]
        if (!it || typeof it !== 'object' || Array.isArray(it))
          return err(`p${pi}i${ii}_ongeldig`)
        if (!KINDS.has(it.kind)) return err(`p${pi}i${ii}_onbekend_kind`)
        // verplichte kernvelden per kind — conversie is tolerant,
        // maar een item zonder payload is per definitie onbruikbaar
        const needStr = {
          text: 'text', formula: 'latex', expressie: null,
        }[it.kind]
        if (it.kind === 'expressie' &&
            typeof it.text !== 'string' && typeof it.latex !== 'string')
          return err(`p${pi}i${ii}_payload_ontbreekt`)
        if (needStr && typeof it[needStr] !== 'string')
          return err(`p${pi}i${ii}_payload_ontbreekt`)
        if (it.kind === 'animation' &&
            (!it.spec || typeof it.spec !== 'object' ||
             Array.isArray(it.spec)))
          return err(`p${pi}i${ii}_payload_ontbreekt`)
        if (['segment', 'triangle', 'polygon', 'point'].includes(it.kind) &&
            (!Array.isArray(it.pts) || !it.pts.length))
          return err(`p${pi}i${ii}_pts_ontbreekt`)
        if (it.kind === 'function' && typeof it.expr !== 'string')
          return err(`p${pi}i${ii}_payload_ontbreekt`)
        for (const c of ['x', 'y']) {
          if (it[c] !== undefined && !Number.isFinite(Number(it[c])))
            return err(`p${pi}i${ii}_${c}_niet_numeriek`)
        }
        const cp = { ...it }
        for (const k of ['text', 'latex', 'label', 'expr', 'color']) {
          if (typeof cp[k] === 'string' && cp[k].length > MAX_TEXT)
            cp[k] = cp[k].slice(0, MAX_TEXT)
        }
        if (cp.pts !== undefined) {
          if (!Array.isArray(cp.pts) || cp.pts.length > 500)
            return err(`p${pi}i${ii}_pts_ongeldig`)
          cp.pts = cp.pts.slice(0, 500).map((pt) =>
            Array.isArray(pt) ? [Number(pt[0]) || 0, Number(pt[1]) || 0]
                              : pt)
        }
        clean.push(cp)
      }
      const pg = { name, items: clean }
      if (background) pg.background = background
      if (format) pg.format = format
      out.push(pg)
    }
    return { ok: true, title: title.trim().slice(0, 200), pages: out,
             theme: docTheme, profile, target_document_id: targetDocumentId }
  }

  // Bouwt een NIEUW document uit een gevalideerde lespayload.
  // Het bestaande document blijft onaangeroerd in de bibliotheek;
  // daarna wordt het lesdocument getoond.
  async insertLesson(payload) {
    const v = this._validateLessonPayload(payload)
    if (!v.ok) return { ok: false, error: v.error }
    try {
      // ANIMATION_08: target_document_id → bestaande les opent en de
      // payload wordt er als nieuwe pagina('s) aan toegevoegd; zonder
      // target blijft het klassieke nieuwe document.
      let doc
      if (v.target_document_id) {
        doc = await this.docStore.openDocument(v.target_document_id)
        if (!doc) return { ok: false, error: 'document_bestaat_niet' }
      } else {
        doc = WhiteboardDocument.create(v.title)
        // M6-5: lesprofiel-thema (bv. 'light' voor witte dia's).
        if (v.theme === 'light' || v.theme === 'dark')
          doc.settings.theme = v.theme
      }
      // create() maakt 'Pagina 1' aan — hergebruiken als eerste
      // lespagina, de rest via addPage in volgorde. Bij een bestaande
      // les worden álle payload-pagina's toegevoegd.
      const pages = v.target_document_id ? [] : [doc.pages[0]]
      for (let i = v.target_document_id ? 0 : 1; i < v.pages.length; i++) {
        pages.push(addPage(doc, { name: v.pages[i].name }))
      }
      let objectCount = 0
      const errors = []
      for (let i = 0; i < pages.length; i++) {
        const page = pages[i]
        const pg = v.pages[i]
        page.page_name = pg.name
        // M6-5: dia-eigenschappen (witte achtergrond, 16:9-formaat).
        if (pg.background) {
          if (pg.background.theme) page.background.theme = pg.background.theme
          if (pg.background.pattern !== undefined && pg.background.pattern !== null)
            page.background.pattern = pg.background.pattern
          if (pg.background.spacing !== undefined && pg.background.spacing !== null)
            page.background.spacing = pg.background.spacing
          page._contentV++
        }
        if (pg.format) page.format = normalizeFormat(pg.format)
        const { qRecs, mObjs } = this._convertExternalItems(
          page, pg.items)
        const n = this._commitExternalParts(page, qRecs, mObjs)
        objectCount += n
        const skipped = pg.items.length -
          (qRecs.length + mObjs.length)
        if (skipped > 0) errors.push(`pagina_${i + 1}: ${skipped} item(s) overgeslagen`)
      }
      await this.docStore.flush().catch(() => {})
      await this.docStore.replace(doc)
      await this.loadDocument(doc)
      this._reportState()
      // ANIMATION_24A-FIX: delivery-acknowledgement — ok:true mag pas
      // "zichtbaar" betekenen als het document truly de actieve,
      // getoonde pagina-set is (niet bedekt door de bibliotheek).
      const libVisible = !!(this.library && this.library.visible)
      return {
        ok: true,
        document_id: doc.document_id,
        document_name: doc.document_name,
        page_count: doc.pages.length,
        object_count: objectCount,
        errors,
        visible_document: this.doc === doc,
        library_visible: libVisible,
        // Zichtbaar = document actief én bibliotheek niet dekkend.
        delivery_visible: this.doc === doc && !libVisible,
        // M6-5: echo van profiel en thema uit de payload
        ...(v.profile ? { profile: v.profile } : {}),
        ...(v.theme ? { theme: v.theme } : {}),
      }
    } catch (e) {
      console.error('insertLesson mislukt:', e)
      return { ok: false, error: 'insert_fout', detail: String(e?.message || e) }
    }
  }

  _postDocResult(request_id, result) {
    try {
      fetch('/__wb_doc_result', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ request_id, ...result }),
      }).catch(() => {})
    } catch { /* host weg — python timeout afgehandeld */ }
  }

  // WP-Connected-4: open een volledige WhiteboardDocument via IPC.
  // Accepteert uitsluitend het native documentformaat
  // (WhiteboardDocument.fromJSON). Het canonieke Share/collab-formaat
  // ('MarwanaOS Whiteboard' v5, pages[].objects) heeft nog geen
  // converter en wordt met een duidelijke fout geweigerd — nooit
  // half-geladen.
  async openSharedDocument(raw, request_id) {
    const fail = (error, detail) =>
      Promise.resolve({ ok: false, error, detail: String(detail || '') })
    try {
      if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
        return fail('invalid_document', 'Geen document-object')
      }
      if (raw.format === 'MarwanaOS Whiteboard') {
        return fail('unsupported_format',
          'Canoniek collaboratieformaat — converter nog niet beschikbaar')
      }
      const doc = WhiteboardDocument.fromJSON(raw)
      // Onopgeslagen-wijzigingen-bescherming: nooit stilletjes
      // vervangen. De gebruiker bevestigt expliciet.
      const st = this.docStore?.storageInfo?.() || {}
      if (st.has_unsaved_changes) {
        const ok = window.confirm(
          'Het huidige document heeft niet-opgeslagen wijzigingen.\n\n' +
          'Toch het gedeelde document openen? De huidige versie ' +
          'blijft in de bibliotheek bewaard.')
        if (!ok) return fail('cancelled', 'Gebruiker annuleerde')
      }
      await this.docStore.flush().catch(() => {})
      await this.docStore.replace(doc)
      await this.loadDocument(doc)
      this._toast(`Document geopend: ${doc.document_name || 'zonder naam'}`)
      return { ok: true, document_id: doc.document_id }
    } catch (e) {
      return fail('open_fout', e?.message || e)
    }
  }

  _postLessonResult(request_id, result) {
    try {
      fetch('/__wb_lesson_result', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ request_id, ...result }),
      }).catch(() => {})
    } catch { /* host weg — result gaat verloren, python timeout afgehandeld */ }
  }

  // ---------- M6-4: durable request_id→result dedup ------------------
  // De host (_lesson_rids/_lesson_results) is in-memory: na een
  // hostherstart of FIFO-evictie kent hij een bekende request_id niet
  // meer en zou dezelfde les opnieuw queuen → dubbel document.
  // localStorage overleeft host- én app-herstart; de webapp is de
  // enige plek die weet of insertLesson() voor deze rid al draaide.
  // Opslag is FIFO-begrensd; alleen een HIT onderdrukt de insert.
  _lessonResultsRead() {
    try {
      const raw = localStorage.getItem('marwanaos.whiteboard.lesson_results')
      const obj = raw ? JSON.parse(raw) : {}
      return (obj && typeof obj === 'object' && !Array.isArray(obj)) ? obj : {}
    } catch { return {} }
  }
  _lessonResultsWrite(map) {
    try {
      const keys = Object.keys(map)
      while (keys.length > 100) {
        delete map[keys.shift()]
      }
      localStorage.setItem('marwanaos.whiteboard.lesson_results',
        JSON.stringify(map))
    } catch { /* private mode / quota — dedup degradeert naar host-only */ }
  }
  _lessonResultGet(request_id) {
    if (!request_id) return null
    const res = this._lessonResultsRead()[request_id]
    return (res && typeof res === 'object') ? res : null
  }
  _lessonResultPut(request_id, result) {
    if (!request_id || !result || typeof result !== 'object') return
    const map = this._lessonResultsRead()
    map[request_id] = result
    this._lessonResultsWrite(map)
  }

  // ---------- G4.7.4: read-back state reporter ----------
  _reportState() {
    const now = Date.now()
    const doc = this.doc
    if (!doc) return
    // BQ-3: storage-status is celgebonden aan het huidige document;
    // wijzigingen in save-state/grootte omzeilen de throttle zodat de
    // host nooit een verouderde opslaanstatus ziet.
    const st = this.docStore.storageInfo()
    const sig = `${st.save_state}|${st.storage_warning}|${st.doc_bytes}|${st.origin_bytes}`
    // een documentwissel mag NOOIT door de throttle vallen — de
    // read-back moet de nieuwe doc meteen zien
    const docChanged = doc.document_id !== this._lastReportedDocId
    if (!docChanged && sig === this._lastReportedSig &&
        now - (this._lastStateReport || 0) < 700) return
    this._lastStateReport = now
    this._lastReportedDocId = doc.document_id
    this._lastReportedSig = sig
    try {
      const activeIdx = this.active ? doc.pages.indexOf(this.active) : -1
      // diagnostiek: welke assen-config staat er écht op de-active
      // pagina (host kan zelf geen JS evalueren; dit is de read-back)
      const mp = this.active
      const mc = mp ? mathConfig(mp) : null
      const mdiag = mc ? {
        enabled: !!mc.enabled, positiveOnly: !!mc.positiveOnly,
        showAxesX: !!mc.showAxesX, showAxesY: !!mc.showAxesY,
        axisStepX: mc.axisStepX, axisStepY: mc.axisStepY,
        axisExtentX: mc.axisExtentX, axisExtentY: mc.axisExtentY,
        pattern: mp.effectivePattern(doc.settings.grid),
        docGrid: doc.settings.grid,
        pagePattern: mp.background?.pattern ?? null,
      } : null
      fetch('/__wb_state_report', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          document_id: doc.document_id,
          document_name: doc.document_name,
          page_count: doc.pages.length,
          page_names: doc.pages.map((p) => p.page_name || ''),
          active_page: activeIdx,
          lesson_mode: !!this.lesson,
          save_state: st.save_state,
          has_unsaved_changes: st.has_unsaved_changes,
          doc_bytes: st.doc_bytes,
          origin_bytes: st.origin_bytes ?? null,
          storage_warning: st.storage_warning,
          last_save_error: st.last_save_error,
          math: mdiag,
        }),
      }).catch(() => {})
    } catch { /* niet-fataal */ }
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

  _insertItem(type, opts = null) {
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
    if (def.construct) {
      // G0-C: anker-objecten aanklikken — geen vrije punten
      // G0-D3: opts.branch selecteert de externe bissectrice-tak
      this.mathOverlay.armConstruct(type, opts)
      this._toast(`${def.label}: klik op de gewenste anker-objecten (Esc = annuleren)`)
      return
    }
    if (def.clicks > 0 || def.freehand) {
      this.mathOverlay.armInsert(type)
      this._toast(`${def.label}: klik op het canvas (${def.clicks || '≥3'} punten, Esc = annuleren)`)
    }
  }

  // ---------- opdracht-blokken (Les) ----------
  // Kant-en-klare frame-notities als sleep-in object: frame (geo-rect)
  // + titelregel + optionele antwoordlijnen. Alles in één transact
  // → één undo-stap. Presets dekken de dagelijkse lesflow:
  // opgave/vraag/opdracht én het werkblad met naamveld.
  _openBlockDialog() {
    this._closeBlockDialog()
    const dlg = document.createElement('div')
    dlg.id = 'block-dlg'
    dlg.className = 'modal-backdrop'
    const cards = [
      ['opgave',   'Opgave',    'met antwoordregel'],
      ['vraag',    'Vraag',     'met antwoordregel'],
      ['opdracht', 'Opdracht',  'met inlever-regel'],
      ['werkblad', 'Werkblad',  'naamveld + answerregels'],
    ]
    dlg.innerHTML = `
      <div class="modal export-modal">
        <div class="modal-title">Opdrachtblok invoegen</div>
        <div class="block-grid">${cards.map(([k, t, s]) =>
          `<button class="bg-opt block-opt" data-k="${k}">
             <span class="bg-opt-label">${t}</span>
             <span class="bg-opt-sub">${s}</span>
           </button>`).join('')}
        </div>
        <div class="modal-actions">
          <button class="btn ghost" data-a="cancel">Annuleren</button>
        </div>
      </div>`
    document.body.appendChild(dlg)
    dlg.querySelectorAll('.block-opt').forEach((b) =>
      b.addEventListener('click', () => {
        const k = b.dataset.k
        dlg.remove()
        this._armBlock(k)
      }))
    dlg.querySelector('[data-a="cancel"]').onclick = () => dlg.remove()
    dlg.addEventListener('pointerdown', (e) => { if (e.target === dlg) dlg.remove() })
    this._blockDlg = dlg
  }

  _closeBlockDialog() {
    const d = $('#block-dlg')
    if (d) d.remove()
    this._blockDlg = null
  }

  // armed: volgende linkermuisklik op het bord plaatst het blok
  _armBlock(kind) {
    if (this._blockArm) this._cancelBlock()
    this._blockArm = kind
    const board = this.boardEl
    board.style.cursor = 'crosshair'
    this._toast('Klik op het canvas waar het blok moet komen — Esc annuleert')
    const onDown = (e) => {
      if (e.button !== 0) return
      e.preventDefault(); e.stopPropagation()
      const ed = this.qd?.editor
      if (!ed || !this.active) { this._cancelBlock(); return }
      const r = board.getBoundingClientRect()
      const p = ed.screenToPage(e.clientX - r.left, e.clientY - r.top)
      this._cancelBlock()
      this._placeBlock(kind, p)
    }
    const onKey = (ev) => { if (ev.key === 'Escape') this._cancelBlock() }
    board.addEventListener('pointerdown', onDown, true)
    window.addEventListener('keydown', onKey, true)
    this._blockArmCleanup = () => {
      board.removeEventListener('pointerdown', onDown, true)
      window.removeEventListener('keydown', onKey, true)
      board.style.cursor = ''
      this._blockArm = null
      this._blockArmCleanup = null
    }
  }

  _cancelBlock() { this._blockArmCleanup?.() }

  // relatieve element-specs per preset; origin = linkerboven van het frame
  _blockSpecs(kind) {
    const T = (text, x, y, size = 'm', color = 'black') =>
      ({ kind: 'text', text, x, y, size, color })
    const DLINE = (x, y, w) =>
      ({ kind: 'line', x, y, dx: w, dy: 0 })
    switch (kind) {
      case 'vraag':
        return { w: 560, h: 200, els: [
          T('Vraag', 24, 22),
          DLINE(24, 140, 512),
        ] }
      case 'opdracht':
        return { w: 560, h: 260, els: [
          T('Opdracht', 24, 22),
          T('Inleveren: ______________________', 24, 74),
          DLINE(24, 200, 512),
        ] }
      case 'werkblad': {
        const els = [T('Werkblad', 24, 22),
          T('Naam: ______________________________________', 24, 76),
          T('Klas: ____________    Datum: ____________', 24, 110)]
        for (let y = 180; y <= 930; y += 95) els.push(DLINE(24, y, 712))
        return { w: 760, h: 1000, els }
      }
      case 'opgave':
      default:
        return { w: 560, h: 240, els: [
          T('Opgave', 24, 22),
          T('Toon je werkwijze.', 24, 70),
          DLINE(24, 176, 512),
        ] }
    }
  }

  _placeBlock(kind, p) {
    const page = this.active
    const spec = this._blockSpecs(kind)
    const ox = Math.round(p.x - spec.w / 2), oy = Math.round(p.y - spec.h / 2)
    const base = {
      typeName: 'shape', rot: 0,
      props: { color: 'grey', size: 's', dash: 'solid' },
    }
    let z = page.store.maxZ()
    page.store.transact(() => {
      page.store.put({
        ...base, id: newId(), type: 'geo', x: ox, y: oy, z: ++z,
        props: { ...base.props, geo: 'rectangle', w: spec.w, h: spec.h, fill: 'semi' },
      })
      for (const el of spec.els) {
        if (el.kind === 'text') {
          page.store.put({
            ...base, id: newId(), type: 'text',
            x: ox + el.x, y: oy + el.y, z: ++z,
            props: { text: el.text, color: el.color, size: el.size,
                     font: 'sans', autosize: true, scale: 1 },
          })
        } else {
          page.store.put({
            ...base, id: newId(), type: 'line',
            x: ox + el.x, y: oy + el.y, z: ++z,
            props: { ...base.props, dx: el.dx, dy: el.dy, bend: 0, dash: 'dotted' },
          })
        }
      }
    })
    this.qd?.editor.requestRender()
    this._toast(`${kind === 'werkblad' ? 'Werkblad' : kind[0].toUpperCase() + kind.slice(1)} geplaatst`)
  }

  // ---------- meetinstrumenten (G0-E2) ----------
  _toggleInstrument(kind) {
    if (!this.instruments || !this.active) return
    const was = this.instruments.kind
    this.instruments.toggle(kind)
    if (this.instruments.kind && this.instruments.kind !== was) {
      this._toast(this.instruments.kind === 'setsquare'
        ? 'Geodriehoek — sleep een greep of een zijkant om te tekenen. Esc = verbergen.'
        : 'Passer — sleep het scharnier om te verplaatsen, de potloodpunt voor de straal, de boog om te tekenen. Esc = verbergen.')
    }
    this._updateModeChip()
  }

  // Commit van een instrument-tekening als gewoon QD-shape. De
  // store._pushUndo-override leidt dit automatisch naar de unified
  // history ({t:'q'}); save/thumbs lopen via de store-listener.
  _instrumentCommit(kind, a, b) {
    const page = this.active
    const ed = this.qd?.editor
    if (!page?.store || !ed) return
    const st = ed.styles || {}
    const dash = st.dash === 'draw' ? 'solid' : (st.dash || 'solid')
    const z = page.store.maxZ() + 1
    const base = {
      typeName: 'shape', rot: 0, z,
      props: {
        color: st.color, size: st.size, dash,
        ...(typeof st.opacity === 'number' && st.opacity < 1 ? { opacity: st.opacity } : {}),
      },
    }
    if (kind === 'line') {
      page.store.put({
        ...base, id: newId(), type: 'line', x: a.x, y: a.y,
        props: { ...base.props, dx: b.x - a.x, dy: b.y - a.y, bend: 0 },
      })
    } else if (kind === 'stroke') {
      // poly-lijn (passerboog): pts = [dx,dy,druk] t.o.v. shape-oorsprong
      const x0 = a[0].x, y0 = a[0].y
      const pts = []
      for (const p of a) pts.push(Math.round((p.x - x0) * 100) / 100, Math.round((p.y - y0) * 100) / 100, 50)
      page.store.put({
        ...base, id: newId(), type: 'draw', x: x0, y: y0,
        props: { ...base.props, pts, done: true },
      })
    } else if (kind === 'circle') {
      // volle cirkel als bewerkbare geo-ellipse (fill:none = passerlijn)
      page.store.put({
        ...base, id: newId(), type: 'geo',
        x: a.x - b, y: a.y - b,
        props: { ...base.props, geo: 'ellipse', w: b * 2, h: b * 2, fill: 'none' },
      })
    }
    this._mathSceneChanged?.()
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
      const label = mo.armed.typeLabel || def?.label || mo.armed.type
      if (mo.armed.construct) {
        text = `Constructie · ${label} · ${mo.armed.hint || 'anker kiezen'} · Esc annuleert`
      } else {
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
      }
    } else if (this.instruments?.active) {
      // G0-E2: actief meetinstrument — statusregel in de chip
      text = this.instruments.kind === 'setsquare'
        ? `Geodriehoek · ${Math.round(this.instruments.sq.angle)}° · Sleep binnen/verplaats · Del verwijdert`
        : `Passer · r ${Math.round(this.instruments.cp.radius)} px · Sleep op boog tekent · Esc verbergt`
    } else if (mo.mode === 'select') {
      text = mo.selection.size
        ? `Selecteren · ${mo.selection.size} object${mo.selection.size > 1 ? 'en' : ''}`
        : 'Selecteren · Wiskundig object'
    } else if (mo.mode === 'cmap') {
      text = 'Conceptmap · Sleep blokken · + voor nieuw · Sleep van ring voor verbinding · Del verwijdert · Esc verlaat'
    }
    if (!text) { chip.hidden = true; chip.textContent = ''; return }
    chip.hidden = false
    chip.textContent = text
  }

  // ----------(math-)selectie + eigenschappenpaneel ----------
  _renderMathProps() {
    // selection-coordinator: alle math-selectiepaden lopen via
    // onSelectionChange→hier (of roepen dit direct aan); notify is
    // idempotent en billijk voor QD-side store.listen-calls
    this.selCoord?.notify()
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

    // undo kan objecten laten verdwijnen terwijl hun id nog in de
    // selectie-state zit — stale refs snoeien (read-repair, geen event)
    const liveIds = new Set(mathObjects(page).map((o) => o.id))
    for (const id of [...sel]) if (!liveIds.has(id)) sel.delete(id)
    if (!sel.size) { panel.style.display = 'none'; this._propsSig = null; return }

    const objs = mathObjects(page).filter((o) => sel.has(o.id))
    const head = document.createElement('div')
    head.className = 'mp-head'
    head.textContent = sel.size === 1 ? OBJECT_TYPES[objs[0]?.type]?.label || objs[0]?.type : `${sel.size} objecten`
    panel.appendChild(head)

    const btnRow = document.createElement('div')
    btnRow.className = 'mp-btns'
    if (sel.size === 1 && objs[0]) {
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

    // G0-C: afhankelijke constructies — read-only status; pts zijn
    // solver-output en worden nooit handmatig bewerkt
    if (isDerivedObject(o)) {
      ro('Status', () => GEO_STATUS_LABEL[o.props.geoStatus] || o.props.geoStatus || '—')
      ro('Afhankelijk van', () => `${(o.anchors || []).length} anker(s)`)
      // G0-D3/D4: tak-eigenschap van constructs met meerderetakoplossing
      if (o.props.branch) {
        ro('Tak', () => ({ internal: 'intern', external: 'extern', first: 'eerste (1)', second: 'tweede (2)' }[o.props.branch] || o.props.branch))
      }
      return
    }

    const P = Array.isArray(o.pts) ? o.pts : []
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
    copy.id = 'm' + newId().slice(1) // zelfde patroon als createObject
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

  // ---------- conceptmap contextmenu ----------
  _openCmapMenu(e, items) {
    if (!items?.length) return
    this.ctxMenu.open(e.clientX, e.clientY, items)
  }

  // Rechtermuisklik-selectie voor het board-menu (contextmenu.js):
  // shift = additief toggleen; zonder shift valt de selectie terug
  // op het geraakte object, tenzij het al in een meervoudige
  // selectie zit (die blijft dan intact).
  _ctxSelectShape(ed, hit, e) {
    const id = hit?.id
    if (!id) return
    if (e.shiftKey) {
      const sel = new Set(ed.selection)
      if (sel.has(id)) sel.delete(id); else sel.add(id)
      ed.setSelection([...sel])
    } else if (!ed.selection.has(id)) {
      ed.setSelection([id])
    }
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

  // Sleep een gebied → PNG naar het klembord (voor Magister/Teams/plak).
  // Valt de clipboard-API weg (bv. WebView-restricties), dan een PNG-download.
  async _copyRegionImage() {
    if (!this.qd?.editor || !this.active) return
    this._exportRect = null
    this._toast('Sleep een gebied op het canvas — laat los om te kopiëren, Esc annuleert')
    this._startAreaPick(async () => {
      const R = this._exportRect
      this._exportRect = null
      if (!R || R.w < 4 || R.h < 4) return
      try {
        if (!this._exporter) this._exporter = new ExportRenderer()
        const page = this.active
        await prefetchPdfImages([page])
        const [pxW, pxH] = exportPixels(R, 'auto')
        const canvas = await this._exporter.renderRegion(page, R, pxW, pxH, {
          docTheme: this.doc.settings.theme,
          docPattern: this.doc.settings.grid,
        })
        const blob = await new Promise((r) => canvas.toBlob(r, 'image/png'))
        try {
          await navigator.clipboard.write([new ClipboardItem({ 'image/png': blob })])
          this._toast('Schermafbeelding gekopieerd naar klembord')
        } catch (ce) {
          // clipboard niet beschikbaar → bestand opslaan als fallback
          const fname = `bord-${Date.now()}.png`
          const how = await this._saveBlob(blob, fname)
          this._toast(how === 'host'
            ? 'Klembord niet beschikbaar — afbeelding opgeslagen'
            : 'Klembord niet beschikbaar — afbeelding gedownload')
        }
      } catch (e) {
        console.warn('copy-region mislukt', e)
        this._toast('Kopiëren mislukt: ' + (e?.message || e))
      }
    })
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
          // math-objecten meetellen; oneindige types (function,
          // numberline zonder range) worden begrensd op de actuele
          // camera-viewport — de relevante zichtbare regio
          const cam = page === this.active ? this.qd.editor.camera : page.camera
          const mcfg = mathConfig(page)
          const z = cam.z || 1
          const mView = mathViewportBounds(-cam.x, -cam.y, vw / z - cam.x, vh / z - cam.y, mcfg)
          const mathB = mathPageBounds(mathObjects(page), mcfg, mView)
          const b = contentBounds(page.store, mathB)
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
        images.push({
          jpeg: dataUrlBytes(canvas.toDataURL('image/jpeg', 0.92)),
          pxW, pxH,
        })
      }
      // echte PDF-bestand (geen printdialoog): JPEG-XObjects per pagina
      const bytes = buildPdf(images, format === 'auto' ? null : format)
      const blob = pdfBlob(bytes)
      const fname = `${(this.doc.document_name || 'whiteboard').replace(/[\\/:*?"<>|]/g, '_')}.pdf`
      const how = await this._saveBlob(blob, fname)
      if (how === 'browser') this._toast(`PDF opgeslagen: ${fname}`)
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
    this.renderSidebar() // sidebar.render() zit niet in activatePage —
                         // zonder deze call blijft de nieuwe pagina onzichtbaar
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
    const done = (v) => {
      document.removeEventListener('keydown', onKey, true)
      wrap.remove(); resolve(v)
    }
    const onKey = (e) => { if (e.key === 'Escape') { e.stopPropagation(); done(false) } }
    wrap.querySelector('[data-a="cancel"]').addEventListener('click', () => done(false))
    wrap.querySelector('[data-a="ok"]').addEventListener('click', () => done(true))
    wrap.addEventListener('pointerdown', (e) => { if (e.target === wrap) done(false) })
    document.addEventListener('keydown', onKey, true)
    document.body.appendChild(wrap)
    wrap.querySelector('[data-a="ok"]').focus()
  })
}

// ---------- boot ----------------------------------------------------------------

// 'wb-asset:<hash>'-bronnen in Quickdraw-assetrecords resolven via het
// IDB-archief (blob-URL's); de renderer (shapes.js assetImage) vraagt
// het hier asynchronously op — zelfde patroon als PDF/formule-lagen.
setAssetSrcResolver(ensureAssetObjectUrl)

export async function boot() {
  const docStore = new DocumentStore(await createPersistentBackend())
  const doc = await docStore.open()
  const app = new App(docStore, $('#board'))
  if (doc.pages.length) app.activatePage(doc.pages[0])
  else app.addPage()
  app.renderSidebar() // boot pad passeerde loadDocument niet: zonder dit
                      // blijft de paginazijbalk leeg tot de eerste mutatie
  app._gcImageArchive() // eenmalige opschoning bij opstarten
  // loadDocument pad niet meegedaan in boot(): PDF-bitmaps en
  // formule-rendercache's warmen hier alsnog — zonder dit blijft een
  // opgeslagen formule op de "fx"-placeholder staan tot de gebruiker
  // het document via de bibliotheek heropent.
  app._prefetchPdfImages()
  // WP-Library: de lessenbibliotheek is het startscherm; het board
  // blijft erachter klaar staan voor directe terugkeer.
  app.libraryStore.recordOpen(app.doc.document_id)
  // De bibliotheek is het startscherm maar mag de boot NOOIT breken:
  // een fout hier doodde voorheen de hele app (window.__wb werd nooit
  // gezet → geen poll, geen menu's, dode UI).
  try {
    app.library.show()
  } catch (e) {
    console.warn('Bibliotheek kon niet starten:', e)
    try { localStorage.setItem('__wb_lib_error', String(e?.stack || e)) } catch { /* negeren */ }
  }
  window.__wb = app // debug/toegang voor tests
  // WP-SHARE: Delen-dialoog + live-sync na elke geslaagde flush.
  // shareUI mag de boot NOOIT breken — eigen try/catch zoals library.
  try {
    app.shareUI = new ShareUI({ docStore })
    docStore.saveListeners.add(() => { app.shareUI.syncAfterSave() })
    window.addEventListener('online', () => app.shareUI.resumeSync())
    setTimeout(() => app.shareUI.resumeSync(), 5000)
  } catch (e) {
    console.warn('ShareUI kon niet starten:', e)
  }
  // GeoGebra: venster-focus → stale thumbs/missing herchecken
  // (Studio kan net een constructie hebben opgeslagen)
  window.addEventListener('focus', () => geoOnWindowFocus(app))
  // live module-handLES voor /__wb_eval-diagnostiek
  window.__wbMath = { mathConfig, setMathConfig }
  // Live-diagnostiek voor de host (/__wb_eval): synchronisch JSON-
  // snapshot van de echte config — geen promises, geen imports.
  window.__wbProbe = () => {
    try {
      const d = app.doc, p = app.active
      const mc = p ? mathConfig(p) : null
      return JSON.stringify({
        href: location.href,
        doc: d?.document_name ?? null,
        pages: d?.pages?.length ?? 0,
        active: p && d ? d.pages.indexOf(p) : -1,
        lesson: !!app.lesson,
        tool: app.qd?.editor?.tool ?? null,
        docGrid: d?.settings?.grid ?? null,
        math: mc ? {
          enabled: !!mc.enabled, positiveOnly: !!mc.positiveOnly,
          showAxesX: !!mc.showAxesX, showAxesY: !!mc.showAxesY,
          showGrid: !!mc.showGrid, snap: !!mc.snap,
          axisStepX: mc.axisStepX, axisStepY: mc.axisStepY,
          axisExtentX: mc.axisExtentX, axisExtentY: mc.axisExtentY,
          origin: mc.origin, scale: mc.scale, gridStep: mc.gridStep,
        } : null,
        pattern: p && d ? p.effectivePattern(d.settings.grid) : null,
        pagePattern: p?.background?.pattern ?? null,
        bgSpacing: p?.background?.spacing ?? null,
        overlays: {
          mathPop: !!document.getElementById('math-pop'),
          mathSet: !!document.getElementById('math-set'),
          bgPop: !!document.getElementById('bg-pop'),
          docMenu: !!document.getElementById('doc-menu'),
          timer: !!document.getElementById('lesson-timer'),
        },
      })
    } catch (e) { return JSON.stringify({ err: String(e) }) }
  }

  // Versie-check (alleen in de pywebview-host; browser-dev krijgt 404):
  // de pagina laadt JS eenmalig bij warmup. Serveert de host intussen
  // nieuwere bestanden (develop-fix), dan herlaadt de pagina zichzelf —
  // maar nooit midden in een les of open dialoog.
  try {
    const v0 = await fetch('/__wb_version', { cache: 'no-store' })
      .then((r) => (r.ok ? r.json() : null))
      .then((j) => j?.v)
      .catch(() => null)
    if (v0) {
      let busyTicks = 0
      let busyToasted = false
      setInterval(async () => {
        // iek state-report: de host-read-back (/__wb_state)
        // blijft zo ook zonder save-activiteit vers
        try { app._reportState() } catch { /* niet-fataal */ }
        try {
          const v = await fetch('/__wb_version', { cache: 'no-store' })
            .then((r) => (r.ok ? r.json() : null))
          if (!v || v.v === v0) { busyTicks = 0; busyToasted = false; return }
          const busy = document.body.classList.contains('lesson-mode') ||
            !!document.querySelector('.modal-backdrop, #math-pop, #math-set, #bg-pop, #doc-menu, #lesson-timer')
          if (busy) {
            busyTicks++
            // Blijft de app continue "bezig" (open menu/paneel) dan
            // blokkeerde de auto-herlaad ONEINDIG — de pagina draaide
            // dan eindeloos verouderde JS. Na ~5 min toch herladen:
            // een Update is beter dan permanent stale.
            if (busyTicks < 15) {
              if (!busyToasted) {
                busyToasted = true
                app._toast?.('Update beschikbaar — sluit open menu’s of gebruik ⋮ → "Whiteboard herladen"')
              }
              return
            }
          }
          location.reload()
        } catch { /* host weg of offline — negeren */ }
      }, 20000)
    }
  } catch { /* geen host-endpoint (browser) */ }
  // externe invoeg-queue (pywebview-brug): items die vóór de boot
  // binnenkwamen worden hier in één insertExternal-verwerking verwerkt
  // G4.7.4: gedeelde drain voor __wbQueue en /__wb_pending. Normale
  // item-arrays gaan naar insertExternal; les-jobs
  // ({__lesson__, request_id, payload}) naar insertLesson met een
  // structured result POST terug naar de host.
  const drainQueue = (items) => {
    if (!Array.isArray(items) || !items.length) return
    const lessons = [], docs = [], geos = [], normal = []
    for (const it of items) {
      if (it && typeof it === 'object' && !Array.isArray(it) && it.__lesson__) {
        lessons.push(it)
      } else if (it && typeof it === 'object' && !Array.isArray(it)
                 && it.__wb_doc__) {
        docs.push(it)
      } else if (it && typeof it === 'object' && !Array.isArray(it)
                 && it.__geogebra__) {
        // WP-GEOGEBRA-02: Opslaan-melding uit GeoGebra Studio
        geos.push(it)
      } else if (Array.isArray(it)) {
        normal.push(...it)
      } else {
        normal.push(it)
      }
    }
    if (normal.length) {
      try { app.insertExternal(normal) } catch (e) { console.error('wbQueue drain:', e) }
    }
    for (const g of geos) {
      app.geoPendingInsert(g).catch((e) => console.warn('geoPendingInsert:', e))
    }
    for (const job of lessons) {
      const rid = job && job.request_id
      // M6-4: durable dedup — als deze rid al een resultaat heeft,
      // GEEN nieuwe insert; het opgeslagen resultaat wordt opnieuw
      // ge-POSTt zodat een herstart-van-de-host de caller alsnog een
      // consistent antwoord geeft (en nooit een tweede document).
      const stored = app._lessonResultGet(rid)
      if (stored) {
        app._postLessonResult(rid, stored)
        continue
      }
      app.insertLesson(job.payload)
        .then((res) => {
          app._lessonResultPut(rid, res)
          app._postLessonResult(rid, res)
        })
        .catch((e) => {
          const res = { ok: false, error: 'insert_fout',
                        detail: String(e?.message || e) }
          app._lessonResultPut(rid, res)
          app._postLessonResult(rid, res)
        })
    }
    // WP-Connected-4: volledige-document opens. Zelfde durable dedup
    // als lessen (localStorage rid→result); een bekende rid wordt
    // alleen opnieuw gerapporteerd, nooit twice-geopend.
    for (const job of docs) {
      const rid = job && job.request_id
      const stored = app._lessonResultGet(rid)
      if (stored) {
        app._postDocResult(rid, stored)
        continue
      }
      app.openSharedDocument(job.doc, rid)
        .then((res) => {
          app._lessonResultPut(rid, res)
          app._postDocResult(rid, res)
        })
        .catch((e) => {
          const res = { ok: false, error: 'open_fout',
                        detail: String(e?.message || e) }
          app._lessonResultPut(rid, res)
          app._postDocResult(rid, res)
        })
    }
  }
  window.__wbDrainQueue = drainQueue // test-hook (lesson-ipc-test.js)
  const pending = window.__wbQueue
  if (Array.isArray(pending) && pending.length) {
    window.__wbQueue = []
    drainQueue(pending)
  }
  // MarwanaOS-host IPC: de pywebview-host pusht items via POST
  // /__wb_insert; wij pollen /__wb_pending (voorkomt evaluate_js over
  // procesgrenzen). In een gewone browser is dit een stille 404.
  const wbPoll = async () => {
    try {
      const r = await fetch('/__wb_pending')
      if (!r.ok) return
      const items = await r.json()
      drainQueue(items)
    } catch { /* geen host actief — pure browsergebruik */ }
  }
  // Poll-tempo is zichtbaarheidsafhankelijk: 800ms zichtbaar, 4s
  // hidden. ANIMATION_24A-FIX: de poll STOPT niet meer bij hidden —
  // een les/job in de queue moet altijd landen (insertLesson werkt
  // headless); alleen het tempo daalt. Anders blijft een les oneindig
  // in /__wb_pending hangen terwijl de host "afgeleverd" rapporteert.
  let wbTimer = null
  let wbHiddenPoll = null
  const wbPollStart = () => {
    if (wbTimer !== null) return
    wbPoll()
    wbTimer = setInterval(wbPoll, 800)
  }
  const wbPollHiddenStart = () => {
    if (wbHiddenPoll !== null) return
    wbHiddenPoll = setInterval(wbPoll, 4000)
  }
  const wbPollHiddenStop = () => {
    if (wbHiddenPoll !== null) {
      clearInterval(wbHiddenPoll)
      wbHiddenPoll = null
    }
  }
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) {
      wbPollHiddenStop()
      if (wbTimer !== null) {
        clearInterval(wbTimer)
        wbTimer = null
      }
      wbPollHiddenStart()
    } else {
      wbPollHiddenStop()
      wbPollStart()
    }
  })
  if (document.hidden) wbPollHiddenStart()
  else wbPollStart()
  return app
}

boot().catch((e) => {
  console.error('Opstarten mislukt:', e)
  // Boot-fouten zijn zonder console onzichtbaar (en doodden de
  // auto-herlaad) — bewaar ze in localStorage voor /__wb_eval.
  try { localStorage.setItem('__wb_boot_error', String(e?.stack || e)) } catch { /* negeren */ }
  $('#save-state').textContent = 'Opstartfout: ' + e.message
})
