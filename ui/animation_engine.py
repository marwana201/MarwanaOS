"""Small, cancellable Tk animation controller using only ``after`` callbacks."""
from math import cos, pi


class AnimationEngine:
    SPEEDS = {"fast": 120, "normal": 190, "calm": 300}

    def __init__(self, owner, settings):
        self.owner, self.settings, self._jobs = owner, settings, {}

    def cancel(self, key):
        job = self._jobs.pop(key, None)
        if job:
            try: self.owner.after_cancel(job)
            except Exception: pass

    def run(self, key, update, complete=None, steps=12):
        self.cancel(key)
        settings = self.settings()
        if not settings.get("enabled", True):
            update(1.0)
            return complete() if complete else None
        duration, step = self.SPEEDS.get(settings.get("speed"), 190), 0
        def tick():
            nonlocal step
            step += 1
            linear = min(step / steps, 1.0)
            update((1 - cos(pi * linear)) / 2)
            if linear < 1:
                self._jobs[key] = self.owner.after(max(1, duration // steps), tick)
            else:
                self._jobs.pop(key, None)
                if complete: complete()
        tick()

    def slide(self, key, widget, start_y, end_y, complete=None):
        self.run(key, lambda p: widget.place_configure(y=round(start_y + (end_y - start_y) * p)), complete)

    def shutdown(self):
        for key in tuple(self._jobs): self.cancel(key)
