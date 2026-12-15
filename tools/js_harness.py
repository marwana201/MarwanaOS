import re, sys, os
from py_mini_racer import MiniRacer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

MODULES = [
    ('whiteboard/app/src/math/expr.js', ['parseExpr']),
    ('whiteboard/app/src/math/transform.js', ['mathToPage','pageToMath','mathViewportBounds','niceStep']),
    ('whiteboard/app/src/math/advanced2dRenderer.js', ['renderAdvanced2D']),
    ('whiteboard/app/src/math/animationDynamics.js', ['normalizeParameters','clampParameter','dependencyOrder','resolveDynamicScene','applyDerivedParameters','evalBindingExpr']),
    ('whiteboard/app/src/math/animationRuntime.js', ['ANIMATION_FORMAT','ANIMATION_SCHEMA_VERSION','ANIMATION_TYPES','ANIMATION_ACTIONS','ANIMATION_INTERPOLATIONS','assertAnimationSpec','ease','blend','AnimationObjectRegistry','defaultAnimationRegistry','AnimationRuntime','AnimationPlayback']),
    ('whiteboard/app/src/math/animationRenderer.js', ['CanvasAnimationRenderer']),
    ('whiteboard/app/src/math/animationPreviewApp.js', ['PreviewDocumentStore','PreviewBridge']),
    ('whiteboard/app/src/math/animationInteractions.js', ['AnimationInteractions']),
    ('whiteboard/app/src/math/constructionGeometry.js', ['evalGeometryCheck','distToSegment','closestOnSegment','midpoint','dist','angleBetween','isPerpendicular','isParallel','distToLine','clipLineToBounds','rightAnglePoints']),
    ('whiteboard/app/src/math/animationObject.js', ['createAnimationObject','animationBounds','playAnimationObject','pauseAnimationObject','stopAnimationObject','seekAnimationObject','tickAnimationObject','animationPlaying','hasPlayingAnimationObjects','tickAnimationObjects','disposeAnimationObject','disposeAnimationObjects','pruneAnimationSessions']),
    ('whiteboard/app/src/contextmenu.js', ['ContextMenu','buildBoardItems','openMathObjectMenu']),
    ('whiteboard/app/src/docmenu.js', ['docMenuModel']),
]

def load(p):
    src = open(os.path.join(ROOT, p), encoding='utf-8').read()
    src = re.sub(r'^import[^\n]*\n', '', src, flags=re.M)
    src = re.sub(r'^export\s+(?=(function|class|const|let))', '', src, flags=re.M)
    return src

bundle = "var console={log:function(s){}};\nvar structuredClone=(o)=>JSON.parse(JSON.stringify(o));\n"
for i,(path,names) in enumerate(MODULES):
    src = load(path)
    bundle += f"const __m_{i} = (()=>{{\n{src}\nreturn {{{','.join(names)}}};\n}})();\n"
for i,(path,names) in enumerate(MODULES):
    for n in names:
        bundle += f"const {n} = __m_{i}.{n};\n"

tests = sys.argv[1:] or ['animation-dynamics-test.js','animation-runtime-test.js','animation-parameters-test.js','animation-param-tween-test.js','animation-interactions-test.js','construction-geometry-test.js','animation-construct-test.js']
for t in tests:
    ctx = MiniRacer()
    try:
        ctx.eval(bundle + "\n" + load(f'whiteboard/app/test/{t}'))
        print(t, "PASS")
    except Exception as e:
        print(t, "FAIL ->", str(e)[:250])
