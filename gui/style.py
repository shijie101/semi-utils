"""Warm, quiet styling for the Semi-Utils v1 desktop shell."""
from __future__ import annotations

from pathlib import Path


def build_stylesheet(resource_root: Path) -> str:
    check = (resource_root / "gui_assets" / "check_white.png").as_posix()
    chevron = (resource_root / "gui_assets" / "chevron_down.png").as_posix()
    qss = r"""
* { font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI"; font-size: 12px; color: #2B241D; }
QMainWindow, QWidget#Root { background-color: #F4EFE7; }
QLabel { background: transparent; }
QLabel#Title { font-size: 26px; font-weight: 800; color: #201912; }
QLabel#BrandChip { background-color: #EADCC8; color: #795836; border-radius: 9px; padding: 3px 8px; font-size: 10px; font-weight: 600; }
QLabel#SaveStatus { color: #857668; font-size: 11px; }
QLabel#CountLabel { font-size: 13px; font-weight: 700; color: #33291F; }
QLabel#FFmpegBadge { background-color: #F1D8B6; color: #A65D1F; border-radius: 12px; font-size: 13px; font-weight: 700; }
QLabel#SectionHeading { font-size: 17px; font-weight: 800; color: #2A2119; }
QLabel#SectionMeta { color: #8B7D6F; font-size: 11px; }
QLabel#HintChip { background-color: #EADFD0; color: #7A6B5D; border-radius: 9px; padding: 3px 8px; font-size: 10px; }
QLabel#PreviewState { color: #B5672B; font-size: 11px; }
QLabel#SampleInfo { color: #7B6C5E; font-size: 11px; }
QLabel#FieldLabel { color: #6C5D50; font-size: 11px; }
QLabel#TinyLabel { color: #97897A; font-size: 10px; }
QLabel#GroupLabel { color: #352A20; font-size: 13px; font-weight: 700; }
QLabel#StatusLabel { font-size: 13px; font-weight: 700; color: #342A20; }
QLabel#PercentLabel { font-size: 18px; font-weight: 700; color: #B8692B; }
QLabel#StatsLabel { font-size: 11px; color: #827466; }
QLabel#ErrorText { color: #B0442C; }
QLabel#SuccessText { color: #328060; }
QLabel#VideoHeading { font-size: 21px; font-weight: 800; color: #201912; }
QLabel#BigSpec { font-size: 23px; font-weight: 800; color: #211912; }
QLabel#VideoFileLabel { font-size: 11px; color: #57483A; font-weight: 600; }
QLabel#VideoThumb { background-color: #121B22; border-radius: 8px; }
QLabel#VideoEmpty { background-color: #F7F1E8; border: 1px dashed #D9CBBB; border-radius: 12px; color: #8C7D6D; padding: 22px; }
QLabel#SeparatorLine { background-color: #EBE1D4; min-height: 1px; max-height: 1px; }

QFrame#Panel, QFrame#FooterPanel { background-color: #FFFDF9; border: 1px solid #E5DACB; border-radius: 16px; }
QFrame#PreviewFrame { background-color: #111A21; border: 1px solid #26333E; border-radius: 13px; }
QLabel#PreviewCanvas { background-color: transparent; color: #C3CED6; font-size: 13px; }

QPushButton { outline: none; }
QPushButton#ModeSwitchButton { background: transparent; border: none; border-radius: 14px; color: #675849; padding: 6px 16px; font-size: 12px; font-weight: 600; }
QPushButton#ModeSwitchButton:hover { color: #A45D29; }
QPushButton#ModeSwitchButton:checked { background-color: #FFFDF8; color: #B26026; font-weight: 800; }
QPushButton#ModeSwitchButton:disabled { color: #B5A797; }
QFrame#ModeSwitch { background-color: #E8DDCE; border-radius: 17px; }

QPushButton#LinkButton { background: transparent; border: none; color: #8D6846; padding: 3px 4px; font-size: 11px; text-decoration: underline; }
QPushButton#LinkButton:hover { color: #C16D30; }
QPushButton#LinkButton:disabled { color: #C3B6A7; }

QPushButton#LayoutCard { background-color: #FFFDF9; border: 1px solid #E5DBCD; border-radius: 12px; padding: 0px; text-align: left; }
QPushButton#LayoutCard:hover { background-color: #FFFBF5; border-color: #DFB08A; }
QPushButton#LayoutCard:focus { border-color: #D2A27C; }
QPushButton#LayoutCard:checked { background-color: #FFF4E7; border: 2px solid #D97A32; }
QPushButton#LayoutCard:checked:focus { border: 2px solid #D97A32; }
QPushButton#LayoutCard:disabled { background-color: #F8F4EE; border-color: #EBE3D8; }
QLabel#LayoutTitle { font-size: 13px; font-weight: 700; color: #2A2119; }
QLabel#LayoutSub { font-size: 10px; color: #8A7C6E; }
QLabel#LayoutCheck { color: #D87930; font-size: 13px; font-weight: 800; }
QLabel#LayoutThumb { background-color: #1B242C; border-radius: 6px; }

QPushButton#PrimaryButton { background-color: #D97830; color: #FFFFFF; border: none; border-radius: 11px; font-size: 14px; font-weight: 700; padding: 10px 17px; }
QPushButton#PrimaryButton:hover { background-color: #E1863E; }
QPushButton#PrimaryButton:pressed { background-color: #BB6323; }
QPushButton#PrimaryButton:disabled { background-color: #E7DCCF; color: #9B8C7C; }
QPushButton#GhostButton { background-color: #FFFDF9; color: #584A3D; border: 1px solid #D8CCBD; border-radius: 9px; padding: 7px 12px; font-size: 11px; font-weight: 600; }
QPushButton#GhostButton:hover { background-color: #FFF6EC; border-color: #D6A878; color: #6C472B; }
QPushButton#GhostButton:pressed { background-color: #F5EBDD; }
QPushButton#GhostButton:disabled { color: #B8AB9B; background-color: #FAF6F0; border-color: #EAE1D6; }
QPushButton#StepButton { background-color: #FFFDF9; border: 1px solid #DCD0C0; border-radius: 6px; min-width: 24px; max-width: 24px; min-height: 24px; max-height: 24px; padding: 0px; font-size: 15px; font-weight: 700; color: #6B5948; }
QPushButton#StepButton:hover { border-color: #D49562; background-color: #FFF6EC; }
QPushButton#StepButton:disabled { color: #C3B8AA; border-color: #E7DED2; background-color: #FAF6EF; }
QPushButton#ExpandButton { text-align: left; background-color: #F7F0E6; border: 1px solid #EBDFD0; border-radius: 8px; padding: 6px 9px; color: #5B4B3D; font-size: 11px; }
QPushButton#ExpandButton:hover { background-color: #FBF1E6; border-color: #DDB58F; }
QPushButton#ExpandButton:disabled { color: #B8AA9B; background-color: #F8F4EC; border-color: #EDE4D9; }
QPushButton#ColorButton { background-color: #FFFDF9; border: 1px solid #DCD0C0; border-radius: 7px; padding: 5px 8px; text-align: left; font-size: 11px; }
QPushButton#ColorButton:hover { border-color: #D49562; background-color: #FFF6EC; }
QPushButton#ColorButton:disabled { color: #B8AA9B; background-color: #F8F4EC; border-color: #EAE1D6; }
QPushButton#MiniChoice { background-color: #FFFDF9; border: 1px solid #D8CCBD; border-radius: 6px; padding: 0px; font-size: 11px; color: #6A5948; }
QPushButton#MiniChoice:hover { border-color: #D49562; background-color: #FFF6EC; }
QPushButton#MiniChoice:checked { background-color: #FBE6D2; border-color: #D97830; color: #AA5923; font-weight: 700; }
QPushButton#MiniChoice:disabled { color: #B8AA9B; background-color: #F8F4EC; border-color: #EAE1D6; }

QComboBox, QLineEdit, QSpinBox { background-color: #FFFCF7; border: 1px solid #DDD1C2; border-radius: 8px; padding: 5px 8px; min-height: 23px; selection-background-color: #D97830; selection-color: white; }
QComboBox:hover, QLineEdit:hover, QSpinBox:hover { border-color: #D4A374; }
QComboBox:focus, QLineEdit:focus, QSpinBox:focus { border-color: #D57C3D; }
QComboBox:disabled, QLineEdit:disabled, QSpinBox:disabled { background-color: #F5EFE7; color: #B0A191; border-color: #E6DDD2; }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox::down-arrow { image: url("__CHEVRON__"); width: 12px; height: 7px; }
QComboBox QAbstractItemView { background-color: #FFFDF9; border: 1px solid #D9CDBF; selection-background-color: #F6E5D3; selection-color: #3C2D21; outline: 0; padding: 3px; }
QSpinBox { padding-right: 6px; }
QSpinBox::up-button, QSpinBox::down-button { width: 0px; height: 0px; border: none; }

QCheckBox { color: #5E5042; spacing: 6px; font-size: 11px; }
QCheckBox::indicator { width: 15px; height: 15px; border: 1px solid #C8BBAC; border-radius: 4px; background-color: #FFFDF9; }
QCheckBox::indicator:hover { border-color: #D78B54; }
QCheckBox::indicator:checked { background-color: #D97830; border-color: #D97830; image: url("__CHECK__"); }
QCheckBox::indicator:disabled { background-color: #EEE8DE; border-color: #DCD3C6; }

QProgressBar { border: none; background-color: #EDE4D8; border-radius: 3px; min-height: 6px; max-height: 6px; }
QProgressBar::chunk { background-color: #D9823F; border-radius: 3px; }

QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 0px 0px 0px 3px; }
QScrollBar::handle:vertical { background: #D8CCBC; border-radius: 4px; min-height: 28px; }
QScrollBar::handle:vertical:hover { background: #C8B8A5; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; background: transparent; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QToolTip { background-color: #2B2520; color: #FFF9F1; border: 1px solid #4A3B2D; padding: 5px 7px; }
"""
    return qss.replace("__CHECK__", check).replace("__CHEVRON__", chevron)
