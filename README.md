# Semi-Utils Desktop · v1 图形版

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-orange.svg)](LICENSE)

**非官方衍生版**：以 [leslievan/semi-utils](https://github.com/leslievan/semi-utils) 的 **v1（build 1521）** 为内核，加上清晰易用的 Windows 桌面图形界面、实时预览和视频制作页。原作者未对本项目背书，本项目也不代表上游官方发布。

![Semi-Utils v1 图形版主界面](docs/screenshot-main.png)

## 这次改了什么

- 保留 v1 原版内核、10 种布局、字体、Logo 和素材；原版 Python 处理代码未修改。
- 新增 PySide6 桌面界面：双击 `Semi-Utils.exe`，不用命令行、不用编辑 YAML。
- 左侧（桌面版为下方大图）实时预览：每改一项设置，就重新执行原版预览渲染。预览固定使用**空白示例图 + 内置示例 EXIF**，不会读取或改动你的照片。
- 右侧「外观设置」：四角文字、Logo、自定义配色/粗体、字号、白色边框、等效焦距、阴影、按比例填充。
- 底栏显示已发现数量、处理进度、成功/失败和失败文件名；`input` → `output` 依旧固定为本目录，不提供文件夹选择器。
- 独立「制作视频」页：把 `output` 根目录的 JPG/JPEG 做成 4K MP4，可设每张停留秒数并自动使用 `output\bgm.mp3`。**发布包不内置 ffmpeg**。
- 图片质量固定为原版最高值 100，没有没必要的质量滑块。
- 外观设置自动存回 `config.yaml`，下次启动保留；「恢复默认」回到 build 1521 的默认配置。

## 下载与使用

1. 从 [Releases](https://github.com/shijie101/semi-utils/releases/latest) 下载 `Semi-Utils-v1-build1521-win64.zip` 并**解压整个文件夹**。
2. 把要处理的 JPG / JPEG / PNG 照片直接放进 `Semi-Utils\input` 的**根层**（v1 不递归子文件夹）；`.jpeg` 与对应大写扩展也可用。
3. 双击 `Semi-Utils.exe`。选布局、调外观，然后点「开始处理 · N 张」。
4. 成品出现在 `Semi-Utils\output`，文件名与输入相同。**v1 没有跳过已有文件：同名成品会被覆盖。**

> Windows 首次运行未签名的本地打包程序时，SmartScreen 可能提示「更多信息 → 仍要运行」。如果介意，可以先核对 Release 页面给出的 SHA-256。

### 制作视频

切到顶部的「制作视频」。它只读取 `output` 根层的 JPG/JPEG（PNG 不参与），按文件名排序，输出 `output\年月日时分秒.mp4`：3840×2160、24 fps、H.264、白底补齐。

- 可设每张照片停留秒数（原版 `video_gap_time`，默认 2 秒）。
- 把 `bgm.mp3` 放进 `output`，生成时会自动合入音轨；没有则输静音视频。
- ffmpeg **没有**打包进发布包，也不会自动下载。若没检测到，把 `ffmpeg.exe` 放到 `Semi-Utils\bin\ffmpeg.exe`，或让它所在目录在系统 PATH 中，再点「重新检测」。没有 ffmpeg 不影响照片水印。

## 外观设置与原版一致的范围

界面会按原版真实生效范围启用控件，不适用的项会灰掉并标注原因，而不是假装可调。

- **布局（10 个）**：标准水印、标准水印 · Logo 居右、黑红配色、黑红配色 · Logo 居右、自定义水印、1:1 填充、简洁、背景模糊、背景模糊 + 白框、白色边框。
- **四角文字（16 个）**：相机型号、相机厂商、镜头型号、拍摄参数、拍摄时间、拍摄日期、文件名、日期 + 文件名、日期时间 + 文件名、相机型号 + 镜头型号、相机厂商 + 相机型号、镜头厂商 + 镜头型号、总像素、地理信息、自定义文字、不显示。四个角可分别选择；选「自定义文字」才出现输入框。只有 5 种水印布局使用四角文字。
- **仅「自定义水印」可调**：显示 Logo、Logo 左/右位置、背景色、四角颜色和粗体。其它布局保留原版固定预设，但「默认 Logo」仍对所有水印布局生效。折叠的「自定义外观」可以展开调色。
- **更多设置**：白色边框开关 + 宽度 0–30、等效焦距、阴影、按原比例填充、字号/间距（常规与粗体，各 1–3 级）。它们按原版规则适用。
- **预览与成品**：预览走原版渲染链；为了交互流畅，只在预览里用较快的 Pillow BOX 降采样，并缓存示例 EXIF。真正写入 `output` 的成品仍走原版 LANCZOS、质量 100。
- **兼容性修补**：界面层重建原版处理器，让「等效焦距」「自定义水印 Logo 位置」等设置确实刷新；修复 v1 带 BGM 时临时文件未替换最终成品的问题；在批量开始前串行预热 ExifTool；打包后的处理为线程池并逐文件报告错误。原版 raw image processor / config / video code 未改。

## 目录

```text
Semi-Utils/
├─ Semi-Utils.exe        唯一一个顶层可执行文件
├─ config.yaml           原版配置（设置自动保存）
├─ input/                放待处理照片（根层）
├─ output/               成品与可选 bgm.mp3
├─ fonts/  logos/        原版字体与品牌 Logo
├─ exiftool/             读取 EXIF 的原版 ExifTool 12.60 发布版
├─ _internal/            PySide6 / Python / 资源等运行库，勿删
├─ licenses/             第三方许可证原文
├─ docs/                 截图
├─ LICENSE               Apache License 2.0
├─ NOTICE                上游署名与本衍生版说明
└─ THIRD_PARTY_NOTICES.md
```

首次运行会生成 `logs/`（运行日志与错误详情）。`config.yaml` 里的 input/output 固定为 `./input` 与 `./output`。

## 从源码运行 / 构建

需要 64 位 Windows、Python 3.13（本次构建使用 3.13.17）。

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-gui.txt
.\.venv\Scripts\python semi_utils_gui.py
# 构建 onedir：
.\.venv\Scripts\python -m PyInstaller --noconfirm --clean SemiUtils.spec
```

`PyInstaller` 只生成 `dist\Semi-Utils\` 里的 `Semi-Utils.exe` 与 `_internal\`。发布时还要把同层的 `config.yaml`、`fonts/`、`logos/`、`exiftool/`、`input/`、`output/`、许可证与 docs 放到 exe 旁边；仓库 Release 里的 zip 已按此装配好。

新增的代码在 `gui/`：`runtime.py`（路径/日志）、`engine.py`（设置、实时预览、批处理、视频）、`widgets.py`（自绘控件）、`main_window.py`（两个页面）、`style.py`（界面样式）、`main.py`（入口）。`SemiUtils.spec` 是 onedir 打包配置，`semi_utils_gui.py` 是入口脚本。

## 许可、署名与隐私

- 上游 [leslievan/semi-utils](https://github.com/leslievan/semi-utils) 与本衍生版均以 **Apache License 2.0** 发布，完整许可见 [LICENSE](LICENSE)。
- 原始版权归原作者 leslievan 及贡献者；新增 GUI、打包适配与文档的改动 © 2026 shijie101。详见 [NOTICE](NOTICE)。
- 第三方组件（Qt/PySide6、Python、ExifTool、字体、品牌 Logo 等）的版权和许可见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) 与 [licenses/](licenses/)；各品牌 Logo 是相应权利人的商标。
- 本项目是**非官方**衍生版，与 leslievan 没有隶属或背书关系。
- 程序在本机离线处理照片，不上传图片、不内置遥测；本项目构建和公开的发布物不含个人路径或本机用户名。
