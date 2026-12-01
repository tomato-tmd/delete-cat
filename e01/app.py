import argparse
import sys

from PyQt6.QtCore import QEvent, QTimer
from PyQt6.QtWidgets import QApplication, QMessageBox

from .animator import SpriteAnimator
from .desktop import PetController, PetWindow
from .skin import Skin
from .workflow import Workflow


class DesktopApplication(QApplication):
    def __init__(self, args):
        super().__init__(args)
        self.window = None
        self.pending_paths = []
        self.setApplicationName("E01 MonsterDeleter")
        self.setQuitOnLastWindowClosed(False)

    def event(self, event):
        if event.type() == QEvent.Type.FileOpen:
            path = event.file()
            if self.window and not self.window.workflow.busy:
                self.pending_paths.append(path)
                # Finder may deliver multiple FileOpen events; capture them as one batch.
                self.open_timer.start(100)
            elif self.window:
                self.window.show_notice("小猫正在处理上一个文件，请完成后再喂它。")
            else:
                self.pending_paths.append(path)
            return True
        return super().event(event)

    def open_pending(self):
        if self.window and self.pending_paths:
            paths, self.pending_paths = self.pending_paths, []
            self.window.set_paths(paths)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    # Finder's old process serial number argument is unrelated to file paths.
    argv = [arg for arg in argv if not arg.startswith("-psn_")]
    parser = argparse.ArgumentParser(description="E01 小猫文件废纸篓")
    parser.add_argument("paths", nargs="*")
    parser.add_argument("--skin", help="skin.json 路径")
    args = parser.parse_args(argv)
    app = DesktopApplication([sys.argv[0]])
    try:
        if sys.platform == "darwin":
            from AppKit import NSApplication, NSApplicationActivationPolicyAccessory
            NSApplication.sharedApplication().setActivationPolicy_(NSApplicationActivationPolicyAccessory)
        skin = Skin(args.skin)
        animator = SpriteAnimator(skin, app)
        workflow = Workflow(animator, parent=app)
        pet = PetWindow(animator)
        window = PetController(workflow, pet, app)
        if sys.platform == "darwin":
            from .finder_services import FinderServices
            app.finder_services = FinderServices(window, app)
            app.aboutToQuit.connect(app.finder_services.close)
    except Exception as exc:
        QMessageBox.critical(None, "E01 无法启动", str(exc))
        return 1
    app.window = window
    app.open_timer = QTimer(app)
    app.open_timer.setSingleShot(True)
    app.open_timer.timeout.connect(app.open_pending)
    window.present()
    if args.paths:
        QTimer.singleShot(0, lambda: window.set_paths(args.paths))
    elif app.pending_paths:
        app.open_timer.start(100)
    print("E01_READY: desktop pet shown; Finder feed is automatic; drops require confirmation; Dock hidden", flush=True)
    return app.exec()
