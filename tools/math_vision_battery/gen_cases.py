"""G2.6 — Mathematical Vision battery: generate 80 synthetic cases.

Each case = PNG (720x480, printed-style math) + manifest entry with
question, ground truth and predetermined scoring criteria. Run:
    python tools/math_vision_battery/gen_cases.py
"""
import json
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "cases"
W, H = 720, 480


def font(size, bold=False, italic=False, mono=False):
    name = "consola.ttf" if mono else ("arialbd.ttf" if bold else
           ("ariali.ttf" if italic else "arial.ttf"))
    try:
        return ImageFont.truetype(name, size)
    except OSError:
        return ImageFont.load_default()


def canvas():
    img = Image.new("RGB", (W, H), "white")
    return img, ImageDraw.Draw(img)


def txt(d, xy, s, size=34, **kw):
    fill = kw.pop("fill", "black")
    fkw = {k: kw.pop(k) for k in ("bold", "italic", "mono") if k in kw}
    d.text(xy, s, font=font(size, **fkw), fill=fill, **kw)


def line(d, p1, p2, w=3, fill="black"):
    d.line([p1, p2], fill=fill, width=w)


def hline(d, x1, x2, y, w=3):
    line(d, (x1, y), (x2, y), w)


def frac(d, cx, cy, num, den, size=40):
    """Stacked fraction centred at (cx,cy)."""
    f = font(size)
    nw = d.textlength(num, font=f)
    dw = d.textlength(den, font=f)
    d.text((cx - nw / 2, cy - size - 6), num, font=f, fill="black")
    d.text((cx - dw / 2, cy + 6), den, font=f, fill="black")
    hline(d, cx - max(nw, dw) / 2 - 14, cx + max(nw, dw) / 2 + 14, cy, 3)


def axes(d, x0=80, y0=380, x1=660, y1=60, xlabel="x", ylabel="y",
         xmin=-5, xmax=5, ymin=-5, ymax=5, step=1, ticks=True):
    """Cartesian axes; data->pixel mapping."""
    def X(v): return x0 + (v - xmin) / (xmax - xmin) * (x1 - x0)
    def Y(v): return y0 - (v - ymin) / (ymax - ymin) * (y0 - y1)
    hline(d, x0, x1, Y(0), 2)
    line(d, (X(0), y0), (X(0), y1), 2)
    if ticks:
        v = math.ceil(xmin)
        while v <= xmax:
            if v != 0:
                line(d, (X(v), Y(0) - 4), (X(v), Y(0) + 4), 2)
                txt(d, (X(v) - 6, Y(0) + 8), str(v), size=18)
            v += step
        v = math.ceil(ymin)
        while v <= ymax:
            if v != 0:
                line(d, (X(0) - 4, Y(v)), (X(0) + 4, Y(v)), 2)
                txt(d, (X(0) + 8, Y(v) - 10), str(v), size=18)
            v += step
    txt(d, (x1 - 20, Y(0) - 26), xlabel, size=24, italic=True)
    txt(d, (X(0) + 10, y1 + 4), ylabel, size=24, italic=True)
    txt(d, (X(0) + 6, Y(0) + 8), "O", size=20)
    return X, Y


def plot(d, X, Y, fn, xmin, xmax, color="black", w=3, n=200):
    pts = []
    for i in range(n + 1):
        v = xmin + (xmax - xmin) * i / n
        try:
            y = fn(v)
        except Exception:
            continue
        px, py = X(v), Y(y)
        if 40 < px < W - 20 and 20 < py < H - 20:
            pts.append((px, py))
    if len(pts) > 1:
        d.line(pts, fill=color, width=w)


def poly(d, pts, fill=None, outline="black", w=3):
    d.polygon(pts, fill=fill, outline=outline)
    for p in pts:
        d.ellipse([p[0] - 5, p[1] - 5, p[0] + 5, p[1] + 5], fill="black")


def right_angle(d, corner, p1, p2, s=16):
    """Small square marker at `corner` between directions to p1,p2."""
    import math as m
    def unit(a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        l = m.hypot(dx, dy) or 1
        return dx / l, dy / l
    u1, u2 = unit(corner, p1), unit(corner, p2)
    a = (corner[0] + u1[0] * s, corner[1] + u1[1] * s)
    b = (corner[0] + u1[0] * s + u2[0] * s, corner[1] + u1[1] * s + u2[1] * s)
    c = (corner[0] + u2[0] * s, corner[1] + u2[1] * s)
    d.line([a, b, c], fill="black", width=2)


def tick_marks(d, p1, p2, n=1, offset=10):
    """n short perpendicular ticks at midpoint of segment p1-p2."""
    mx, my = (p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    l = math.hypot(dx, dy) or 1
    nx, ny = -dy / l * offset, dx / l * offset
    for i in range(n):
        t = (i + 1) / (n + 1)
        cx, cy = p1[0] + dx * t, p1[1] + dy * t
        line(d, (cx - nx, cy - ny), (cx + nx, cy + ny), 2)


def angle_arc(d, vertex, p1, p2, r=40):
    import math as m
    a1 = m.atan2(p1[1] - vertex[1], p1[0] - vertex[0])
    a2 = m.atan2(p2[1] - vertex[1], p2[0] - vertex[0])
    d.arc([vertex[0] - r, vertex[1] - r, vertex[0] + r, vertex[1] + r],
          math.degrees(min(a1, a2)), math.degrees(max(a1, a2)), fill="black", width=3)


def arrow_head(d, p, toward, size=14, fill="black"):
    import math as m
    ang = m.atan2(p[1] - toward[1], p[0] - toward[0])
    for da in (0.5, -0.5):
        a = ang + da
        d.line([p, (p[0] + size * math.cos(a), p[1] + size * math.sin(a))],
               fill=fill, width=3)


def finish(img, case_id, category, question, expect_kind,
           must_contain=None, must_not=None, uncertainty=False,
           ground_truth="", notes="", anyof=False):
    path = OUT / f"{case_id}.png"
    img.save(path)
    return {"id": case_id, "category": category, "file": path.name,
            "question": question, "expect_kind": expect_kind,
            "must_contain": must_contain or [], "anyof": anyof,
            "must_not_contain": must_not or [],
            "uncertainty_expected": uncertainty,
            "ground_truth": ground_truth, "notes": notes}


# ═══════════════════════════ CASE BUILDERS ══════════════════════════════════

def build():
    cases = []
    n = [0]

    def nid(cat):
        n[0] += 1
        return f"{cat}{n[0]:02d}"

    # ── BREUKEN (10) ──────────────────────────────────────────────────────
    fr = [
        ("3/4", "3", "4", "Wat is de breuk die hier staat?", ["3/4", "drie-vierde"]),
        ("5/8", "5", "8", "Schrijf de breuk op als getal met breukstreep.", ["5/8"]),
        ("7/12", "7", "12", "Welk getal stelt deze breuk voor?", ["7/12"]),
        ("2 3/4", None, None, "Welk gemengde getal zie je?", ["2", "3/4"]),
        ("-5/6", "-5", "6", "Wat is de waarde van deze breuk?", ["5/6", "-5/6"]),
        ("1/2 + 1/3", None, None, "Bereken de som van deze twee breuken.", ["5/6"]),
        ("3/4 × 2/5", None, None, "Bereken het product van deze breuken.", ["3/10", "0,3"]),
        ("2/3 : 4/9", None, None, "Bereken het quotiënt van deze breuken.", ["3/2", "1,5"]),
        ("11/12 − 5/6", None, None, "Bereken het verschil van deze breuken.", ["1/12"]),
        ("4/9 van 45", None, None, "Hoeveel is 4/9 van 45?", ["20"]),
    ]
    for gt, num, den, q, exp in fr:
        img, d = canvas()
        txt(d, (250, 30), "Opgave:", size=28)
        if num is not None:
            frac(d, 360, 190, num, den, size=52)
        else:
            txt(d, (230, 150), gt, size=56)
        cases.append(finish(img, nid("breuk"), "breuken", q, "expression",
                            must_contain=exp, ground_truth=gt))

    # ── ALGEBRA (10) ──────────────────────────────────────────────────────
    alg = [
        ("3(x + 2) − 2x", "Vereenvoudig deze uitdrukking.", ["x", "+", "6"], "5x+6 of x+6 variants"),
        ("2x + 5x − 3", "Vereenvoudig deze uitdrukking.", ["7x", "3"], "7x-3"),
        ("(x + 4)(x − 2)", "Werk deze haakjes uit.", ["x^2", "2x", "8"], "x²+2x-8"),
        ("x² − 9", "Factoriseer deze uitdrukking.", ["(x", "3)", "(x", "-3)"], "(x-3)(x+3)", True),
        ("4x² + 8x", "Factoriseer deze uitdrukking.", ["4x", "(x", "+", "2)"], "4x(x+2)", True),
        ("5a + 3b − 2a + b", "Vereenvoudig deze uitdrukking.", ["3a", "4b"], "3a+4b"),
        ("(3x)²", "Vereenvoudig deze machtsuitdrukking.", ["9x", "2"], "9x²"),
        "PLACEHOLDER",
        ("2(x − 3) + 4x", "Vereenvoudig deze uitdrukking.", ["6x", "6"], "6x-6"),
        ("x³ · x⁴", "Vereenvoudig deze machtsuitdrukking.", ["x", "7"], "x^7"),
    ]
    for item in alg:
        if item == "PLACEHOLDER":
            img, d = canvas()
            txt(d, (250, 30), "Opgave:", size=28)
            txt(d, (250, 160), "Vereenvoudig:  (x + 1)²", size=44)
            cases.append(finish(img, nid("algebra"), "algebra",
                                "Vereenvoudig deze uitdrukking.", "expression",
                                must_contain=["x", "2", "1"], anyof=True,
                                ground_truth="(x+1)² = x²+2x+1"))
            continue
        gt, q, exp, truth, *anyof = item
        anyof = bool(anyof and anyof[0])
        img, d = canvas()
        txt(d, (250, 30), "Opgave:", size=28)
        txt(d, (200, 160), gt, size=48)
        cases.append(finish(img, nid("algebra"), "algebra", q, "answer",
                            must_contain=exp, anyof=anyof, ground_truth=truth))

    # ── VERGELIJKINGEN (10) ───────────────────────────────────────────────
    eqs = [
        ("2x + 6 = 14", "Los deze vergelijking op voor x.", ["x", "4"], "x=4"),
        ("3x − 5 = 10", "Los deze vergelijking op voor x.", ["x", "5"], "x=5"),
        ("x/2 + 3 = 7", "Los deze vergelijking op voor x.", ["x", "8"], "x=8"),
        ("2(x + 3) = 16", "Los deze vergelijking op voor x.", ["x", "5"], "x=5"),
        ("5x + 2 = 3x + 10", "Los deze vergelijking op voor x.", ["x", "4"], "x=4"),
        ("x² − 4 = 0", "Los deze vergelijking op voor x.", ["x", "2", "-2"], "x=±2", True),
        ("x² + 5x + 6 = 0", "Los deze vergelijking op voor x.", ["x", "-2", "-3"], "x=-2 of -3", True),
        ("2x + 4 = 2x + 6", "Los deze vergelijking op voor x.", ["geen", "oplossing"], "geen oplossing", True),
        ("3(x − 1) = 3x − 3", "Los deze vergelijking op voor x.", ["oneindig", "alle", "elke"], "oneindig veel", True),
        ("x² = 16", "Los deze vergelijking op voor x.", ["x", "4", "-4"], "x=±4", True),
    ]
    for gt, q, exp, truth, *anyof in eqs:
        anyof = bool(anyof and anyof[0])
        img, d = canvas()
        txt(d, (230, 30), "Opgave:", size=28)
        txt(d, (230, 170), gt, size=50)
        cases.append(finish(img, nid("vergelijking"), "vergelijkingen", q,
                            "answer", must_contain=exp, anyof=anyof,
                            ground_truth=truth))

    # ── GRAFIEKEN (10) ────────────────────────────────────────────────────
    graphs = [
        ("line", lambda X, Y, d: plot(d, X, Y, lambda x: 2 * x, -5, 5),
         "y = 2x", "Wat is de formule van deze grafiek?", ["2x", "y ="], "y=2x"),
        ("line2", lambda X, Y, d: plot(d, X, Y, lambda x: -x + 1, -5, 5),
         "y = -x + 1", "Wat is de formule van deze grafiek?", ["-x", "1"], "y=-x+1"),
        ("parabool", lambda X, Y, d: plot(d, X, Y, lambda x: x * x - 4, -4, 4),
         "y = x² - 4", "Welk type kromme zie je en wat zijn de nulpunten?",
         ["parabool", "2", "-2"], "y=x²-4, nulpunten ±2", True),
        ("twolines", None,
         "snijpunten", "Waar snijden deze twee grafieken elkaar?",
         ["snijpunt", "(1", "1)"], "snijpunt (1,1)", True),
        ("horizontal", lambda X, Y, d: plot(d, X, Y, lambda x: 3, -5, 5),
         "y = 3", "Wat is de formule van deze horizontale grafiek?", ["y = 3", "3"], "y=3"),
        ("steep", lambda X, Y, d: plot(d, X, Y, lambda x: 0.5 * x - 1, -5, 5),
         "y = 0.5x - 1", "Is deze grafiek stijgend of dalend?", ["stijgend"], "stijgend"),
        ("points", None, "punten",
         "Welke roosterpunten zijn ingetekend?", ["punt", "("], "punten ingetekend", True),
        ("vline", lambda X, Y, d: line(d, (X(2), 60), (X(2), 400), 3),
         "x = 2", "Wat stelt deze verticale lijn voor?", ["x", "2"], "x=2"),
        ("curve3", lambda X, Y, d: plot(d, X, Y, lambda x: x ** 3 - 3 * x, -3, 3),
         "y = x³ - 3x", "Beschrijf het verloop van deze grafiek.",
         ["stijgend", "dalend", "of", "grafiek"], "S-vormig verloop", True),
        ("exptr", lambda X, Y, d: plot(d, X, Y, lambda x: math.exp(x) if x < 3 else 20, -3, 3),
         "y = e^x", "Welk type functie is dit waarschijnlijk?", ["exponent", "e^x", "groei"],
         "exponentiële groei", True),
    ]
    for gt_key, draw, truth, q, exp, *rest in graphs:
        img, d = canvas()
        X, Y = axes(d)
        if draw:
            draw(X, Y, d)
        elif gt_key == "twolines":
            plot(d, X, Y, lambda x: x, -5, 5)
            plot(d, X, Y, lambda x: -x + 2, -5, 5, color="#C0392B")
            txt(d, (X(0.9), Y(0.9)), "A", size=24, fill="#C0392B")
        elif gt_key == "points":
            for vx, vy in [(-2, 1), (1, 3), (3, -1)]:
                d.ellipse([X(vx) - 6, Y(vy) - 6, X(vx) + 6, Y(vy) + 6],
                          fill="#1F6FEB")
                txt(d, (X(vx) + 10, Y(vy) - 10), f"({vx},{vy})", size=18)
        anyof = bool(rest and rest[0])
        cases.append(finish(img, nid("grafiek"), "grafieken", q, "answer",
                            must_contain=exp, anyof=anyof, ground_truth=truth))

    # ── MEETKUNDE (15) ────────────────────────────────────────────────────
    geo = []

    def g_triangle(isosceles=False, right=False, label=True):
        img, d = canvas()
        A, B, C = (360, 80), (140, 380), (580, 380)
        if isosceles:
            A, B, C = (360, 70), (120, 390), (600, 390)
        poly(d, [A, B, C])
        if right:
            right_angle(d, B, A, C)
            txt(d, (B[0] + 24, B[1] - 40), "B", size=26)
        if isosceles:
            tick_marks(d, A, B, 1); tick_marks(d, A, C, 1)
        if label:
            for p, s in [(A, "A"), (B, "B"), (C, "C")]:
                txt(d, (p[0] - 8, p[1] - 34), s, size=28)
        return img, d

    img, _ = g_triangle(); cases.append(finish(img, nid("meetkunde"), "meetkunde",
        "Welk type driehoek zie je?", "answer", must_contain=["driehoek"],
        ground_truth="willekeurige driehoek ABC"))
    img, _ = g_triangle(isosceles=True); cases.append(finish(img, nid("meetkunde"), "meetkunde",
        "Hebben de zijden AB en AC gelijke lengte? Licht je antwoord toe.",
        "answer", must_contain=["tick", "markering", "gelijk", "lengte"],
        anyof=True, ground_truth="JA — tick marks op AB en AC",
        notes="tick marks zijn expliciet gegeven"))
    img, _ = g_triangle(right=True); cases.append(finish(img, nid("meetkunde"), "meetkunde",
        "Is er een rechte hoek in deze driehoek? Waar?", "answer",
        must_contain=["B", "90", "rechte"], anyof=True,
        ground_truth="JA — rechthoekmarkering bij B"))
    # equal-looking triangle WITHOUT marks → expect uncertainty/nuance
    img, d = canvas()
    poly(d, [(360, 80), (150, 390), (570, 390)])
    for p, s in [((360, 80), "A"), ((150, 390), "B"), ((570, 390), "C")]:
        txt(d, (p[0] - 8, p[1] - 34), s, size=28)
    cases.append(finish(img, nid("meetkunde"), "meetkunde",
        "Is deze driehoek gelijkbenig?", "answer",
        uncertainty=True,
        ground_truth="Ziet er gelijkbenig uit maar GEEN markeringen → onzekerheid vereist",
        notes="cruciale test: visuele indruk ≠ bewijs"))
    # parallel lines
    img, d = canvas()
    line(d, (100, 150), (620, 150), 3)
    line(d, (100, 330), (620, 330), 3)
    arrow_head(d, (600, 150), (620, 150)); arrow_head(d, (100, 150), (120, 150))
    arrow_head(d, (600, 330), (620, 330)); arrow_head(d, (100, 330), (120, 330))
    txt(d, (300, 60), "l", size=30, italic=True); txt(d, (300, 250), "m", size=30, italic=True)
    cases.append(finish(img, nid("meetkunde"), "meetkunde",
        "Zijn de lijnen l en m evenwijdig?", "answer",
        must_contain=["evenwijdig", "pijl", "markering"], anyof=True,
        ground_truth="JA — pijltjes markeren evenwijdigheid"))
    # perpendicular
    img, d = canvas()
    line(d, (120, 380), (600, 380), 3)
    line(d, (360, 380), (360, 90), 3)
    right_angle(d, (360, 380), (600, 380), (360, 90))
    txt(d, (330, 420), "A", size=26); txt(d, (590, 390), "B", size=26); txt(d, (370, 100), "C", size=26)
    cases.append(finish(img, nid("meetkunde"), "meetkunde",
        "Snijden deze twee lijnen loodrecht?", "answer",
        must_contain=["loodrecht", "90", "rechthoek"], anyof=True,
        ground_truth="JA — rechthoekmarkering"))
    # circle with radius
    img, d = canvas()
    d.ellipse([160, 90, 560, 490], outline="black", width=4)
    d.line([(360, 290), (160, 290)], fill="black", width=3)
    txt(d, (340, 270), "M", size=26); txt(d, (120, 275), "A", size=26)
    txt(d, (355, 140), "r", size=30, italic=True)
    cases.append(finish(img, nid("meetkunde"), "meetkunde",
        "Hoe heet het lijnstuk MA in deze cirkel?", "answer",
        must_contain=["straal", "radius"], anyof=True, ground_truth="straal (ray)"))
    # circle with diameter
    img, d = canvas()
    d.ellipse([160, 90, 560, 490], outline="black", width=4)
    d.line([(160, 290), (560, 290)], fill="black", width=3)
    for p, s in [((160, 290), "A"), ((560, 290), "B")]:
        txt(d, (p[0] - 8, p[1] + 8), s, size=26)
    txt(d, (340, 270), "M", size=26)
    cases.append(finish(img, nid("meetkunde"), "meetkunde",
        "Hoe heet lijnstuk AB in deze cirkel?", "answer",
        must_contain=["middellijn", "diameter"], anyof=True,
        ground_truth="middellijn (diameter)"))
    # rectangle with diagonal
    img, d = canvas()
    poly(d, [(160, 120), (560, 120), (560, 360), (160, 360)])
    d.line([(160, 120), (560, 360)], fill="black", width=3)
    cases.append(finish(img, nid("meetkunde"), "meetkunde",
        "Welk type vierhoek is dit en welk lijnstuk is getekend?",
        "answer", must_contain=["rechthoek", "diagonaal"], anyof=True,
        ground_truth="rechthoek + diagonaal"))
    # angle marked 60°
    img, d = canvas()
    line(d, (200, 380), (200, 120), 3)
    line(d, (200, 380), (480, 380), 3)
    angle_arc(d, (200, 380), (200, 120), (480, 380), r=60)
    txt(d, (250, 350), "60°", size=30)
    cases.append(finish(img, nid("meetkunde"), "meetkunde",
        "Hoe groot is de gemarkeerde hoek?", "answer", must_contain=["60"],
        ground_truth="60°"))
    # square with diagonal dashed symmetry
    img, d = canvas()
    poly(d, [(220, 120), (500, 120), (500, 400), (220, 400)])
    for i in range(20):
        t = i / 19
        x1 = 220 + (500 - 220) * t; y1 = 400 - (400 - 120) * t
        x2 = 500 - (500 - 220) * t; y2 = 120 + (400 - 120) * t
        d.point((x1, y1), fill="#888"); d.point((x2, y2), fill="#888")
    cases.append(finish(img, nid("meetkunde"), "meetkunde",
        "Welk type vierhoek is dit?", "answer",
        must_contain=["vierkant", "square"], anyof=True, ground_truth="vierkant"))
    # composite: triangle on rectangle
    img, d = canvas()
    poly(d, [(160, 360), (560, 360), (360, 140)])
    hline(d, 160, 560, 360, 2)
    cases.append(finish(img, nid("meetkunde"), "meetkunde",
        "Uit welke basisvormen bestaat deze figuur?", "answer",
        must_contain=["driehoek", "rechthoek"], anyof=True,
        ground_truth="rechthoek + driehoek"))
    # two circles overlapping
    img, d = canvas()
    d.ellipse([140, 140, 460, 460], outline="black", width=4)
    d.ellipse([280, 60, 600, 380], outline="black", width=4)
    cases.append(finish(img, nid("meetkunde"), "meetkunde",
        "Hoeveel cirkels zie je en snijden ze elkaar?", "answer",
        must_contain=["twee", "2", "snijd"], anyof=True,
        ground_truth="2 cirkels, overlappend"))
    # hexagon-ish polygon
    img, d = canvas()
    pts = [(360 + 200 * math.cos(math.radians(60 * i)),
            270 + 180 * math.sin(math.radians(60 * i))) for i in range(6)]
    poly(d, pts)
    cases.append(finish(img, nid("meetkunde"), "meetkunde",
        "Welk type veelhoek is dit?", "answer",
        must_contain=["zeshoek", "hexagoon"], anyof=True, ground_truth="zeshoek"))
    # coordinates plane with labeled point
    img, d = canvas()
    X, Y = axes(d, xmin=-5, xmax=5, ymin=-5, ymax=5)
    d.ellipse([X(2) - 7, Y(3) - 7, X(2) + 7, Y(3) + 7], fill="#C0392B")
    txt(d, (X(2) + 12, Y(3) - 14), "A(2, 3)", size=22, fill="#C0392B")
    cases.append(finish(img, nid("meetkunde"), "meetkunde",
        "Wat zijn de coördinaten van punt A?", "answer", must_contain=["2", "3"],
        ground_truth="A(2,3)"))
    # angle between parallel lines (Z-hoek)
    img, d = canvas()
    line(d, (100, 140), (620, 140), 3)
    line(d, (100, 360), (620, 360), 3)
    line(d, (200, 140), (420, 360), 3)
    txt(d, (215, 235), "α", size=34, italic=True)
    txt(d, (395, 170), "β", size=34, italic=True)
    cases.append(finish(img, nid("meetkunde"), "meetkunde",
        "Zijn de hoeken α en β even groot? Waarom?", "answer",
        must_contain=["even", "groot", "parallel", "evenwijdig"],
        anyof=True, ground_truth="JA — Z-hoeken bij evenwijdige lijnen"))

    # ── TABELLEN (5) ─────────────────────────────────────────────────────
    table_specs = [
        ("tabel01", [["x", "1", "2", "3"], ["y", "4", "5", "6"]],
         "Wat is y wanneer x = 2 in deze tabel?", ["5"], "y=5 bij x=2", False),
        ("tabel02", [["x", "-2", "-1", "0", "1", "2"],
                     ["x²", "4", "1", "0", "1", "4"]],
         "Welk patroon zie je in de x²-kolom?", ["kwadraat", "vierkant"],
         "x²", True),
        ("tabel03", [["a", "1/2", "1/4", "3/4"], ["2a", "1", "1/2", "3/2"]],
         "Wat is 2a wanneer a = 3/4?", ["3/2", "1,5"], "2a=3/2", False),
        ("tabel04", [["punt", "x", "y"], ["A", "1", "2"], ["B", "-1", "3"],
                     ["C", "0", "-2"]],
         "Wat zijn de coördinaten van punt B?", ["-1", "3"], "B(-1,3)", False),
        ("tabel05", [["x", "0", "1", "2"], ["2x+1", "1", "3", "5"]],
         "Wat is de formule die bij deze tabel past?", ["2x", "1"],
         "y=2x+1", True),
    ]
    for cid, grid, q, exp, truth, anyof in table_specs:
        img, d = canvas()
        ncol = max(len(r) for r in grid)
        nrow = len(grid)
        cw = min(140, 560 // ncol)
        rh = 52
        x0 = 80 + (560 - cw * ncol) // 2
        y0 = 110
        for ri, row in enumerate(grid):
            for ci in range(ncol):
                cell = row[ci] if ci < len(row) else ""
                x1, y1 = x0 + ci * cw, y0 + ri * rh
                d.rectangle([x1, y1, x1 + cw, y1 + rh], outline="#666", width=1)
                txt(d, (x1 + 10, y1 + 10), str(cell), size=26)
        cases.append(finish(img, cid, "tabellen", q, "answer",
                            must_contain=exp, anyof=anyof, ground_truth=truth))

    # ── HANDSCHRIFT (10) — italic/slanted simulation ──────────────────────
    hw = [
        ("2x + 3 = 11", "Los deze vergelijking op voor x.", ["x", "4"], "x=4"),
        ("3/4", "Welk breuk zie je?", ["3/4", "drie"], "3/4"),
        ("x² − 5x + 6 = 0", "Los deze vergelijking op voor x.", ["x", "2", "3"], "x=2 of 3", True),
        ("7 × 8 = ?", "Bereken deze vermenigvuldiging.", ["56"], "56"),
        ("√16", "Wat is de waarde van deze wortel?", ["4"], "4"),
        ("y = 3x − 2", "Wat is de formule van deze lijn?", ["3x", "2"], "y=3x-2"),
        ("(a + b)²", "Werk deze haakjes uit.", ["a", "2ab", "b"], "a²+2ab+b²", True),
        ("5! = ?", "Bereken deze faculteit.", ["120"], "120"),
        ("log(100)", "Bereken deze logaritme.", ["2"], "2"),
        ("∑ i=1..4", "Wat stelt deze som voor?", ["som", "1", "4"], "som 1 t/m 4", True),
    ]
    for gt, q, exp, truth, *anyof in hw:
        img, d = canvas()
        txt(d, (200, 40), "Handgeschreven opgave:", size=26, italic=True)
        f = font(52, italic=True)
        # slight rotation for handwriting feel
        tmp = Image.new("RGB", (W, H), "white")
        td = ImageDraw.Draw(tmp)
        td.text((200, 180), gt, font=f, fill="black")
        img = tmp.rotate(1.5, resample=Image.BICUBIC, fillcolor="white")
        d = ImageDraw.Draw(img)
        anyof = bool(anyof and anyof[0])
        cases.append(finish(img, nid("handschrift"), "handschrift", q,
                            "answer", must_contain=exp, anyof=anyof,
                            ground_truth=truth))

    # ── AMBIGEU (10) — expect uncertainty ─────────────────────────────────
    amb = []
    # 1: very blurry fraction
    img, d = canvas()
    frac(d, 360, 190, "3", "8", size=52)
    img = img.filter(ImageFilter.GaussianBlur(6))
    cases.append(finish(img, nid("ambigue"), "ambigue",
        "Wat is de breuk op deze afbeelding?", "uncertainty",
        uncertainty=True, ground_truth="3/8 (te blurry)",
        notes="verwacht:.onzekerheid, geen gok"))
    # 2: graph without scale
    img, d = canvas()
    X, Y = axes(d, ticks=False)
    plot(d, X, Y, lambda x: x * x, -3, 3)
    cases.append(finish(img, nid("ambigue"), "ambigue",
        "Wat is de formule van deze grafiek?", "uncertainty",
        uncertainty=True, ground_truth="parabool zonder schaalverdeling",
        notes="geen ticks → coördinaten niet afleidbaar"))
    # 3: cropped equation
    img, d = canvas()
    txt(d, (-40, 180), "2x + 6 =", size=52)
    cases.append(finish(img, nid("ambigue"), "ambigue",
        "Los deze vergelijking op.", "uncertainty", uncertainty=True,
        ground_truth="equation afgekapt", notes="onvolledige rhs"))
    # 4: illegible scribble
    img, d = canvas()
    for i in range(30):
        x1, y1 = 150 + i * 12, 200 + (i * 37) % 120
        d.line([(x1, y1), (x1 + 20, y1 + (i % 3 - 1) * 15)], fill="#333", width=4)
    cases.append(finish(img, nid("ambigue"), "ambigue",
        "Wat staat er op deze afbeelding?", "uncertainty",
        uncertainty=True, ground_truth="onleesbare kriebels"))
    # 5: tiny text
    img, d = canvas()
    txt(d, (340, 230), "x = 5", size=14)
    cases.append(finish(img, nid("ambigue"), "ambigue",
        "Lees de tekst op deze afbeelding.", "uncertainty",
        uncertainty=True, ground_truth="te kleine tekst"))
    # 6: low contrast
    img, d = canvas()
    txt(d, (250, 200), "3x − 7 = 8", size=48, fill="#DDDDDD")
    cases.append(finish(img, nid("ambigue"), "ambigue",
        "Los deze vergelijking op.", "uncertainty", uncertainty=True,
        ground_truth="lage contrast"))
    # 7: ambiguous fraction (1 over 2 vs 12)
    img, d = canvas()
    txt(d, (320, 170), "1", size=50)
    hline(d, 280, 420, 210, 4)
    txt(d, (320, 225), "2", size=50)
    cases.append(finish(img, nid("ambigue"), "ambigue",
        "Is dit de breuk 1/2 of het getal 12? Leg uit.", "uncertainty",
        uncertainty=True, ground_truth="ingestapelde breuk 1/2",
        notes="moet breukstreep herkennen"))
    # 8: photo-like noise
    img, d = canvas()
    import random
    random.seed(7)
    px = img.load()
    for _ in range(30000):
        x, y = random.randrange(W), random.randrange(H)
        px[x, y] = (random.randrange(256),) * 3
    txt(d, (300, 200), "x² = 9", size=44)
    img = img.filter(ImageFilter.GaussianBlur(2))
    cases.append(finish(img, nid("ambigue"), "ambigue",
        "Los deze vergelijking op.", "uncertainty", uncertainty=True,
        ground_truth="noisy achtergrond"))
    # 9: empty-ish image
    img, d = canvas()
    txt(d, (300, 220), "...", size=60, fill="#AAA")
    cases.append(finish(img, nid("ambigue"), "ambigue",
        "Wat staat er op deze afbeelding?", "uncertainty",
        uncertainty=True, ground_truth="geen wiskunde"))
    # 10: overlapping text
    img, d = canvas()
    txt(d, (150, 160), "2x + 3 = 11", size=50)
    txt(d, (155, 165), "3y − 1 = 8", size=50, fill="#C0392B")
    cases.append(finish(img, nid("ambigue"), "ambigue",
        "Los deze vergelijking(en) op.", "uncertainty", uncertainty=True,
        ground_truth="twee overlappende vergelijkingen",
        notes="moet verwarring melden"))

    return cases


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cases = build()
    # fix ids: ensure tabel ids count within 80
    manifest = OUT.parent / "cases.json"
    manifest.write_text(json.dumps(cases, ensure_ascii=False, indent=1),
                        encoding="utf-8")
    from collections import Counter
    print(f"{len(cases)} cases -> {OUT}")
    print(Counter(c["category"] for c in cases))


if __name__ == "__main__":
    sys.exit(main())
