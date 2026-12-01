# E01 小猫 · 桌面文件废纸篓 v1.4.1

基于 [531149627/MonsterDeleter](https://github.com/531149627/MonsterDeleter) 适配 macOS，并接入 E01 小猫动画与桌面交互；保留原版 Windows 源码和历史提交。

先打开 `.app`，在 Finder 或桌面右键真实文件，选择「服务 → 喂给小猫」。小猫从当前位置走到右键位置旁，直接吞入并移入废纸篓，不再询问确认。选择该服务即表示同意删除本次选中的文件。

把文件拖到小猫身上仍会弹出「确认要小猫吃掉这个文件吗？」确认框，点击「确认」才删除，「取消」保留；悬停文件名可看完整路径。左键拖动小猫可移动位置，向左拖时显示尾巴在右侧的姿态，向右拖时显示尾巴在左侧的镜像姿态，松手后保持朝向，纯竖直拖动不改变朝向。右键小猫可退出。运行时隐藏 Dock 图标，没有控制面板和演示入口。小猫画布为 100×87 逻辑像素（初版宽高的 25%），22 组动作、352 张透明图及取消过渡按 30 fps 播放。

## Finder 服务

应用通过 `NSServices` 和 Cocoa Services provider 接收 Finder 的文件路径，不需要手工创建 Automator 快速操作。运行中的小猫记录 Finder 右键坐标，将实际选中路径与动画位置分别传入处理流程。右键位置不用于猜测文件路径。

若服务未出现，先打开应用，检查「系统设置 → 键盘 → 键盘快捷键 → 服务 → 文件和文件夹」中的「喂给小猫」，再重新打开菜单。首次通过服务启动应用时，可能没收到先前右键坐标，动画使用当前鼠标附近位置；建议先启动小猫。服务也可从 Finder 顶部菜单运行，此时使用鼠标附近位置。

Qt 使用 Retina 逻辑坐标，Cocoa 坐标转换保留负坐标显示器；目标窗口在目标屏幕可用区域内约束。走路按距离持续循环，到达后自动吞吃。吞入的是程序绘制的文件图标副本，真实 Finder 图标由系统刷新。

## 文件操作

`send2trash` 操作本次选中的真实路径，提交前检查文件身份。拖入目标必须显式确认；右键服务自带本次删除授权。取消、拖入未确认、文件被替换时不提交。每批仅发起一次异步操作，不重试。收到真实成功结果才播放庆祝；部分失败按每个文件显示结果，整体播放失败。被选中的是符号链接时仅处理该链接。

当前任务未完成时不接收新目标。移入废纸篓后可在 Finder 恢复。原 Windows 程序保留在 `legacy_windows_main.py`，仅显式 `--legacy` 启动。

## 源码运行

Python 3.10+，macOS 原生服务依赖 PyObjC。

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
.venv/bin/python main.py "/实际路径/文件.txt"
```

已包含运行素材。`scripts/prepare_e01.py` 可从原始正式皮肤包重新生成运行资源。

## 测试与打包

```bash
.venv/bin/python -m pip install pytest
.venv/bin/python -m pytest tests/test_e01.py -v
.venv/bin/python -m pip install -r requirements-build.txt
.venv/bin/python scripts/build_macos.py
python3 scripts/launch_macos.py
```

真实废纸篓测试仅使用系统临时目录中测试新建的 `e01-fixture-*` 文件。覆盖真实路径、连续不同目标、原生服务剪贴板、符号链接、取消、失败、单次提交、长距离行走与无控制面板。旧 Windows 测试不属于本次测试集。

当前交付为 macOS 14+ Apple Silicon 应用。接收方无需 Python、Qt、PyObjC 或原始素材。Intel 需使用 x86_64 Python 重新构建。当前只有 ad-hoc 签名，未做 Apple Developer ID 公证，其他机器下载后首次打开可能需在「隐私与安全性」允许；不宣称已完成跨机器验证。

## 接入结构

- `e01/skin.py`：资源路径、动作、时长、事件和锚点校验。
- `e01/animator.py`：精确计时、循环切换、过渡与事件去重。
- `e01/workflow.py`：确认、取消、行走到达门控、异步批量操作与结果分支。
- `e01/desktop.py`：透明小猫、拖拽、连续位移、图标绘制和简洁确认框。
- `e01/finder_services.py`：Cocoa 原生 Finder 服务、真实文件剪贴板、右键坐标。
- `e01/app.py`：CLI、Finder FileOpen 和服务入口。
- `scripts/build_macos.py`、`scripts/package_macos.py`：独立应用与保留链接权限的 ZIP。
