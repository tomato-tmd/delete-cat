import json
import sys
from pathlib import Path


def default_skin_path():
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    return base / "skins" / "e01_aby_pixel" / "skin.json"


class Skin:
    def __init__(self, path=None):
        self.path = Path(path or default_skin_path()).resolve()
        self.root = self.path.parent
        self.data = json.loads(self.path.read_text(encoding="utf-8"))
        self.width = self.data["canvas"]["width"]
        self.height = self.data["canvas"]["height"]
        self.actions = self.data["actions"]
        if self.data["skin_format_version"] != "3.0":
            raise ValueError("Unsupported skin format")
        self.validate()

    def resource(self, name):
        path = (self.root / name).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError(f"Skin resource outside skin directory: {name}")
        if not path.is_file():
            raise FileNotFoundError(path)
        return path

    def validate(self):
        commits = []
        for name in self.data["required_actions"]:
            action = self.actions[name]
            frames = action["frames"]
            if not frames or action["fps"] < 30:
                raise ValueError(f"Missing frames or insufficient fps: {name}")
            for frame in frames:
                self.resource(frame["file"])
                for anchor in ("ground", "mouth", "elbow", "paw_contact"):
                    if len(frame["anchors"][anchor]) != 2:
                        raise ValueError(f"Invalid anchor: {name}.{anchor}")
                if frame["duration_ms"] <= 0:
                    raise ValueError(f"Invalid duration: {name}")
            for event in action.get("events", []):
                if not 0 <= event["frame_index"] < len(frames):
                    raise ValueError(f"Invalid event: {name}")
                if event["event_id"] == "trash_commit":
                    commits.append((name, event))
        if len(commits) != 1 or commits[0][0] != "swallow":
            raise ValueError("Exactly one swallow trash_commit event is required")
        for frames in self.data.get("transitions", {}).values():
            for frame in frames:
                self.resource(frame["file"])

    def anchor(self, frame, name, mirrored=False):
        x, y = frame["anchors"][name]
        return (self.width - 1 - x if mirrored else x), y

    def events_at(self, action, index):
        return [e for e in self.actions[action].get("events", [])
                if e["frame_index"] == index]
