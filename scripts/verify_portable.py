"""Validate a delivered ZIP after macOS extraction without launching a second app."""
import argparse
import json
import os
import plistlib
import subprocess
import tempfile
import zipfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("zip", type=Path)
    parser.add_argument("--version", default="1.4.1")
    args = parser.parse_args()
    archive_path = args.zip.resolve()
    with zipfile.ZipFile(archive_path) as archive:
        assert archive.testzip() is None
        assert all(info.flag_bits & 0x800 for info in archive.infolist())
    extracted = Path(tempfile.mkdtemp(prefix="e01-zip-verify-"))
    subprocess.run(["ditto", "-x", "-k", str(archive_path), str(extracted)], check=True)
    app, = extracted.glob("*/E01MonsterDeleter.app")
    subprocess.run(["codesign", "--verify", "--deep", "--strict", str(app)], check=True)
    executable = app / "Contents/MacOS/E01MonsterDeleter"
    assert os.access(executable, os.X_OK)
    links = [path for path in app.rglob("*") if path.is_symlink()]
    assert links and all(path.exists() for path in links)
    plist = plistlib.loads((app / "Contents/Info.plist").read_bytes())
    assert plist["CFBundleShortVersionString"] == args.version
    assert plist["LSUIElement"] is True
    assert plist["NSServices"][0]["NSMessage"] == "feedFiles"
    assert plist["NSServices"][0]["NSMenuItem"]["default"] == "喂给小猫"
    architecture = subprocess.check_output(["file", str(executable)], text=True).strip()
    assert "arm64" in architecture
    result = {"zip": str(archive_path), "size_mb": archive_path.stat().st_size / 1e6,
              "symlinks_preserved": len(links), "executable": True, "signature_valid": True,
              "version": plist["CFBundleShortVersionString"], "dock_hidden": plist["LSUIElement"],
              "architecture": architecture,
              "finder_service": plist["NSServices"][0], "extraction": str(extracted)}
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
