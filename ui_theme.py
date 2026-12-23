"""星光咖啡馆对话气泡与描金图标统一主题资源。

集中管理：
- 霞鹜文楷（LXGW WenKai）字体注册与统一字体
- dialogue_ui / icons 素材路径与高 DPI 缩放缓存
- 深色天鹅绒描金右键菜单样式
"""
from __future__ import annotations

import sys
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPixmap

if getattr(sys, "frozen", False):
    ASSETS_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent)) / "assets"
else:
    ASSETS_DIR = Path(__file__).resolve().parent / "assets"

DIALOGUE_DIR = ASSETS_DIR / "ui" / "dialogue"
TRAY_ICON_DIR = ASSETS_DIR / "icons" / "tray"
CALENDAR_ICON_DIR = ASSETS_DIR / "icons" / "calendar"
FONT_PATH = ASSETS_DIR / "fonts" / "LXGWWenKai-Regular.ttf"

FONT_FAMILY = "LXGW WenKai"

# 深/浅对话气泡色板（与 UI_DESIGN_SPEC.md 一致）
NIGHT_BG = QColor(35, 27, 36, 232)        # #231B24 @ 91%
NIGHT_BORDER = QColor(216, 185, 134)      # #D8B986
NIGHT_INNER = QColor(216, 185, 134, 115)  # #D8B986 @ 45%
NIGHT_NAMEPLATE = "#4A1521"
NIGHT_TEXT = "#F7F0E8"
SOUL_GLOW = "#79D7FF"

DAY_BG = QColor(251, 246, 238, 237)       # #FBF6EE @ 93%
DAY_BORDER = QColor(190, 152, 98)         # #BE9862
DAY_INNER = QColor(106, 78, 66, 115)      # #6A4E42 @ 45%
DAY_NAMEPLATE = "#6A4E42"
DAY_TEXT = "#3B2A26"

_VELVET = "#231B24"
_GOLD = "#D8B986"
_CREAM = "#F7F0E8"
_WINE = "#4A1521"

MENU_STYLE = f"""
QMenu {{
    background-color: {_VELVET};
    color: {_CREAM};
    border: 1px solid {_GOLD};
    border-radius: 8px;
    padding: 6px 4px;
    font-family: "{FONT_FAMILY}";
    font-size: 13px;
}}
QMenu::item {{
    padding: 7px 28px 7px 10px;
    margin: 1px 3px;
    border-radius: 5px;
}}
QMenu::item:selected {{
    background-color: {_WINE};
    color: {_CREAM};
    border: 1px solid {_GOLD};
}}
QMenu::item:disabled {{
    color: #9c8d91;
}}
QMenu::separator {{
    height: 1px;
    background: rgba(216, 185, 134, 0.55);
    margin: 5px 12px;
}}
QMenu::indicator {{
    width: 13px;
    height: 13px;
    margin-left: 8px;
    border: 1px solid {_GOLD};
    border-radius: 3px;
    background-color: {_VELVET};
}}
QMenu::indicator:checked {{
    background-color: {_GOLD};
    border: 1px solid {_CREAM};
}}
QMenu::right-arrow {{
    width: 0px;
    height: 0px;
    border: none;
    margin: 0px;
}}
"""

_PIXMAP_CACHE: dict[tuple[str, object], QPixmap] = {}
_ICON_CACHE: dict[tuple[str, int], QIcon] = {}
_FONT_REGISTERED = False


def init_app_font(app=None) -> str:
    """注册霞鹜文楷；返回实际使用的字体家族名。"""
    global _FONT_REGISTERED
    family = FONT_FAMILY
    if not _FONT_REGISTERED and FONT_PATH.exists():
        fid = QFontDatabase.addApplicationFont(str(FONT_PATH))
        if fid >= 0:
            families = QFontDatabase.applicationFontFamilies(fid)
            if families:
                family = families[0]
        _FONT_REGISTERED = True
    if app is not None:
        app.setFont(ui_font(10))
    return family


def ui_font(size: float = 10.0, bold: bool = False) -> QFont:
    font = QFont(FONT_FAMILY)
    font.setPointSizeF(size)
    font.setBold(bold)
    return font


def asset_pixmap(path: Path, size: int | tuple[int, int] | None = None) -> QPixmap:
    """按高 DPI 平滑缩放并缓存素材 PNG。"""
    key = (str(path), size)
    cached = _PIXMAP_CACHE.get(key)
    if cached is not None:
        return cached
    pix = QPixmap(str(path))
    if not pix.isNull() and size is not None:
        w, h = (size, size) if isinstance(size, int) else size
        pix = pix.scaled(
            w, h,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    _PIXMAP_CACHE[key] = pix
    return pix


def dialogue_pixmap(name: str, size: int | tuple[int, int] | None = None) -> QPixmap:
    return asset_pixmap(DIALOGUE_DIR / name, size)


def tray_icon(name: str, size: int = 20) -> QIcon:
    key = (name, size)
    if key not in _ICON_CACHE:
        _ICON_CACHE[key] = QIcon(asset_pixmap(TRAY_ICON_DIR / f"{name}.png", size))
    return _ICON_CACHE[key]


def calendar_icon(name: str, size: int = 18) -> QIcon:
    key = (name, size)
    if key not in _ICON_CACHE:
        _ICON_CACHE[key] = QIcon(asset_pixmap(CALENDAR_ICON_DIR / f"{name}.png", size))
    return _ICON_CACHE[key]


def dialogue_icon(name: str, size: int = 20) -> QIcon:
    key = (f"dialogue:{name}", size)
    if key not in _ICON_CACHE:
        stem = name[:-4] if name.endswith(".png") else name
        _ICON_CACHE[key] = QIcon(dialogue_pixmap(f"{stem}.png", size))
    return _ICON_CACHE[key]
