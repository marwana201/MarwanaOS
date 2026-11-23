"""Persistent worksheet model, correct question generation and PDF output."""
from __future__ import annotations

from fractions import Fraction
from pathlib import Path
from random import randint
from textwrap import wrap
from uuid import uuid4

from PIL import Image, ImageDraw, ImageFont

from core.data_store import read_json, write_json

DOCUMENT_FILE = "math_studio_documents.json"
QUESTION_FILE = "math_studio_questions.json"


def blank_document():
    return {"id": uuid4().hex, "title": "Nieuw werkblad", "subtitle": "",
            "level": "Standaard", "blocks": []}


def load_documents():
    return read_json(DOCUMENT_FILE, [])


def save_documents(documents):
    write_json(DOCUMENT_FILE, documents)


def load_question_bank():
    return read_json(QUESTION_FILE, [])


def save_question_bank(questions):
    write_json(QUESTION_FILE, questions)


def new_block(kind, prompt, answer="", explanation="", points=1, **extra):
    return {"id": uuid4().hex, "kind": kind, "prompt": prompt, "answer": answer,
            "explanation": explanation, "points": int(points), **extra}


def generate_questions(topic, level="Standaard", amount=5):
    """Generate algebraically checked questions; every result is computed first."""
    amount = max(1, min(int(amount), 30))
    multiplier = {"Basis": 6, "Standaard": 12, "Uitdaging": 24}.get(level, 12)
    questions = []
    for _ in range(amount):
        if topic == "Breuken":
            a, b = randint(1, multiplier), randint(2, multiplier)
            c, d = randint(1, multiplier), randint(2, multiplier)
            result = Fraction(a, b) + Fraction(c, d)
            questions.append(new_block("question", f"Bereken: {a}/{b} + {c}/{d}", str(result),
                                       f"Breng op gelijke noemer en vereenvoudig: {result}."))
        elif topic == "Procenten":
            percent, value = randint(5, 75), randint(2, multiplier) * 10
            result = percent * value / 100
            questions.append(new_block("question", f"Bereken {percent}% van {value}.", f"{result:g}",
                                       f"{percent}/100 × {value} = {result:g}."))
        elif topic == "Verhoudingen":
            a, b, factor = randint(1, 8), randint(1, 8), randint(2, multiplier)
            questions.append(new_block("question", f"Een verhouding is {a}:{b}. Als het eerste deel {a*factor} is, hoe groot is het tweede deel?", str(b*factor), f"De schaalfactor is {factor}, dus {b} × {factor} = {b*factor}."))
        elif topic == "Negatieve getallen":
            a, b = randint(-multiplier, multiplier), randint(-multiplier, multiplier)
            result = a - b
            questions.append(new_block("question", f"Bereken: ({a}) − ({b})", str(result), f"{a} − ({b}) = {result}."))
        elif topic == "Machten en wortels":
            base, power = randint(2, 6), randint(2, 3)
            result = base ** power
            questions.append(new_block("question", f"Bereken: {base}^{power}", str(result), f"{base} tot de macht {power} is {result}."))
        elif topic == "Lineaire verbanden":
            slope, intercept, x = randint(-5, 7), randint(-10, 10), randint(-multiplier, multiplier)
            y = slope * x + intercept
            questions.append(new_block("question", f"Voor y = {slope}x {'+' if intercept >= 0 else '−'} {abs(intercept)}: bereken y bij x = {x}.", str(y), f"y = {slope} × {x} {'+' if intercept >= 0 else '−'} {abs(intercept)} = {y}."))
        elif topic == "Vergelijkingen":
            x, coefficient, constant = randint(-10, 10), randint(2, 9), randint(-10, 10)
            rhs = coefficient * x + constant
            questions.append(new_block("question", f"Los op: {coefficient}x {'+' if constant >= 0 else '−'} {abs(constant)} = {rhs}", f"x = {x}", f"Trek {constant} af en deel door {coefficient}: x = {x}."))
        elif topic == "Meetkunde":
            width, height = randint(2, multiplier), randint(2, multiplier)
            area = width * height
            questions.append(new_block("question", f"Een rechthoek is {width} cm bij {height} cm. Bereken de oppervlakte.", f"{area} cm²", f"Oppervlakte = {width} × {height} = {area} cm².", figure="rectangle"))
        elif topic == "Oppervlakte en inhoud":
            length, width, height = randint(2, multiplier), randint(2, multiplier), randint(2, multiplier)
            volume = length * width * height
            questions.append(new_block("question", f"Een balk is {length} cm × {width} cm × {height} cm. Bereken de inhoud.", f"{volume} cm³", f"Inhoud = {length} × {width} × {height} = {volume} cm³.", figure="cuboid"))
        else:  # Statistiek
            values = [randint(1, multiplier * 2) for _ in range(5)]
            mean = sum(values) / len(values)
            questions.append(new_block("question", f"Bereken het gemiddelde van: {', '.join(map(str, values))}.", f"{mean:g}", f"Som = {sum(values)}; deel door {len(values)}: {mean:g}."))
    return questions


def draw_document_pdf(document, path, answers=False):
    """Export a print-ready A4 PDF using Pillow, available in every build."""
    path = Path(path)
    page_size = (1654, 2339)  # A4 at approximately 150 dpi
    margin, line = 110, 39
    pages, image = [], Image.new("RGB", page_size, "white")
    draw = ImageDraw.Draw(image)
    try:
        title_font = ImageFont.truetype("segoeuib.ttf", 34)
        text_font = ImageFont.truetype("segoeui.ttf", 22)
    except OSError:
        title_font = text_font = ImageFont.load_default()
    y = margin

    def page_break():
        nonlocal image, draw, y
        pages.append(image)
        image = Image.new("RGB", page_size, "white")
        draw = ImageDraw.Draw(image)
        y = margin

    def lines(text, font=text_font):
        nonlocal y
        for paragraph in str(text).splitlines() or [""]:
            for part in wrap(paragraph, width=105) or [""]:
                if y > page_size[1] - margin - line:
                    page_break()
                draw.text((margin, y), part, fill="#151A20", font=font)
                y += line

    draw.text((margin, y), document.get("title", "Werkblad"), fill="#09111D", font=title_font); y += 58
    lines(document.get("subtitle", "")); y += 22
    for number, block in enumerate(document.get("blocks", []), 1):
        if block.get("kind") == "text":
            lines(block.get("prompt", "")); y += 12; continue
        label = f"{number}. {block.get('prompt', '')}  ({block.get('points', 1)} pt)"
        lines(label)
        if block.get("kind") == "graph":
            if y > page_size[1] - margin - 280:
                page_break()
            left, top, size = margin + 40, y + 12, 235
            draw.rectangle((left, top, left + size, top + size), outline="#89949D", width=2)
            for offset in range(0, size + 1, 24):
                draw.line((left + offset, top, left + offset, top + size), fill="#E1E5E8")
                draw.line((left, top + offset, left + size, top + offset), fill="#E1E5E8")
            draw.line((left, top + size / 2, left + size, top + size / 2), fill="#111820", width=2)
            draw.line((left + size / 2, top, left + size / 2, top + size), fill="#111820", width=2)
            slope, intercept = block.get("slope", 1), block.get("intercept", 0)
            points = []
            for px in range(size + 1):
                x = (px - size / 2) / 12
                py = size / 2 - (slope * x + intercept) * 12
                points.append((left + px, top + py))
            draw.line(points, fill="#245E86", width=3)
            y = top + size + 24
        elif block.get("figure") in {"rectangle", "cuboid", "triangle", "circle"}:
            if y > page_size[1] - margin - 170:
                page_break()
            left, top = margin + 40, y + 8
            if block["figure"] == "rectangle":
                draw.rectangle((left, top, left + 220, top + 110), outline="#245E86", width=4)
            elif block["figure"] == "triangle":
                draw.polygon(((left, top + 125), (left + 120, top), (left + 240, top + 125)), outline="#245E86", width=4)
            elif block["figure"] == "circle":
                draw.ellipse((left, top, left + 150, top + 150), outline="#245E86", width=4)
            else:
                draw.rectangle((left, top + 35, left + 170, top + 145), outline="#245E86", width=3)
                draw.rectangle((left + 45, top, left + 215, top + 110), outline="#245E86", width=3)
                draw.line((left, top + 35, left + 45, top), fill="#245E86", width=3)
                draw.line((left + 170, top + 35, left + 215, top), fill="#245E86", width=3)
                draw.line((left + 170, top + 145, left + 215, top + 110), fill="#245E86", width=3)
            y = top + 170
        if answers:
            lines(f"Antwoord: {block.get('answer', '')}")
            lines(f"Uitwerking: {block.get('explanation', '')}")
        else:
            y += line * 2
    pages.append(image)
    path.parent.mkdir(parents=True, exist_ok=True)
    pages[0].save(path, "PDF", resolution=150, save_all=True, append_images=pages[1:])
    return path
