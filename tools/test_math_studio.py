"""Small non-GUI regression checks for Math Studio's real document core."""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.math_studio import blank_document, draw_document_pdf, generate_questions


def main():
    topics = ("Breuken", "Procenten", "Verhoudingen", "Negatieve getallen", "Machten en wortels",
              "Lineaire verbanden", "Vergelijkingen", "Meetkunde", "Oppervlakte en inhoud", "Statistiek")
    for topic in topics:
        questions = generate_questions(topic, "Standaard", 3)
        assert len(questions) == 3 and all(q["answer"] for q in questions), topic
    document = blank_document()
    document["blocks"] = generate_questions("Vergelijkingen", "Basis", 2)
    with tempfile.TemporaryDirectory() as temp:
        pdf = draw_document_pdf(document, Path(temp) / "worksheet.pdf")
        assert pdf.exists() and pdf.stat().st_size > 500, "PDF export failed"
    print("Math Studio core tests passed")


if __name__ == "__main__":
    main()
