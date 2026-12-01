"""Copy the authored native pixel frames; 2x files duplicate the same pixel grid."""
import argparse
import json
import shutil
from pathlib import Path


def prepare(source=None):
    repo = Path(__file__).resolve().parents[1]
    source = Path(source) if source else repo.parent / "E01小猫正式动画皮肤包_v4/skins/e01_aby_pixel"
    config = json.loads((source / "skin.json").read_text(encoding="utf-8"))
    dest = repo / "skins/e01_aby_pixel"
    files = {"skin.json", config["reference"]}
    for action in config["actions"].values():
        files.update(f["file"] for f in action["frames"])
    for frames in config.get("transitions", {}).values():
        files.update(f["file"] for f in frames)
    for name in sorted(files):
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / name, target)
    config["integration_status"] = "application_integrated_e01_desktop_v1"
    config["runtime_assets"] = "native_pixel_frames_nearest_neighbor"
    (dest / "skin.json").write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Copied {len(files)} runtime resources to {dest}")
    return dest


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source")
    args = parser.parse_args()
    prepare(args.source)
