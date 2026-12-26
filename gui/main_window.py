"""The complete Semi-Utils v1 graphical shell.

All image processing is delegated to the original v1 modules through
gui.engine.  This file only provides the two-page Qt interface, responsive
state handling and background workers.
"""
from __future__ import annotations

import copy
import logging
import threading
import time
from pathlib import Path

from PySide6.QtCore import QEvent, QSignalBlocker, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QMainWindow, QMessageBox, QProgressBar, QPushButton,
    QScrollArea, QSizePolicy, QSpinBox, QStackedWidget, QVBoxLayout, QWidget,
)

from . import engine
from .style import build_stylesheet
from .widgets import (
    ColorButton, LayoutCard, PreviewCanvas, ToggleRow, ToggleSwitch,
    thumbnail_pixmap, fit_pixmap,
)

logger = logging.getLogger(__name__)


def _safe_int(value, fallback: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return fallback


def _clip(text: str, limit: int = 54) -> str:
    text = str(text)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _separator() -> QFrame:
    line = QFrame()
    line.setObjectName("SeparatorLine")
    line.setFixedHeight(1)
    line.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    return line


class MainWindow(QMainWindow):
    preview_ready = Signal(int, object)
    preview_failed = Signal(int, str)
    process_event = Signal(int, object)
    process_failed = Signal(int, str)
    video_event = Signal(int, object)
    video_failed = Signal(int, str)

    def __init__(self, app_root: Path, resource_root: Path,
                 renderer: engine.PreviewRenderer | None = None, parent=None):
        super().__init__(parent)
        self.app_root = Path(app_root).resolve()
        self.resource_root = Path(resource_root).resolve()
        self.renderer = renderer or engine.PreviewRenderer(self.app_root, self.resource_root)
        self.settings_path = self.app_root / "config.yaml"
        self.input_dir = self.app_root / "input"
        self.output_dir = self.app_root / "output"
        self.settings = engine.load_settings(self.settings_path)

        if self.settings.get("layout", {}).get("type") not in engine.LAYOUT_BY_ID:
            logger.warning("未知 layout.type=%r，界面按原版默认布局显示", self.settings.get("layout", {}).get("type"))
            self.settings["layout"]["type"] = "watermark_right_logo"

        self.setWindowTitle("Semi-Utils 照片水印")
        icon_path = self.resource_root / "gui_assets" / "logo.ico"
        if icon_path.is_file():
            icon = QIcon(str(icon_path))
            if not icon.isNull():
                self.setWindowIcon(icon)
        self.setStyleSheet(build_stylesheet(self.resource_root))

        self._closing = False
        self.force_exit_requested = False
        self._busy = False              # photo batch in flight
        self._video_busy = False        # video generation in flight
        self._processed_once = False
        self._input_files: list[Path] = []
        self._input_signature = None
        self._photo_seq = 0

        # preview worker state: only the newest settings snapshot is rendered
        self._preview_seq = 0
        self._preview_desired_data = None
        self._preview_running = False
        self._preview_running_seq = 0

        # video page state
        self._video_seq = 0
        self._video_photos: list[Path] = []
        self._video_signature = None
        self._video_tiles = []
        self._ffmpeg_path = None
        self._video_started_at = None
        self._last_bgm_present = False

        self._layout_cards: list[LayoutCard] = []
        self._corner_combos: dict[str, QComboBox] = {}
        self._corner_edits: dict[str, QLineEdit] = {}
        self._corner_color_buttons: dict[str, ColorButton] = {}
        self._corner_bold_checks: dict[str, QCheckBox] = {}
        self._logo_buttons: dict[str, QPushButton] = {}

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(260)
        self._save_timer.timeout.connect(self._save_settings_now)

        self._preview_debounce = QTimer(self)
        self._preview_debounce.setSingleShot(True)
        self._preview_debounce.setInterval(45)
        self._preview_debounce.timeout.connect(self._start_preview_if_possible)

        self._scan_timer = QTimer(self)
        self._scan_timer.setInterval(1200)
        self._scan_timer.timeout.connect(self._periodic_refresh)

        self._video_tick_timer = QTimer(self)
        self._video_tick_timer.setInterval(120)
        self._video_tick_timer.timeout.connect(self._on_video_tick)

        self._build_ui()
        self._populate_controls_from_settings()
        self._connect_signals()
        self._update_control_states()
        self._refresh_video_page(force=True)
        self._check_ffmpeg()
        self._scan_inputs()
        self._scan_timer.start()
        self._schedule_preview()

    # ================================================================ layout
    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(26, 12, 26, 14)
        outer.setSpacing(7)
        outer.addLayout(self._build_header(), 0)
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_watermark_page())
        self.stack.addWidget(self._build_video_page())
        outer.addWidget(self.stack, 1)

    def _build_header(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setContentsMargins(2, 0, 2, 0)
        row.setSpacing(8)
        icon_label = QLabel()
        icon = QIcon(str(self.resource_root / "gui_assets" / "logo.ico"))
        icon_label.setPixmap(icon.pixmap(QSize(36, 36)))
        icon_label.setFixedSize(36, 36)
        row.addWidget(icon_label)
        title = QLabel("Semi-Utils")
        title.setObjectName("Title")
        row.addWidget(title)
        chip = QLabel("v1 · build 1521")
        chip.setObjectName("BrandChip")
        row.addWidget(chip, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addSpacing(10)
        row.addStretch(1)

        mode_frame = QFrame()
        mode_frame.setObjectName("ModeSwitch")
        mode_layout = QHBoxLayout(mode_frame)
        mode_layout.setContentsMargins(3, 3, 3, 3)
        mode_layout.setSpacing(1)
        self._mode_group = QButtonGroup(self)
        self._mode_group.setExclusive(True)
        self.mode_buttons: list[QPushButton] = []
        for index, caption in enumerate(("照片水印", "制作视频")):
            button = QPushButton(caption)
            button.setObjectName("ModeSwitchButton")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setMinimumHeight(28)
            self._mode_group.addButton(button, index)
            self.mode_buttons.append(button)
            mode_layout.addWidget(button)
        self.mode_buttons[0].setChecked(True)
        row.addWidget(mode_frame, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addStretch(1)

        self.save_status_label = QLabel("● 设置自动保存")
        self.save_status_label.setObjectName("SaveStatus")
        self.save_status_label.setToolTip("设置会自动写入 config.yaml，下次打开继续使用")
        row.addWidget(self.save_status_label)
        self.reset_button = QPushButton("恢复默认")
        self.reset_button.setObjectName("LinkButton")
        self.reset_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_button.setToolTip("恢复 build1521 初装默认设置（不会删除照片）")
        row.addWidget(self.reset_button)
        return row

    # ------------------------------------------------------------ watermark page
    def _build_watermark_page(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)

        head = QHBoxLayout()
        head.setSpacing(8)
        h = QLabel("选择布局")
        h.setObjectName("SectionHeading")
        head.addWidget(h)
        meta = QLabel("原版 10 种样式，点击任意一张卡片即可切换")
        meta.setObjectName("SectionMeta")
        head.addWidget(meta)
        head.addStretch(1)
        self.current_layout_label = QLabel("")
        self.current_layout_label.setObjectName("SectionMeta")
        head.addWidget(self.current_layout_label)
        v.addLayout(head)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(6)
        self._layout_group = QButtonGroup(self)
        self._layout_group.setExclusive(True)
        for i, spec in enumerate(engine.LAYOUTS):
            thumb = thumbnail_pixmap(self.resource_root / "gui_assets" / "thumbs" / spec.thumb, 76, 46, 6.0)
            card = LayoutCard(spec.id, spec.title, spec.subtitle, thumb)
            self._layout_group.addButton(card, i)
            self._layout_cards.append(card)
            grid.addWidget(card, i // 5, i % 5)
            grid.setColumnStretch(i % 5, 1)
            card.clicked.connect(lambda checked=False, lid=spec.id: self._on_layout_clicked(lid))
        v.addLayout(grid)
        v.addSpacing(2)

        body = QHBoxLayout()
        body.setSpacing(14)
        body.addWidget(self._build_preview_panel(), 1)
        self.inspector_scroll = QScrollArea()
        self.inspector_scroll.setObjectName("InspectorScroll")
        self.inspector_scroll.setWidgetResizable(True)
        self.inspector_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.inspector_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.inspector_scroll.setFixedWidth(444)
        self.inspector_scroll.setWidget(self._build_inspector())
        self.inspector_scroll.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        body.addWidget(self.inspector_scroll)
        v.addLayout(body, 1)

        v.addWidget(self._build_footer())
        return page

    def _build_preview_panel(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("Panel")
        v = QVBoxLayout(frame)
        v.setContentsMargins(16, 11, 16, 9)
        v.setSpacing(5)
        top = QHBoxLayout()
        top.setSpacing(8)
        heading = QLabel("实时预览")
        heading.setObjectName("SectionHeading")
        top.addWidget(heading)
        hint = QLabel("空白示意图 · 内置示例 EXIF")
        hint.setObjectName("HintChip")
        hint.setToolTip("预览只使用空白底图与内置示例数据；不会读取 input 中的真实照片。")
        top.addWidget(hint)
        top.addStretch(1)
        self.preview_state_label = QLabel("正在准备预览…")
        self.preview_state_label.setObjectName("PreviewState")
        top.addWidget(self.preview_state_label)
        v.addLayout(top)

        self.preview_frame = QFrame()
        self.preview_frame.setObjectName("PreviewFrame")
        pv = QVBoxLayout(self.preview_frame)
        pv.setContentsMargins(5, 5, 5, 5)
        self.preview_canvas = PreviewCanvas()
        pv.addWidget(self.preview_canvas, 1)
        v.addWidget(self.preview_frame, 1)

        self.sample_info_label = QLabel(self.renderer.summary_text())
        self.sample_info_label.setObjectName("SampleInfo")
        self.sample_info_label.setWordWrap(True)
        self.sample_info_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.sample_info_label.setToolTip("预览用示例 EXIF（SIGMA）：等效焦距等开关也能直观看到变化。")
        v.addWidget(self.sample_info_label)
        return frame

    def _build_inspector(self) -> QWidget:
        body = QWidget()
        body.setObjectName("InspectorBody")
        v = QVBoxLayout(body)
        v.setContentsMargins(14, 11, 14, 10)
        v.setSpacing(4)

        top = QHBoxLayout()
        top.setSpacing(8)
        h = QLabel("外观设置")
        h.setObjectName("SectionHeading")
        top.addWidget(h)
        top.addStretch(1)
        live = QLabel("改哪一项，左边马上跟着变")
        live.setObjectName("SectionMeta")
        top.addWidget(live)
        v.addLayout(top)

        # ---- corners
        corner_head = QHBoxLayout()
        corner_head.setSpacing(7)
        group = QLabel("四角文字")
        group.setObjectName("GroupLabel")
        corner_head.addWidget(group)
        self.corner_chip = QLabel("每一角单独选 · 16 项原版内容")
        self.corner_chip.setObjectName("HintChip")
        corner_head.addWidget(self.corner_chip)
        corner_head.addStretch(1)
        v.addLayout(corner_head)
        cg = QGridLayout()
        cg.setHorizontalSpacing(6)
        cg.setVerticalSpacing(4)
        for i, loc in enumerate(engine.LOCATION_KEYS):
            cell = QWidget()
            cv = QVBoxLayout(cell)
            cv.setContentsMargins(0, 0, 0, 0)
            cv.setSpacing(2)
            lab = QLabel(engine.LOCATION_LABELS[loc])
            lab.setObjectName("TinyLabel")
            cv.addWidget(lab)
            combo = QComboBox()
            combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            combo.setMaxVisibleItems(12)
            for value, text in engine.ELEMENT_OPTIONS:
                combo.addItem(text, value)
            combo.setAccessibleName(f"{engine.LOCATION_LABELS[loc]}文字")
            cv.addWidget(combo)
            edit = QLineEdit()
            edit.setPlaceholderText("输入自定义文字…")
            edit.setAccessibleName(f"{engine.LOCATION_LABELS[loc]}自定义文字")
            edit.setVisible(False)
            cv.addWidget(edit)
            self._corner_combos[loc] = combo
            self._corner_edits[loc] = edit
            cg.addWidget(cell, i // 2, i % 2)
            cg.setColumnStretch(i % 2, 1)
        v.addLayout(cg)
        v.addSpacing(1)
        v.addWidget(_separator())
        v.addSpacing(1)

        # ---- logo and custom appearance
        logo_head = QHBoxLayout()
        logo_head.setSpacing(7)
        lh = QLabel("Logo 与自定义样式")
        lh.setObjectName("GroupLabel")
        logo_head.addWidget(lh)
        self.logo_hint_chip = QLabel("仅「自定义水印」可调")
        self.logo_hint_chip.setObjectName("HintChip")
        self.logo_hint_chip.setToolTip("原版只有「自定义水印」读取 Logo 开关、位置与配色；其他布局用固定预设。默认 Logo 对所有水印布局都有效。")
        logo_head.addWidget(self.logo_hint_chip)
        logo_head.addStretch(1)
        v.addLayout(logo_head)

        row = QHBoxLayout()
        row.setSpacing(5)
        self.logo_toggle = ToggleSwitch("显示 Logo")
        self.logo_toggle.setToolTip("仅「自定义水印」布局读取此开关（原版规则）")
        row.addWidget(self.logo_toggle)
        logo_text = QLabel("显示 Logo")
        logo_text.setObjectName("FieldLabel")
        row.addWidget(logo_text)
        row.addStretch(1)
        pos_label = QLabel("Logo 位置")
        pos_label.setObjectName("TinyLabel")
        row.addWidget(pos_label)
        self._logo_group = QButtonGroup(self)
        self._logo_group.setExclusive(True)
        for side, caption in (("left", "左"), ("right", "右")):
            b = QPushButton(caption)
            b.setObjectName("MiniChoice")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFixedSize(30, 24)
            b.setToolTip("仅「自定义水印」布局读取 Logo 位置（原版规则）")
            self._logo_group.addButton(b)
            self._logo_buttons[side] = b
            row.addWidget(b)
        v.addLayout(row)

        logo_row = QHBoxLayout()
        logo_row.setSpacing(6)
        default_label = QLabel("默认 Logo")
        default_label.setObjectName("FieldLabel")
        default_label.setToolTip("原版在相机厂商匹配不到 Logo 时会使用这个默认 Logo；五种水印布局均有效。")
        logo_row.addWidget(default_label)
        dl_tip = QLabel("识别不到厂商时使用")
        dl_tip.setObjectName("TinyLabel")
        logo_row.addWidget(dl_tip)
        logo_row.addStretch(1)
        self.default_logo_combo = QComboBox()
        self.default_logo_combo.setMinimumWidth(158)
        self.default_logo_combo.setAccessibleName("默认 Logo")
        logo_row.addWidget(self.default_logo_combo)
        v.addLayout(logo_row)

        self.custom_look_button = QPushButton("自定义外观 · 背景色 / 四角颜色 / 粗体   展开 ▾")
        self.custom_look_button.setObjectName("ExpandButton")
        self.custom_look_button.setCheckable(True)
        self.custom_look_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.custom_look_button.setToolTip("仅「自定义水印」布局可调")
        v.addWidget(self.custom_look_button)

        self.custom_look_panel = QWidget()
        cp = QVBoxLayout(self.custom_look_panel)
        cp.setContentsMargins(3, 3, 3, 3)
        cp.setSpacing(4)
        bg_row = QHBoxLayout()
        bg_row.setSpacing(6)
        bg_label = QLabel("背景色")
        bg_label.setObjectName("FieldLabel")
        bg_row.addWidget(bg_label)
        bg_row.addStretch(1)
        self.bg_color_button = ColorButton("#ffffff")
        self.bg_color_button.setAccessibleName("自定义水印背景色")
        self.bg_color_button.setFixedWidth(98)
        bg_row.addWidget(self.bg_color_button)
        cp.addLayout(bg_row)
        look_grid = QGridLayout()
        look_grid.setHorizontalSpacing(6)
        look_grid.setVerticalSpacing(4)
        for i, loc in enumerate(("left_top", "right_top", "left_bottom", "right_bottom")):
            cell = QWidget()
            ch = QHBoxLayout(cell)
            ch.setContentsMargins(0, 0, 0, 0)
            ch.setSpacing(4)
            short = QLabel(engine.LOCATION_LABELS[loc].replace("角", ""))
            short.setObjectName("TinyLabel")
            ch.addWidget(short)
            color = ColorButton("#212121")
            color.setAccessibleName(engine.LOCATION_LABELS[loc] + "文字颜色")
            color.setFixedWidth(88)
            ch.addWidget(color)
            bold = QCheckBox("粗体")
            bold.setAccessibleName(engine.LOCATION_LABELS[loc] + "粗体")
            ch.addWidget(bold)
            ch.addStretch(1)
            self._corner_color_buttons[loc] = color
            self._corner_bold_checks[loc] = bold
            look_grid.addWidget(cell, i // 2, i % 2)
            look_grid.setColumnStretch(i % 2, 1)
        cp.addLayout(look_grid)
        self.custom_look_panel.setVisible(False)
        v.addWidget(self.custom_look_panel)
        v.addSpacing(1)
        v.addWidget(_separator())
        v.addSpacing(1)

        # ---- more settings
        more_head = QHBoxLayout()
        more_head.setSpacing(7)
        mh = QLabel("更多设置")
        mh.setObjectName("GroupLabel")
        more_head.addWidget(mh)
        mhint = QLabel("沿用原版适用规则")
        mhint.setObjectName("HintChip")
        more_head.addWidget(mhint)
        more_head.addStretch(1)
        v.addLayout(more_head)

        white_row = QHBoxLayout()
        white_row.setSpacing(5)
        self.white_toggle = ToggleSwitch("白色边框")
        self.white_toggle.setToolTip("原版：仅水印系列布局读取此开关；另有「背景模糊 + 白框」「白色边框」布局直接使用下方宽度")
        white_row.addWidget(self.white_toggle)
        white_lab = QLabel("白色边框")
        white_lab.setObjectName("FieldLabel")
        white_row.addWidget(white_lab)
        white_row.addStretch(1)
        wlab = QLabel("宽度")
        wlab.setObjectName("TinyLabel")
        white_row.addWidget(wlab)
        self.white_minus_btn = QPushButton("−")
        self.white_minus_btn.setObjectName("StepButton")
        self.white_width_spin = QSpinBox()
        self.white_width_spin.setRange(0, 30)
        self.white_width_spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.white_width_spin.setFixedWidth(46)
        self.white_width_spin.setAccessibleName("白色边框宽度")
        self.white_width_spin.setToolTip("原版宽度 0–30；对水印为占短边百分比，对白框布局为原版比例")
        self.white_plus_btn = QPushButton("+")
        self.white_plus_btn.setObjectName("StepButton")
        self.white_width_stepper = QWidget()
        ws = QHBoxLayout(self.white_width_stepper)
        ws.setContentsMargins(0, 0, 0, 0)
        ws.setSpacing(2)
        for w in (self.white_minus_btn, self.white_width_spin, self.white_plus_btn):
            ws.addWidget(w)
        white_row.addWidget(self.white_width_stepper)
        v.addLayout(white_row)

        toggle_grid = QGridLayout()
        toggle_grid.setHorizontalSpacing(10)
        toggle_grid.setVerticalSpacing(3)
        self.equiv_toggle = ToggleSwitch("等效焦距")
        self.equiv_toggle.setToolTip("仅水印系列及「简洁」布局的拍摄参数受影响")
        equiv_row = ToggleRow(self.equiv_toggle, "等效焦距")
        toggle_grid.addWidget(equiv_row, 0, 0)
        self.shadow_toggle = ToggleSwitch("阴影")
        self.shadow_toggle.setToolTip("除「1:1 填充」外均可用（原版规则）")
        shadow_row = ToggleRow(self.shadow_toggle, "阴影")
        toggle_grid.addWidget(shadow_row, 0, 1)
        self.padding_toggle = ToggleSwitch("按原比例填充")
        self.padding_toggle.setToolTip("除「1:1 填充」外均可用（原版规则）")
        padding_row = ToggleRow(self.padding_toggle, "按原比例填充")
        toggle_grid.addWidget(padding_row, 1, 0, 1, 2)
        v.addLayout(toggle_grid)

        font_row = QHBoxLayout()
        font_row.setSpacing(5)
        flab = QLabel("字号 / 间距")
        flab.setObjectName("FieldLabel")
        flab.setToolTip("影响水印系列布局以及「简洁」布局；1–3 级，原来在 config.yaml 中设置")
        font_row.addWidget(flab)
        font_row.addStretch(1)
        reglabel = QLabel("常规")
        reglabel.setObjectName("TinyLabel")
        font_row.addWidget(reglabel)
        self.font_size_spin = QSpinBox()
        self.font_size_spin.setRange(1, 3)
        self.font_size_spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.font_size_spin.setFixedWidth(44)
        self.font_size_spin.setAccessibleName("常规字号与间距级别")
        font_row.addWidget(self.font_size_spin)
        bolabel = QLabel("粗体")
        bolabel.setObjectName("TinyLabel")
        font_row.addWidget(bolabel)
        self.bold_font_size_spin = QSpinBox()
        self.bold_font_size_spin.setRange(1, 3)
        self.bold_font_size_spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.bold_font_size_spin.setFixedWidth(44)
        self.bold_font_size_spin.setAccessibleName("粗体字号与间距级别")
        font_row.addWidget(self.bold_font_size_spin)
        v.addLayout(font_row)
        v.addStretch(1)
        return body

    def _build_footer(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("FooterPanel")
        row = QHBoxLayout(frame)
        row.setContentsMargins(16, 7, 14, 7)
        row.setSpacing(10)

        left = QVBoxLayout()
        left.setSpacing(0)
        self.count_label = QLabel("已发现 0 张照片")
        self.count_label.setObjectName("CountLabel")
        left.addWidget(self.count_label)
        count_hint = QLabel("自动读取 input\\ 根层照片，成品写入 output\\")
        count_hint.setObjectName("TinyLabel")
        left.addWidget(count_hint)
        row.addLayout(left)

        mid = QVBoxLayout()
        mid.setSpacing(2)
        st = QHBoxLayout()
        st.setSpacing(6)
        self.status_label = QLabel("等待开始")
        self.status_label.setObjectName("StatusLabel")
        st.addWidget(self.status_label)
        st.addStretch(1)
        self.stats_label = QLabel("成功 0 · 失败 0")
        self.stats_label.setObjectName("StatsLabel")
        st.addWidget(self.stats_label)
        mid.addLayout(st)
        pb = QHBoxLayout()
        pb.setSpacing(7)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        pb.addWidget(self.progress_bar, 1)
        self.percent_label = QLabel("0%")
        self.percent_label.setObjectName("PercentLabel")
        self.percent_label.setFixedWidth(48)
        self.percent_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        pb.addWidget(self.percent_label)
        mid.addLayout(pb)
        row.addLayout(mid, 1)

        self.start_btn = QPushButton("开始处理")
        self.start_btn.setObjectName("PrimaryButton")
        self.start_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start_btn.setMinimumWidth(168)
        self.start_btn.setMinimumHeight(42)
        row.addWidget(self.start_btn)
        self.open_output_btn = QPushButton("打开 output 文件夹")
        self.open_output_btn.setObjectName("GhostButton")
        self.open_output_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_output_btn.setMinimumHeight(36)
        row.addWidget(self.open_output_btn)
        return frame

    # --------------------------------------------------------------- video page
    def _build_video_page(self) -> QWidget:
        page = QWidget()
        root = QVBoxLayout(page)
        root.setContentsMargins(0, 2, 0, 0)
        root.setSpacing(10)

        top = QHBoxLayout()
        top.setSpacing(10)
        heading_col = QVBoxLayout()
        heading_col.setSpacing(1)
        heading = QLabel("把 output 里的成品照片，做成一段短片")
        heading.setObjectName("VideoHeading")
        heading_col.addWidget(heading)
        meta = QLabel("沿用原版：JPG / JPEG 按文件名排序，每张停留几秒，有 bgm.mp3 就自动配乐。")
        meta.setObjectName("SectionMeta")
        heading_col.addWidget(meta)
        top.addLayout(heading_col, 1)
        self.video_count_chip = QLabel("output 中找到 0 张 JPG 成品")
        self.video_count_chip.setObjectName("HintChip")
        top.addWidget(self.video_count_chip, 0, Qt.AlignmentFlag.AlignBottom)
        root.addLayout(top)

        body = QHBoxLayout()
        body.setSpacing(14)

        left = QFrame()
        left.setObjectName("Panel")
        lv = QVBoxLayout(left)
        lv.setContentsMargins(18, 12, 18, 12)
        lv.setSpacing(7)

        strip_head = QHBoxLayout()
        strip_head.setSpacing(7)
        shots_title = QLabel("成品照片")
        shots_title.setObjectName("GroupLabel")
        strip_head.addWidget(shots_title)
        shots_hint = QLabel("只读取 output 根层的 JPG / JPEG，按文件名排序")
        shots_hint.setObjectName("HintChip")
        strip_head.addWidget(shots_hint)
        strip_head.addStretch(1)
        self.video_range_label = QLabel("")
        self.video_range_label.setObjectName("SectionMeta")
        strip_head.addWidget(self.video_range_label)
        lv.addLayout(strip_head)

        self.video_tiles_widget = QWidget()
        self.video_tiles_layout = QHBoxLayout(self.video_tiles_widget)
        self.video_tiles_layout.setContentsMargins(0, 0, 0, 0)
        self.video_tiles_layout.setSpacing(10)
        lv.addWidget(self.video_tiles_widget)
        self.video_empty_label = QLabel("output 里还没有 JPG / JPEG 成品。\n先用「照片水印」完成一次处理，再回来制作视频。")
        self.video_empty_label.setObjectName("VideoEmpty")
        self.video_empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.video_empty_label.setWordWrap(True)
        self.video_empty_label.setMinimumHeight(130)
        lv.addWidget(self.video_empty_label)

        lv.addWidget(_separator())

        gap_row = QHBoxLayout()
        gap_row.setSpacing(7)
        gap_col = QVBoxLayout()
        gap_col.setSpacing(0)
        gap_title = QLabel("每张照片停留")
        gap_title.setObjectName("GroupLabel")
        gap_col.addWidget(gap_title)
        gap_hint = QLabel("沿用原版 video_gap_time")
        gap_hint.setObjectName("TinyLabel")
        gap_col.addWidget(gap_hint)
        gap_row.addLayout(gap_col)
        gap_row.addSpacing(12)
        self.gap_minus_btn = QPushButton("−")
        self.gap_minus_btn.setObjectName("StepButton")
        self.gap_spin = QSpinBox()
        self.gap_spin.setRange(1, 60)
        self.gap_spin.setValue(2)
        self.gap_spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.gap_spin.setFixedWidth(54)
        self.gap_spin.setAccessibleName("每张照片停留秒数")
        self.gap_plus_btn = QPushButton("+")
        self.gap_plus_btn.setObjectName("StepButton")
        gap_row.addWidget(self.gap_minus_btn)
        gap_row.addWidget(self.gap_spin)
        gap_row.addWidget(self.gap_plus_btn)
        gap_unit = QLabel("秒 / 张")
        gap_unit.setObjectName("TinyLabel")
        gap_row.addWidget(gap_unit)
        gap_row.addSpacing(24)
        gap_row.addStretch(1)
        lv.addLayout(gap_row)

        bgm_head = QHBoxLayout()
        bgm_head.setSpacing(7)
        bgm_title = QLabel("背景音乐")
        bgm_title.setObjectName("GroupLabel")
        bgm_head.addWidget(bgm_title)
        bgm_opt = QLabel("可选")
        bgm_opt.setObjectName("HintChip")
        bgm_head.addWidget(bgm_opt)
        bgm_head.addStretch(1)
        self.bgm_status_label = QLabel("未找到 bgm.mp3 · 将生成静音视频")
        self.bgm_status_label.setObjectName("SuccessText")
        bgm_head.addWidget(self.bgm_status_label)
        lv.addLayout(bgm_head)
        bgm_desc = QLabel("把 bgm.mp3 放进 output 就自动加入；没有就生成静音视频。")
        bgm_desc.setObjectName("TinyLabel")
        lv.addWidget(bgm_desc)

        lv.addWidget(_separator())

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.video_start_btn = QPushButton("生成视频")
        self.video_start_btn.setObjectName("PrimaryButton")
        self.video_start_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.video_start_btn.setMinimumWidth(152)
        self.video_start_btn.setMinimumHeight(40)
        actions.addWidget(self.video_start_btn)
        self.video_open_btn = QPushButton("打开 output 文件夹")
        self.video_open_btn.setObjectName("GhostButton")
        self.video_open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.video_open_btn.setMinimumHeight(36)
        actions.addWidget(self.video_open_btn)
        actions.addStretch(1)
        self.video_progress_bar = QProgressBar()
        self.video_progress_bar.setTextVisible(False)
        self.video_progress_bar.setRange(0, 100)
        self.video_progress_bar.setValue(0)
        self.video_progress_bar.setFixedWidth(130)
        self.video_progress_bar.hide()
        actions.addWidget(self.video_progress_bar)
        self.video_elapsed_label = QLabel("")
        self.video_elapsed_label.setObjectName("TinyLabel")
        actions.addWidget(self.video_elapsed_label)
        lv.addLayout(actions)

        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(8)
        self.video_status_label = QLabel("等待成品照片")
        self.video_status_label.setObjectName("StatusLabel")
        bottom_row.addWidget(self.video_status_label)
        bottom_row.addStretch(1)
        lv.addLayout(bottom_row)
        self.video_message_label = QLabel("")
        self.video_message_label.setObjectName("SampleInfo")
        self.video_message_label.setWordWrap(True)
        self.video_message_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.video_message_label.setVisible(False)
        lv.addWidget(self.video_message_label)
        lv.addStretch(1)

        right = QWidget()
        right.setFixedWidth(338)
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        rv.setSpacing(10)

        spec = QFrame()
        spec.setObjectName("Panel")
        sv = QVBoxLayout(spec)
        sv.setContentsMargins(16, 12, 16, 12)
        sv.setSpacing(5)
        spec_title = QLabel("输出规格 · 沿用原版")
        spec_title.setObjectName("GroupLabel")
        sv.addWidget(spec_title)
        spec_line = QHBoxLayout()
        spec_line.setSpacing(6)
        big = QLabel("3840 × 2160")
        big.setObjectName("BigSpec")
        spec_line.addWidget(big)
        quality_hint = QLabel("4K 画幅")
        quality_hint.setObjectName("FieldLabel")
        spec_line.addWidget(quality_hint, 0, Qt.AlignmentFlag.AlignBottom)
        spec_line.addStretch(1)
        sv.addLayout(spec_line)
        specs = QLabel("24 fps · H.264 · MP4 · 原比例缩放 · 白底补齐")
        specs.setObjectName("HintChip")
        specs.setWordWrap(True)
        sv.addWidget(specs, 0, Qt.AlignmentFlag.AlignLeft)
        desc = QLabel("原图按比例放进 4K 画幅，空白处用白色补齐。\n有 output\\bgm.mp3 时，自动加入音轨。")
        desc.setObjectName("SampleInfo")
        desc.setWordWrap(True)
        sv.addWidget(desc)
        rv.addWidget(spec)

        ff = QFrame()
        ff.setObjectName("Panel")
        fv = QVBoxLayout(ff)
        fv.setContentsMargins(16, 12, 16, 12)
        fv.setSpacing(5)
        ff_head = QHBoxLayout()
        ff_head.setSpacing(6)
        self.ffmpeg_icon_label = QLabel("!")
        self.ffmpeg_icon_label.setObjectName("FFmpegBadge")
        self.ffmpeg_icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.ffmpeg_icon_label.setFixedSize(24, 24)
        ff_head.addWidget(self.ffmpeg_icon_label)
        self.ffmpeg_title_label = QLabel("ffmpeg 未检测到")
        self.ffmpeg_title_label.setObjectName("GroupLabel")
        ff_head.addWidget(self.ffmpeg_title_label)
        ff_head.addStretch(1)
        self.ffmpeg_state_chip = QLabel("不内置")
        self.ffmpeg_state_chip.setObjectName("HintChip")
        ff_head.addWidget(self.ffmpeg_state_chip)
        fv.addLayout(ff_head)
        self.ffmpeg_detail_label = QLabel("把 ffmpeg.exe 放到 bin 文件夹（或所在文件夹加入系统 PATH），然后点「重新检测」。")
        self.ffmpeg_detail_label.setObjectName("SampleInfo")
        self.ffmpeg_detail_label.setWordWrap(True)
        fv.addWidget(self.ffmpeg_detail_label)
        ff_buttons = QHBoxLayout()
        ff_buttons.setSpacing(7)
        self.recheck_btn = QPushButton("重新检测")
        self.recheck_btn.setObjectName("GhostButton")
        self.recheck_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        ff_buttons.addWidget(self.recheck_btn)
        self.open_bin_btn = QPushButton("打开 bin 文件夹")
        self.open_bin_btn.setObjectName("GhostButton")
        self.open_bin_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        ff_buttons.addWidget(self.open_bin_btn)
        ff_buttons.addStretch(1)
        fv.addLayout(ff_buttons)
        self.ffmpeg_hint_label = QLabel("● 不会自动下载；照片水印照常使用，不受影响。")
        self.ffmpeg_hint_label.setObjectName("TinyLabel")
        self.ffmpeg_hint_label.setWordWrap(True)
        fv.addWidget(self.ffmpeg_hint_label)
        fv.addStretch(1)
        rv.addWidget(ff)
        rv.addStretch(1)

        body.addWidget(left, 1)
        body.addWidget(right, 0)
        root.addLayout(body, 1)
        return page

    # --------------------------------------------------------------- wiring
    def _connect_signals(self) -> None:
        self._mode_group.idClicked.connect(self._switch_page)
        self.start_btn.clicked.connect(self._on_start_clicked)
        self.open_output_btn.clicked.connect(self._open_output)
        self.reset_button.clicked.connect(self._restore_defaults)

        for loc, combo in self._corner_combos.items():
            combo.currentIndexChanged.connect(lambda _index, loc=loc: self._on_corner_changed(loc))
            self._corner_edits[loc].textEdited.connect(lambda text, loc=loc: self._on_corner_value_edited(loc, text))
            self._corner_color_buttons[loc].colorChanged.connect(lambda value, loc=loc: self._on_corner_color_changed(loc, value))
            self._corner_bold_checks[loc].toggled.connect(lambda checked, loc=loc: self._on_corner_bold_toggled(loc, checked))

        self.logo_toggle.toggled.connect(self._on_logo_toggle)
        for side, button in self._logo_buttons.items():
            button.clicked.connect(lambda checked=False, side=side: self._on_logo_position_clicked(side))
        self.default_logo_combo.currentIndexChanged.connect(self._on_default_logo_changed)
        self.bg_color_button.colorChanged.connect(self._on_background_color_changed)
        self.custom_look_button.toggled.connect(self._on_custom_look_toggled)

        self.white_toggle.toggled.connect(self._on_white_toggle)
        self.white_width_spin.valueChanged.connect(self._on_white_width_changed)
        self.white_minus_btn.clicked.connect(self.white_width_spin.stepDown)
        self.white_plus_btn.clicked.connect(self.white_width_spin.stepUp)
        self.equiv_toggle.toggled.connect(self._on_equiv_toggle)
        self.shadow_toggle.toggled.connect(self._on_shadow_toggle)
        self.padding_toggle.toggled.connect(self._on_padding_toggle)
        self.font_size_spin.valueChanged.connect(self._on_font_size_changed)
        self.bold_font_size_spin.valueChanged.connect(self._on_bold_font_size_changed)

        self.gap_spin.valueChanged.connect(self._on_gap_changed)
        self.gap_minus_btn.clicked.connect(self.gap_spin.stepDown)
        self.gap_plus_btn.clicked.connect(self.gap_spin.stepUp)
        self.video_start_btn.clicked.connect(self._on_video_start_clicked)
        self.video_open_btn.clicked.connect(self._open_output)
        self.recheck_btn.clicked.connect(self._recheck_ffmpeg)
        self.open_bin_btn.clicked.connect(self._open_bin_folder)

        queued = Qt.ConnectionType.QueuedConnection
        self.preview_ready.connect(self._on_preview_ready, queued)
        self.preview_failed.connect(self._on_preview_failed, queued)
        self.process_event.connect(self._on_process_event, queued)
        self.process_failed.connect(self._on_process_failed, queued)
        self.video_event.connect(self._on_video_event, queued)
        self.video_failed.connect(self._on_video_failed, queued)

    def _switch_page(self, index: int) -> None:
        if index not in (0, 1):
            return
        if self._busy or self._video_busy:
            self.mode_buttons[self.stack.currentIndex()].setChecked(True)
            return
        self.stack.setCurrentIndex(index)
        self.mode_buttons[index].setChecked(True)
        if index == 1:
            self._refresh_video_page()
            self._check_ffmpeg()
        else:
            self._scan_inputs()

    # ---------------------------------------------------------- populate view
    def _populate_controls_from_settings(self) -> None:
        blockers = []

        def block(widget) -> None:
            blockers.append(QSignalBlocker(widget))

        layout_data = self.settings.setdefault("layout", {})
        layout_type = str(layout_data.get("type", "watermark_right_logo"))
        for index, card in enumerate(self._layout_cards):
            card.setChecked(card.layout_id == layout_type)

        elements = layout_data.setdefault("elements", {})
        for loc in engine.LOCATION_KEYS:
            element = elements.setdefault(loc, {})
            combo = self._corner_combos[loc]
            name = str(element.get("name", "Model"))
            index = combo.findData(name)
            if index < 0:
                combo.addItem(name, name)
                index = combo.count() - 1
            block(combo)
            combo.setCurrentIndex(index)
            edit = self._corner_edits[loc]
            block(edit)
            edit.setText(str(element.get("value", "")))
            color = self._corner_color_buttons[loc]
            block(color)
            color.set_color(str(element.get("color", "#212121")), emit=False)
            bold = self._corner_bold_checks[loc]
            block(bold)
            bold.setChecked(bool(element.get("is_bold", False)))

        block(self.logo_toggle)
        self.logo_toggle.setChecked(bool(layout_data.get("logo_enable", False)))
        side = "left" if str(layout_data.get("logo_position", "left")).lower() == "left" else "right"
        for key, button in self._logo_buttons.items():
            block(button)
            button.setChecked(key == side)

        block(self.bg_color_button)
        self.bg_color_button.set_color(str(layout_data.get("background_color", "#ffffff")), emit=False)

        logo_data = self.settings.setdefault("logo", {})
        makes = logo_data.get("makes", {}) or {}
        default_logo = str((logo_data.get("default") or {}).get("path", ""))
        combo = self.default_logo_combo
        block(combo)
        combo.clear()
        for key in engine.LOGO_LABELS:
            if key in makes:
                combo.addItem(engine.LOGO_LABELS[key], str(makes[key].get("path", "")))
        for key, entry in makes.items():
            if key not in engine.LOGO_LABELS and isinstance(entry, dict):
                combo.addItem(str(entry.get("id") or key), str(entry.get("path", "")))
        index = combo.findData(default_logo)
        if index < 0:
            combo.addItem("当前：" + default_logo, default_logo)
            index = combo.count() - 1
        combo.setCurrentIndex(index)

        block(self.custom_look_button)
        self.custom_look_button.setChecked(False)
        self._on_custom_look_toggled(False, update_only=True)

        global_data = self.settings.setdefault("global", {})
        white = global_data.setdefault("white_margin", {})
        block(self.white_toggle)
        self.white_toggle.setChecked(bool(white.get("enable", True)))
        block(self.white_width_spin)
        self.white_width_spin.setValue(max(0, min(30, _safe_int(white.get("width", 3), 3))))

        focal = global_data.setdefault("focal_length", {})
        block(self.equiv_toggle)
        self.equiv_toggle.setChecked(bool(focal.get("use_equivalent_focal_length", False)))
        shadow = global_data.setdefault("shadow", {})
        block(self.shadow_toggle)
        self.shadow_toggle.setChecked(bool(shadow.get("enable", False)))
        padding = global_data.setdefault("padding_with_original_ratio", {})
        block(self.padding_toggle)
        self.padding_toggle.setChecked(bool(padding.get("enable", False)))

        base = self.settings.setdefault("base", {})
        block(self.font_size_spin)
        self.font_size_spin.setValue(max(1, min(3, _safe_int(base.get("font_size", 1), 1))))
        block(self.bold_font_size_spin)
        self.bold_font_size_spin.setValue(max(1, min(3, _safe_int(base.get("bold_font_size", 1), 1))))

        block(self.gap_spin)
        self.gap_spin.setValue(max(1, min(60, _safe_int(self.settings.get("video_gap_time", 2), 2))))
        self._update_corner_value_visibility()
        self._update_layout_heading()
        self._on_custom_look_toggled(False, update_only=True)

    def _update_corner_value_visibility(self) -> None:
        for loc, combo in self._corner_combos.items():
            self._corner_edits[loc].setVisible(combo.currentData() == "Custom")

    def _update_layout_heading(self) -> None:
        spec = engine.LAYOUT_BY_ID.get(str(self.settings.get("layout", {}).get("type", "")))
        self.current_layout_label.setText(("当前布局：" + spec.title) if spec else "")

    # ----------------------------------------------------------- control state
    def _update_control_states(self) -> None:
        layout = str(self.settings.get("layout", {}).get("type", ""))
        caps = engine.layout_capabilities(layout)
        locked = self._busy or self._video_busy
        can = not locked
        for card in self._layout_cards:
            card.setEnabled(can)
        for button in self.mode_buttons:
            button.setEnabled(can)
        self.reset_button.setEnabled(can)

        for loc, combo in self._corner_combos.items():
            combo.setEnabled(can and caps["corners"])
            self._corner_edits[loc].setEnabled(can and caps["corners"])
            self._corner_color_buttons[loc].setEnabled(can and caps["custom_look"])
            self._corner_bold_checks[loc].setEnabled(can and caps["custom_look"])
        self.corner_chip.setText("每一角单独选 · 16 项原版内容" if caps["corners"] else "此布局不使用四角文字")

        self.logo_toggle.setEnabled(can and caps["custom_look"])
        for button in self._logo_buttons.values():
            button.setEnabled(can and caps["custom_look"])
        self.logo_hint_chip.setText("此布局可调" if caps["custom_look"] else "仅「自定义水印」可调")
        self.custom_look_button.setEnabled(can and caps["custom_look"])
        self.custom_look_panel.setEnabled(can and caps["custom_look"])
        if not caps["custom_look"] and self.custom_look_button.isChecked():
            self.custom_look_button.setChecked(False)
        self.default_logo_combo.setEnabled(can and ("watermark" in layout))

        self.font_size_spin.setEnabled(can and caps["font_scale"])
        self.bold_font_size_spin.setEnabled(can and caps["font_scale"])
        self.white_toggle.setEnabled(can and caps["white_switch"])
        width_on = can and caps["white_width"] and (not caps["white_switch"] or self.white_toggle.isChecked())
        self.white_width_stepper.setEnabled(width_on)
        self.equiv_toggle.setEnabled(can and caps["focal"])
        self.shadow_toggle.setEnabled(can and caps["shadow"])
        self.padding_toggle.setEnabled(can and caps["padding"])

        self.gap_spin.setEnabled(can)
        self.gap_minus_btn.setEnabled(can)
        self.gap_plus_btn.setEnabled(can)
        self.recheck_btn.setEnabled(can)
        self._update_corner_value_visibility()
        self._refresh_start_button()
        self._refresh_video_controls()

    def _refresh_start_button(self) -> None:
        if self._busy:
            self.start_btn.setText("正在处理…")
            self.start_btn.setEnabled(False)
            return
        count = len(self._input_files)
        if count:
            self.start_btn.setText(("再次处理 · %d 张" if self._processed_once else "开始处理 · %d 张") % count)
        else:
            self.start_btn.setText("开始处理")
        self.start_btn.setEnabled(count > 0 and not self._video_busy and not self._closing)

    # ---------------------------------------------------------- live preview
    def _schedule_preview(self) -> None:
        if self._closing:
            return
        self._preview_seq += 1
        self._preview_desired_data = copy.deepcopy(self.settings)
        self.preview_state_label.setText("正在更新预览…")
        self.preview_state_label.setToolTip("")
        self._preview_debounce.start()

    def _start_preview_if_possible(self) -> None:
        if self._closing or self._preview_running or self._preview_desired_data is None:
            return
        data = self._preview_desired_data
        self._preview_desired_data = None
        seq = self._preview_seq
        self._preview_running = True
        self._preview_running_seq = seq

        def worker() -> None:
            try:
                payload = self.renderer.render(data)
                self.preview_ready.emit(seq, payload)
            except Exception as exc:
                logger.exception("实时预览渲染失败")
                self.preview_failed.emit(seq, str(exc))

        threading.Thread(target=worker, name="SemiUtilsPreview", daemon=True).start()

    def _on_preview_ready(self, seq: int, payload) -> None:
        self._preview_running = False
        if self._closing:
            return
        if seq == self._preview_seq:
            try:
                ok = isinstance(payload, (bytes, bytearray)) and self.preview_canvas.set_image(bytes(payload))
            except Exception:
                ok = False
            if ok:
                self.preview_state_label.setText("已是最新")
                self.preview_state_label.setToolTip("")
            else:
                message = "预览图片无法显示，请检查 logs 文件夹中的日志。"
                self.preview_state_label.setText("预览失败")
                self.preview_state_label.setToolTip(message)
                self.preview_canvas.set_message("预览失败\n" + message)
        if self._preview_desired_data is not None:
            self._start_preview_if_possible()

    def _on_preview_failed(self, seq: int, message: str) -> None:
        self._preview_running = False
        if self._closing:
            return
        if seq == self._preview_seq:
            self.preview_state_label.setText("预览失败")
            self.preview_state_label.setToolTip(message)
            self.preview_canvas.set_message("预览失败\n" + _clip(message, 130))
        if self._preview_desired_data is not None:
            self._start_preview_if_possible()

    # --------------------------------------------------------- saving changes
    def _on_settings_changed(self, preview: bool = True) -> None:
        if self._closing:
            return
        self.save_status_label.setText("● 正在保存…")
        self._save_timer.start()
        self._update_control_states()
        if preview:
            self._schedule_preview()

    def _save_settings_now(self) -> None:
        try:
            engine.atomic_save_yaml(self.settings_path, self.settings)
        except Exception as exc:
            logger.exception("保存 config.yaml 失败")
            self.save_status_label.setText("● 保存失败")
            self.save_status_label.setToolTip(str(exc))
            if not self._closing:
                QMessageBox.warning(self, "无法保存设置", "config.yaml 保存失败：\n%s" % exc)
            return
        self.save_status_label.setText("● 已保存")
        self.save_status_label.setToolTip("设置自动写入本目录的 config.yaml，下次打开继续使用")

    # ------------------------------------------------------- setting handlers
    def _on_layout_clicked(self, layout_id: str) -> None:
        if self._closing or self._busy or self._video_busy:
            return
        if layout_id not in engine.LAYOUT_BY_ID:
            return
        self.settings.setdefault("layout", {})["type"] = layout_id
        for card in self._layout_cards:
            if card.layout_id == layout_id and not card.isChecked():
                card.setChecked(True)
        self._update_layout_heading()
        self._on_settings_changed(preview=True)

    def _on_corner_changed(self, loc: str) -> None:
        name = self._corner_combos[loc].currentData()
        if name is None:
            return
        element = self.settings.setdefault("layout", {}).setdefault("elements", {}).setdefault(loc, {})
        element["name"] = str(name)
        if str(name) == "Custom":
            element.setdefault("value", "Photo by NONE")
        self._update_corner_value_visibility()
        self._on_settings_changed(preview=True)

    def _on_corner_value_edited(self, loc: str, text: str) -> None:
        element = self.settings.setdefault("layout", {}).setdefault("elements", {}).setdefault(loc, {})
        element["value"] = text
        self._on_settings_changed(preview=True)

    def _on_corner_color_changed(self, loc: str, value: str) -> None:
        element = self.settings.setdefault("layout", {}).setdefault("elements", {}).setdefault(loc, {})
        element["color"] = str(value)
        self._on_settings_changed(preview=True)

    def _on_corner_bold_toggled(self, loc: str, checked: bool) -> None:
        element = self.settings.setdefault("layout", {}).setdefault("elements", {}).setdefault(loc, {})
        element["is_bold"] = bool(checked)
        self._on_settings_changed(preview=True)

    def _on_logo_toggle(self, checked: bool) -> None:
        self.settings.setdefault("layout", {})["logo_enable"] = bool(checked)
        self._on_settings_changed(preview=True)

    def _on_logo_position_clicked(self, side: str) -> None:
        if side not in ("left", "right"):
            return
        layout = self.settings.setdefault("layout", {})
        if layout.get("logo_position") == side:
            self._logo_buttons[side].setChecked(True)
            return
        layout["logo_position"] = side
        for key, button in self._logo_buttons.items():
            button.setChecked(key == side)
        self._on_settings_changed(preview=True)

    def _on_default_logo_changed(self, index: int) -> None:
        if index < 0:
            return
        path = self.default_logo_combo.itemData(index)
        if path is None:
            return
        self.settings.setdefault("logo", {}).setdefault("default", {})["path"] = str(path)
        self._on_settings_changed(preview=True)

    def _on_background_color_changed(self, value: str) -> None:
        self.settings.setdefault("layout", {})["background_color"] = str(value)
        self._on_settings_changed(preview=True)

    def _on_custom_look_toggled(self, checked: bool, update_only: bool = False) -> None:
        self.custom_look_panel.setVisible(bool(checked))
        self.custom_look_button.setText(
            "自定义外观 · 背景色 / 四角颜色 / 粗体   收起 ▴" if checked
            else "自定义外观 · 背景色 / 四角颜色 / 粗体   展开 ▾"
        )

    def _on_white_toggle(self, checked: bool) -> None:
        self.settings.setdefault("global", {}).setdefault("white_margin", {})["enable"] = bool(checked)
        self._on_settings_changed(preview=True)

    def _on_white_width_changed(self, value: int) -> None:
        self.settings.setdefault("global", {}).setdefault("white_margin", {})["width"] = int(value)
        self._on_settings_changed(preview=True)

    def _on_equiv_toggle(self, checked: bool) -> None:
        self.settings.setdefault("global", {}).setdefault("focal_length", {})["use_equivalent_focal_length"] = bool(checked)
        self._on_settings_changed(preview=True)

    def _on_shadow_toggle(self, checked: bool) -> None:
        self.settings.setdefault("global", {}).setdefault("shadow", {})["enable"] = bool(checked)
        self._on_settings_changed(preview=True)

    def _on_padding_toggle(self, checked: bool) -> None:
        self.settings.setdefault("global", {}).setdefault("padding_with_original_ratio", {})["enable"] = bool(checked)
        self._on_settings_changed(preview=True)

    def _on_font_size_changed(self, value: int) -> None:
        self.settings.setdefault("base", {})["font_size"] = int(value)
        self._on_settings_changed(preview=True)

    def _on_bold_font_size_changed(self, value: int) -> None:
        self.settings.setdefault("base", {})["bold_font_size"] = int(value)
        self._on_settings_changed(preview=True)

    def _on_gap_changed(self, value: int) -> None:
        self.settings["video_gap_time"] = int(value)
        self._on_settings_changed(preview=False)

    def _restore_defaults(self) -> None:
        if self._closing or self._busy or self._video_busy:
            return
        answer = QMessageBox.question(
            self, "恢复默认设置",
            "将布局、四角文字、Logo 和其他外观设置恢复为 build1521 初装默认值。\n"
            "照片、成品和日志不会被删除。\n\n继续吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.settings = engine.load_settings(self.resource_root / "gui_assets" / "default_config.yaml")
        except Exception as exc:
            logger.exception("读取默认配置失败")
            QMessageBox.warning(self, "无法恢复默认设置", str(exc))
            return
        self._populate_controls_from_settings()
        self._on_settings_changed(preview=True)

    # ------------------------------------------------------ input and batch run
    @staticmethod
    def _files_signature(files: list[Path]) -> tuple:
        entries = []
        for path in files:
            try:
                stat = path.stat()
                entries.append((str(path), stat.st_mtime_ns, stat.st_size))
            except OSError:
                entries.append((str(path), -1, -1))
        return tuple(sorted(entries))

    def _scan_inputs(self) -> None:
        if self._closing:
            return
        try:
            files = list(engine.list_input_photos(self.input_dir))
        except Exception as exc:
            logger.exception("扫描 input 文件夹失败")
            self.status_label.setText("扫描 input 失败 · 请检查文件夹")
            self.status_label.setToolTip(str(exc))
            return
        signature = self._files_signature(files)
        changed = signature != self._input_signature
        self.count_label.setText("已发现 %d 张照片" % len(files))
        if changed:
            self._input_signature = signature
            self._input_files = files
            self._processed_once = False
            if not self._busy:
                self.progress_bar.setValue(0)
                self.percent_label.setText("0%")
                self.stats_label.setText("成功 0 · 失败 0")
                self.stats_label.setToolTip("")
                if not files:
                    self.status_label.setText("input 文件夹里还没有可处理的照片")
                    self.status_label.setToolTip("把 JPG / JPEG / PNG 照片放进 input 文件夹后，这里会自动发现。")
                else:
                    self.status_label.setText("等待开始")
                    self.status_label.setToolTip("")
        self._refresh_start_button()

    def _periodic_refresh(self) -> None:
        if self._closing:
            return
        if not self._busy:
            self._scan_inputs()
        if self.stack.currentIndex() == 1 and not self._video_busy:
            self._refresh_video_page()

    def _on_start_clicked(self) -> None:
        if self._closing or self._busy or self._video_busy:
            return
        if self._save_timer.isActive():
            self._save_timer.stop()
            self._save_settings_now()
        self._scan_inputs()
        files = list(self._input_files)
        if not files:
            self.status_label.setText("input 文件夹里还没有可处理的照片")
            return
        self._busy = True
        self._photo_seq += 1
        seq = self._photo_seq
        snapshot = copy.deepcopy(self.settings)
        self.progress_bar.setValue(0)
        self.percent_label.setText("0%")
        self.stats_label.setText("成功 0 · 失败 0")
        self.stats_label.setToolTip("")
        self.status_label.setText("正在准备处理…")
        self.status_label.setToolTip("")
        self._update_control_states()

        def worker() -> None:
            try:
                engine.process_photos(snapshot, files, on_event=lambda ev: self.process_event.emit(seq, ev))
            except Exception as exc:
                logger.exception("批量处理中断")
                self.process_failed.emit(seq, str(exc))

        threading.Thread(target=worker, name="SemiUtilsPhotos", daemon=True).start()

    def _on_process_event(self, seq: int, event: dict) -> None:
        if seq != self._photo_seq or self._closing:
            return
        kind = event.get("type")
        if kind == "start":
            total = _safe_int(event.get("total"), 0)
            self.status_label.setText("正在处理 0 / %d" % total)
            return
        if kind == "progress":
            total = max(1, _safe_int(event.get("total"), len(self._input_files)))
            processed = _safe_int(event.get("processed"), 0)
            success = _safe_int(event.get("success"), 0)
            failure = _safe_int(event.get("failure"), 0)
            percent = max(0, min(100, int(processed * 100 / total)))
            self.progress_bar.setValue(percent)
            self.percent_label.setText("%d%%" % percent)
            self.stats_label.setText("成功 %d · 失败 %d" % (success, failure))
            self.stats_label.setToolTip("")
            name = str(event.get("file") or "")
            self.status_label.setText("正在处理 %d / %d · %s" % (processed, total, _clip(name, 34)))
            error = str(event.get("error") or "")
            self.status_label.setToolTip(name + ("\n" + error if error else ""))
            return
        if kind == "done":
            self._finish_photos(event)

    def _finish_photos(self, event: dict) -> None:
        self._busy = False
        self._processed_once = True
        success = _safe_int(event.get("success"), 0)
        failure = _safe_int(event.get("failure"), 0)
        elapsed = float(event.get("elapsed") or 0.0)
        self.progress_bar.setValue(100)
        self.percent_label.setText("100%")
        self.stats_label.setText("成功 %d · 失败 %d" % (success, failure))
        if failure == 0:
            self.status_label.setText("处理完成 · 全部成功")
            self.status_label.setToolTip("共 %d 张 · 用时 %.1f 秒" % (success, elapsed))
            self.stats_label.setToolTip("")
        else:
            failures = list(event.get("failed") or [])
            names = [str(item.get("file") or "") for item in failures]
            self.status_label.setText(_clip("处理完成 · %d 张失败：%s" % (failure, "、".join(names)), 76))
            details = "\n".join("%s: %s" % (item.get("file", ""), item.get("error", "")) for item in failures)
            self.status_label.setToolTip(details + "\n\n详细日志见 logs\\error.log")
            self.stats_label.setToolTip("把鼠标停在左侧状态文字上可看失败原因")
        self._update_control_states()
        self._scan_inputs()
        self._refresh_video_page()

    def _on_process_failed(self, seq: int, message: str) -> None:
        if seq != self._photo_seq or self._closing:
            return
        self._busy = False
        self.status_label.setText("处理中断 · " + _clip(message, 48))
        self.status_label.setToolTip(message)
        self._update_control_states()
        self._scan_inputs()

    # --------------------------------------------------------------- video page
    def _video_idle_status(self) -> str:
        if not self._video_photos:
            return "等待成品照片"
        if self._ffmpeg_path:
            return "准备就绪"
        return "等待 ffmpeg"

    def _refresh_video_page(self, force: bool = False) -> None:
        if self._closing or self._video_busy:
            return
        try:
            photos = engine.list_video_photos(self.output_dir)
        except Exception:
            logger.exception("扫描 output 中的 JPG 成品失败")
            photos = []
        signature = self._files_signature(photos)
        changed = force or signature != self._video_signature
        self._video_photos = photos
        has_bgm = (self.output_dir / "bgm.mp3").is_file()
        self._last_bgm_present = has_bgm
        self.video_count_chip.setText("output 中找到 %d 张 JPG 成品" % len(photos))
        self.bgm_status_label.setText("已找到 bgm.mp3 · 生成时自动加入音轨" if has_bgm
                                      else "未找到 bgm.mp3 · 将生成静音视频")
        self.bgm_status_label.setStyleSheet("color: #2E7D5B;" if has_bgm else "color: #8B7D6F;")
        if changed:
            self._video_signature = signature
            self._update_video_tiles(photos)
            self.video_elapsed_label.setText("")
            self.video_progress_bar.hide()
            self.video_message_label.hide()
            self.video_message_label.setText("")
            self.video_status_label.setText(self._video_idle_status())
            self.video_status_label.setToolTip("")
        self._refresh_video_controls()

    def _update_video_tiles(self, photos: list[Path]) -> None:
        while self.video_tiles_layout.count():
            item = self.video_tiles_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._video_tiles = []
        have = bool(photos)
        self.video_tiles_widget.setVisible(have)
        self.video_empty_label.setVisible(not have)
        if not have:
            self.video_range_label.setText("")
            return
        if len(photos) > 4:
            self.video_range_label.setText("显示前 4 张 · 共 %d 张" % len(photos))
        else:
            self.video_range_label.setText("第 1 → %d 张" % len(photos))
        for i, path in enumerate(photos[:4], 1):
            tile = QWidget()
            tv = QVBoxLayout(tile)
            tv.setContentsMargins(0, 0, 0, 0)
            tv.setSpacing(3)
            image = QLabel()
            image.setObjectName("VideoThumb")
            image.setFixedSize(200, 112)
            image.setAlignment(Qt.AlignmentFlag.AlignCenter)
            image.setPixmap(fit_pixmap(path, 200, 112, 8.0))
            image.setToolTip(str(path))
            tv.addWidget(image)
            label = QLabel()
            label.setObjectName("VideoFileLabel")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            display = "%02d  %s" % (i, path.name)
            label.setText(label.fontMetrics().elidedText(display, Qt.TextElideMode.ElideMiddle, 195))
            label.setToolTip(str(path))
            tv.addWidget(label)
            self.video_tiles_layout.addWidget(tile, 1)
            self._video_tiles.append({"root": tile, "image": image, "label": label, "path": path})
        self.video_tiles_layout.addStretch(1)

    def _check_ffmpeg(self) -> None:
        try:
            self._ffmpeg_path = engine.find_ffmpeg(self.app_root)
        except Exception:
            logger.exception("查找 ffmpeg 失败")
            self._ffmpeg_path = None
        if self._ffmpeg_path:
            self.ffmpeg_icon_label.setText("✓")
            self.ffmpeg_icon_label.setStyleSheet("background:#2F7D5B;color:#FFFFFF;border-radius:12px;font-weight:700;")
            self.ffmpeg_title_label.setText("ffmpeg 已就绪")
            self.ffmpeg_state_chip.setText("已检测到")
            self.ffmpeg_detail_label.setText(str(self._ffmpeg_path))
            self.ffmpeg_hint_label.setText("● 只读取本机 ffmpeg；不会打包或自动下载。")
            self.ffmpeg_hint_label.setStyleSheet("color: #2E7D5B;")
        else:
            self.ffmpeg_icon_label.setText("!")
            self.ffmpeg_icon_label.setStyleSheet("background:#F1D8B6;color:#A65D1F;border-radius:12px;font-weight:700;")
            self.ffmpeg_title_label.setText("ffmpeg 未检测到")
            self.ffmpeg_state_chip.setText("不内置")
            self.ffmpeg_detail_label.setText(
                "把 ffmpeg.exe 放到 bin 文件夹（或所在文件夹加入系统 PATH），然后点「重新检测」。")
            self.ffmpeg_hint_label.setText("● 不会自动下载；照片水印照常使用，不受影响。")
            self.ffmpeg_hint_label.setStyleSheet("")
        if not self._video_busy and self.stack.currentIndex() == 1 and \
                self.video_status_label.text() in ("等待成品照片", "等待 ffmpeg", "准备就绪"):
            self.video_status_label.setText(self._video_idle_status())
        self._refresh_video_controls()

    def _refresh_video_controls(self) -> None:
        locked = self._busy or self._video_busy or self._closing
        self.video_start_btn.setEnabled(bool(not locked and self._ffmpeg_path and self._video_photos))
        self.video_start_btn.setText("正在制作…" if self._video_busy else "生成视频")

    def _on_video_start_clicked(self) -> None:
        if self._closing or self._busy or self._video_busy:
            return
        if self._save_timer.isActive():
            self._save_timer.stop()
            self._save_settings_now()
        self._refresh_video_page(force=True)
        self._check_ffmpeg()
        if not self._video_photos or not self._ffmpeg_path:
            return
        self._video_busy = True
        self._video_seq += 1
        seq = self._video_seq
        self._video_started_at = time.perf_counter()
        self.video_progress_bar.setRange(0, 0)
        self.video_progress_bar.show()
        self.video_status_label.setText("正在准备视频…")
        self.video_status_label.setToolTip("")
        self.video_elapsed_label.setText("已用 0.0 秒")
        self.video_message_label.setVisible(False)
        self.video_message_label.setText("")
        self._update_control_states()
        self._video_tick_timer.start()
        gap = max(1, min(60, _safe_int(self.settings.get("video_gap_time", 2), 2)))
        ffmpeg = str(self._ffmpeg_path)

        def worker() -> None:
            try:
                engine.generate_video(self.app_root, self.output_dir, gap, ffmpeg,
                                      on_event=lambda ev: self.video_event.emit(seq, ev))
            except Exception as exc:
                logger.exception("生成视频失败")
                self.video_failed.emit(seq, str(exc))

        threading.Thread(target=worker, name="SemiUtilsVideo", daemon=True).start()

    def _on_video_event(self, seq: int, event: dict) -> None:
        if seq != self._video_seq or self._closing:
            return
        kind = event.get("type")
        if kind == "stage":
            self.video_status_label.setText(str(event.get("message") or "正在制作视频…"))
        elif kind == "done":
            self._finish_video(seq, event)

    def _on_video_tick(self) -> None:
        if not self._video_busy or self._video_started_at is None:
            return
        self.video_elapsed_label.setText("已用 %.1f 秒" % (time.perf_counter() - self._video_started_at))

    def _finish_video(self, seq: int, event: dict) -> None:
        if seq != self._video_seq or self._closing:
            return
        self._video_busy = False
        self._video_tick_timer.stop()
        self._video_started_at = None
        self.video_progress_bar.hide()
        self.video_progress_bar.setRange(0, 100)
        self.video_progress_bar.setValue(100)
        self.video_status_label.setText("制作完成")
        self.video_status_label.setToolTip("")
        self.video_elapsed_label.setText("用时 %.1f 秒" % float(event.get("elapsed") or 0.0))
        suffix = " · 已加入背景音乐" if event.get("with_bgm") else " · 静音"
        self.video_message_label.setStyleSheet("color: #2E7D5B;")
        self.video_message_label.setText("成品：" + str(event.get("path") or "") + suffix)
        self.video_message_label.setVisible(True)
        self._update_control_states()
        self._refresh_video_page()

    def _on_video_failed(self, seq: int, message: str) -> None:
        if seq != self._video_seq or self._closing:
            return
        self._video_busy = False
        self._video_tick_timer.stop()
        self._video_started_at = None
        self.video_progress_bar.hide()
        self.video_status_label.setText("制作失败")
        self.video_elapsed_label.setText("")
        self.video_message_label.setStyleSheet("color: #B0442C;")
        self.video_message_label.setText("失败：" + _clip(message, 500))
        self.video_message_label.setToolTip(message)
        self.video_message_label.setVisible(True)
        self._update_control_states()

    def _recheck_ffmpeg(self) -> None:
        self._check_ffmpeg()

    # ------------------------------------------------------------- misc actions
    def _open_folder(self, folder: Path) -> bool:
        try:
            target = Path(folder)
            target.mkdir(parents=True, exist_ok=True)
            opened = QDesktopServices.openUrl(QUrl.fromLocalFile(str(target.resolve())))
        except Exception as exc:
            logger.exception("打开文件夹失败 %s", folder)
            if not self._closing:
                QMessageBox.warning(self, "无法打开文件夹", "%s\n%s" % (folder, exc))
            return False
        if not opened and not self._closing:
            QMessageBox.warning(self, "无法打开文件夹", str(target))
        return bool(opened)

    def _open_output(self) -> None:
        self._open_folder(self.output_dir)

    def _open_bin_folder(self) -> None:
        self._open_folder(self.app_root / "bin")

    # -------------------------------------------------------------- lifecycle
    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowActivate and not self._closing:
            QTimer.singleShot(0, self._periodic_refresh)

    def closeEvent(self, event) -> None:
        busy = self._busy or self._video_busy
        if busy:
            answer = QMessageBox.question(
                self, "仍在处理",
                "照片或视频还在处理中。现在退出可能留下未完成的成品。\n\n确定要退出吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.force_exit_requested = True
        pending_save = self._save_timer.isActive()
        self._closing = True
        for timer in (self._save_timer, self._preview_debounce, self._scan_timer, self._video_tick_timer):
            timer.stop()
        if pending_save:
            self._save_settings_now()
        event.accept()
