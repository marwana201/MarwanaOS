// WP-SHARE-06 — Share-eigen i18n-module.
//
// Share is volledig zelfvoorzienend en hangt niet af van de algemene
// whiteboard-i18n-infrastructuur (src/i18n.js + gegenereerde catalogus):
// alleen de share-sleutels plus 'whiteboard.main.close' staan hier,
// Nederlands en Engels.
//
// Resolutievolgorde in t():
//   1. window.t(key, vars) — de host-geïnjecteerde catalogus
//      (core.webview_i18n), als die het key kent. Compatibel met de
//      bestaande injectie; de actuele host-vertaling wint.
//   2. Eigen catalogus op basis van window.__MARWANA_LANG__ of
//      navigator.language ('en*' → Engels).
//   3. Nederlandse fallback bij ontbrekende Engelse keys.
//   4. De key zelf als laatste redmiddel (zichtbaar, nooit crash).

const NL = {
  'whiteboard.share.cancel': 'Annuleren',
  'whiteboard.share.checking': 'Accountstatus controleren…',
  'whiteboard.share.col_created': 'Aangemaakt',
  'whiteboard.share.col_updated': 'Bijgewerkt',
  'whiteboard.share.col_version': 'Versie',
  'whiteboard.share.copied': 'Gekopieerd',
  'whiteboard.share.copy_failed': 'Kopiëren mislukt',
  'whiteboard.share.copy_link': 'Link kopiëren',
  'whiteboard.share.delete': 'Verwijderen',
  'whiteboard.share.delete_confirm': 'Weet je zeker dat je deze publicatie wilt verwijderen? De gedeelde link werkt daarna niet meer.',
  'whiteboard.share.delete_hint': 'Publicatie definitief verwijderen',
  'whiteboard.share.dialog_title': 'Deel je les',
  'whiteboard.share.done': 'Klaar',
  'whiteboard.share.err_no_doc': 'Er is geen document om te delen',
  'whiteboard.share.last_sync': 'Laatst gesynchroniseerd: {when}',
  'whiteboard.share.load_failed': 'Kon publicaties niet laden',
  'whiteboard.share.loading': 'Laden…',
  'whiteboard.share.manage': 'Gedeelde lessen beheren',
  'whiteboard.share.manager_note': 'Alle lessen die je via MarwanaOS Share hebt gepubliceerd.',
  'whiteboard.share.manager_title': 'Gedeelde lessen',
  'whiteboard.share.menu_manage': 'Gedeelde lessen…',
  'whiteboard.share.menu_share': 'Delen…',
  'whiteboard.share.mode_live': 'Automatisch bijwerken',
  'whiteboard.share.mode_live_desc': 'Dezelfde link toont na iedere succesvolle opslag de nieuwste gepubliceerde versie. Geschikt voor lessen die je blijft bijwerken.',
  'whiteboard.share.mode_live_short': 'Live',
  'whiteboard.share.mode_snapshot': 'Momentopname',
  'whiteboard.share.mode_snapshot_desc': 'Deel precies deze versie. Latere wijzigingen worden niet automatisch gepubliceerd — publiceer opnieuw voor een nieuwe link.',
  'whiteboard.share.mode_snapshot_short': 'Momentopname',
  'whiteboard.share.none': 'Nog geen gedeelde lessen. Gebruik \'Delen…\' om je eerste les te publiceren.',
  'whiteboard.share.open': 'Openen',
  'whiteboard.share.publish': 'Publiceren',
  'whiteboard.share.published_note': 'Gedeeld als {mode}. De link is nu live voor iedereen die hem heeft.',
  'whiteboard.share.published_title': 'Les gedeeld',
  'whiteboard.share.publishing': 'Publiceren…',
  'whiteboard.share.refresh': 'Vernieuwen',
  'whiteboard.share.revoke': 'Intrekken',
  'whiteboard.share.revoke_hint': 'Link ongeldig maken — publieke toegang stopt direct',
  'whiteboard.share.signed_in': 'Je bent ingelogd — je publicaties verschijnen onder jouw account.',
  'whiteboard.share.signed_out': 'Log eerst in via je MarwanaOS-account om te kunnen delen.',
  'whiteboard.share.status_active': 'Actief',
  'whiteboard.share.status_expired': 'Verlopen',
  'whiteboard.share.status_label': 'Status',
  'whiteboard.share.status_nolink': 'Geen actieve link',
  'whiteboard.share.status_revoked': 'Ingetrokken',
  'whiteboard.share.flow_preparing': 'Share voorbereiden…',
  'whiteboard.share.flow_starting_backend': 'Share-server wordt opgestart…',
  'whiteboard.share.flow_publishing': 'Les publiceren…',
  'whiteboard.share.flow_checking': 'Beschikbaarheid controleren…',
  'whiteboard.share.flow_retrying': 'Verbinding herstellen…',
  'whiteboard.share.flow_online': 'Online',
  'whiteboard.share.flow_pending': 'Nog niet online',
  'whiteboard.share.flow_failed': 'Publicatie mislukt',
  'whiteboard.share.flow_cancelled': 'Geannuleerd',
  'whiteboard.share.flow_attempt': 'Poging {n}',
  'whiteboard.share.keep_open_hint': 'Houd deze app open totdat de publicatie klaar is.',
  'whiteboard.share.publish_failed': 'Publicatie mislukt. Controleer je verbinding en probeer opnieuw.',
  'whiteboard.share.cancelled_hint': 'De publicatie is geannuleerd.',
  'whiteboard.share.sync_error': 'Synchronisatiefout: {msg}',
  'whiteboard.share.title_label': 'Titel van de publicatie',
  'whiteboard.main.close': 'Sluiten',
}

const EN = {
  'whiteboard.share.cancel': 'Cancel',
  'whiteboard.share.checking': 'Checking account status…',
  'whiteboard.share.col_created': 'Created',
  'whiteboard.share.col_updated': 'Updated',
  'whiteboard.share.col_version': 'Version',
  'whiteboard.share.copied': 'Copied',
  'whiteboard.share.copy_failed': 'Copy failed',
  'whiteboard.share.copy_link': 'Copy link',
  'whiteboard.share.delete': 'Delete',
  'whiteboard.share.delete_confirm': 'Delete this publication? The shared link will stop working.',
  'whiteboard.share.delete_hint': 'Permanently delete the publication',
  'whiteboard.share.dialog_title': 'Share your lesson',
  'whiteboard.share.done': 'Done',
  'whiteboard.share.err_no_doc': 'There is no document to share',
  'whiteboard.share.last_sync': 'Last synced: {when}',
  'whiteboard.share.load_failed': 'Could not load publications',
  'whiteboard.share.loading': 'Loading…',
  'whiteboard.share.manage': 'Manage shared lessons',
  'whiteboard.share.manager_note': 'All lessons you have published via MarwanaOS Share.',
  'whiteboard.share.manager_title': 'Shared lessons',
  'whiteboard.share.menu_manage': 'Shared lessons…',
  'whiteboard.share.menu_share': 'Share…',
  'whiteboard.share.mode_live': 'Auto-update',
  'whiteboard.share.mode_live_desc': 'The same link shows the newest published version after every successful save. Ideal for lessons you keep updating.',
  'whiteboard.share.mode_live_short': 'Live',
  'whiteboard.share.mode_snapshot': 'Snapshot',
  'whiteboard.share.mode_snapshot_desc': 'Share exactly this version. Later changes are not published automatically — publish again for a new link.',
  'whiteboard.share.mode_snapshot_short': 'Snapshot',
  'whiteboard.share.none': 'No shared lessons yet. Use \'Share…\' to publish your first lesson.',
  'whiteboard.share.open': 'Open',
  'whiteboard.share.publish': 'Publish',
  'whiteboard.share.published_note': 'Shared as {mode}. The link is now live for everyone who has it.',
  'whiteboard.share.published_title': 'Lesson shared',
  'whiteboard.share.publishing': 'Publishing…',
  'whiteboard.share.refresh': 'Refresh',
  'whiteboard.share.revoke': 'Revoke',
  'whiteboard.share.revoke_hint': 'Invalidate the link — public access stops immediately',
  'whiteboard.share.signed_in': 'You are signed in — your publications appear under your account.',
  'whiteboard.share.signed_out': 'Sign in with your MarwanaOS account to share.',
  'whiteboard.share.status_active': 'Active',
  'whiteboard.share.status_expired': 'Expired',
  'whiteboard.share.status_label': 'Status',
  'whiteboard.share.status_nolink': 'No active link',
  'whiteboard.share.status_revoked': 'Revoked',
  'whiteboard.share.flow_preparing': 'Preparing share…',
  'whiteboard.share.flow_starting_backend': 'Starting the share server…',
  'whiteboard.share.flow_publishing': 'Publishing lesson…',
  'whiteboard.share.flow_checking': 'Checking availability…',
  'whiteboard.share.flow_retrying': 'Reconnecting…',
  'whiteboard.share.flow_online': 'Online',
  'whiteboard.share.flow_pending': 'Not online yet',
  'whiteboard.share.flow_failed': 'Publishing failed',
  'whiteboard.share.flow_cancelled': 'Cancelled',
  'whiteboard.share.flow_attempt': 'Attempt {n}',
  'whiteboard.share.keep_open_hint': 'Keep the app open until publishing finishes.',
  'whiteboard.share.publish_failed': 'Publishing failed. Check your connection and try again.',
  'whiteboard.share.cancelled_hint': 'Publishing was cancelled.',
  'whiteboard.share.sync_error': 'Sync error: {msg}',
  'whiteboard.share.title_label': 'Publication title',
  'whiteboard.main.close': 'Close',
}

export const SHARE_NL = NL
export const SHARE_EN = EN

export function shareLang() {
  const injected = (typeof window !== 'undefined' && window.__MARWANA_LANG__) || ''
  const nav = (typeof navigator !== 'undefined' && navigator.language) || ''
  const l = String(injected || nav).toLowerCase()
  return l.startsWith('en') ? 'en' : 'nl'
}

export function t(key, vars) {
  if (typeof window !== 'undefined' && typeof window.t === 'function') {
    const v = window.t(key, vars)
    if (v && v !== key) return v
  }
  const cat = shareLang() === 'en' ? EN : NL
  let text = Object.prototype.hasOwnProperty.call(cat, key) ? cat[key]
    : (Object.prototype.hasOwnProperty.call(NL, key) ? NL[key] : key)
  if (vars && typeof vars === 'object' && text !== key) {
    text = String(text).replace(/\{([a-zA-Z0-9_]+)\}/g, (m, k) =>
      Object.prototype.hasOwnProperty.call(vars, k) ? String(vars[k]) : m)
  }
  return text
}
