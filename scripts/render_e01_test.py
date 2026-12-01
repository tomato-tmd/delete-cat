"""Render application widgets to verify separate file/icon compositing."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PyQt6.QtCore import QPoint, QPointF, QRect, Qt
from PyQt6.QtGui import QColor, QImage, QPainter
from PyQt6.QtWidgets import QApplication

from e01.animator import SpriteAnimator
from e01.desktop import PetWindow
from e01.skin import Skin


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    app = QApplication(["E01 render verification"])
    skin = Skin()
    animator = SpriteAnimator(skin)
    pet = PetWindow(animator)
    pet.set_target()
    pet.place(QPoint(800, 700))
    poses = [("reach", 8, False), ("grab", 5, False), ("pull", 8, False),
             ("bite", 8, False), ("swallow", 5, False), ("pull", 8, True)]
    cell_w, cell_h = 430, 390
    canvas = QImage(cell_w * 3 * 2, cell_h * 2 * 2, QImage.Format.Format_ARGB32)
    canvas.fill(QColor("#f6f3ed"))
    painter = QPainter(canvas)
    painter.scale(2, 2)
    for i, (action, index, mirrored) in enumerate(poses):
        pet.mirrored = mirrored
        gx = skin.width - 1 - 314 if mirrored else 314
        pet.fixed_global = QPointF(pet.pos()) + QPointF(gx * pet.scale, 321 * pet.scale)
        animator.action = action
        animator.frame = skin.actions[action]["frames"][index]
        image = QImage(pet.size() * 2, QImage.Format.Format_ARGB32)
        image.setDevicePixelRatio(2)
        image.fill(Qt.GlobalColor.transparent)
        pet.render(image)
        x, y = (i % 3) * cell_w, (i // 3) * cell_h
        painter.drawImage(QRect(x + 15, y + 12, pet.width(), pet.height()), image)
        painter.setPen(QColor("#342e29"))
        painter.drawText(QRect(x + 15, y + 350, cell_w - 30, 25),
                         Qt.AlignmentFlag.AlignCenter,
                         f"{action} · frame {index}" + (" · mirrored" if mirrored else ""))
    painter.end()
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    if not canvas.save(str(output)):
        raise SystemExit("Failed to save render verification")
    pet.close()
    print(output)


if __name__ == "__main__":
    main()
