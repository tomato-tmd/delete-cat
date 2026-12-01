"""Create a Finder-compatible portable ZIP and preserve app symlinks and modes."""
import argparse
import struct
import subprocess
import zipfile
from pathlib import Path


def fix_utf8_flags(path):
    # ditto writes UTF-8 entry names without the standard UTF-8 flag on some Macs.
    with zipfile.ZipFile(path) as archive:
        infos = archive.infolist()
        central = archive.start_dir
        for info in infos:
            if not info.flag_bits & 0x800:
                info.filename.encode("cp437").decode("utf-8")
    with path.open("r+b") as file:
        for info in infos:
            file.seek(info.header_offset)
            if file.read(4) != b"PK\x03\x04":
                raise ValueError("Invalid ZIP local header")
            file.seek(info.header_offset + 6)
            flags = struct.unpack("<H", file.read(2))[0]
            file.seek(info.header_offset + 6)
            file.write(struct.pack("<H", flags | 0x800))
        file.seek(central)
        for _ in infos:
            offset = file.tell()
            header = file.read(46)
            if header[:4] != b"PK\x01\x02":
                raise ValueError("Invalid ZIP central header")
            lengths = struct.unpack_from("<HHH", header, 28)
            flags = struct.unpack_from("<H", header, 8)[0]
            file.seek(offset + 8)
            file.write(struct.pack("<H", flags | 0x800))
            file.seek(offset + 46 + sum(lengths))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", required=True)
    parser.add_argument("--folder", required=True)
    parser.add_argument("--zip", required=True)
    args = parser.parse_args()
    app = Path(args.app).resolve()
    folder = Path(args.folder).resolve()
    output = Path(args.zip).resolve()
    if not app.is_dir() or not (folder / "使用说明.txt").is_file():
        raise SystemExit("App and portable usage instructions must exist")
    subprocess.run(["ditto", str(app), str(folder / app.name)], check=True)
    subprocess.run(["codesign", "--verify", "--deep", "--strict",
                    str(folder / app.name)], check=True)
    subprocess.run(["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent",
                    str(folder), str(output)], check=True)
    fix_utf8_flags(output)
    with zipfile.ZipFile(output) as archive:
        if archive.testzip() is not None:
            raise SystemExit("ZIP checksum validation failed")
        expected = f"{folder.name}/{app.name}/Contents/MacOS/E01MonsterDeleter"
        archive.getinfo(expected)
        archive.getinfo(f"{folder.name}/使用说明.txt")
        print(f"PORTABLE_ZIP_READY: {output}", flush=True)
        print(f"SIZE_MB: {output.stat().st_size / 1e6:.1f}", flush=True)


if __name__ == "__main__":
    main()
