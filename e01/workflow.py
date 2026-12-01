import os
import stat
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path

from PyQt6.QtCore import QObject, QThread, pyqtSignal
from send2trash import send2trash


@dataclass
class Target:
    path: str
    identity: tuple

    @classmethod
    def capture(cls, path):
        # abspath preserves symlinks: trash the selected link, never its destination.
        path = os.path.abspath(os.fspath(path))
        s = os.lstat(path)
        if Path(path).parent == Path(path) or path == str(Path.home()):
            raise ValueError("不能将磁盘根目录或用户主目录作为目标")
        return cls(path, (s.st_dev, s.st_ino, stat.S_IFMT(s.st_mode)))

    def verify(self):
        s = os.lstat(self.path)
        if (s.st_dev, s.st_ino, stat.S_IFMT(s.st_mode)) != self.identity:
            raise RuntimeError("文件已被替换，请重新选择并确认")


def capture_targets(paths):
    targets, seen = [], set()
    for path in paths:
        target = Target.capture(path)
        if target.path not in seen:
            targets.append(target)
            seen.add(target.path)
    if not targets:
        raise ValueError("请选择至少一个文件或文件夹")
    for target in targets:
        if any(target.path != other.path and Path(target.path).is_relative_to(other.path)
               for other in targets):
            raise ValueError("请勿同时选择文件夹和该文件夹内的文件")
    return targets


class TrashWorker(QThread):
    completed = pyqtSignal(object)

    def __init__(self, targets, backend=send2trash, parent=None):
        super().__init__(parent)
        self.targets = targets
        self.backend = backend
        self.request_count = 0

    def run(self):
        results = [{"path": t.path, "success": False, "error": ""} for t in self.targets]
        try:
            for target in self.targets:
                target.verify()
            # One batch call, never retry. Some platforms can partially complete a batch.
            self.request_count = 1
            self.backend([t.path for t in self.targets])
            for result in results:
                result["success"] = not os.path.lexists(result["path"])
                if not result["success"]:
                    result["error"] = "系统操作返回，但文件仍在原路径"
        except Exception as exc:
            for result in results:
                # If a batch failed halfway, show each actual path outcome.
                result["success"] = self.request_count > 0 and not os.path.lexists(result["path"])
                result["error"] = "" if result["success"] else f"{type(exc).__name__}: {exc}"
        self.completed.emit({"items": results, "request_count": self.request_count,
                             "success": all(r["success"] for r in results)})


class Workflow(QObject):
    stateChanged = pyqtSignal(str)
    confirmationNeeded = pyqtSignal(object)
    resultReady = pyqtSignal(object)
    completed = pyqtSignal(str)
    actionStarted = pyqtSignal(str)

    BEFORE = ["appear", "approach", "sniff", "confirm"]
    EAT = ["anticipate", "reach", "grab", "pull", "bite", "swallow", "wait"]
    SUCCESS = ["chew", "lick", "success", "exit"]
    FAILURE = ["spit", "failure", "exit"]

    def __init__(self, animator, backend=send2trash, parent=None):
        super().__init__(parent)
        self.animator = animator
        self.backend = backend
        self.state = "idle"
        self.history = []
        self.worker = None
        self.targets = []
        self.committed = False
        self.confirmed = False
        self.cancel_requested = False
        self.result = None
        self.outcome = None
        self.sequence_id = None
        self.approach_ready = lambda: True
        animator.actionFinished.connect(self._finished_action)
        animator.eventReached.connect(self._event)

    @property
    def busy(self):
        return self.state not in ("idle", "done")

    def start(self, paths, preview=False, preview_outcome="success", confirm_first=False,
              auto_confirm=False):
        if self.busy or (self.worker is not None and self.worker.isRunning()):
            return False
        self.targets = [] if preview else capture_targets(paths)
        self.preview = preview
        self.confirm_first = confirm_first and not auto_confirm
        self.preview_outcome = preview_outcome
        self.sequence_id = uuid.uuid4().hex
        self.committed = self.cancel_requested = False
        # Explicit Finder "喂给小猫" is consent; drops still require the dialog.
        self.confirmed = bool(auto_confirm)
        self.result = self.outcome = None
        self.history = []
        self.animator.new_sequence()
        self.queue = (self.BEFORE[:-1] + self.EAT.copy() if auto_confirm else
                      ["confirm"] if self.confirm_first else self.BEFORE.copy())
        self._next()
        return True

    def _set_state(self, state):
        self.state = state
        self.history.append(state)
        self.stateChanged.emit(state)

    def _next(self):
        if not self.queue:
            self._set_state("done")
            self.completed.emit(self.outcome or "cancelled")
            return
        action = self.queue.pop(0)
        self._set_state(action)
        self.actionStarted.emit(action)
        self.animator.play(action, loop=True if action == "approach" else None)
        if action == "confirm":
            self.confirmationNeeded.emit([asdict(t) for t in self.targets])

    def confirm(self):
        if self.state != "confirm" or self.cancel_requested or self.confirmed:
            return False
        self.confirmed = True
        return True

    def cancel(self):
        if not self.busy or self.cancel_requested or self.outcome is not None:
            return False
        if self.committed:
            # Submitted file operations cannot be undone by stopping animation.
            return False
        self.cancel_requested = True
        return True

    def _finished_action(self, action):
        if not self.busy or action != self.state:
            return
        if self.cancel_requested and not self.committed:
            # Carrying poses reach the authored pull→cancel transition before release.
            if action in ("reach", "grab"):
                self.queue = ["grab", "pull"] if action == "reach" else ["pull"]
            elif action in ("pull", "bite", "swallow"):
                self.queue = ["cancel", "exit"] if action == "pull" else ["spit", "exit"]
                self.outcome = "cancelled"
                self.cancel_requested = False
            else:
                self.queue = ["exit"]
                self.outcome = "cancelled"
                self.cancel_requested = False
            self._next()
            return
        if action == "confirm":
            if self.confirmed:
                self.queue = (self.BEFORE[:-1] if self.confirm_first else []) + self.EAT.copy()
                self.confirm_first = False
                self._next()
            return
        if action == "wait":
            if self.result is not None:
                self.queue = self.SUCCESS.copy() if self.result["success"] else self.FAILURE.copy()
                self.outcome = "success" if self.result["success"] else "failure"
                self._next()
            return
        if action == "approach" and not self.approach_ready():
            return
        self._next()

    def _event(self, event):
        if event != "trash_commit" or self.committed or not self.confirmed or self.cancel_requested:
            return
        self.committed = True
        if self.preview:
            ok = self.preview_outcome == "success"
            self._result({"success": ok, "request_count": 0, "preview": True,
                          "items": [{"path": "演示文件.txt", "success": ok,
                                     "error": "" if ok else "演示：文件无法移入废纸篓"}]})
            return
        self.worker = TrashWorker(self.targets, self.backend, self)
        self.worker.completed.connect(self._result)
        self.worker.start()

    def _result(self, result):
        self.result = result
        self.resultReady.emit(result)
