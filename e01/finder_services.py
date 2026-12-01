"""Native macOS Services: selected paths come from Finder's service pasteboard."""
import time

from PyQt6.QtCore import QObject, QPoint, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QCursor
from PyQt6.QtWidgets import QApplication

SERVICE_DEFINITION = {
    "NSMenuItem": {"default": "喂给小猫"},
    "NSMessage": "feedFiles",
    "NSPortName": "E01MonsterDeleter",
    "NSSendTypes": ["NSFilenamesPboardType", "public.file-url"],
    "NSRequiredContext": {"NSApplicationIdentifier": "com.apple.finder"},
}


def cocoa_to_qt(x, y, primary_height):
    return QPoint(round(x), round(primary_height - y))


def pasteboard_paths(pasteboard):
    from AppKit import NSFilenamesPboardType
    from Foundation import NSURL
    # Prefer the explicit list: file URLs can otherwise be represented as one item.
    names = pasteboard.propertyListForType_(NSFilenamesPboardType)
    if names:
        return [str(name) for name in names if isinstance(name, str) and name]
    urls = pasteboard.readObjectsForClasses_options_([NSURL], {}) or []
    return [str(url.path()) for url in urls if url.isFileURL() and url.path()]


class FinderServices(QObject):
    requested = pyqtSignal(object, object)

    def __init__(self, controller, parent=None):
        super().__init__(parent)
        import objc
        from AppKit import NSEvent, NSEventMaskRightMouseDown, NSWorkspace
        from Foundation import NSObject
        self.last_click = None
        self.last_click_at = 0
        self.requested.connect(controller.feed_files, Qt.ConnectionType.QueuedConnection)
        bridge = self

        class E01ServiceProvider(NSObject):
            @objc.signature(b"v@:@@o^@")
            def feedFiles_userData_error_(self, pasteboard, user_data, error):
                try:
                    paths = pasteboard_paths(pasteboard)
                    if not paths:
                        return "没有收到 Finder 选中的文件，请重新右键文件。"
                    from Foundation import NSLog
                    NSLog("E01 service received %ld selected item(s)", len(paths))
                    bridge.requested.emit(paths, bridge.target_point())
                    return None
                except Exception as exc:
                    return str(exc)

        self.provider = E01ServiceProvider.alloc().init()
        self.register()
        # Qt finishes installing its Cocoa delegate when the native event loop starts.
        # Rebind after that step so an app launched by Finder keeps this provider.
        QTimer.singleShot(0, self.register)

        def right_click(event):
            front = NSWorkspace.sharedWorkspace().frontmostApplication()
            if front and front.bundleIdentifier() == "com.apple.finder":
                p = event.locationInWindow()
                self.record_click(p.x, p.y)

        self.handler = right_click
        self.monitor = NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(
            NSEventMaskRightMouseDown, self.handler)

    def register(self):
        from AppKit import NSApplication, NSUpdateDynamicServices
        from Foundation import NSLog
        application = NSApplication.sharedApplication()
        application.setServicesProvider_(self.provider)
        NSUpdateDynamicServices()
        NSLog("E01 Finder service provider registered")

    def record_click(self, x, y):
        height = QApplication.primaryScreen().geometry().height()
        self.last_click = cocoa_to_qt(x, y, height)
        self.last_click_at = time.monotonic()

    def target_point(self):
        if self.last_click is not None and time.monotonic() - self.last_click_at < 30:
            point, self.last_click = self.last_click, None
            return point
        # On first invocation Finder can launch the app after the original click.
        return QCursor.pos()

    def close(self):
        from AppKit import NSEvent
        if self.monitor is not None:
            NSEvent.removeMonitor_(self.monitor)
            self.monitor = None
