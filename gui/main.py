"""Desktop entry point for the Semi-Utils v1 graphical shell."""
from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path


def _place_window(qt_app, window) -> None:
    """Size the window in Qt's logical pixels (screen geometry is physical)."""
    window.setMinimumSize(1240, 660)
    window.resize(1440, 795)
    screen = qt_app.primaryScreen()
    if screen is None:
        return
    dpr = float(screen.devicePixelRatio() or 1.0)
    avail = screen.availableGeometry()
    avail_w = avail.width() / dpr
    avail_h = avail.height() / dpr
    margin_w = min(72.0, max(24.0, avail_w * 0.04))
    margin_h = min(110.0, max(36.0, avail_h * 0.09))
    usable_w = max(900.0, avail_w - margin_w)
    usable_h = max(600.0, avail_h - margin_h)
    width = int(min(1440, usable_w))
    height = int(min(795, usable_h))
    width = max(width, min(1240, int(avail_w)))
    height = max(height, min(660, int(avail_h)))
    window.setMinimumSize(min(1240, width), min(660, height))
    window.resize(width, height)
    x = int(avail.x() / dpr + max(0.0, (avail_w - width) / 2.0))
    y = int(avail.y() / dpr + max(0.0, (avail_h - height) / 2.0))
    window.move(x, y)


def _run_frozen_selftest(window, app_root) -> None:
    """Small opt-in diagnostic for the packaged build (no desktop input used)."""
    import json
    import time

    from PySide6.QtCore import QTimer

    started = time.monotonic()
    log_dir = app_root / "logs"
    state = {"phase": "preview", "ticks": 0, "ok": False}

    def finish(ok: bool, error: str = "") -> None:
        state["ok"] = ok
        if error:
            state["error"] = error
        state["seconds"] = round(time.monotonic() - started, 2)
        (log_dir / "frozen_selftest.json").write_text(
            json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        window.close()

    def poll() -> None:
        state["ticks"] += 1
        if state["ticks"] > 600:
            finish(False, "timeout in " + state["phase"])
            return
        if state["phase"] == "preview":
            if not window.preview_state_label.text() == "已是最新":
                QTimer.singleShot(100, poll)
                return
            state["preview_seconds"] = round(time.monotonic() - started, 2)
            state["photo_count"] = len(window._input_files)
            state["preview_has_image"] = not window.preview_canvas.pixmap().isNull()
            window.grab().save(str(log_dir / "frozen_ready.png"))
            if state["photo_count"] != 4 or not state["preview_has_image"]:
                finish(False, "unexpected initial state")
                return
            state["phase"] = "processing"
            window._on_start_clicked()
            QTimer.singleShot(100, poll)
            return
        if state["phase"] == "processing":
            if window._busy:
                QTimer.singleShot(100, poll)
                return
            state["status"] = window.status_label.text()
            state["stats"] = window.stats_label.text()
            state["processed_once"] = bool(window._processed_once)
            state["output_files"] = sorted(
                p.name for p in (app_root / "output").iterdir() if p.is_file()
            )
            window.grab().save(str(log_dir / "frozen_done.png"))
            state["phase"] = "done"
            ok = state["processed_once"] and state["stats"] == "成功 3 · 失败 1" and len(state["output_files"]) == 3
            finish(ok, "" if ok else "unexpected batch result")
            return

    QTimer.singleShot(100, poll)


def _run(argv=None) -> int:
    from .runtime import application_root, ensure_console_streams, prepare_runtime, resource_root, setup_logging

    app_root = application_root()
    ensure_console_streams(app_root)
    app_root = prepare_runtime()
    setup_logging(app_root)

    from PySide6.QtGui import QFont, QIcon
    from PySide6.QtWidgets import QApplication

    qt_app = QApplication.instance() or QApplication(list(argv) if argv is not None else sys.argv[:1])
    qt_app.setApplicationName("Semi-Utils")
    qt_app.setApplicationDisplayName("Semi-Utils 照片水印")
    qt_app.setOrganizationName("Semi-Utils")
    qt_app.setStyle("Fusion")
    qt_app.setFont(QFont("Microsoft YaHei UI", 10))
    icon_path = resource_root() / "gui_assets" / "logo.ico"
    if icon_path.is_file():
        qt_app.setWindowIcon(QIcon(str(icon_path)))

    from . import engine
    from .main_window import MainWindow

    renderer = engine.PreviewRenderer(app_root, resource_root())
    window = MainWindow(app_root, resource_root(), renderer)
    _place_window(qt_app, window)
    window.show()
    if os.environ.get("SEMI_UTILS_FROZEN_SELFTEST") == "1":
        from PySide6.QtCore import QTimer
        QTimer.singleShot(50, lambda: _run_frozen_selftest(window, app_root))
    exit_code = int(qt_app.exec() or 0)
    if window.force_exit_requested:
        # v1.5 threads may still be in an ffmpeg/process call; the user already
        # confirmed leaving, so do not let a non-daemon thread hold the process.
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        except Exception:
            pass
        os._exit(exit_code)
    return exit_code


def main(argv=None) -> int:
    try:
        return _run(argv)
    except Exception:
        details = traceback.format_exc()
        try:
            from .runtime import application_root
            error_dir = application_root() / "logs"
            error_dir.mkdir(parents=True, exist_ok=True)
            (error_dir / "startup_error.log").write_text(details, encoding="utf-8")
        except Exception:
            pass
        try:
            print(details, file=sys.stderr)
        except Exception:
            pass
        try:
            from PySide6.QtWidgets import QApplication, QMessageBox
            qt_app = QApplication.instance() or QApplication(sys.argv[:1])
            QMessageBox.critical(
                None, "Semi-Utils 启动失败",
                "程序无法启动。\n\n" + details.splitlines()[-1] +
                "\n\n请确认 Semi-Utils 文件夹保持完整，并查看 logs\\startup_error.log。",
            )
        except Exception:
            pass
        return 1
