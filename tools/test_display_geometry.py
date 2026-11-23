"""Regression tests for geometry values without requiring a visible Tk root."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.display_geometry import MonitorGeometry


def main():
    monitor = MonitorGeometry(-1920, 0, 1920, 1080, 1920, 1040, 144)
    assert monitor.fullscreen_geometry == "1920x1080+-1920+0"
    assert monitor.dpi == 144
    assert monitor.windowed_geometry == "1280x820+-1600+110"
    print("Display geometry tests passed")


if __name__ == "__main__":
    main()
