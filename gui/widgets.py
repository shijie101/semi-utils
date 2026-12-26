"""Small custom-painted widgets used by the v1 desktop shell."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractButton, QColorDialog, QHBoxLayout, QLabel, QPushButton,
    QSizePolicy, QVBoxLayout, QWidget,
)


def thumbnail_pixmap(path: Path, width: int, height: int, radius: float = 6.0) -> QPixmap:
    """Cover-fit an image into a rounded thumbnail."""
    source = QPixmap(str(path))
    if source.isNull():
        return QPixmap()
    scaled = source.scaled(width, height, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                           Qt.TransformationMode.SmoothTransformation)
    cropped = scaled.copy(max(0, (scaled.width() - width) // 2), max(0, (scaled.height() - height) // 2), width, height)
    result = QPixmap(width, height)
    result.fill(Qt.GlobalColor.transparent)
    painter = QPainter(result)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    clip = QPainterPath()
    clip.addRoundedRect(0, 0, width, height, radius, radius)
    painter.setClipPath(clip)
    painter.drawPixmap(0, 0, cropped)
    painter.end()
    return result


def fit_pixmap(path: Path, width: int, height: int, radius: float = 8.0) -> QPixmap:
    """Contain an image in a rounded dark tile without hiding its watermark."""
    source = QPixmap(str(path))
    if source.isNull():
        return QPixmap()
    scaled = source.scaled(width, height, Qt.AspectRatioMode.KeepAspectRatio,
                           Qt.TransformationMode.SmoothTransformation)
    result = QPixmap(width, height)
    result.fill(Qt.GlobalColor.transparent)
    painter = QPainter(result)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    clip = QPainterPath()
    clip.addRoundedRect(0, 0, width, height, radius, radius)
    painter.setClipPath(clip)
    painter.fillRect(0, 0, width, height, QColor("#111A21"))
    painter.drawPixmap((width - scaled.width()) // 2, (height - scaled.height()) // 2, scaled)
    painter.end()
    return result


class PreviewCanvas(QLabel):
    """Keeps the latest preview centred, aspect-correct and flicker-free."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("PreviewCanvas")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setWordWrap(True)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setMinimumHeight(190)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._source_pixmap: QPixmap | None = None
        self.setText("正在准备预览…")

    def set_image(self, data: bytes) -> bool:
        pixmap = QPixmap()
        if not pixmap.loadFromData(data) or pixmap.isNull():
            return False
        self._source_pixmap = pixmap
        self.setText("")
        self._rescale()
        return True

    def set_message(self, text: str) -> None:
        self._source_pixmap = None
        self.setPixmap(QPixmap())
        self.setText(text)

    def _rescale(self) -> None:
        if self._source_pixmap is None:
            return
        scaled = self._source_pixmap.scaled(max(1, self.width() - 2), max(1, self.height() - 2),
                                            Qt.AspectRatioMode.KeepAspectRatio,
                                            Qt.TransformationMode.SmoothTransformation)
        self.setPixmap(scaled)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._rescale()


class LayoutCard(QPushButton):
    """A one-click, checkable thumbnail card in the original 10-layout gallery."""

    def __init__(self, layout_id: str, title: str, subtitle: str, thumbnail: QPixmap, parent=None):
        super().__init__(parent)
        self.layout_id = layout_id
        self.setObjectName("LayoutCard")
        self.setCheckable(True)
        self.setFixedHeight(58)
        self.setMinimumWidth(220)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"{title}\n{subtitle}")
        self.setAccessibleName(f"布局：{title}")
        row = QHBoxLayout(self)
        row.setContentsMargins(6, 4, 6, 4)
        row.setSpacing(7)
        thumb = QLabel()
        thumb.setObjectName("LayoutThumb")
        thumb.setFixedSize(76, 46)
        thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        thumb.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        if not thumbnail.isNull():
            thumb.setPixmap(thumbnail)
        row.addWidget(thumb, 0, Qt.AlignmentFlag.AlignVCenter)
        text_column = QVBoxLayout()
        text_column.setContentsMargins(0, 0, 0, 0)
        text_column.setSpacing(1)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("LayoutTitle")
        self.title_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.subtitle_label = QLabel(subtitle)
        self.subtitle_label.setObjectName("LayoutSub")
        self.subtitle_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        text_column.addWidget(self.title_label)
        text_column.addWidget(self.subtitle_label)
        row.addLayout(text_column, 1)
        self.check_label = QLabel("")
        self.check_label.setObjectName("LayoutCheck")
        self.check_label.setFixedWidth(14)
        self.check_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.check_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        row.addWidget(self.check_label, 0, Qt.AlignmentFlag.AlignVCenter)
        self.toggled.connect(self._sync_check_mark)

    def _sync_check_mark(self, checked: bool | None = None) -> None:
        if checked is None:
            checked = self.isChecked()
        self.check_label.setText("✓" if checked else "")


class ToggleSwitch(QAbstractButton):
    """A compact accessible toggle (custom-painted so it follows the warm theme)."""

    def __init__(self, accessible_name: str = "", parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedSize(34, 18)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        if accessible_name:
            self.setAccessibleName(accessible_name)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if not self.isEnabled():
            track = QColor("#E5DCD1")
            knob = QColor("#F8F4EE")
        elif self.isChecked():
            track = QColor("#D97830")
            knob = QColor("#FFFFFF")
        else:
            track = QColor("#D1C3B3")
            knob = QColor("#FFFDF9")
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(QRectF(0, 0, 34, 18), 9, 9)
        x = 16 if self.isChecked() else 2
        p.setBrush(knob)
        p.drawEllipse(QRectF(x, 2, 14, 14))
        if self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor("#C89662"), 1))
            p.drawRoundedRect(QRectF(0.5, 0.5, 33, 17), 8.5, 8.5)
        p.end()


class ColorButton(QPushButton):
    """Swatch + hex value; click opens the standard colour dialog."""

    colorChanged = Signal(str)

    def __init__(self, initial: str = "#ffffff", parent=None):
        super().__init__(parent)
        self.setObjectName("ColorButton")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(28)
        self._color = "#ffffff"
        self.set_color(initial, emit=False)
        self.clicked.connect(self._pick)

    def color(self) -> str:
        return self._color

    def set_color(self, value: str, emit: bool = True) -> None:
        c = QColor(str(value))
        if not c.isValid():
            c = QColor("#212121")
        normalized = c.name(QColor.NameFormat.HexRgb).upper()
        self._color = normalized
        swatch = QPixmap(14, 14)
        swatch.fill(QColor(normalized))
        painter = QPainter(swatch)
        painter.setPen(QPen(QColor("#7B6D5F"), 1))
        painter.drawRect(0, 0, 13, 13)
        painter.end()
        self.setIcon(QIcon(swatch))
        self.setIconSize(QSize(14, 14))
        self.setText(normalized.lower())
        if emit:
            self.colorChanged.emit(normalized)

    def _pick(self) -> None:
        chosen = QColorDialog.getColor(QColor(self._color), self, "选择颜色")
        if chosen.isValid():
            self.set_color(chosen.name(QColor.NameFormat.HexRgb))


class ToggleRow(QWidget):
    """Switch + caption + optional trailing note (clicking caption is handled by the switch only)."""

    def __init__(self, switch: ToggleSwitch, caption: str, trailing: QWidget | None = None, parent=None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        row.addWidget(switch)
        label = QLabel(caption)
        label.setObjectName("FieldLabel")
        row.addWidget(label)
        row.addStretch(1)
        if trailing is not None:
            row.addWidget(trailing)
        self.switch = switch
        self.label = label
        self.setAccessibleName(caption)
