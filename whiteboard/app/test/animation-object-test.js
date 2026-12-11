import { Page } from '../src/document.js'
import { mathObjects, mutateMath, mathUndo, mathRedo, createObject, translateObject, hitTestObject } from '../src/math/objects.js'
import { playAnimationObject, seekAnimationObject, pauseAnimationObject, tickAnimationObjects, hasPlayingAnimationObjects, disposeAnimationObject } from '../src/math/animationObject.js'
const spec = { format: 'MarwanaMathAnimation', schema_version: 1, id: 'a', title_key: 'a', duration_ms: 1000, loop: false, scene: { entities: [{ id: 'p', type: 'point', position: { x: 0, y: 0 } }] }, timeline: [{ at_ms: 0, action: 'show', target: 'p' }], math: {}, provenance: { source: 'manual' } }
const page = new Page({}); let a, b
mutateMath(page, (items) => { a = createObject('animation', [], { spec, x: 2, y: 3, width: 6, height: 4 }); b = createObject('animation', [], { spec, x: 10, y: 3 }); items.push(a, b) })
if (mathObjects(page).length !== 2 || !hitTestObject(a, { x: 2, y: 3 }, .1)) throw new Error('creation/hit test failed')
translateObject(a, 2, -1); if (a.pts[0].x !== 4) throw new Error('translate failed')
playAnimationObject(a); if (!hasPlayingAnimationObjects([a, b]) || seekAnimationObject(a, 500).time_ms !== 500) throw new Error('playback/seek failed'); tickAnimationObjects([a, b], 10); pauseAnimationObject(a)
mutateMath(page, (items) => items.splice(items.indexOf(b), 1)); if (!mathUndo(page) || mathObjects(page).length !== 2 || !mathRedo(page) || mathObjects(page).length !== 1) throw new Error('history failed')
const restored = Page.fromJSON(page.toJSON()); const saved = mathObjects(restored)[0]
if (saved.id !== a.id || saved.props.spec.scene.entities[0].id !== 'p' || saved.pts[0].x !== 4) throw new Error('persistence failed')
disposeAnimationObject(a.id); console.log('animation-object: passed')
