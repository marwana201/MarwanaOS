"""Non-GUI checks for the lightweight MARWANA AI math formatter."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ui.chat_formatting import latex_to_readable


def main():
    formula = latex_to_readable(r"x^{2} + \sqrt{y} = \frac{-b \pm \sqrt{b^2-4ac}}{2a}")
    assert "²" in formula
    assert "√" in formula
    assert "⁄" in formula
    assert "±" in formula
    assert latex_to_readable(r"\pi r^2") == "π r²"
    print("Chat math formatting tests passed")


if __name__ == "__main__":
    main()
