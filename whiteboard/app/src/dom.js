// Gedeelde DOM-helper: is het event-target een bewerkbaar invoerveld?
// Gebruikt door de keyboard-routers in main.js en math/interact.js zodat
// canvas-sneltoetsen nooit tekstinvoer onderscheppen.
export const isEditable = (t) => !!t && (
  t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' ||
  t.isContentEditable || !!t.closest?.('math-field, [contenteditable="true"]')
)
