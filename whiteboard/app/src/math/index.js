// Publieke face van de wiskundelaag.
export { mathToPage, pageToMath, mathViewportBounds, niceStep } from './transform.js'
export { mathConfig, setMathConfig, MATH_DEFAULTS, MATH_VERSION, patternConflicts } from './config.js'
export { renderMathLayer } from './renderer.js'
export { AnimationRuntime, AnimationPlayback, AnimationObjectRegistry } from './animationRuntime.js'
export { CanvasAnimationRenderer } from './animationRenderer.js'
export { renderAdvanced2D } from './advanced2dRenderer.js'
export { createAnimationObject, playAnimationObject, pauseAnimationObject, stopAnimationObject, seekAnimationObject, tickAnimationObject, tickAnimationObjects, hasPlayingAnimationObjects, disposeAnimationObject, disposeAnimationObjects, pruneAnimationSessions, animationPlaying } from './animationObject.js'
export { renderMathObjects } from './objectRender.js'
export {
  OBJECT_TYPES, INSERT_LIBRARY, CONSTRUCT_TYPES, GEO_STATUS_LABEL,
  createObject, createConstructObject, solveConstructObject,
  isDerivedObject, anchorGeomOf, resolveDependencies, propagateMath,
  dist, angleDegrees,
  recomputeDerived, editablePtIndices,
  translateObject, hitTestObject, objectMathBounds, mathPageBounds,
  mathObjects, mutateMath, restoreMathObjects, beginMathGesture, commitMathGesture,
  abortMathGesture, mathUndo, mathRedo, mathCanUndo, mathCanRedo,
} from './objects.js'
export { GEO_STATUS } from './solve.js'
export { parseExpr } from './expr.js'
export { buildSnapData, snapResolve, KIND_LABEL } from './snap.js'
export { compileFunc, funcY, funcRuns, funcRoots, funcYAxisHit } from './func.js'
export { MathOverlay, geoGestureStats } from './interact.js'
export {
  rasterizeFormula, ensureFormulaImage, formulaLayerFor, ensureFormulaLayer,
  FORMULA_VERSION, FORMULA_H,
} from './formula.js'
