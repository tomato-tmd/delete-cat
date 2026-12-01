import time
from collections import OrderedDict

from PyQt6.QtCore import QObject, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QImage


class SpriteAnimator(QObject):
    frameChanged = pyqtSignal(str, int, object)
    actionFinished = pyqtSignal(str)
    eventReached = pyqtSignal(str)

    def __init__(self, skin, parent=None):
        super().__init__(parent)
        self.skin = skin
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._tick)
        self.action = None
        self.index = 0
        self.frame = None
        self.cache = OrderedDict()
        self.serial = 0
        self.fired_events = set()
        self.samples = []
        self.frames = []

    def image(self, frame=None):
        frame = frame or self.frame
        if frame is None:
            return QImage()
        key = frame["file"]
        if key not in self.cache:
            image = QImage(str(self.skin.resource(key)))
            if image.isNull():
                raise ValueError(f"Cannot decode frame: {key}")
            self.cache[key] = image
            if len(self.cache) > 96:
                self.cache.popitem(last=False)
        self.cache.move_to_end(key)
        return self.cache[key]

    def new_sequence(self):
        self.fired_events.clear()
        self.samples.clear()

    def play(self, action, loop=None):
        previous = self.action
        self.stop()
        spec = self.skin.actions[action]
        bridge = self.skin.data.get("transitions", {}).get(f"{previous}__{action}", [])
        self.action = action
        self.loop = spec["loop"] if loop is None else loop
        self.frames = [(f, -len(bridge) + i) for i, f in enumerate(bridge)]
        self.frames += [(f, i) for i, f in enumerate(spec["frames"])]
        self.loop_start = len(bridge)
        # Decode once before starting the clock; UI remains responsive during playback.
        for frame, _ in self.frames:
            self.image(frame)
        self.index = 0
        self.started = time.monotonic()
        self.deadline = self.started
        self._show()
        self._schedule()

    def stop(self):
        self.timer.stop()
        self.serial += 1

    def _show(self):
        frame, index = self.frames[self.index]
        self.frame = frame
        self.samples.append((self.action, index, time.monotonic()))
        self.frameChanged.emit(self.action, index, frame)
        if index >= 0:
            for event in self.skin.events_at(self.action, index):
                key = event["event_id"]
                if key not in self.fired_events:
                    self.fired_events.add(key)
                    self.eventReached.emit(key)
        self.deadline += frame["duration_ms"] / 1000

    def _schedule(self):
        self.timer.start(max(1, round((self.deadline - time.monotonic()) * 1000)))

    def _tick(self):
        serial = self.serial
        while time.monotonic() >= self.deadline - 0.0005:
            self.index += 1
            if self.index >= len(self.frames):
                self.actionFinished.emit(self.action)
                if self.serial != serial:
                    return
                if not self.loop:
                    self.stop()
                    return
                self.index = self.loop_start
            self._show()
            if self.serial != serial:
                return
        self._schedule()
