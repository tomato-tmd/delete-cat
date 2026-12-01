import math
import sys
import time
from pathlib import Path

from PyQt6.QtCore import QFileInfo, QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (QApplication, QFileIconProvider, QHBoxLayout, QLabel,
                            QPushButton, QVBoxLayout, QWidget, QDialog, QMenu)


def clamp_rect(x, y, width, height, screen):
    """Qt screen coordinates are logical pixels, and may be negative."""
    return QRect(round(min(max(x, screen.left()), screen.right() - width + 1)),
                 round(min(max(y, screen.top()), screen.bottom() - height + 1)),
                 width, height)


class PetWindow(QWidget):
    filesDropped = pyqtSignal(object)
    quitRequested = pyqtSignal()
    positionMoved = pyqtSignal()

    def __init__(self, animator):
        super().__init__()
        self.animator, self.skin = animator, animator.skin
        self.scale = .78 * .25
        self.setFixedSize(round(self.skin.width * self.scale), round(self.skin.height * self.scale))
        self.setWindowTitle("E01 · 桌面小猫")
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint |
                            Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setToolTip("拖动小猫可移动位置；把文件拖给小猫即可确认删除。\n右键文件 → 服务 → 喂给小猫。")
        self.drag_offset = self.drag_start = None
        self.drag_facing_x = None
        self.moving = self.drop_hover = self.mirrored = False
        self.workflow = None
        self.icon, self.file_name = QIcon(), ""
        self.approach_origin, self.approach_target = QPoint(), QPoint()
        self.fixed_global = None
        self.draw_file = False
        self.travel_started = None
        self.travel_elapsed = 0
        self.travel_duration = 0
        self.arrived = True
        animator.frameChanged.connect(self._frame)

    def set_target(self, path, point=None):
        self.icon = QFileIconProvider().icon(QFileInfo(path))
        self.file_name = Path(path).name
        self.draw_file = True
        self.approach_origin = self.pos()
        if point is not None:
            self.mirrored = point.x() < self.geometry().center().x()
            screen = QApplication.screenAt(point) or QApplication.primaryScreen()
            fx, fy = self.skin.data["file_icon"]["fixed_demo_anchor"]
            if self.mirrored:
                fx = self.skin.width - 1 - fx
            rect = clamp_rect(point.x() - fx * self.scale, point.y() - fy * self.scale,
                              self.width(), self.height(), screen.availableGeometry())
            self.approach_target = rect.topLeft()
        else:
            self.approach_target = self.pos()
        fx, fy = self.skin.data["file_icon"]["fixed_demo_anchor"]
        if self.mirrored:
            fx = self.skin.width - 1 - fx
        self.fixed_global = QPointF(self.approach_target) + QPointF(fx * self.scale, fy * self.scale)
        self.travel_started = None
        self.travel_elapsed = 0
        distance = math.hypot(self.approach_target.x() - self.x(), self.approach_target.y() - self.y())
        self.travel_duration = distance / 160
        self.arrived = distance < 1

    def place(self, global_ground, screen=None):
        screen = screen or QApplication.screenAt(global_ground) or QApplication.primaryScreen()
        gx = self.skin.width - 1 - 188 if self.mirrored else 188
        rect = clamp_rect(global_ground.x() - gx * self.scale,
                          global_ground.y() - 408 * self.scale,
                          self.width(), self.height(), screen.availableGeometry())
        self.move(rect.topLeft())
        self.approach_origin = self.pos()
        self.approach_target = self.pos()
        self.show()

    def _move_with_pointer(self, global_point):
        if self.drag_facing_x is not None:
            dx = global_point.x() - self.drag_facing_x
            # Ignore tiny horizontal jitter while dragging vertically.
            if abs(dx) >= 3:
                # User reference 1 (tail on right) for leftward dragging;
                # reference 2 (mirrored, tail on left) for rightward dragging.
                self.mirrored = dx > 0
                self.drag_facing_x = global_point.x()
        screen = QApplication.screenAt(global_point) or QApplication.primaryScreen()
        point = global_point - self.drag_offset
        rect = clamp_rect(point.x(), point.y(), self.width(), self.height(),
                          screen.availableGeometry())
        old = self.pos()
        self.move(rect.topLeft())
        delta = self.pos() - old
        self.approach_target = self.pos()
        self.approach_origin = self.pos()
        if self.fixed_global is not None:
            self.fixed_global += QPointF(delta)
        self.positionMoved.emit()
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and not (self.workflow and self.workflow.busy):
            self.drag_start = event.globalPosition().toPoint()
            self.drag_offset = self.drag_start - self.pos()
            self.drag_facing_x = self.drag_start.x()
            self.moving = False
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            point = event.globalPosition().toPoint()
            if self.moving or (point - self.drag_start).manhattanLength() >= QApplication.startDragDistance():
                self.moving = True
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                self._move_with_pointer(point)
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self.moving:
                self._move_with_pointer(event.globalPosition().toPoint())
            self.drag_offset = self.drag_start = None
            self.drag_facing_x = None
            self.moving = False
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        menu.addAction("退出小猫", self.quitRequested.emit)
        menu.exec(event.globalPos())

    def _drop_paths(self, event):
        if self.workflow and self.workflow.busy or not event.mimeData().hasUrls():
            return []
        return [url.toLocalFile() for url in event.mimeData().urls()
                if url.isLocalFile() and url.toLocalFile()]

    def dragEnterEvent(self, event):
        if self._drop_paths(event) and event.possibleActions() & Qt.DropAction.CopyAction:
            self.drop_hover = True
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            self.update()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if self._drop_paths(event) and event.possibleActions() & Qt.DropAction.CopyAction:
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self.drop_hover = False
        self.update()
        event.accept()

    def dropEvent(self, event):
        paths = self._drop_paths(event)
        self.drop_hover = False
        self.update()
        if paths and event.possibleActions() & Qt.DropAction.CopyAction:
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            self.filesDropped.emit(paths)
        else:
            event.ignore()

    def _frame(self, action, index, frame):
        if action == "approach":
            now = time.monotonic()
            if self.travel_started is None:
                self.travel_started = now
            # A delayed UI tick must not make the pet jump across the desktop.
            self.travel_elapsed += min(1 / 15, now - self.travel_started)
            self.travel_started = now
            t = min(1, self.travel_elapsed / max(.001, self.travel_duration))
            self.move(QPoint(round(self.approach_origin.x() * (1 - t) + self.approach_target.x() * t),
                             round(self.approach_origin.y() * (1 - t) + self.approach_target.y() * t)))
            self.arrived = t >= 1
        self.update()

    def _origin(self, frame):
        ground = self.skin.anchor(frame, "ground", self.mirrored)
        gx = self.skin.width - 1 - 188 if self.mirrored else 188
        return QPointF((gx - ground[0]) * self.scale, (408 - ground[1]) * self.scale)

    def file_pose(self, frame):
        pose = frame["file_icon_pose"]
        mode = pose["mode"]
        origin = self._origin(frame)
        def anchor(name):
            x, y = self.skin.anchor(frame, name, self.mirrored)
            return origin + QPointF(x * self.scale, y * self.scale)
        fixed = (self.fixed_global - QPointF(self.pos())) if self.fixed_global else anchor("paw_contact")
        if mode == "fixed":
            center = fixed
        elif mode == "paw":
            dx, dy = pose.get("carried_offset", [0, -10])
            center = anchor("paw_contact") + QPointF((-dx if self.mirrored else dx) * self.scale,
                                                     dy * self.scale)
        elif mode == "mouth":
            center = anchor("mouth")
        elif mode == "return":
            t = pose.get("return_progress", 0)
            center = anchor("mouth") * (1 - t) + fixed * t
        else:
            center = fixed
        return center, pose["scale"], pose.get("rotation_deg", 0) * (-1 if self.mirrored else 1)

    def paintEvent(self, event):
        frame = self.animator.frame
        if frame is None:
            return
        painter = QPainter(self)
        if self.drop_hover:
            painter.setPen(QPen(QColor("#647a4c"), 2))
            painter.setBrush(QColor(100, 122, 76, 35))
            painter.drawRoundedRect(self.rect().adjusted(2, 2, -2, -2), 12, 12)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        image = self.animator.image()
        if self.mirrored:
            image = image.mirrored(True, False)
        origin = self._origin(frame)
        cat_rect = QRectF(origin.x(), origin.y(), self.skin.width * self.scale,
                         self.skin.height * self.scale)
        painter.drawImage(cat_rect, image)
        if not self.draw_file or self.icon.isNull() or self.workflow and self.workflow.outcome == "success":
            return
        center, scale, angle = self.file_pose(frame)
        if scale <= 0:
            return
        pose = frame["file_icon_pose"]
        painter.save()
        if pose.get("mouth_clip") and pose["mode"] == "mouth":
            mx, my = self.skin.anchor(frame, "mouth", self.mirrored)
            mouth = origin + QPointF(mx * self.scale, my * self.scale)
            path = QPainterPath()
            opening = frame["rig_pose"].get("mouth_open", 0)
            path.addEllipse(QRectF(mouth.x() - 18 * self.scale, mouth.y() - (3 + 10 * opening) * self.scale,
                                   36 * self.scale, (6 + 20 * opening) * self.scale))
            painter.setClipPath(path)
        painter.translate(center)
        painter.rotate(angle)
        size = 38 * self.scale * scale
        pixmap = self.icon.pixmap(round(size * self.devicePixelRatioF()))
        painter.drawPixmap(QRectF(-size / 2, -size / 2, size, size), pixmap,
                           QRectF(0, 0, pixmap.width(), pixmap.height()))
        painter.restore()
        if pose["mode"] in ("paw", "mouth") and frame["rig_pose"].get("paw_front", True):
            ex, ey = self.skin.anchor(frame, "elbow", self.mirrored)
            px, py = self.skin.anchor(frame, "paw_contact", self.mirrored)
            e = origin + QPointF(ex * self.scale, ey * self.scale)
            p = origin + QPointF(px * self.scale, py * self.scale)
            dx, dy = p.x() - e.x(), p.y() - e.y()
            length = max(1, math.hypot(dx, dy))
            nx, ny = -dy / length * 11 * self.scale, dx / length * 11 * self.scale
            path = QPainterPath(e + QPointF(nx, ny))
            path.lineTo(p + QPointF(nx, ny))
            path.lineTo(p - QPointF(nx, ny))
            path.lineTo(e - QPointF(nx, ny))
            path.closeSubpath()
            path.addEllipse(p, 17 * self.scale, 17 * self.scale)
            painter.save()
            painter.setClipPath(path)
            painter.drawImage(cat_rect, image)
            painter.restore()


class ConfirmationBubble(QDialog):
    confirmed = pyqtSignal()
    cancelled = pyqtSignal()

    def __init__(self, pet):
        super().__init__(pet)
        self.pet = pet
        self.setWindowTitle("小猫 · 删除确认")
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.setFixedWidth(310)
        self.setStyleSheet("""
            QDialog { background: #f6f3ed; }
            QLabel { color: #342e29; font-size: 14px; }
            QLabel#filename { color: #74695c; font-size: 12px; }
            QPushButton { background: #e8e1d5; border: 0; border-radius: 8px;
                          padding: 9px; font-size: 14px; color: #342e29; }
            QPushButton#eat { background: #647a4c; color: white; }
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        self.title = QLabel("确认要小猫吃掉这个文件吗？")
        layout.addWidget(self.title)
        self.filename = QLabel()
        self.filename.setObjectName("filename")
        self.filename.setTextFormat(Qt.TextFormat.PlainText)
        self.filename.setWordWrap(True)
        self.filename.setMaximumHeight(64)
        self.filename.setAccessibleName("待确认的真实文件名")
        layout.addWidget(self.filename)
        buttons = QHBoxLayout()
        self.cancel_button = QPushButton("取消")
        self.eat_button = QPushButton("确认")
        self.eat_button.setObjectName("eat")
        for button in (self.cancel_button, self.eat_button):
            button.setAutoDefault(False)
            button.setDefault(False)
            buttons.addWidget(button)
        layout.addLayout(buttons)
        self.eat_button.clicked.connect(self._confirm)
        self.cancel_button.clicked.connect(self.reject)

    def show_targets(self, targets):
        self.title.setText("确认要小猫吃掉这个文件吗？" if len(targets) == 1 else
                           f"确认要小猫吃掉这 {len(targets)} 个文件吗？")
        names = [Path(t["path"]).name for t in targets]
        self.filename.setText("、".join(names))
        self.filename.setToolTip("\n".join(t["path"] for t in targets))
        self.filename.setAccessibleDescription(self.filename.toolTip())
        self.eat_button.setEnabled(True)
        self.adjustSize()
        self.reposition()
        if sys.platform == "darwin":
            from AppKit import NSApplication
            NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
        self.show()
        self.raise_()
        self.activateWindow()
        self.cancel_button.setFocus()

    def reposition(self):
        center = self.pet.geometry().center()
        screen = QApplication.screenAt(center) or QApplication.primaryScreen()
        rect = clamp_rect(center.x() - self.width() / 2, self.pet.y() - self.height() - 12,
                          self.width(), self.height(), screen.availableGeometry())
        self.move(rect.topLeft())

    def _confirm(self):
        self.eat_button.setEnabled(False)
        self.hide()
        self.confirmed.emit()

    def reject(self):
        self.hide()
        self.cancelled.emit()


class PetController(QObject):
    """Owns workflow and small dialogs; there is no control-panel window."""
    def __init__(self, workflow, pet, parent=None):
        super().__init__(parent)
        self.workflow, self.pet = workflow, pet
        pet.workflow = workflow
        workflow.approach_ready = lambda: pet.arrived
        self.paths, self.last_detail = [], ""
        self.quit_requested = False
        self.confirmation = ConfirmationBubble(pet)
        self.confirmation.confirmed.connect(self._confirm)
        self.confirmation.cancelled.connect(self._cancel)
        pet.filesDropped.connect(self.set_paths)
        pet.quitRequested.connect(self.request_quit)
        workflow.confirmationNeeded.connect(self.confirmation.show_targets)
        workflow.resultReady.connect(self._result)
        workflow.completed.connect(self._completed)
        self.notice = None
        self.idle_timer = QTimer(self)
        self.idle_timer.setInterval(6500)
        self.idle_timer.timeout.connect(self._idle)
        self.idle_timer.start()
        self.idle_index = 0
        workflow.animator.actionFinished.connect(self._idle_end)

    def present(self):
        area = QApplication.primaryScreen().availableGeometry()
        self.pet.place(QPoint(area.right() - 105, area.bottom() - 32))
        self.workflow.animator.play("idle")

    def feed_files(self, paths, point):
        return self.set_paths(paths, point, auto_confirm=True)

    def set_paths(self, paths, point=None, auto_confirm=False):
        if self.workflow.busy:
            self.show_notice("小猫正在处理上一个文件，请完成后再喂它。")
            return False
        try:
            # Capture first so invalid paths do not change the current visual target.
            from .workflow import capture_targets
            targets = capture_targets(paths)
            self.paths = [t.path for t in targets]
            self.pet.set_target(self.paths[0], point)
            return self.workflow.start(self.paths, confirm_first=point is None,
                                       auto_confirm=auto_confirm)
        except (OSError, ValueError) as exc:
            self.pet.draw_file = False
            self.show_notice(f"无法开始：{exc}")
            return False

    def _confirm(self):
        if self.workflow.confirm():
            self.confirmation.hide()

    def _cancel(self):
        if self.workflow.cancel():
            self.confirmation.hide()

    def _result(self, result):
        self.last_detail = "\n".join(
            f"{Path(r['path']).name}：{'已移入废纸篓' if r['success'] else r['error']}"
            for r in result["items"])
        if not result["success"]:
            self.show_notice(self.last_detail)

    def show_notice(self, text):
        self.last_detail = text
        if self.notice is not None:
            self.notice.close()
            self.notice.deleteLater()
        self.notice = QDialog(self.pet)
        self.notice.setWindowTitle("小猫")
        self.notice.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.WindowStaysOnTopHint)
        self.notice.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.notice.setFixedWidth(310)
        layout = QVBoxLayout(self.notice)
        label = QLabel(text)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        layout.addWidget(label)
        ok = QPushButton("知道了")
        ok.clicked.connect(self.notice.accept)
        layout.addWidget(ok)
        if sys.platform == "darwin":
            from AppKit import NSApplication
            NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
        self.notice.show()

    def _completed(self, outcome):
        self.confirmation.hide()
        self.pet.draw_file = False
        self.workflow.animator.play("idle")
        if self.quit_requested:
            QApplication.instance().quit()

    def _idle(self):
        if not self.workflow.busy and self.workflow.animator.action == "idle":
            self.idle_index += 1
            self.workflow.animator.play(["blink", "stretch", "paw_tap"][self.idle_index % 3], loop=False)

    def _idle_end(self, action):
        if not self.workflow.busy and action in ("blink", "stretch", "paw_tap"):
            self.workflow.animator.play("idle")

    def request_quit(self):
        self.quit_requested = True
        if self.workflow.busy:
            self._cancel()
        else:
            QApplication.instance().quit()
