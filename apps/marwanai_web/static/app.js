/* MarwanAI R4a foundation — bridge client, theme engine, i18n,
 * component helpers and the component-gallery self-test.
 * All bridge traffic uses Bridge Contract v1 envelopes; the frontend
 * is never a trust boundary — Python validates everything. */

/* ================= Bridge Contract v1 client ================= */
const BRIDGE_V = 1
const DEFAULT_TIMEOUT = 30000
const _pending = new Map()   // id -> {resolve, timer}
const _eventHandlers = new Map() // type -> Set<fn>
let _idCounter = 0

function _newId() {
  _idCounter = (_idCounter + 1) % 0xffffffff
  return `req_${Date.now().toString(36)}_${_idCounter.toString(36)}_${
          Math.random().toString(36).slice(2, 8)}`
}

/* host -> JS event push channel (evaluate_js) */
window.MarwanAI = window.MarwanAI || {}
window.MarwanAI._onEvent = function (env) {
  const set = _eventHandlers.get(env.type)
  if (set) set.forEach(fn => { try { fn(env) } catch (e) {} })
  const wild = _eventHandlers.get('*')
  if (wild) wild.forEach(fn => { try { fn(env) } catch (e) {} })
}
window.MarwanAI.on = function (type, fn) {
  if (!_eventHandlers.has(type)) _eventHandlers.set(type, new Set())
  _eventHandlers.get(type).add(fn)
  return () => _eventHandlers.get(type).delete(fn)
}

function _rawCall(envelope) {
  const api = window.pywebview && window.pywebview.api
  if (!api || typeof api.mwai_call !== 'function') {
    return Promise.reject(new Error('bridge unavailable'))
  }
  return api.mwai_call(envelope)
}

/** call(op, payload?, {session, timeoutMs}) -> Promise<data> */
export function call(op, payload = {}, opts = {}) {
  const id = _newId()
  const env = { v: BRIDGE_V, id, op, session: opts.session || null,
                payload }
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      _pending.delete(id)
      reject(Object.assign(new Error('timeout'),
                           { code: 'TIMEOUT', retryable: true }))
    }, opts.timeoutMs ?? DEFAULT_TIMEOUT)
    _pending.set(id, { resolve, reject, timer })
    _rawCall(env).then(resp => {
      const p = _pending.get(id)
      if (!p) return               // timed out already
      _pending.delete(id)
      clearTimeout(p.timer)
      if (resp && resp.ok) p.resolve(resp.data || {})
      else {
        const e = resp && resp.error || {}
        p.reject(Object.assign(new Error(e.message || 'bridge error'),
                               { code: e.code || 'INTERNAL',
                                 retryable: !!e.retryable }))
      }
    }).catch(err => {
      const p = _pending.get(id)
      if (!p) return
      _pending.delete(id)
      clearTimeout(p.timer)
      p.reject(err)
    })
  })
}

/** cancel a pending request by id (contract chat.cancel op). */
export function cancel(requestId) {
  return call('chat.cancel', { request_id: requestId })
    .catch(() => {})            // idempotent; unknown ids are no-ops
}

export const bridge = { call, cancel, on: window.MarwanAI.on,
                        version: BRIDGE_V }
window.MarwanAI.bridge = bridge

/* ================= i18n ================= */
let LANG = 'nl'
const FALLBACK = {
  nl: { 'marwanai_f.phase': 'R4a foundation',
        'marwanai_f.new_chat': '＋ Nieuw gesprek',
        'marwanai_f.search': 'Zoeken…',
        'marwanai_f.pinned': 'Vastgemaakt',
        'marwanai_f.recents': 'Recent',
        'marwanai_f.sessions_r4b': 'Sessiebeheer komt in R4b',
        'marwanai_f.toggle_theme': 'Thema wisselen',
        'marwanai_f.settings': 'Instellingen',
        'marwanai_f.attach': 'Bijlage',
        'marwanai_f.emoji': 'Emoji',
        'marwanai_f.math': 'Formule',
        'marwanai_f.composer_ph': 'Bericht…',
        'marwanai_f.send': 'Versturen',
        'marwanai_f.cancel': 'Annuleren',
        'marwanai_f.confirm': 'Bevestigen',
        'marwanai_f.dialog_body': 'Componentdemo — dialogs werken met focus trap en Esc.',
        'marwanai_f.g_toast': 'Toast',
        'marwanai_f.g_tokens': 'Design tokens',
        'marwanai_f.g_buttons': 'Buttons',
        'marwanai_f.g_forms': 'Formulieren',
        'marwanai_f.g_cards': 'Kaarten & badges',
        'marwanai_f.g_msgs': 'Bericht-primitieven',
        'marwanai_f.g_overlays': 'Overlays',
        'marwanai_f.g_states': 'Staten',
        'marwanai_f.g_proposal': 'ProposalCard',
        'marwanai_f.g_math': 'Wiskunde',
        'marwanai_f.demo_dialog': 'Demo-dialog',
        'marwanai_f.demo_menu': 'Demo-menu',
        'marwanai_f.demo_toast_ok': 'Operatie geslaagd',
        'marwanai_f.demo_toast_err': 'Er ging iets mis',
        'marwanai_f.bridge_ok': 'Bridge OK',
        'marwanai_f.bridge_fail': 'Bridge niet bereikbaar',
        'marwanai_f.sessions_loaded': '{n} sessies geladen',
        'marwanai_f.provider': 'Provider',
        'marwanai_f.theme_dark': 'Donker',
        'marwanai_f.theme_light': 'Licht',
        'marwanai_f.offline': 'offline',
        'marwanai_f.gd_tokens': 'Semantische tokens — dark/light varianten',
        'marwanai_f.gd_buttons': 'Primary, secondary, ghost, danger, icon',
        'marwanai_f.gd_forms': 'Input, select, textarea, toggle, segmented',
        'marwanai_f.gd_cards': 'Surface cards, badges, chips, pills',
        'marwanai_f.gd_msgs': 'User/assistant anatomy, meta, actions',
        'marwanai_f.gd_overlays': 'Dialog, menu, toast, tooltip',
        'marwanai_f.gd_states': 'Empty, skeleton, error, spinner',
        'marwanai_f.gd_proposal': 'Les/werkblad-voorstel basis',
        'marwanai_f.gd_math': 'Inline/display math, stappen, grafiek',
        /* R4b workspace */
        'marwanai_f.nav_chat': 'Chat',
        'marwanai_f.nav_library': 'Research & Library',
        'marwanai_f.nav_settings': 'Instellingen',
        'marwanai_f.soon': 'Binnenkort',
        'marwanai_f.you': 'Jij',
        'marwanai_f.ai': 'MarwanAI',
        'marwanai_f.copy': 'Kopiëren',
        'marwanai_f.retry': 'Opnieuw',
        'marwanai_f.loading': 'Laden…',
        'marwanai_f.no_sessions': 'Nog geen gesprekken',
        'marwanai_f.empty_title': 'Waarmee kan ik helpen?',
        'marwanai_f.empty_sub': 'Stel een wiskundevraag of vraag lesmateriaal — answers renderen met formules en stappen.',
        'marwanai_f.suggest1': 'Los deze breuk op: 1/2 + 1/3',
        'marwanai_f.suggest2': 'Leg uit wat een afgeleide is',
        'marwanai_f.suggest3': 'Maak een oefening over de stelling van Pythagoras',
        'marwanai_f.suggest4': 'Hoe zorg ik voor differentiatie in de les?',
        'marwanai_f.draft': 'Concept',
        'marwanai_f.msg_unavailable': 'Deze actie is nog niet beschikbaar via de web-interface.',
        'marwanai_f.rename': 'Hernoemen',
        'marwanai_f.delete': 'Verwijderen',
        'marwanai_f.export': 'Exporteren',
        'marwanai_f.pin': 'Vastmaken',
        'marwanai_f.unpin': 'Losmaken',
        'marwanai_f.confirm_delete': 'Gesprek definitief verwijderen?',
        'marwanai_f.delete_irreversible': 'Deze actie kan niet ongedaan worden gemaakt.',
        'marwanai_f.connecting': 'Verbinden…',
        'marwanai_f.busy': 'Er loopt al een antwoord — wacht even af.',
        'marwanai_f.gen_stopped': 'Generatie gestopt.',
        'marwanai_f.send_error': 'Verzenden mislukt',
        'marwanai_f.ai_error': 'AI-antwoord mislukt',
        'marwanai_f.consent_title': 'Cloud-toestemming',
        'marwanai_f.consent_images': 'Bijgevoegde afbeeldingen worden geüpload.',
        'marwanai_f.consent_remember': 'Onthoud deze keuze',
        'marwanai_f.local_only': 'Alleen lokaal',
        'marwanai_f.allow_cloud': 'Toestaan via cloud',
        'marwanai_f.tc_title': 'Toolbevestiging',
        'marwanai_f.tc_tool': 'Tool',
        'marwanai_f.tc_perm': 'Permissie',
        'marwanai_f.tc_level': 'niveau',
        'marwanai_f.tc_mutates': 'muteert document',
        'marwanai_f.tc_args': 'Argumenten',
        'marwanai_f.settings_appearance': 'Weergave',
        'marwanai_f.settings_language': 'Taal',
        'marwanai_f.settings_chat': 'Chat & provider',
        'marwanai_f.settings_about': 'Over',
        'marwanai_f.theme': 'Thema',
        'marwanai_f.theme_dark': 'Donker',
        'marwanai_f.theme_light': 'Licht',
        'marwanai_f.motion': 'Animaties',
        'marwanai_f.motion_on': 'Aan',
        'marwanai_f.motion_off': 'Uit',
        'marwanai_f.provider_mode': 'Provider-modus',
        'marwanai_f.cloud_model': 'Cloud-model',
        'marwanai_f.bridge_version': 'Bridge-contract',
        'marwanai_f.rl_title': 'Research & Library',
        'marwanai_f.rl_sub': 'Verkenning van AI-mogelijkheden — alleen-lezen weergave; beheer en downloads blijven in de desktop-app.',
        'marwanai_f.rl_catalog': 'Candidate catalogus',
        'marwanai_f.rl_host': 'Host-profiel',
        'marwanai_f.rl_ollama': 'Lokale Ollama',
        'marwanai_f.rl_approved': 'Goedgekeurd',
        'marwanai_f.rl_pending': 'In review',
        'marwanai_f.rl_none': 'Nog geen kandidaten in de catalogus.',
        'marwanai_f.rl_note': 'Alleen-lezen weergave. GitHub-onderzoek, goedkeuring en staging blijven beheerde desktop-acties.',
        'marwanai_f.arch': 'Architectuur',
        'marwanai_f.ram': 'Beschikbaar RAM',
        'marwanai_f.storage': 'Vrije opslag',
        'marwanai_f.models': 'Modellen',
        'marwanai_f.rl_offline': 'Ollama offline',
        'marwanai_f.math_inline': 'Inline',
        'marwanai_f.math_display': 'Display',
        'marwanai_f.math_add': 'Toevoegen',
        'marwanai_f.math_title': 'Formule invoegen',
        'marwanai_f.attach_soon': 'Bijlagen komen in R4c',
        'marwanai_f.verified': 'geverifieerd',
        'marwanai_f.ai_generated': 'AI-gegenereerd',
        'marwanai_f.attachments': 'Bijlagen',
        'marwanai_f.session_load_error': 'Conversatie kon niet worden geladen.',
        'marwanai_f.sessions_error': 'Sessielijst kon niet worden geladen.',
        'marwanai_f.search_sessions': 'Zoek gesprekken…',
        /* R4d */
        'marwanai_f.attach': 'Bijlage toevoegen',
        'marwanai_f.att_remove': 'Verwijderen',
        'marwanai_f.att_rejected': '{n} bestand(en) geweigerd — niet ondersteund of te groot.',
        'marwanai_f.att_error': 'Bijlagen konden niet worden geladen.',
        'marwanai_f.regenerate': 'Opnieuw genereren',
        'marwanai_f.action_error': 'Actie mislukt',
        'marwanai_f.variant': 'Variant {n}',
        'marwanai_f.provider_local': 'Lokaal',
        'marwanai_f.provider_auto': 'Automatisch',
        'marwanai_f.provider_cloud': 'Cloud',
        'marwanai_f.discover_models': 'Ontdek cloudmodellen',
        'marwanai_f.discover_running': 'Modelontdekking loopt…',
        'marwanai_f.discover_done': 'Modellijst bijgewerkt.',
        'marwanai_f.discover_error': 'Ontdekking mislukt',
        'marwanai_f.provider_saved': 'Providerinstelling opgeslagen.',
        'marwanai_f.consent_remembered': 'Cloud-toestemming onthouden',
        'marwanai_f.consent_ask': 'Cloud-toestemming wordt gevraagd',
        'marwanai_f.consent_implicit': 'Stilzwijgende toestemming actief',
        'marwanai_f.free_tier_on': 'Gratis tier afdwinging aan',
        'marwanai_f.free_tier_off': 'Gratis tier afdwinging UIT',
        'marwanai_f.rl_search_ph': 'Zoek GitHub-projecten…',
        'marwanai_f.rl_search': 'Zoeken',
        'marwanai_f.rl_need_query': 'Voer een zoekterm in.',
        'marwanai_f.rl_searching': 'GitHub doorzoeken…',
        'marwanai_f.rl_found': 'resultaten',
        'marwanai_f.rl_loading': 'Laden…',
        'marwanai_f.rl_review_only': 'Alleen-lezen — geen mutaties.',
        'marwanai_f.rl_done': 'Actie voltooid.',
        'marwanai_f.rl_error': 'Lab-actie mislukt',
        'marwanai_f.rl_confirm_pending': 'Wacht op bevestiging…',
        'marwanai_f.rl_approve': 'Goedkeuren',
        'marwanai_f.rl_unapprove': 'Intrekken',
        'marwanai_f.rl_readme': 'README',
        'marwanai_f.rl_releases': 'Releases',
        'marwanai_f.rl_stage': 'Staging manifest',
        'marwanai_f.rl_action': 'Lab-actie',
        'marwanai_f.rl_readme_title': 'README',
        'marwanai_f.rl_releases_title': 'Releases',
        'marwanai_f.lab_confirm_title': 'Lab-bevestiging',
        'marwanai_f.lab_confirm_yes': 'Bevestigen',
        'marwanai_f.lab_confirm_no': 'Annuleren',
        /* R4e final UX */
        'marwanai_f.copied': 'Gekopieerd',
        'marwanai_f.msgs': 'berichten',
        'marwanai_f.today': 'Vandaag',
        'marwanai_f.week_ago': 'Vorige 7 dagen',
        'marwanai_f.older': 'Ouder',
        'marwanai_f.math_source': 'LaTeX-bron',
        'marwanai_f.rl_search_results': 'Zoekresultaten',
        'marwanai_f.rl_back': '← Terug naar catalogus' },
  en: { 'marwanai_f.phase': 'R4a foundation',
        'marwanai_f.new_chat': '+ New chat',
        'marwanai_f.search': 'Search…',
        'marwanai_f.pinned': 'Pinned',
        'marwanai_f.recents': 'Recent',
        'marwanai_f.sessions_r4b': 'Session management lands in R4b',
        'marwanai_f.toggle_theme': 'Toggle theme',
        'marwanai_f.settings': 'Settings',
        'marwanai_f.attach': 'Attach',
        'marwanai_f.emoji': 'Emoji',
        'marwanai_f.math': 'Formula',
        'marwanai_f.composer_ph': 'Message…',
        'marwanai_f.send': 'Send',
        'marwanai_f.cancel': 'Cancel',
        'marwanai_f.confirm': 'Confirm',
        'marwanai_f.dialog_body': 'Component demo — dialogs trap focus and close on Esc.',
        'marwanai_f.g_toast': 'Toast',
        'marwanai_f.g_tokens': 'Design tokens',
        'marwanai_f.g_buttons': 'Buttons',
        'marwanai_f.g_forms': 'Forms',
        'marwanai_f.g_cards': 'Cards & badges',
        'marwanai_f.g_msgs': 'Message primitives',
        'marwanai_f.g_overlays': 'Overlays',
        'marwanai_f.g_states': 'States',
        'marwanai_f.g_proposal': 'ProposalCard',
        'marwanai_f.g_math': 'Mathematics',
        'marwanai_f.demo_dialog': 'Demo dialog',
        'marwanai_f.demo_menu': 'Demo menu',
        'marwanai_f.demo_toast_ok': 'Operation succeeded',
        'marwanai_f.demo_toast_err': 'Something went wrong',
        'marwanai_f.bridge_ok': 'Bridge OK',
        'marwanai_f.bridge_fail': 'Bridge unavailable',
        'marwanai_f.sessions_loaded': '{n} sessions loaded',
        'marwanai_f.provider': 'Provider',
        'marwanai_f.theme_dark': 'Dark',
        'marwanai_f.theme_light': 'Light',
        'marwanai_f.offline': 'offline',
        'marwanai_f.gd_tokens': 'Semantic tokens — dark/light variants',
        'marwanai_f.gd_buttons': 'Primary, secondary, ghost, danger, icon',
        'marwanai_f.gd_forms': 'Input, select, textarea, toggle, segmented',
        'marwanai_f.gd_cards': 'Surface cards, badges, chips, pills',
        'marwanai_f.gd_msgs': 'User/assistant anatomy, meta, actions',
        'marwanai_f.gd_overlays': 'Dialog, menu, toast, tooltip',
        'marwanai_f.gd_states': 'Empty, skeleton, error, spinner',
        'marwanai_f.gd_proposal': 'Lesson/worksheet proposal basis',
        'marwanai_f.gd_math': 'Inline/display math, steps, graph',
        /* R4b workspace */
        'marwanai_f.nav_chat': 'Chat',
        'marwanai_f.nav_library': 'Research & Library',
        'marwanai_f.nav_settings': 'Settings',
        'marwanai_f.soon': 'Soon',
        'marwanai_f.you': 'You',
        'marwanai_f.ai': 'MarwanAI',
        'marwanai_f.copy': 'Copy',
        'marwanai_f.retry': 'Retry',
        'marwanai_f.loading': 'Loading…',
        'marwanai_f.no_sessions': 'No conversations yet',
        'marwanai_f.empty_title': 'How can I help?',
        'marwanai_f.empty_sub': 'Ask a math question or request lesson material — answers render with formulas and steps.',
        'marwanai_f.suggest1': 'Solve this fraction: 1/2 + 1/3',
        'marwanai_f.suggest2': 'Explain what a derivative is',
        'marwanai_f.suggest3': 'Create an exercise on the Pythagorean theorem',
        'marwanai_f.suggest4': 'How do I differentiate in class?',
        'marwanai_f.draft': 'Draft',
        'marwanai_f.msg_unavailable': 'This action is not yet available via the web interface.',
        'marwanai_f.rename': 'Rename',
        'marwanai_f.delete': 'Delete',
        'marwanai_f.export': 'Export',
        'marwanai_f.pin': 'Pin',
        'marwanai_f.unpin': 'Unpin',
        'marwanai_f.confirm_delete': 'Permanently delete this conversation?',
        'marwanai_f.delete_irreversible': 'This action cannot be undone.',
        'marwanai_f.connecting': 'Connecting…',
        'marwanai_f.busy': 'A response is already running — please wait.',
        'marwanai_f.gen_stopped': 'Generation stopped.',
        'marwanai_f.send_error': 'Send failed',
        'marwanai_f.ai_error': 'AI response failed',
        'marwanai_f.consent_title': 'Cloud consent',
        'marwanai_f.consent_images': 'Attached images will be uploaded.',
        'marwanai_f.consent_remember': 'Remember this choice',
        'marwanai_f.local_only': 'Local only',
        'marwanai_f.allow_cloud': 'Allow via cloud',
        'marwanai_f.tc_title': 'Tool confirmation',
        'marwanai_f.tc_tool': 'Tool',
        'marwanai_f.tc_perm': 'Permission',
        'marwanai_f.tc_level': 'level',
        'marwanai_f.tc_mutates': 'mutates document',
        'marwanai_f.tc_args': 'Arguments',
        'marwanai_f.settings_appearance': 'Appearance',
        'marwanai_f.settings_language': 'Language',
        'marwanai_f.settings_chat': 'Chat & provider',
        'marwanai_f.settings_about': 'About',
        'marwanai_f.theme': 'Theme',
        'marwanai_f.theme_dark': 'Dark',
        'marwanai_f.theme_light': 'Light',
        'marwanai_f.motion': 'Animations',
        'marwanai_f.motion_on': 'On',
        'marwanai_f.motion_off': 'Off',
        'marwanai_f.provider_mode': 'Provider mode',
        'marwanai_f.cloud_model': 'Cloud model',
        'marwanai_f.bridge_version': 'Bridge contract',
        'marwanai_f.rl_title': 'Research & Library',
        'marwanai_f.rl_sub': 'Explore AI capabilities — read-only view; management and downloads stay in the desktop app.',
        'marwanai_f.rl_catalog': 'Candidate catalog',
        'marwanai_f.rl_host': 'Host profile',
        'marwanai_f.rl_ollama': 'Local Ollama',
        'marwanai_f.rl_approved': 'Approved',
        'marwanai_f.rl_pending': 'In review',
        'marwanai_f.rl_none': 'No candidates in the catalog yet.',
        'marwanai_f.rl_note': 'Read-only view. GitHub research, approval and staging remain managed desktop actions.',
        'marwanai_f.arch': 'Architecture',
        'marwanai_f.ram': 'Available RAM',
        'marwanai_f.storage': 'Free storage',
        'marwanai_f.models': 'Models',
        'marwanai_f.rl_offline': 'Ollama offline',
        'marwanai_f.math_inline': 'Inline',
        'marwanai_f.math_display': 'Display',
        'marwanai_f.math_add': 'Insert',
        'marwanai_f.math_title': 'Insert formula',
        'marwanai_f.attach_soon': 'Attachments arrive in R4c',
        'marwanai_f.verified': 'verified',
        'marwanai_f.ai_generated': 'AI-generated',
        'marwanai_f.attachments': 'Attachments',
        'marwanai_f.session_load_error': 'Conversation could not be loaded.',
        'marwanai_f.sessions_error': 'Session list could not be loaded.',
        'marwanai_f.search_sessions': 'Search conversations…',
        /* R4d */
        'marwanai_f.attach': 'Attach files',
        'marwanai_f.att_remove': 'Remove',
        'marwanai_f.att_rejected': '{n} file(s) rejected — unsupported type or too large.',
        'marwanai_f.att_error': 'Could not load attachments.',
        'marwanai_f.regenerate': 'Regenerate',
        'marwanai_f.action_error': 'Action failed',
        'marwanai_f.variant': 'Variant {n}',
        'marwanai_f.provider_local': 'Local',
        'marwanai_f.provider_auto': 'Auto',
        'marwanai_f.provider_cloud': 'Cloud',
        'marwanai_f.discover_models': 'Discover cloud models',
        'marwanai_f.discover_running': 'Model discovery running…',
        'marwanai_f.discover_done': 'Model list refreshed.',
        'marwanai_f.discover_error': 'Discovery failed',
        'marwanai_f.provider_saved': 'Provider setting saved.',
        'marwanai_f.consent_remembered': 'Cloud consent remembered',
        'marwanai_f.consent_ask': 'Cloud consent is requested',
        'marwanai_f.consent_implicit': 'Implicit consent active',
        'marwanai_f.free_tier_on': 'Free-tier enforcement on',
        'marwanai_f.free_tier_off': 'Free-tier enforcement OFF',
        'marwanai_f.rl_search_ph': 'Search GitHub projects…',
        'marwanai_f.rl_search': 'Search',
        'marwanai_f.rl_need_query': 'Enter a search term.',
        'marwanai_f.rl_searching': 'Searching GitHub…',
        'marwanai_f.rl_found': 'results',
        'marwanai_f.rl_loading': 'Loading…',
        'marwanai_f.rl_review_only': 'Read-only — no mutations.',
        'marwanai_f.rl_done': 'Action completed.',
        'marwanai_f.rl_error': 'Lab action failed',
        'marwanai_f.rl_confirm_pending': 'Awaiting confirmation…',
        'marwanai_f.rl_approve': 'Approve',
        'marwanai_f.rl_unapprove': 'Unapprove',
        'marwanai_f.rl_readme': 'README',
        'marwanai_f.rl_releases': 'Releases',
        'marwanai_f.rl_stage': 'Stage manifest',
        'marwanai_f.rl_action': 'Lab action',
        'marwanai_f.rl_readme_title': 'README',
        'marwanai_f.rl_releases_title': 'Releases',
        'marwanai_f.lab_confirm_title': 'Lab confirmation',
        'marwanai_f.lab_confirm_yes': 'Confirm',
        'marwanai_f.lab_confirm_no': 'Cancel',
        /* R4e final UX */
        'marwanai_f.copied': 'Copied',
        'marwanai_f.msgs': 'messages',
        'marwanai_f.today': 'Today',
        'marwanai_f.week_ago': 'Previous 7 days',
        'marwanai_f.older': 'Older',
        'marwanai_f.math_source': 'LaTeX source',
        'marwanai_f.rl_search_results': 'Search results',
        'marwanai_f.rl_back': '← Back to catalog' },
}

export function getLang() { return LANG }
export function setLang(v) { LANG = v }

export function t(key, vars) {
  const cat = window.__MARWANA_I18N__ || {}
  let s = cat[key] || (FALLBACK[LANG] || FALLBACK.nl)[key] || key
  if (vars) for (const k in vars) s = s.replaceAll(`{${k}}`, vars[k])
  return s
}

export function applyI18n(root = document) {
  root.querySelectorAll('[data-i18n]').forEach(el => {
    el.textContent = t(el.dataset.i18n)
  })
  root.querySelectorAll('[data-i18n-ph]').forEach(el => {
    el.placeholder = t(el.dataset.i18nPh)
  })
  document.documentElement.lang = LANG
}

/* ================= theme engine ================= */
const THEME_KEY = 'marwanai_theme'
export function getTheme() {
  return localStorage.getItem(THEME_KEY) || 'dark'
}
export function setTheme(theme) {
  document.documentElement.dataset.theme = theme
  localStorage.setItem(THEME_KEY, theme)
  window.MarwanAI.bridge && window.MarwanAI.bridge
    .call('config.set', { key: 'marwanai_theme_ui', value: theme })
    .catch(() => {})   // config.set is R4b+; localStorage is the
                       // foundation persistence until then
}

/* ================= component helpers ================= */

/* toast */
export function toast(msg, kind = '') {
  const wrap = document.getElementById('toasts')
  const el = document.createElement('div')
  el.className = `mw-toast ${kind ? 'mw-toast--' + kind : ''}`
  el.textContent = msg
  wrap.appendChild(el)
  setTimeout(() => { el.style.opacity = '0';
    el.style.transition = 'opacity .3s';
    setTimeout(() => el.remove(), 320) }, 3600)
}

/* dialog */
export function openDialog(el) {
  el.hidden = false
  el._prevFocus = document.activeElement   // BUGFIX-01: focus terug
  const first = el.querySelector('button, [href], input, select, textarea')
  first && first.focus()
  const onKey = (e) => {
    if (e.key === 'Escape') { closeDialog(el); return }
    if (e.key === 'Tab') {
      const f = [...el.querySelectorAll(
        'button, [href], input, select, textarea, [tabindex]')]
        .filter(x => !x.disabled && x.offsetParent)
      if (!f.length) return
      const i = f.indexOf(document.activeElement)
      if (e.shiftKey && i <= 0) { f[f.length - 1].focus(); e.preventDefault() }
      else if (!e.shiftKey && i === f.length - 1) {
        f[0].focus(); e.preventDefault() }
    }
  }
  el._onKey = onKey
  document.addEventListener('keydown', onKey)
}
export function closeDialog(el) {
  el.hidden = true
  if (el._onKey) document.removeEventListener('keydown', el._onKey)
  const prev = el._prevFocus
  el._prevFocus = null
  if (prev && prev.isConnected && typeof prev.focus === 'function') {
    try { prev.focus() } catch (e) { /* focus restore is best-effort */ }
  }
}

/* context menu (anchored) */
export function openMenu(x, y, items) {
  closeMenus()
  const menu = document.createElement('div')
  menu.className = 'mw-menu'
  menu.setAttribute('role', 'menu')
  items.forEach(it => {
    if (it === '-') {
      const s = document.createElement('div')
      s.className = 'mw-menu__sep'; menu.appendChild(s); return
    }
    const b = document.createElement('button')
    b.className = 'mw-menu__item' + (it.danger ? ' mw-menu__item--danger' : '')
    b.setAttribute('role', 'menuitem')
    b.innerHTML = `<span>${it.label}</span>` +
      (it.kbd ? `<span class="kbd">${it.kbd}</span>` : '')
    b.onclick = () => { closeMenus(); it.onClick && it.onClick() }
    menu.appendChild(b)
  })
  document.body.appendChild(menu)
  const r = menu.getBoundingClientRect()
  menu.style.left = Math.min(x, innerWidth - r.width - 8) + 'px'
  menu.style.top = Math.min(y, innerHeight - r.height - 8) + 'px'
  setTimeout(() => document.addEventListener('pointerdown', _menuOutside,
    { once: true }), 0)
  return menu
}
function _menuOutside(e) {
  if (!e.target.closest('.mw-menu')) closeMenus()
}
export function closeMenus() {
  document.querySelectorAll('.mw-menu').forEach(m => m.remove())
}

/* tooltip (data-tip attr, 400ms delay) */
const _tip = document.createElement('div')
_tip.className = 'mw-tooltip'; _tip.hidden = true
document.getElementById('tooltip-root').appendChild(_tip)
let _tipTimer = null
document.addEventListener('pointerover', e => {
  const el = e.target.closest('[data-tip]')
  clearTimeout(_tipTimer)
  if (!el) { _tip.hidden = true; return }
  _tipTimer = setTimeout(() => {
    _tip.textContent = t(el.dataset.tip)
    _tip.hidden = false
    const r = el.getBoundingClientRect()
    _tip.style.left = (r.left + r.width / 2 - _tip.offsetWidth / 2) + 'px'
    _tip.style.top = (r.top - _tip.offsetHeight - 6) + 'px'
  }, 400)
})
document.addEventListener('pointerout', e => {
  if (e.target.closest('[data-tip]')) { clearTimeout(_tipTimer); _tip.hidden = true }
})

/* tabs */
export function tabs(el, items, onPick) {
  el.className = 'mw-tabs'; el.setAttribute('role', 'tablist')
  items.forEach(([id, label], i) => {
    const b = document.createElement('button')
    b.textContent = label; b.setAttribute('role', 'tab')
    b.setAttribute('aria-selected', i === 0 ? 'true' : 'false')
    b.onclick = () => {
      el.querySelectorAll('button').forEach(x =>
        x.setAttribute('aria-selected', 'false'))
      b.setAttribute('aria-selected', 'true')
      onPick && onPick(id)
    }
    el.appendChild(b)
  })
}

/* ================= gallery ================= */
const G = document.getElementById('gallery')

function section(key, descKey, html) {
  const s = document.createElement('section')
  s.className = 'mw-section'
  s.innerHTML = `<h2>${t('marwanai_f.g_' + key)}</h2>` +
    `<p class="desc">${t('marwanai_f.gd_' + descKey)}</p>` + html
  G.appendChild(s)
}

function buildGallery() {
  G.innerHTML = ''
  /* tokens */
  section('tokens', 'tokens', `<div class="mw-grid" id="swatches"></div>`)
  const sw = document.getElementById('swatches')
  const names = ['bg','bg-subtle','surface','surface-raised','surface-hover',
    'border','border-strong','text','text-secondary','text-muted',
    'accent','accent-strong','success','warning','danger','ai-tint']
  names.forEach(n => {
    const d = document.createElement('div')
    d.innerHTML = `<div class="mw-swatch" style="background:var(--${n})"></div>` +
      `<div style="font-size:var(--fs-micro);color:var(--text-muted);margin-top:4px">--${n}</div>`
    sw.appendChild(d)
  })

  /* buttons */
  section('buttons', 'buttons', `<div class="mw-row">
    <button class="mw-btn mw-btn--primary">Primary</button>
    <button class="mw-btn mw-btn--secondary">Secondary</button>
    <button class="mw-btn mw-btn--ghost">Ghost</button>
    <button class="mw-btn mw-btn--danger">Danger</button>
    <button class="mw-btn mw-btn--primary" disabled>Disabled</button>
    <button class="mw-btn mw-btn--primary mw-btn--sm">Small</button>
    <button class="mw-iconbtn" data-tip="marwanai_f.attach"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="m21.4 11.05-9.19 9.19a6 6 0 0 1-8.49-8.49l8.57-8.57A4 4 0 1 1 18 8.84l-8.59 8.57a2 2 0 0 1-2.83-2.83l8.49-8.48"/></svg></button>
    <button class="mw-iconbtn mw-iconbtn--active" aria-label="active"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 2l2.4 6.9H21l-5.4 4.2 2 7.1-5.6-4.3-5.6 4.3 2-7.1L3 8.9h6.6z"/></svg></button>
  </div>`)

  /* forms */
  section('forms', 'forms', `<div class="mw-card">
    <div class="mw-row" style="gap:var(--s4)">
      <label class="mw-field" style="flex:1"><span class="mw-label">Text</span>
        <input class="mw-input" placeholder="…"></label>
      <label class="mw-field"><span class="mw-label">Select</span>
        <select class="mw-select"><option>A</option><option>B</option></select></label>
      <label class="mw-field"><span class="mw-label">Toggle</span>
        <button class="mw-toggle" role="switch" aria-checked="false"
          onclick="this.setAttribute('aria-checked', this.getAttribute('aria-checked')==='true'?'false':'true')"></button></label>
    </div>
    <div class="mw-row">
      <div class="mw-segmented" id="seg">
        <button aria-pressed="true">Local</button>
        <button aria-pressed="false">Hybrid</button>
        <button aria-pressed="false">Cloud</button>
      </div>
      <label class="mw-check"><input type="checkbox"> Optie</label>
    </div>
    <textarea class="mw-textarea" placeholder="Multiline…"></textarea>
  </div>`)
  document.querySelectorAll('#seg button').forEach(b =>
    b.onclick = () => document.querySelectorAll('#seg button').forEach(x =>
      x.setAttribute('aria-pressed', x === b ? 'true' : 'false')))

  /* cards & badges */
  section('cards', 'cards', `<div class="mw-grid">
    <div class="mw-card"><h3>Card</h3><p style="margin:0;font-size:var(--fs-small);color:var(--text-secondary)">Surface + hairline border.</p></div>
    <div class="mw-card mw-card--raised"><h3>Raised</h3><p style="margin:0;font-size:var(--fs-small);color:var(--text-secondary)">Popover elevation.</p></div>
    <div>
      <div class="mw-row"><span class="mw-badge">Default</span>
        <span class="mw-badge mw-badge--accent">Accent</span>
        <span class="mw-badge mw-badge--success">Verified</span>
        <span class="mw-badge mw-badge--warning">AI-generated</span>
        <span class="mw-badge mw-badge--danger">Error</span></div>
      <div class="mw-row"><span class="mw-chip">chip ×<button>✕</button></span>
        <span class="mw-pill"><span class="dot"></span> local_only</span>
        <span class="mw-pill"><span class="dot dot--warn"></span> hybrid_auto</span>
        <span class="mw-pill"><span class="dot dot--off"></span> offline</span></div>
    </div>
  </div>`)

  /* messages */
  section('msgs', 'msgs', `<div class="mw-card">
    <div class="mw-msg mw-msg--user"><div class="mw-msg-meta">Jij · 12:04</div>
      <div class="mw-user-msg">Hoe reken ik $\\frac{1}{2}+\\frac{1}{3}$ uit?</div>
      <div class="mw-msg-actions"><button class="mw-iconbtn" data-tip="copy"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h10"/></svg></button></div>
    </div>
    <div class="mw-msg mw-msg--ai"><div class="mw-msg-meta">MarwanAI
      <span class="mw-badge mw-badge--success">verified</span></div>
      <div class="mw-ai-msg">Optellen van breuken:
        $$\\frac{1}{2}+\\frac{1}{3}=\\frac{3}{6}+\\frac{2}{6}=\\frac{5}{6}$$</div>
      <div class="mw-warn-strip">ai_generated — docent controleert</div>
      <div class="mw-msg-actions"><button class="mw-iconbtn"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h10"/></svg></button>
        <button class="mw-iconbtn"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 12a9 9 0 1 1-3-6.7"/><path d="M21 3v6h-6"/></svg></button></div>
    </div>
  </div>`)

  /* overlays */
  section('overlays', 'overlays', `<div class="mw-row">
    <button class="mw-btn mw-btn--secondary" id="btn-dialog">Dialog</button>
    <button class="mw-btn mw-btn--secondary" id="btn-menu">Context menu</button>
    <button class="mw-btn mw-btn--secondary" id="btn-toast-ok">Toast ✓</button>
    <button class="mw-btn mw-btn--secondary" id="btn-toast-err">Toast ✕</button>
  </div>`)
  document.getElementById('btn-dialog').onclick = () =>
    openDialog(document.getElementById('demo-dialog'))
  document.getElementById('demo-dialog').querySelectorAll('[data-close]')
    .forEach(b => b.onclick = () => closeDialog(document.getElementById('demo-dialog')))
  document.getElementById('btn-menu').onclick = (e) => {
    const r = e.target.getBoundingClientRect()
    openMenu(r.left, r.bottom + 6, [
      { label: 'Item 1', kbd: 'Ctrl+1', onClick: () => toast('Item 1') },
      { label: 'Item 2', onClick: () => toast('Item 2') },
      '-',
      { label: 'Verwijderen', danger: true, onClick: () => toast('Verwijderd', 'error') },
    ])
  }
  document.getElementById('btn-toast-ok').onclick = () =>
    toast(t('marwanai_f.demo_toast_ok'), 'success')
  document.getElementById('btn-toast-err').onclick = () =>
    toast(t('marwanai_f.demo_toast_err'), 'error')

  /* states */
  section('states', 'states', `<div class="mw-grid">
    <div class="mw-card"><div class="mw-empty" style="padding:var(--s4)">
      <div class="ico">◌</div><h3>Empty state</h3>
      <p>Niets hier — elegante placeholder.</p>
      <button class="mw-btn mw-btn--primary mw-btn--sm">Actie</button></div></div>
    <div class="mw-card"><div class="mw-skel" style="height:14px;width:80%;margin-bottom:8px"></div>
      <div class="mw-skel" style="height:14px;width:60%"></div>
      <div class="mw-skel" style="height:14px;width:70%"></div></div>
    <div class="mw-card"><div class="mw-error-card"><span>⚠</span>
      <div class="msg">Provider offline — local_only actief.
        <div style="margin-top:6px"><button class="mw-btn mw-btn--secondary mw-btn--sm">Opnieuw</button></div></div></div></div>
    <div class="mw-card"><div class="mw-spinner"></div>
      <span style="margin-left:8px;font-size:var(--fs-small);color:var(--text-secondary)">Laden…</span></div>
  </div>`)

  /* proposal */
  section('proposal', 'proposal', `<div class="mw-proposal" style="max-width:560px">
    <div class="mw-proposal__head">
      <span class="kind">LESVOORSTEL</span>
      <span class="mw-badge mw-badge--success">verified</span>
      <span class="mw-badge mw-badge--warning">AI-gegenereerd</span>
    </div>
    <div class="mw-proposal__body">
      <strong>Les: Oppervlakte en inhoud</strong>
      <div class="mw-proposal__params">wiskunde · havo 3 · 45 min · 9 p.</div>
      <p style="font-size:var(--fs-small);color:var(--text-secondary);margin:var(--s2) 0 0">
        Lesopzet met geverifieerde oefenstof, worked examples en differentiatie.</p>
    </div>
    <div class="mw-proposal__actions">
      <button class="mw-btn mw-btn--primary mw-btn--sm">Open Whiteboard</button>
      <button class="mw-btn mw-btn--secondary mw-btn--sm">Math Studio</button>
      <button class="mw-btn mw-btn--ghost mw-btn--sm">Verwerp</button>
    </div>
  </div>`)

  /* math */
  section('math', 'math', `<div class="mw-card">
    <p style="margin-top:0">Inline: <span class="mw-math-inline">\frac{a+b}{c-d}</span>
       en <span class="mw-math-inline">e^{i\pi}+1=0</span></p>
    <span class="mw-math-display">\int_0^1 x^2\,dx = \frac{1}{3}</span>
    <div class="mw-formula-step"><span class="mw-badge mw-badge--accent">Stap 1</span>
      <div style="margin-top:4px">Bepaal de gemene noemer van
        <span class="mw-math-inline">\frac{1}{2}+\frac{1}{3}</span></div></div>
    <div class="mw-graph">📈<span class="cap">y = x² — GraphContainer (R4c)</span></div>
  </div>`)
}

/* ================= boot =================
 * The component gallery only boots on the R4a dev page (#gallery).
 * The R4b workspace (#workspace) boots via workspace.js instead. */
const IS_GALLERY = !!document.getElementById('gallery')
if (IS_GALLERY) {
document.documentElement.dataset.theme = getTheme()
const langSel = document.getElementById('sel-lang')
langSel.value = LANG
langSel.onchange = async () => {
  LANG = langSel.value
  try {
    const p = await bridge.call('i18n.get', { lang: LANG })
    if (p && p.translations) window.__MARWANA_I18N__ = p.translations
  } catch (e) {}
  applyI18n(); buildGallery()
}
document.getElementById('btn-theme').onclick = () =>
  setTheme(getTheme() === 'dark' ? 'light' : 'dark')
document.getElementById('btn-settings').onclick = () =>
  toast('Settings → R4d', 'success')
document.getElementById('btn-fx').onclick = () => {
  const bar = document.getElementById('mathbar')
  bar.hidden = !bar.hidden
  bar.querySelector('.mw-iconbtn, button')?.focus?.()
}
document.getElementById('btn-send').onclick = async () => {
  const inp = document.getElementById('composer-input')
  const text = inp.value.trim()
  if (!text) return
  inp.value = ''
  toast(`${t('marwanai_f.send')}: ${text.slice(0, 40)}… — chat.send is R4b`, 'success')
}

/* provider pill via bridge provider.state (read-only) */
async function refreshPill() {
  const el = document.getElementById('pill-text')
  const dot = document.querySelector('#provider-pill .dot')
  try {
    const s = await bridge.call('provider.state')
    el.textContent = `${s.provider_mode} · ${s.cloud_model || 'local'}`
    dot.className = 'dot' + (s.provider_mode === 'local_only' ? ' dot--off' : '')
  } catch (e) {
    el.textContent = t('marwanai_f.offline')
    dot.className = 'dot dot--off'
  }
}

/* session count via bridge session.list (read-only proof) */
async function refreshSessions() {
  try {
    const d = await bridge.call('session.list', { query: '' })
    const n = (d.sessions || []).length
    const lbl = document.querySelector('.mw-navgroup:last-child .mw-navlabel')
    // small badge next to Recents label
    let badge = document.getElementById('sess-count')
    if (!badge) {
      badge = document.createElement('span')
      badge.id = 'sess-count'; badge.className = 'mw-badge'
      badge.style.marginLeft = '6px'
      lbl.parentElement.querySelector('.mw-navlabel')
        .appendChild(badge)
    }
    badge.textContent = t('marwanai_f.sessions_loaded', { n })
  } catch (e) { /* bridge down — gallery still works */ }
}

buildGallery()
applyI18n()
refreshPill()
refreshSessions()
}

/* ================= foundation self-test ================= */
window.__foundation_results = null
if (IS_GALLERY) window.__foundation_selftest = async function () {
  const R = {}
  const sleep = ms => new Promise(r => setTimeout(r, ms))
  try {
    // 1. bridge roundtrip
    const pong = await bridge.call('lifecycle.ping')
    R.ping = (pong && pong.pong) ? 'PASS' : 'FAIL'

    // 2. read-only ops
    try {
      const ss = await bridge.call('session.list', {})
      R.session_list = Array.isArray(ss.sessions) ? 'PASS' : 'FAIL'
    } catch (e) { R.session_list = `FAIL:${e.code || e}` }
    try {
      const i18n = await bridge.call('i18n.get', { lang: 'en' })
      R.i18n_get = (i18n && i18n.language === 'en') ? 'PASS' : 'FAIL'
    } catch (e) { R.i18n_get = `FAIL:${e.code || e}` }
    try {
      const ps = await bridge.call('provider.state')
      R.provider_state = (ps && ps.provider_mode) ? 'PASS' : 'FAIL'
    } catch (e) { R.provider_state = `FAIL:${e.code || e}` }
    try {
      const cg = await bridge.call('config.get',
        { key: 'ai.chat_font_size' })
      R.config_get = ('value' in cg) ? 'PASS' : 'FAIL'
    } catch (e) { R.config_get = `FAIL:${e.code || e}` }

    // 3. contract ops honestly unavailable
    try {
      await bridge.call('chat.send', { text: 'x' })
      R.chat_send_gate = 'FAIL:no-error'
    } catch (e) {
      R.chat_send_gate = (e.code === 'OP_NOT_AVAILABLE') ? 'PASS' :
        `FAIL:${e.code}`
    }
    try {
      await bridge.call('session.delete', { id: 'x' })
      R.session_delete_gate = 'FAIL:no-error'
    } catch (e) {
      R.session_delete_gate = (e.code === 'OP_NOT_AVAILABLE') ? 'PASS' :
        `FAIL:${e.code}`
    }

    // 4. validation
    try {
      await bridge.call('config.get', { key: 'ai.cloud_api_key' })
      R.config_allowlist = 'FAIL:secret-readable'
    } catch (e) {
      R.config_allowlist = (e.code === 'VALIDATION' ||
        e.code === 'OP_NOT_AVAILABLE') ? 'PASS' : `FAIL:${e.code}`
    }

    // 5. unknown op
    try {
      await bridge.call('bogus.op', {})
      R.unknown_op = 'FAIL:no-error'
    } catch (e) {
      R.unknown_op = (e.code === 'UNKNOWN_OP' ||
        e.code === 'OP_NOT_AVAILABLE') ? 'PASS' : `FAIL:${e.code}`
    }

    // 6. DOM: tokens present both themes
    const cs = getComputedStyle(document.documentElement)
    R.token_bg_dark = cs.getPropertyValue('--bg').trim() === '#0D1014'
    document.documentElement.dataset.theme = 'light'
    await sleep(30)
    const csl = getComputedStyle(document.documentElement)
    R.token_bg_light = csl.getPropertyValue('--bg').trim() === '#F6F7F9'
    document.documentElement.dataset.theme = 'dark'
    R.theme_toggle = (R.token_bg_dark && R.token_bg_light) ? 'PASS' : 'FAIL'

    // 7. components rendered
    R.components = {
      buttons: document.querySelectorAll('.mw-btn').length,
      badges: document.querySelectorAll('.mw-badge').length,
      cards: document.querySelectorAll('.mw-card').length,
      sections: document.querySelectorAll('.mw-section').length,
    }
    R.components_ok = (R.components.buttons >= 6 &&
      R.components.sections >= 8) ? 'PASS' : 'FAIL'

    // 8. i18n apply
    const sendTxt = document.getElementById('btn-send').textContent
    R.i18n_dom = sendTxt.length > 0 ? 'PASS' : 'FAIL'

    // 9. dialog + menu + toast smoke
    try {
      openDialog(document.getElementById('demo-dialog'))
      const open = !document.getElementById('demo-dialog').hidden
      closeDialog(document.getElementById('demo-dialog'))
      R.dialog = open ? 'PASS' : 'FAIL'
    } catch (e) { R.dialog = `FAIL:${e}` }
    try {
      toast('selftest', 'success')
      R.toast = document.querySelectorAll('.mw-toast').length > 0 ?
        'PASS' : 'FAIL'
    } catch (e) { R.toast = `FAIL:${e}` }
  } catch (e) {
    R.fatal = `FAIL:${e}`
  }
  window.__foundation_results = JSON.stringify(R)
  return R
}
