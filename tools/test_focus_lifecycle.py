"""Offline checks for focus safety; no real Tk window is required."""

from pathlib import Path
import sys
from tkinter import TclError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ui.focus import safe_focus


class MissingWidget:
    def winfo_exists(self):
        return False


class DisappearingWidget:
    def winfo_exists(self):
        return True

    def winfo_toplevel(self):
        raise TclError("bad window path name")


class ActiveRoot:
    def winfo_exists(self):
        return True


class ActiveWidget:
    def __init__(self):
        self.focused = False

    def winfo_exists(self):
        return True

    def winfo_toplevel(self):
        return ActiveRoot()

    def focus_set(self):
        self.focused = True

    def focus_force(self):
        self.focused = True


def main():
    assert not safe_focus(MissingWidget())
    assert not safe_focus(DisappearingWidget())
    active = ActiveWidget()
    assert safe_focus(active) and active.focused
    print("Focus lifecycle tests passed")


if __name__ == "__main__":
    main()
