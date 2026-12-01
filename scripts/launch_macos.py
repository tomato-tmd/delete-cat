"""Open this checkout's built .app and track its native executable lifecycle."""
import subprocess
import time
import argparse
from pathlib import Path


repo = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--app", type=Path)
args = parser.parse_args()
app = args.app.resolve() if args.app else repo / "dist/E01MonsterDeleter.app"
executable = app / "Contents/MacOS/E01MonsterDeleter"
if not executable.is_file():
    raise SystemExit("先运行 scripts/build_macos.py 构建本项目的 .app")
subprocess.run(["open", str(app)], check=True)
for _ in range(40):
    result = subprocess.run(["pgrep", "-f", str(executable)], capture_output=True, text=True)
    if result.returncode == 0:
        break
    time.sleep(.25)
else:
    raise SystemExit("未检测到本项目的应用进程")
print("E01_READY: this checkout's macOS application opened", flush=True)
while subprocess.run(["pgrep", "-f", str(executable)],
                     stdout=subprocess.DEVNULL).returncode == 0:
    time.sleep(1)
