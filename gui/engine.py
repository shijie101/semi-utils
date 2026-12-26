"""Original v1 engine adapters used by the graphical interface.

The upstream v1 code in entity/, enums/, utils.py and gen_video.py is not
modified.  This module creates a fresh Config snapshot and processor chain for
each job, adds a fast-filter path used only by the preview worker, and wraps
the batch/video work so that the UI can receive accurate per-file results.
"""
from __future__ import annotations

import copy
import glob
import json
import logging
import os
import shutil
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

import yaml
from PIL import Image

import utils
import entity.image_container as image_container_module
import entity.image_processor as image_processor_module
from entity.config import Config, ElementConfig
from entity.image_container import ImageContainer
from entity.image_processor import (
    BackgroundBlurProcessor,
    BackgroundBlurWithWhiteBorderProcessor,
    CustomWatermarkProcessor,
    DarkWatermarkLeftLogoProcessor,
    DarkWatermarkRightLogoProcessor,
    MarginProcessor,
    PaddingToOriginalRatioProcessor,
    ProcessorChain,
    PureWhiteMarginProcessor,
    ShadowProcessor,
    SimpleProcessor,
    SquareProcessor,
    WatermarkLeftLogoProcessor,
    WatermarkRightLogoProcessor,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LayoutSpec:
    id: str
    title: str
    subtitle: str
    thumb: str


LAYOUTS = [
    LayoutSpec("watermark_left_logo", "标准水印", "白底 · Logo 在左", "layout_01.jpg"),
    LayoutSpec("watermark_right_logo", "标准水印 · Logo 居右", "白底 · Logo 在右", "layout_02.jpg"),
    LayoutSpec("dark_watermark_left_logo", "黑红配色", "黑红底 · Logo 在左", "layout_03.jpg"),
    LayoutSpec("dark_watermark_right_logo", "黑红配色 · Logo 居右", "黑红底 · Logo 在右", "layout_04.jpg"),
    LayoutSpec("custom_watermark", "自定义水印", "配色 / Logo / 粗体自由调", "layout_05.jpg"),
    LayoutSpec("square", "1:1 填充", "1:1 方形画幅", "layout_06.jpg"),
    LayoutSpec("simple", "简洁", "居中一句 · 极简", "layout_07.jpg"),
    LayoutSpec("background_blur", "背景模糊", "原图模糊衬底", "layout_08.jpg"),
    LayoutSpec("background_blur_with_white_border", "背景模糊 + 白框", "模糊衬底 + 细白框", "layout_09.jpg"),
    LayoutSpec("pure_white_margin", "白色边框", "四周留白", "layout_10.jpg"),
]
LAYOUT_BY_ID = {spec.id: spec for spec in LAYOUTS}



class CompatibleCustomWatermarkProcessor(CustomWatermarkProcessor):
    """Keep the intended left/right logo position from the original config.

    v1's CustomWatermarkProcessor stores Config.is_logo_left() (True/None) in a
    field later compared with the string 'left'.  As shipped that makes the
    position setting ineffective.  We only adapt the snapshot value in this
    new subclass; the original source stays untouched.
    """

    def __init__(self, config: Config):
        super().__init__(config)
        self.logo_position = 'left' if config.is_logo_left() else 'right'

LAYOUT_PROCESSOR_CLASSES = {
    "watermark_left_logo": WatermarkLeftLogoProcessor,
    "watermark_right_logo": WatermarkRightLogoProcessor,
    "dark_watermark_left_logo": DarkWatermarkLeftLogoProcessor,
    "dark_watermark_right_logo": DarkWatermarkRightLogoProcessor,
    "custom_watermark": CompatibleCustomWatermarkProcessor,
    "square": SquareProcessor,
    "simple": SimpleProcessor,
    "background_blur": BackgroundBlurProcessor,
    "background_blur_with_white_border": BackgroundBlurWithWhiteBorderProcessor,
    "pure_white_margin": PureWhiteMarginProcessor,
}

LOCATION_KEYS = ("left_top", "right_top", "left_bottom", "right_bottom")
LOCATION_LABELS = {"left_top": "左上角", "right_top": "右上角", "left_bottom": "左下角", "right_bottom": "右下角"}

# Friendly labels for the sixteen original Element names (v1 enums.constant).
ELEMENT_OPTIONS = [
    ("Model", "相机型号"),
    ("Make", "相机厂商"),
    ("LensModel", "镜头型号"),
    ("Param", "拍摄参数"),
    ("Datetime", "拍摄时间"),
    ("Date", "拍摄日期"),
    ("Custom", "自定义文字"),
    ("None", "不显示"),
    ("LensMake_LensModel", "镜头厂商 + 镜头型号"),
    ("CameraModel_LensModel", "相机型号 + 镜头型号"),
    ("TotalPixel", "总像素 (MP)"),
    ("CameraMake_CameraModel", "相机厂商 + 相机型号"),
    ("Filename", "文件名"),
    ("Date_Filename", "日期 + 文件名"),
    ("Datetime_Filename", "日期时间 + 文件名"),
    ("GeoInfo", "地理信息"),
]

LOGO_LABELS = {
    "apple": "APPLE", "canon": "Canon", "dji": "DJI", "empty": "空 Logo（原版默认）",
    "fujifilm": "FUJIFILM", "hasselblad": "HASSELBLAD", "huawei": "HUAWEI / XMAGE",
    "leica": "Leica", "nikon": "NIKON", "olympus": "Olympus", "panasonic": "Panasonic",
    "pentax": "PENTAX", "ricoh": "RICOH", "sony": "SONY",
}


def _as_bool(value) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return bool(value)


def _get(data: dict, *keys, default=None):
    cur = data
    for key in keys:
        if not isinstance(cur, dict) or key not in cur:
            return default
        cur = cur[key]
    return cur


def layout_capabilities(layout_type: str) -> dict:
    """Which original settings actually take effect for this layout."""
    is_watermark = "watermark" in layout_type
    is_custom = layout_type == "custom_watermark"
    is_square = layout_type == "square"
    return {
        "corners": is_watermark,
        "custom_look": is_custom,
        "font_scale": is_watermark or layout_type == "simple",
        "white_switch": is_watermark,
        "white_width": is_watermark or layout_type in ("background_blur_with_white_border", "pure_white_margin"),
        "focal": is_watermark or layout_type == "simple",
        "shadow": not is_square,
        "padding": not is_square,
    }


def normalize_settings(data: dict) -> tuple[dict, bool]:
    """Force the three original fixed-path/quality promises, preserving every other key."""
    if not isinstance(data, dict):
        raise RuntimeError("config.yaml 内容不是有效的 YAML 映射。")
    changed = False

    def ensure(path, default):
        nonlocal changed
        parent = data
        for key in path[:-1]:
            if not isinstance(parent.get(key), dict):
                parent[key] = {}
                changed = True
            parent = parent[key]
        if path[-1] not in parent:
            parent[path[-1]] = default
            changed = True
        return parent[path[-1]]

    for key in ("base", "global", "layout", "logo"):
        if not isinstance(data.get(key), dict):
            data[key] = {}
            changed = True
    base = data["base"]
    if base.get("quality") != 100:
        base["quality"] = 100
        changed = True
    for key, fixed in (("input_dir", "./input"), ("output_dir", "./output")):
        if base.get(key) != fixed:
            base[key] = fixed
            changed = True
    ensure(("global", "shadow", "enable"), False)
    ensure(("global", "white_margin", "enable"), True)
    ensure(("global", "white_margin", "width"), 3)
    ensure(("global", "focal_length", "use_equivalent_focal_length"), False)
    ensure(("global", "padding_with_original_ratio", "enable"), False)
    ensure(("layout", "type"), "watermark_right_logo")
    ensure(("layout", "logo_enable"), False)
    ensure(("layout", "logo_position"), "left")
    ensure(("layout", "background_color"), "#ffffff")
    ensure(("logo", "default", "path"), "./logos/empty.png")
    elements = ensure(("layout", "elements"), {})
    defaults = {
        "left_top": {"name": "LensModel", "color": "#212121", "is_bold": True},
        "right_top": {"name": "Param", "color": "#212121", "is_bold": True},
        "left_bottom": {"name": "Model", "color": "#757575", "is_bold": False},
        "right_bottom": {"name": "Datetime", "color": "#757575", "is_bold": False, "value": "Photo by NONE"},
    }
    for loc in LOCATION_KEYS:
        el = elements.get(loc)
        if not isinstance(el, dict):
            el = copy.deepcopy(defaults[loc])
            elements[loc] = el
            changed = True
        if "name" not in el:
            el["name"] = defaults[loc]["name"]
            changed = True
        if "color" not in el:
            el["color"] = defaults[loc]["color"]
            changed = True
        if "is_bold" not in el:
            el["is_bold"] = defaults[loc]["is_bold"]
            changed = True
    if not isinstance(data.get("logo", {}).get("makes"), dict) or not data["logo"]["makes"]:
        raise RuntimeError("config.yaml 缺少原版 logo.makes 设置，请从原始 build1521 配置恢复。")
    return data, changed


def load_settings(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    data, _ = normalize_settings(data)
    return data


def atomic_save_yaml(path: Path, data: dict) -> None:
    path = Path(path)
    text = yaml.safe_dump(data, allow_unicode=True, sort_keys=False, default_flow_style=False)
    fd, tmp_name = tempfile.mkstemp(prefix=".config-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def config_from_data(data: dict) -> Config:
    """A fresh Config whose nested dicts are private to this job."""
    cfg = Config.__new__(Config)
    cfg._path = ""
    cfg._data = copy.deepcopy(data)
    cfg._logos = {}
    elements = cfg._data["layout"]["elements"]
    cfg._left_top = ElementConfig(elements["left_top"])
    cfg._left_bottom = ElementConfig(elements["left_bottom"])
    cfg._right_top = ElementConfig(elements["right_top"])
    cfg._right_bottom = ElementConfig(elements["right_bottom"])
    cfg._makes = cfg._data["logo"]["makes"]
    cfg.bg_color = cfg._data["layout"].get("background_color", "#ffffff")
    return cfg


def build_processor_chain(cfg: Config) -> ProcessorChain:
    """Exact order of upstream main.py: shadow -> layout -> margin -> padding."""
    layout = cfg.get_layout_type()
    chain = ProcessorChain()
    if cfg.has_shadow_enabled() and layout != "square":
        chain.add(ShadowProcessor(cfg))
    chain.add(LAYOUT_PROCESSOR_CLASSES.get(layout, SimpleProcessor)(cfg))
    if cfg.has_white_margin_enabled() and "watermark" in layout:
        chain.add(MarginProcessor(cfg))
    if cfg.has_padding_with_original_ratio_enabled() and layout != "square":
        chain.add(PaddingToOriginalRatioProcessor(cfg))
    return chain


# ---------------------------------------------------------------------------
# Preview-only thread-local dispatcher. Normal exports keep the original
# LANCZOS paths and the normal ExifTool lookup untouched.
# ---------------------------------------------------------------------------
_preview_state = threading.local()

_ORIGINAL_UTILS_RESIZE_W = utils.resize_image_with_width
_ORIGINAL_UTILS_RESIZE_H = utils.resize_image_with_height
_ORIGINAL_IP_RESIZE_W = image_processor_module.resize_image_with_width
_ORIGINAL_IP_RESIZE_H = image_processor_module.resize_image_with_height
_ORIGINAL_CONTAINER_GET_EXIF = image_container_module.get_exif


def _preview_width(image, width, auto_close=True):
    if getattr(_preview_state, "active", False):
        old_w, old_h = image.size
        resized = image.resize((width, round(old_h * width / old_w)), Image.Resampling.BOX)
        if auto_close:
            image.close()
        return resized
    return _ORIGINAL_UTILS_RESIZE_W(image, width, auto_close=auto_close)


def _preview_height(image, height, auto_close=True):
    if getattr(_preview_state, "active", False):
        old_w, old_h = image.size
        resized = image.resize((round(old_w * height / old_h), height), Image.Resampling.BOX)
        if auto_close:
            image.close()
        return resized
    return _ORIGINAL_UTILS_RESIZE_H(image, height, auto_close=auto_close)


def _preview_get_exif(path):
    if getattr(_preview_state, "active", False):
        return _preview_state.exif
    return _ORIGINAL_CONTAINER_GET_EXIF(path)


def _install_preview_dispatch() -> None:
    if getattr(utils, "_semi_v1_preview_dispatch", False):
        return
    utils.resize_image_with_width = _preview_width
    utils.resize_image_with_height = _preview_height
    image_processor_module.resize_image_with_width = _preview_width
    image_processor_module.resize_image_with_height = _preview_height
    image_container_module.get_exif = _preview_get_exif
    utils._semi_v1_preview_dispatch = True


_install_preview_dispatch()


def sample_exif_from_assets(resources_root: Path) -> dict:
    with open(Path(resources_root) / "gui_assets" / "preview_sample_exif.json", "r", encoding="utf-8") as f:
        return json.load(f)


def sample_summary(exif: dict) -> str:
    focal = (exif.get("FocalLength") or "").split(" mm")[0].strip()
    lens = exif.get("LensModel") or "—"
    date = (exif.get("DateTimeOriginal") or "")[:16]
    return f"{exif.get('CameraModelName', '—')}  ·  {lens}  ·  {focal}mm（等效 {exif.get('FocalLengthIn35mmFormat', '—')}）  ·  f/{exif.get('FNumber', '—')}  ·  {exif.get('ExposureTime', '—')}s  ·  ISO {exif.get('ISO', '—')}  ·  {date}"


def _close_container_safely(container) -> None:
    if container is None:
        return
    try:
        if getattr(container, "watermark_img", None) is not None:
            container.close()
            return
    except Exception:
        pass
    try:
        img = getattr(container, "img", None)
        if img is not None:
            img.close()
    except Exception:
        pass


class PreviewRenderer:
    """Runs the original v1 chain on the blank sample image with cached sample EXIF."""

    def __init__(self, app_root: Path, resources_root: Path):
        self.app_root = Path(app_root)
        self.resources_root = Path(resources_root)
        self.assets = self.resources_root / "gui_assets"
        self.blank_path = self.assets / "preview_blank.jpg"
        if not self.blank_path.is_file():
            raise FileNotFoundError("预览底图缺失：" + str(self.blank_path))
        self.sample_exif = sample_exif_from_assets(self.resources_root)
        self.temp_dir = self.app_root / "logs"
        self.temp_dir.mkdir(exist_ok=True)
        self._serial = 0
        self._serial_lock = threading.Lock()

    def summary_text(self) -> str:
        return "示例 EXIF：" + sample_summary(self.sample_exif)

    def render(self, data: dict) -> bytes:
        cfg = config_from_data(data)
        self._serial += 1
        tmp_name = None
        container = None
        previous = getattr(_preview_state, "active", False)
        prev_exif = getattr(_preview_state, "exif", None)
        _preview_state.active = True
        _preview_state.exif = self.sample_exif
        try:
            container = ImageContainer(self.blank_path)
            container.is_use_equivalent_focal_length(cfg.use_equivalent_focal_length())
            # Upstream caches "Param" in __init__ before the flag is set; refresh it so
            # the equivalent-focal-length setting actually affects preview text.
            container._param_dict["Param"] = container.get_param_str()
            chain = build_processor_chain(cfg)
            chain.process(container)
            fd, tmp_name = tempfile.mkstemp(prefix=".semiu_preview_", suffix=".jpg", dir=str(self.temp_dir))
            os.close(fd)
            container.save(tmp_name, quality=cfg.get_quality())
            return Path(tmp_name).read_bytes()
        finally:
            _preview_state.active = previous
            _preview_state.exif = prev_exif
            _close_container_safely(container)
            if tmp_name is not None:
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass


def list_input_photos(input_dir: Path) -> list[Path]:
    # v1's exact rule: root-level only, jpg/jpeg/png (and original uppercase variants).
    try:
        return list(utils.get_file_list(str(input_dir)))
    except FileNotFoundError:
        Path(input_dir).mkdir(parents=True, exist_ok=True)
        return []


def _process_one(source_path: str, data: dict):
    container = None
    try:
        cfg = config_from_data(data)
        chain = build_processor_chain(cfg)
        container = ImageContainer(Path(source_path))
        container.is_use_equivalent_focal_length(cfg.use_equivalent_focal_length())
        # Same upstream stale-cache fix as in PreviewRenderer.render().
        container._param_dict["Param"] = container.get_param_str()
        chain.process(container)
        target = Path(cfg.get_output_dir()) / Path(source_path).name
        container.save(target, quality=cfg.get_quality())
        return None
    except Exception as exc:
        logger.exception("处理文件失败 %s", source_path)
        return f"{type(exc).__name__}: {exc}"
    finally:
        _close_container_safely(container)


def process_photos(data: dict, files: list, on_event: Callable[[dict], None] | None = None) -> dict:
    """Process all given input paths in five worker threads; every file has its own snapshot."""
    files = [Path(x) for x in files]
    total = len(files)
    started = time.perf_counter()
    if on_event:
        on_event({"type": "start", "total": total})
    if total == 0:
        result = {"success": 0, "failure": 0, "total": 0, "failed": [], "elapsed": 0.0}
        if on_event:
            on_event({"type": "done", **result})
        return result
    Path(data["base"]["output_dir"]).mkdir(parents=True, exist_ok=True)
    # ExifTool 12.60's Windows self-extracting build unpacks its Perl runtime into
    # logs\temp on first use. If several worker threads trigger that first unpack
    # together they can see a half-written module cache (Perl "did not return a
    # true value" / exit 255), losing EXIF for that photo. Prime the cache once,
    # serially, before any worker starts; every subsequent ExifTool call is safe.
    try:
        image_container_module.get_exif(files[0])
    except Exception:
        logger.debug("ExifTool 缓存预热异常（继续尝试实际处理）", exc_info=True)
    executor = ThreadPoolExecutor(max_workers=min(5, total), thread_name_prefix="SemiUtilsWatermark")
    future_map = {executor.submit(_process_one, str(src), data): src for src in files}
    success = failure = processed = 0
    failures: list[dict] = []
    try:
        for future in as_completed(future_map):
            src = future_map[future]
            try:
                error = future.result()
            except Exception as exc:  # defensive: _process_one normally returns text instead
                logger.exception("工作线程异常 %s", src)
                error = f"{type(exc).__name__}: {exc}"
            processed += 1
            if error is None:
                success += 1
            else:
                failure += 1
                failures.append({"file": src.name, "error": error})
            if on_event:
                on_event({
                    "type": "progress", "total": total, "processed": processed,
                    "success": success, "failure": failure, "file": src.name,
                    "ok": error is None, "error": error or "",
                    "elapsed": time.perf_counter() - started,
                })
    finally:
        executor.shutdown(wait=True)
    result = {
        "success": success, "failure": failure, "total": total, "failed": failures,
        "elapsed": time.perf_counter() - started,
    }
    if on_event:
        on_event({"type": "done", **result})
    return result


# ---------------------------------------------------------------------------
# Video (original gen_video.py algorithm, with its BGM replacement bug fixed in
# this wrapper). It is deliberately built into the app only when present.
# ---------------------------------------------------------------------------
VIDEO_PATTERNS = ("jpg", "jpeg", "JPG", "JPEG")


def list_video_photos(output_dir: Path) -> list[Path]:
    output_dir = Path(output_dir)
    found = []
    seen = set()
    for pattern in VIDEO_PATTERNS:
        for p in glob.glob(str(output_dir / f"*.{pattern}")):
            candidate = Path(p)
            # Windows globbing is case-insensitive: *.jpg also returns .JPG.
            # De-duplicate so each final photo appears in the video once.
            key = os.path.normcase(str(candidate.resolve()))
            if key not in seen:
                seen.add(key)
                found.append(candidate)
    return sorted(found)


def find_ffmpeg(app_root: Path) -> str | None:
    local = Path(app_root) / "bin" / "ffmpeg.exe"
    if local.is_file():
        return str(local.resolve())
    candidate = shutil.which("ffmpeg") or shutil.which("ffmpeg.exe")
    return candidate


def _ffconcat_line(path: Path, cwd: Path) -> str:
    # FFmpeg resolves relative entries against the concat list's own directory
    # (our list lives in logs\), so always use the absolute forward-slash path.
    absolute = path.resolve().as_posix()
    return "file '" + absolute.replace("'", "'\\''") + "'"


def _run_ffmpeg(cmd: list[str], cwd: Path) -> tuple[int, str]:
    process = subprocess.Popen(
        cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace",
    )
    out, _ = process.communicate()
    return process.returncode, out


def _tail(text: str, limit: int = 1800) -> str:
    text = (text or "").strip().replace("\r", "\n")
    return text[-limit:]


def generate_video(app_root: Path, output_dir: Path, gap_time, ffmpeg_path: str,
                   on_event: Callable[[dict], None] | None = None) -> dict:
    """Build the same 3840x2160 / 24 fps H.264 MP4 as upstream gen_video.py."""
    app_root = Path(app_root)
    output_dir = Path(output_dir)
    started = time.perf_counter()
    try:
        gap = int(gap_time)
    except (TypeError, ValueError):
        gap = 2
    if gap < 1:
        gap = 2
    files = list_video_photos(output_dir)
    if not files:
        raise RuntimeError("output 里没有 JPG / JPEG 照片，先用「照片水印」生成成品。")
    ts = datetime.now().strftime("%Y%m%d%H%M%S")
    output_file = output_dir / f"{ts}.mp4"
    bgm = output_dir / "bgm.mp3"
    has_bgm = bgm.exists()
    concat_path = None
    temp_audio_output = None
    try:
        if on_event:
            on_event({"type": "stage", "stage": "concat", "message": f"正在把 {len(files)} 张照片拼接为 4K 视频…"})
        fd, concat_name = tempfile.mkstemp(prefix="video_concat_", suffix=".txt", dir=str(app_root / "logs"))
        concat_path = Path(concat_name)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            for p in files:
                f.write(_ffconcat_line(p, app_root) + "\n")
        vf = "scale=3840:2160:force_original_aspect_ratio=decrease,pad=3840:2160:(ow-iw)/2:(oh-ih)/2:color=white"
        cmd = [ffmpeg_path, "-y", "-f", "concat", "-safe", "0", "-r", f"1/{gap}", "-i", str(concat_path),
               "-vf", vf, "-c:v", "libx264", "-r", "24", "-pix_fmt", "yuv420p", "-color_range", "1", str(output_file)]
        code, out = _run_ffmpeg(cmd, app_root)
        if code != 0:
            logger.error("ffmpeg 拼接失败 code=%s: %s", code, _tail(out))
            raise RuntimeError("视频拼接失败（ffmpeg 退出码 %s）：%s" % (code, _tail(out, 600)))
        if has_bgm:
            if on_event:
                on_event({"type": "stage", "stage": "bgm", "message": "正在合入背景音乐…"})
            temp_audio_output = output_dir / f"temp_{ts}.mp4"
            cmd2 = [ffmpeg_path, "-y", "-i", str(output_file), "-i", str(bgm), "-c:v", "copy",
                    "-c:a", "aac", "-map", "0:v:0", "-map", "1:a:0", "-shortest", str(temp_audio_output)]
            code2, out2 = _run_ffmpeg(cmd2, app_root)
            if code2 != 0:
                logger.error("ffmpeg 加背景音乐失败 code=%s: %s", code2, _tail(out2))
                raise RuntimeError("背景音乐合入失败（请检查 output\\bgm.mp3）：%s" % _tail(out2, 600))
            os.replace(str(temp_audio_output), str(output_file))
        elapsed = time.perf_counter() - started
        result = {"path": str(output_file), "elapsed": elapsed, "with_bgm": has_bgm, "count": len(files)}
        if on_event:
            on_event({"type": "done", **result})
        return result
    except Exception:
        # Remove only temporary artefacts created by this attempt; leave any pre-existing file alone.
        if temp_audio_output is not None:
            try:
                temp_audio_output.unlink(missing_ok=True)
            except OSError:
                pass
        raise
    finally:
        if concat_path is not None:
            try:
                concat_path.unlink(missing_ok=True)
            except OSError:
                pass
