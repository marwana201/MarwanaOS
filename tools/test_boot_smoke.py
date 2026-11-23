"""Dependency-free regression checks for the non-GUI boot controller."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ui.boot_controller import BootController
from ui.boot_status import checks


class FakeApp:
    def __init__(self):
        self.jobs, self.cancelled = [], []

    def after(self, _delay, callback):
        job = f"job-{len(self.jobs)}"
        self.jobs.append((job, callback))
        return job

    def after_cancel(self, job):
        self.cancelled.append(job)

    def bind(self, _sequence, _callback, add=None):
        return "escape-handler"

    def unbind(self, _sequence, _handler):
        pass


class FakeRenderer:
    def __init__(self):
        self.states = []

    def set_state(self, *state, **options):
        self.states.append((state, options))


def main():
    planned = BootController.planned_duration_ms(len(checks()))
    assert planned <= 20_000, f"boot timeline exceeds 20 seconds: {planned} ms"

    app, renderer = FakeApp(), FakeRenderer()
    completions = []
    preparations = []
    controller = BootController(app, renderer, lambda: completions.append(True),
                                lambda: preparations.append(True))
    controller.start()
    controller.skip()
    controller.finish()
    assert completions == [True], "desktop transition must execute exactly once"
    assert preparations == [True], "Escape must also prepare the desktop exactly once"
    assert app.cancelled, "scheduled callbacks must be cancelled on skip"

    # A non-critical failing status control must not prevent the desktop hand-off.
    import ui.boot_controller as controller_module
    original_checks = controller_module.checks
    controller_module.checks = lambda: (("FAILING CHECK", lambda: (_ for _ in ()).throw(OSError())),)
    try:
        app, renderer = FakeApp(), FakeRenderer()
        completed = []
        controller = BootController(app, renderer, lambda: completed.append(True))
        controller.verify(instant=True)
        while app.jobs:
            _job, callback = app.jobs.pop(0)
            callback()
        assert completed == [True]
        assert ("FAILING CHECK", "WARNING") in controller.statuses
    finally:
        controller_module.checks = original_checks

    print("Boot controller smoke tests passed")


if __name__ == "__main__":
    main()
