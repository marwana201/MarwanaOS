// WP-MATHANIM playback trigger — context-menu items for animation objects.
// Runs under tools/js_harness.py (V8). Stripped-import stubs first.
globalThis.newId = () => 'menuobj1'
globalThis.t = (k) => k

const spec = { format: 'MarwanaMathAnimation', schema_version: 1, id: 'menu', title_key: 'x', duration_ms: 1000, loop: false,
  scene: { entities: [{ id: 'p', type: 'point', position: { x: 0, y: 0 } }] },
  timeline: [{ at_ms: 100, action: 'move', target: 'p', duration_ms: 400, to: { position: { x: 10, y: 4 } } }],
  math: {}, provenance: { source: 'manual' } }

const o = createAnimationObject(spec)
const calls = { play: [], pause: [], stop: [] }
let captured = null
const app = {
  mathOverlay: { selection: new Set(), _refresh () {} },
  _renderMathProps () {}, selCoord: { notify () {} },
  ctxMenu: { open (x, y, items) { captured = items } },
  playAnimation (id) { calls.play.push(id) },
  pauseAnimation (id) { calls.pause.push(id) },
  stopAnimation (id) { calls.stop.push(id) },
  _editFormula () {}, _mathDuplicate () {}, _mathDeleteSelected () {}, _editMathObject () {},
}
const ev = { clientX: 10, clientY: 20 }
const animLabels = () => captured.filter((i) => i.label && i.label.startsWith('whiteboard.ctx.anim_')).map((i) => i.label)

// 1. Not playing → Play + Stop, no Pause
openMathObjectMenu(app, ev, o)
if (animationPlaying(o)) throw new Error('fresh object reports playing')
let labels = animLabels()
if (!labels.includes('whiteboard.ctx.anim_play')) throw new Error('anim_play missing: ' + labels)
if (labels.includes('whiteboard.ctx.anim_pause')) throw new Error('anim_pause shown while stopped')
if (!labels.includes('whiteboard.ctx.anim_stop')) throw new Error('anim_stop missing')

// 2. Play → menu flips to Pause
playAnimationObject(o)
if (!animationPlaying(o)) throw new Error('playAnimationObject did not set playing')
openMathObjectMenu(app, ev, o)
labels = animLabels()
if (!labels.includes('whiteboard.ctx.anim_pause')) throw new Error('anim_pause missing while playing: ' + labels)
if (labels.includes('whiteboard.ctx.anim_play')) throw new Error('anim_play shown while playing')

// 3. Pause item routes to app.pauseAnimation
const pauseItem = captured.find((i) => i.label === 'whiteboard.ctx.anim_pause')
pauseItem.run()
if (calls.pause.join() !== o.id) throw new Error('pause item did not call app.pauseAnimation: ' + JSON.stringify(calls))

// 4. Stop item routes to app.stopAnimation; stop resets playing flag via session
const stopItem = captured.find((i) => i.label === 'whiteboard.ctx.anim_stop')
stopItem.run()
if (calls.stop.join() !== o.id) throw new Error('stop item did not call app.stopAnimation')

// 5. Play item (stopped state) routes to app.playAnimation
pauseAnimationObject(o)
openMathObjectMenu(app, ev, o)
const playItem = captured.find((i) => i.label === 'whiteboard.ctx.anim_play')
playItem.run()
if (calls.play.join() !== o.id) throw new Error('play item did not call app.playAnimation')

// 6. Non-animation object → no animation items
disposeAnimationObjects([o])
openMathObjectMenu(app, ev, { id: 'f1', type: 'formule', locked: false, visible: true })
if (animLabels().length !== 0) throw new Error('anim items leaked onto non-animation object')

console.log && console.log('animation-menu-test: all assertions passed')
