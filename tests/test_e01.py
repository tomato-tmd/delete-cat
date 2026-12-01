"""Only test-created fixtures may enter the real send2trash backend."""
import json
import os
import statistics
import tempfile
import threading
import time
from pathlib import Path

import pytest
from PyQt6.QtCore import QPoint, QPointF, QRect, Qt, QEvent, QMimeData, QUrl
from PyQt6.QtGui import QImage, QMouseEvent, QDragEnterEvent, QDropEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QMainWindow, QListWidget, QLabel
from send2trash import send2trash

from e01.animator import SpriteAnimator
from e01.desktop import PetController, PetWindow, clamp_rect
from e01.skin import Skin
from e01.workflow import Workflow, capture_targets

EVIDENCE = []


@pytest.fixture(scope="session")
def app():
    app = QApplication.instance() or QApplication(["E01 integration tests"])
    app.setQuitOnLastWindowClosed(False)
    return app


@pytest.fixture
def scene(app):
    animator = SpriteAnimator(Skin())
    pet = PetWindow(animator)
    workflow = Workflow(animator)
    controller = PetController(workflow, pet)
    controller.present()
    yield workflow, controller, pet
    animator.stop()
    controller.idle_timer.stop()
    if workflow.worker and workflow.worker.isRunning():
        workflow.worker.wait(5000)
    controller.confirmation.hide()
    if controller.notice:
        controller.notice.hide()
    pet.hide()
    controller.deleteLater()
    pet.deleteLater()
    QTest.qWait(20)


def wait_until(predicate, timeout=22000):
    started = time.monotonic()
    while not predicate():
        if time.monotonic() - started > timeout / 1000:
            raise AssertionError("Timed out waiting for Qt workflow")
        QTest.qWait(5)


def fixture_file(name="file.txt"):
    path = Path(tempfile.mkdtemp(prefix="e01-fixture-")) / name
    path.write_text("Created exclusively for E01 integration testing.\n", encoding="utf-8")
    return path


def finish(workflow):
    wait_until(lambda: workflow.state == "done")
    if workflow.worker:
        wait_until(lambda: not workflow.worker.isRunning())
    EVIDENCE.append({"history": workflow.history.copy(), "result": workflow.result,
                     "outcome": workflow.outcome})


def confirm(workflow, controller):
    wait_until(lambda: workflow.state == "confirm")
    controller.confirmation.eat_button.click()


def drop_files(pet, paths):
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(path)) for path in paths])
    point = QPoint(pet.width() // 2, pet.height() // 2)
    enter = QDragEnterEvent(point, Qt.DropAction.CopyAction, mime,
                            Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(pet, enter)
    if not enter.isAccepted():
        return False
    drop = QDropEvent(QPointF(point), Qt.DropAction.CopyAction, mime,
                     Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(pet, drop)
    return drop.isAccepted()


def test_all_authored_frames_decode_and_anchors(app):
    skin = Skin()
    count = 0
    for action in skin.actions.values():
        assert sum(f["duration_ms"] for f in action["frames"]) == action["duration_ms"]
        for frame in action["frames"]:
            image = QImage(str(skin.resource(frame["file"])))
            assert not image.isNull()
            assert (image.width(), image.height()) == (512, 448) and image.hasAlphaChannel()
            x, y = skin.anchor(frame, "mouth")
            mx, my = skin.anchor(frame, "mouth", True)
            assert x + mx == 511 and y == my
            assert skin.anchor(frame, "ground") == (188, 408)
            count += 1
    assert count == 352


def test_screen_bounds_and_retina_logical_geometry(scene):
    area = QRect(-1920, -300, 1920, 1080)
    for x, y in [(-5000, -5000), (0, 0), (5000, 5000), (-1200, 400)]:
        assert area.contains(clamp_rect(x, y, 100, 87, area))
    _, _, pet = scene
    pet.place(QPoint(0, 0))
    assert QApplication.primaryScreen().availableGeometry().contains(pet.geometry())


def test_real_trash_unicode_space_and_single_commit(scene):
    workflow, controller, _ = scene
    path = fixture_file("中文 空格 E01.txt")
    calls = []
    def backend(paths):
        assert paths == [str(path)]
        calls.append(paths)
        send2trash(paths)
    workflow.backend = backend
    assert controller.set_paths([str(path)])
    assert path.exists() and not workflow.committed
    assert controller.confirmation.title.text() == "确认要小猫吃掉这个文件吗？"
    assert controller.confirmation.filename.text() == path.name
    assert controller.confirmation.filename.toolTip() == str(path)
    for _ in range(4):
        controller.confirmation.eat_button.click()
    finish(workflow)
    workflow._event("trash_commit")
    assert len(calls) == 1 and not os.path.lexists(path)
    assert workflow.result["request_count"] == 1 and workflow.outcome == "success"
    assert workflow.history.index("wait") < workflow.history.index("chew")
    assert "已移入废纸篓" in controller.last_detail


def test_real_batch_and_symlink_does_not_trash_destination(scene):
    workflow, controller, _ = scene
    one = fixture_file("one.txt")
    two = one.parent / "two.txt"
    two.write_text("batch fixture")
    destination = fixture_file("destination.txt")
    link = one.parent / "link.txt"
    link.symlink_to(destination)
    calls = []
    def backend(paths):
        calls.append(paths)
        send2trash(paths)
    workflow.backend = backend
    assert controller.set_paths([str(one), str(two), str(link), str(one)])
    confirm(workflow, controller)
    finish(workflow)
    assert len(calls) == 1 and len(calls[0]) == 3
    assert not any(os.path.lexists(p) for p in [one, two, link])
    assert destination.exists() and workflow.result["success"]


def test_permission_failure_never_celebrates(scene):
    workflow, controller, _ = scene
    path = fixture_file()
    def denied(paths):
        raise PermissionError("test permission denied")
    workflow.backend = denied
    controller.set_paths([str(path)])
    confirm(workflow, controller)
    finish(workflow)
    assert path.exists() and workflow.outcome == "failure"
    assert "spit" in workflow.history and "failure" in workflow.history
    assert not {"chew", "lick", "success"} & set(workflow.history)
    assert "permission denied" in controller.last_detail
    assert controller.notice is not None and workflow.result["request_count"] == 1
    assert any("permission denied" in label.text() for label in controller.notice.findChildren(QLabel))


def test_partial_batch_shows_each_path_without_success_animation(scene):
    workflow, controller, _ = scene
    one = fixture_file("partial_one.txt")
    two = one.parent / "partial_two.txt"
    two.write_text("retained")
    def partial(paths):
        send2trash(paths[0])
        raise PermissionError("test partial batch")
    workflow.backend = partial
    controller.set_paths([str(one), str(two)])
    confirm(workflow, controller)
    finish(workflow)
    assert not one.exists() and two.exists()
    assert [i["success"] for i in workflow.result["items"]] == [True, False]
    assert workflow.outcome == "failure" and "success" not in workflow.history
    assert one.name in controller.last_detail and two.name in controller.last_detail


def test_cancel_at_confirmation_no_request(scene):
    workflow, controller, _ = scene
    path = fixture_file()
    workflow.backend = lambda paths: pytest.fail("cancelled flow submitted a trash request")
    controller.set_paths([str(path)])
    controller.confirmation.cancel_button.click()
    finish(workflow)
    assert path.exists() and not workflow.committed and workflow.outcome == "cancelled"


def test_cancel_while_carrying_uses_authored_bridge(scene):
    workflow, controller, _ = scene
    path = fixture_file()
    workflow.backend = lambda paths: pytest.fail("cancelled flow submitted a trash request")
    bridges = []
    workflow.animator.frameChanged.connect(lambda a, i, f: bridges.append((a, i)) if i < 0 else None)
    controller.set_paths([str(path)])
    confirm(workflow, controller)
    wait_until(lambda: workflow.state == "pull")
    controller._cancel()
    wait_until(lambda: workflow.state == "cancel")
    assert workflow.cancel() is False
    finish(workflow)
    assert path.exists() and not workflow.committed
    assert "cancel" in workflow.history and "swallow" not in workflow.history
    assert len(bridges) == 4 and workflow.history.count("exit") == 1


def test_delayed_result_keeps_ui_live_and_rejects_late_cancel(scene):
    workflow, controller, _ = scene
    path = fixture_file("delayed.txt")
    release = threading.Event()
    def slow(paths):
        if not release.wait(10):
            raise TimeoutError("test backend release was not signalled")
        send2trash(paths)
    workflow.backend = slow
    controller.set_paths([str(path)])
    confirm(workflow, controller)
    wait_until(lambda: workflow.state == "wait")
    assert workflow.result is None and workflow.cancel() is False
    assert not workflow.start([str(path)])
    samples = len(workflow.animator.samples)
    QTest.qWait(600)
    assert len(workflow.animator.samples) > samples + 10 and "success" not in workflow.history
    release.set()
    finish(workflow)
    assert workflow.outcome == "success"


def test_replaced_target_requires_new_confirmation(scene):
    workflow, controller, _ = scene
    path = fixture_file("replaced.txt")
    workflow.backend = lambda paths: pytest.fail("replacement entered backend")
    controller.set_paths([str(path)])
    path.rename(path.with_suffix(".original"))
    path.write_text("new identity")
    confirm(workflow, controller)
    finish(workflow)
    assert path.exists() and workflow.result["request_count"] == 0
    assert workflow.outcome == "failure" and "文件已被替换" in controller.last_detail


def test_missing_and_nested_inputs_do_not_start(scene):
    workflow, controller, _ = scene
    path = fixture_file()
    assert not controller.set_paths([str(path.parent / "missing")])
    assert not workflow.busy and not workflow.committed
    with pytest.raises(ValueError, match="文件夹"):
        capture_targets([str(path.parent), str(path)])
    with pytest.raises(ValueError):
        capture_targets([str(Path.home())])


def test_30fps_event_loop_without_file_operations(scene):
    workflow, controller, pet = scene
    # Preview is internal test support, never a public menu or argument.
    workflow.backend = lambda paths: pytest.fail("preview entered backend")
    workflow.start([], preview=True)
    confirm(workflow, controller)
    finish(workflow)
    samples = workflow.animator.samples
    deltas = [(samples[i][2] - samples[i-1][2]) * 1000 for i in range(1, len(samples))
              if samples[i][0] == samples[i-1][0] and samples[i][1] == samples[i-1][1] + 1]
    median = statistics.median(deltas)
    EVIDENCE.append({"frame_interval_median_ms": median,
                     "frame_interval_p95_ms": sorted(deltas)[round(.95 * (len(deltas)-1))],
                     "sample_count": len(deltas)})
    assert 29 <= median <= 38 and workflow.result["request_count"] == 0


def test_small_pet_and_panel_is_completely_absent(scene):
    _, controller, pet = scene
    assert pet.scale == pytest.approx(.78 * .25)
    assert (pet.width(), pet.height()) == (100, 87) and pet.acceptDrops()
    assert pet.testAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
    assert pet.windowType() == Qt.WindowType.Window
    assert controller.confirmation.windowType() == Qt.WindowType.Dialog
    assert controller.confirmation.testAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
    assert controller.confirmation.eat_button.text() == "确认"
    assert controller.confirmation.cancel_button.text() == "取消"
    assert not controller.confirmation.findChildren(QListWidget)
    QTest.mouseDClick(pet, Qt.MouseButton.LeftButton, pos=QPoint(50, 40))
    assert not any(isinstance(w, QMainWindow) for w in QApplication.topLevelWidgets())
    assert not hasattr(pet, "controlsRequested") and not hasattr(controller, "preview")


def test_mouse_drag_updates_position_and_keeps_it(scene):
    _, _, pet = scene
    screen = QApplication.primaryScreen().availableGeometry()
    pet.place(QPoint(screen.left() + 250, screen.top() + 300))
    initial = pet.pos()
    local = QPoint(50, 40)
    start = pet.mapToGlobal(local)
    QTest.mousePress(pet, Qt.MouseButton.LeftButton, pos=local)
    point = start + QPoint(120, 80)
    move = QMouseEvent(QEvent.Type.MouseMove, QPointF(local + QPoint(120, 80)), QPointF(point),
                       Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton,
                       Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(pet, move)
    release = QMouseEvent(QEvent.Type.MouseButtonRelease, QPointF(local), QPointF(point),
                          Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton,
                          Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(pet, release)
    assert pet.pos() == initial + QPoint(120, 80) and pet.approach_target == pet.pos()
    QTest.qWait(100)
    assert pet.pos() == initial + QPoint(120, 80)


def test_drop_on_pet_immediate_simple_confirmation_and_cancel(scene):
    workflow, controller, pet = scene
    path = fixture_file("拖给小猫 保留.txt")
    workflow.backend = lambda paths: pytest.fail("file drop consent was skipped")
    assert drop_files(pet, [path])
    assert workflow.state == "confirm" and not workflow.confirmed and not workflow.committed
    assert controller.confirmation.isVisible() and controller.confirmation.filename.text() == path.name
    QTest.keyClick(controller.confirmation, Qt.Key.Key_Return)
    assert not workflow.confirmed and path.exists()
    controller.confirmation.cancel_button.click()
    finish(workflow)
    assert path.exists() and workflow.outcome == "cancelled"


def test_drop_on_pet_confirm_runs_real_trash_once(scene):
    workflow, controller, pet = scene
    path = fixture_file("拖给小猫 成功.txt")
    calls = []
    def backend(paths):
        calls.append(paths)
        send2trash(paths)
    workflow.backend = backend
    assert drop_files(pet, [path]) and path.exists() and not workflow.committed
    confirm(workflow, controller)
    finish(workflow)
    assert len(calls) == 1 and not path.exists() and workflow.outcome == "success"


def test_new_drop_rejected_during_confirmation(scene):
    workflow, controller, pet = scene
    one, two = fixture_file("first.txt"), fixture_file("second.txt")
    assert drop_files(pet, [one]) and not drop_files(pet, [two])
    assert workflow.targets[0].path == str(one)
    controller.confirmation.cancel_button.click()
    finish(workflow)
    assert one.exists() and two.exists()


def test_right_click_target_travels_from_current_position_before_confirmation(scene):
    workflow, controller, pet = scene
    area = QApplication.primaryScreen().availableGeometry()
    pet.place(QPoint(area.left() + 150, area.top() + 240))
    origin = pet.pos()
    point = QPoint(area.left() + 650, area.top() + 330)
    path = fixture_file("右键文件 保留.txt")
    workflow.backend = lambda paths: pytest.fail("travel skipped consent")
    positions = []
    workflow.animator.frameChanged.connect(lambda a, i, f: positions.append(pet.pos()) if a == "approach" else None)
    controller.set_paths([str(path)], point)
    assert pet.pos() == origin and not controller.confirmation.isVisible()
    wait_until(lambda: workflow.state == "approach")
    QTest.qWait(400)
    assert pet.pos() != origin and pet.pos() != pet.approach_target
    assert not controller.confirmation.isVisible() and path.exists()
    wait_until(lambda: workflow.state == "confirm")
    assert pet.pos() == pet.approach_target and pet.arrived
    assert (pet.fixed_global - QPointF(point)).manhattanLength() <= 2
    assert max((positions[i] - positions[i-1]).manhattanLength() for i in range(1, len(positions))) < 24
    EVIDENCE.append({"travel_samples": len(positions), "origin": [origin.x(), origin.y()],
                     "destination": [pet.x(), pet.y()]})
    controller.confirmation.cancel_button.click()
    finish(workflow)
    assert path.exists() and pet.pos() == pet.approach_target


@pytest.mark.skipif(os.sys.platform != "darwin", reason="native macOS pasteboard")
def test_native_service_two_actual_selections_and_unrelated_file(scene):
    from AppKit import NSPasteboard, NSFilenamesPboardType, NSPasteboardTypeFileURL
    from Foundation import NSURL
    from e01.finder_services import FinderServices, SERVICE_DEFINITION, pasteboard_paths, cocoa_to_qt
    workflow, controller, pet = scene
    bridge = FinderServices(controller)
    one, two = fixture_file("右键实际一.txt"), fixture_file("右键实际二.txt")
    sentinel = fixture_file("不要删除.txt")
    board = NSPasteboard.pasteboardWithUniqueName()
    calls = []
    def backend(paths):
        calls.append(paths.copy())
        send2trash(paths)
    workflow.backend = backend
    try:
        assert SERVICE_DEFINITION["NSMessage"] == "feedFiles"
        assert cocoa_to_qt(-1200, 1200, 1080) == QPoint(-1200, -120)
        for path in (one, two):
            board.clearContents()
            board.setPropertyList_forType_([str(path)], NSFilenamesPboardType)
            assert pasteboard_paths(board) == [str(path)]
            current = pet.geometry().center()
            bridge.record_click(current.x(), QApplication.primaryScreen().geometry().height() - current.y())
            assert bridge.provider.feedFiles_userData_error_(board, None, None) is None
            wait_until(lambda: workflow.busy)
            assert workflow.targets[0].path == str(path) and path.exists()
            assert workflow.confirmed and not workflow.committed
            assert not controller.confirmation.isVisible() and sentinel.exists()
            finish(workflow)
            assert not path.exists() and sentinel.exists() and "confirm" not in workflow.history
        assert calls == [[str(one)], [str(two)]]
        board.clearContents()
        board.writeObjects_([NSURL.fileURLWithPath_(str(sentinel))])
        assert pasteboard_paths(board) == [str(sentinel)]
        assert bridge.target_point() is not None
        EVIDENCE.append({"native_service_selected_paths": calls, "sentinel_retained": sentinel.exists()})
    finally:
        bridge.close()
        board.releaseGlobally()


def test_feed_files_skips_confirmation_but_next_drop_requires_it(scene):
    workflow, controller, pet = scene
    fed = fixture_file("喂给小猫_直接删除.txt")
    dropped = fixture_file("拖给小猫_需要确认.txt")
    calls = []
    def backend(paths):
        calls.append(paths.copy())
        send2trash(paths)
    workflow.backend = backend
    assert controller.feed_files([str(fed)], pet.geometry().center())
    assert workflow.confirmed and not workflow.committed
    assert not controller.confirmation.isVisible() and fed.exists()
    wait_until(lambda: workflow.state == "reach")
    assert fed.exists() and not calls
    finish(workflow)
    assert not fed.exists() and calls == [[str(fed)]]
    assert "confirm" not in workflow.history and workflow.outcome == "success"
    workflow._event("trash_commit")
    assert len(calls) == 1
    assert drop_files(pet, [dropped])
    assert workflow.state == "confirm" and not workflow.confirmed and not workflow.committed
    assert controller.confirmation.isVisible() and dropped.exists()
    controller.confirmation.cancel_button.click()
    finish(workflow)
    assert dropped.exists() and len(calls) == 1


@pytest.fixture(scope="session", autouse=True)
def write_evidence():
    yield
    Path("/tmp/e01-test-evidence.json").write_text(json.dumps(EVIDENCE, ensure_ascii=False, indent=2))
