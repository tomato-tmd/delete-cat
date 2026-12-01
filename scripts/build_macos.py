"""Build an arm64 or x86_64 .app using the current Python interpreter."""
import argparse
import os
import plistlib
import subprocess
import sys
import tempfile
from pathlib import Path

from prepare_e01 import prepare


def build_icon(skin, cache):
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QImage, QPainter, QColor
    source = QImage(str(skin / "reference/E01_reference.png"))
    if source.isNull():
        raise RuntimeError("Missing kitten application icon source")
    canvas = QImage(1024, 1024, QImage.Format.Format_ARGB32)
    canvas.fill(QColor("#f6f3ed"))
    painter = QPainter(canvas)
    image = source.scaled(880, 880, Qt.AspectRatioMode.KeepAspectRatio,
                          Qt.TransformationMode.SmoothTransformation)
    painter.drawImage((1024 - image.width()) // 2, (1024 - image.height()) // 2, image)
    painter.end()
    iconset = cache / "E01.iconset"
    iconset.mkdir()
    for size in (16, 32, 128, 256, 512):
        for retina in (1, 2):
            suffix = "@2x" if retina == 2 else ""
            canvas.scaled(size * retina, size * retina,
                          Qt.AspectRatioMode.IgnoreAspectRatio,
                          Qt.TransformationMode.SmoothTransformation).save(
                              str(iconset / f"icon_{size}x{size}{suffix}.png"))
    icon = cache / "E01.icns"
    subprocess.run(["iconutil", "-c", "icns", "-o", str(icon), str(iconset)], check=True)
    return icon


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default=None)
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    skin = repo / "skins/e01_aby_pixel"
    if not (skin / "skin.json").is_file():
        skin = prepare()
    output = Path(args.output).resolve() if args.output else repo / "dist"
    output.mkdir(parents=True, exist_ok=True)
    cache = Path(tempfile.mkdtemp(prefix="e01-pyinstaller-"))
    icon = build_icon(skin, cache)
    command = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--windowed", "--onedir",
        "--name", "E01MonsterDeleter", "--osx-bundle-identifier",
        "local.monsterdeleter.e01", "--distpath", str(output),
        "--workpath", str(cache / "build"), "--specpath", str(cache),
        "--icon", str(icon),
        "--add-data", f"{skin}:{'skins/e01_aby_pixel'}",
        "--hidden-import", "send2trash", "--hidden-import", "AppKit",
        "--hidden-import", "Foundation", "--hidden-import", "objc", str(repo / "main.py"),
    ]
    environment = os.environ.copy()
    environment["PYINSTALLER_CONFIG_DIR"] = str(cache / "config")
    subprocess.run(command, check=True, cwd=repo, env=environment)
    app = output / "E01MonsterDeleter.app"
    plist = app / "Contents/Info.plist"
    data = plistlib.loads(plist.read_bytes())
    sys.path.insert(0, str(repo))
    from e01.finder_services import SERVICE_DEFINITION
    data.update(CFBundleDisplayName="E01 小猫文件废纸篓",
                CFBundleShortVersionString="1.4.1", CFBundleVersion="6",
                LSMinimumSystemVersion="14.0",
                LSUIElement=True,
                NSHighResolutionCapable=True,
                NSPrincipalClass="NSApplication",
                NSServices=[SERVICE_DEFINITION],
                CFBundleDocumentTypes=[{
                    "CFBundleTypeName": "Selected Files",
                    "CFBundleTypeRole": "Viewer",
                    "LSHandlerRank": "Alternate",
                    "LSItemContentTypes": ["public.item"],
                }])
    plist.write_bytes(plistlib.dumps(data))
    # Ad-hoc signature is for local execution, not a Developer ID release.
    subprocess.run(["codesign", "--force", "--deep", "--sign", "-", str(app)], check=True)
    print(f"E01_APP_BUILT: {app}", flush=True)


if __name__ == "__main__":
    main()
