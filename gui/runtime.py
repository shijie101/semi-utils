"""Small runtime helpers for the Semi-Utils v1 graphical shell."""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

APP_NAME = "Semi-Utils"
ORIGINAL_LABEL = "v1 · build 1521"


def application_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def resource_root() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return application_root()


def ensure_console_streams(root: Path) -> None:
    """Windowed PyInstaller has no stdout/stderr; give the original logger real files."""
    logs = root / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    if sys.stdout is None:
        sys.stdout = open(logs / "stdout.log", "a", encoding="utf-8", buffering=1)
    if sys.stderr is None:
        sys.stderr = open(logs / "stderr.log", "a", encoding="utf-8", buffering=1)


def prepare_runtime() -> Path:
    root = application_root()
    os.chdir(str(root))
    (root / "logs").mkdir(exist_ok=True)
    (root / "input").mkdir(exist_ok=True)
    (root / "output").mkdir(exist_ok=True)
    # ExifTool 12.60 is a packed Perl launcher: it needs a guaranteed writable TEMP
    # and the system Temp may be unavailable in portable/offline environments.
    exif_temp = root / "logs" / "temp"
    exif_temp.mkdir(parents=True, exist_ok=True)
    os.environ["TEMP"] = str(exif_temp)
    os.environ["TMP"] = str(exif_temp)
    if not (root / "config.yaml").is_file():
        raise FileNotFoundError("未找到 config.yaml，请保持整个 Semi-Utils 文件夹完整。")
    if not (root / "exiftool" / "exiftool.exe").is_file():
        raise FileNotFoundError("未找到 exiftool\\exiftool.exe，请保持整个 Semi-Utils 文件夹完整。")
    return root


def setup_logging(root: Path) -> None:
    logs = root / "logs"
    logs.mkdir(exist_ok=True)
    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    handlers = []
    for name, level in (("all.log", logging.DEBUG), ("info.log", logging.INFO), ("error.log", logging.ERROR)):
        handler = logging.FileHandler(str(logs / name), mode="w", encoding="utf-8")
        handler.setLevel(level)
        handler.setFormatter(fmt)
        handlers.append(handler)
    logging.basicConfig(level=logging.DEBUG, handlers=handlers, force=True)
    logging.getLogger("PIL").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)
