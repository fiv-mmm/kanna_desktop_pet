# -*- coding: utf-8 -*-
"""《星光咖啡馆与死神之蝶》风格双主题悬停对话气泡（PyQt6 即插即用组件）。

兼容原 `pet.py` 中 `HoverQuoteBubble` 的全部接口：
  - set_quote(text: str, speaker: str = "明月栞那")
  - fade_in()
  - fade_out()
  - step_fade(dt: float)
  - position_above(pet_rect: QRect)
额外支持：
  - set_theme("auto" | "night" | "day")  # auto: 06:00-17:59 日间奶油版，其余时段夜间天鹅绒版
"""

from __future__ import annotations

import datetime
import math
import os
import sys
from typing import Dict, Optional

from PyQt6.QtCore import QRect, QRectF, Qt
from PyQt6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QFontMetrics,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QTextOption,
)
from PyQt6.QtWidgets import QApplication, QWidget


def _resource_base() -> str:
    """兼容源码运行与 PyInstaller 打包后的资源路径。"""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return sys._MEIPASS  # type: ignore[attr-defined]
    return os.path.dirname(os.path.abspath(__file__))


def _resolve_theme(mode: str) -> str:
    if mode in ("night", "day"):
        return mode
    hour = datetime.datetime.now().hour
    return "day" if 6 <= hour < 18 else "night"


_LOADED_FONT_FAMILY: Optional[str] = None


def _ensure_bubble_font_family() -> str:
    """优先加载 bundled 霞鹜文楷，其次系统霞鹜文楷，最后优雅回退。"""
    global _LOADED_FONT_FAMILY
    if _LOADED_FONT_FAMILY:
        return _LOADED_FONT_FAMILY

    base = _resource_base()
    font_candidates = [
        os.path.join(base, "assets", "fonts", "LXGWWenKai-Regular.ttf"),
        os.path.join(base, "assets", "fonts", "LXGWWenKai-Medium.ttf"),
        os.path.join(base, "assets", "fonts", "LXGWWenKaiLite-Regular.ttf"),
    ]
    for fp in font_candidates:
        if os.path.isfile(fp):
            fid = QFontDatabase.addApplicationFont(fp)
            if fid != -1:
                fams = QFontDatabase.applicationFontFamilies(fid)
                if fams:
                    _LOADED_FONT_FAMILY = fams[0]
                    return _LOADED_FONT_FAMILY

    available = set(QFontDatabase.families())
    for fam in ("LXGW WenKai", "霞鹜文楷", "LXGW WenKai Lite", "霞鹜文楷 轻便版", "KaiTi", "STKaiti", "Microsoft YaHei UI", "Microsoft YaHei"):
        if fam in available:
            _LOADED_FONT_FAMILY = fam
            return _LOADED_FONT_FAMILY

    _LOADED_FONT_FAMILY = QApplication.font().family()
    return _LOADED_FONT_FAMILY


class HoverQuoteBubble(QWidget):
    """星光咖啡馆风格独立无边框对话气泡。"""

    # 布局常量（留出上方铭牌与下方菱形尾尖空间）
    MARGIN_SIDE = 10
    TOP_OVERLAP = 18     # 铭牌高出底框的部分
    TAIL_HEIGHT = 12     # 底部菱形尾尖高度
    PAD_X = 24
    PAD_Y = 16
    MAX_TEXT_W = 256
    MIN_BOX_W = 168
    MIN_BOX_H = 58

    def __init__(self, theme: str = "auto", speaker: str = "明月栞那"):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        self._text = ""
        self._speaker = speaker
        self._theme_mode = theme  # "auto" | "night" | "day"
        self._opacity = 0.0
        self._target_opacity = 0.0
        self._anim_t = 0.0
        self._pixmaps: Dict[str, QPixmap] = {}
        self._load_assets()

        self._font_family = _ensure_bubble_font_family()
        self._body_font = self._make_body_font()
        self._name_font = self._make_name_font()

    def _make_body_font(self) -> QFont:
        f = QFont(self._font_family)
        f.setPointSize(10)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.35)
        return f

    def _make_name_font(self) -> QFont:
        f = QFont(self._font_family)
        f.setPointSize(9)
        f.setBold(True)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.8)
        return f

    def _load_assets(self) -> None:
        ui_dir = os.path.join(_resource_base(), "assets", "ui", "dialogue")
        files = [
            "bubble_night_velvet.png",
            "bubble_day_cream.png",
            "nameplate_night.png",
            "nameplate_day.png",
            "icon_soul_butterfly.png",
            "icon_crescent_butterfly.png",
            "corner_flourish_gold.png",
            "star_sparkle_gold.png",
            "next_arrow_gold.png",
            "tail_diamond_night.png",
            "tail_diamond_day.png",
        ]
        for fn in files:
            p = os.path.join(ui_dir, fn)
            if os.path.isfile(p):
                pm = QPixmap(p)
                if not pm.isNull():
                    self._pixmaps[fn] = pm

    def set_theme(self, mode: str) -> None:
        """切换气泡主题：'auto'（默认随昼夜切换）、'night'、'day'。"""
        if mode in ("auto", "night", "day"):
            self._theme_mode = mode
            self.update()

    def set_speaker(self, speaker: str) -> None:
        self._speaker = speaker or "明月栞那"
        self.update()

    def set_quote(self, text: str, speaker: Optional[str] = None) -> None:
        self._text = text or ""
        if speaker is not None:
            self._speaker = speaker
        if not self._text:
            return

        fm = QFontMetrics(self._body_font)
        # 预留舒适行距
        text_rect = fm.boundingRect(
            QRect(0, 0, self.MAX_TEXT_W, 300),
            Qt.TextFlag.TextWordWrap,
            self._text,
        )
        # 多行时略微加高以匹配 1.6x 视觉小说阅读感
        line_count = max(1, round(text_rect.height() / max(1, fm.lineSpacing())))
        extra_h = max(0, (line_count - 1) * 4)

        box_w = max(self.MIN_BOX_W, text_rect.width() + self.PAD_X * 2)
        box_h = max(self.MIN_BOX_H, text_rect.height() + extra_h + self.PAD_Y * 2)

        total_w = int(box_w + self.MARGIN_SIDE * 2)
        total_h = int(box_h + self.TOP_OVERLAP + self.TAIL_HEIGHT)
        self.resize(total_w, total_h)
        self.update()

    def fade_in(self) -> None:
        self._target_opacity = 1.0
        if not self.isVisible():
            self.setWindowOpacity(0.0)
            self.show()

    def fade_out(self) -> None:
        self._target_opacity = 0.0

    def step_fade(self, dt: float) -> None:
        self._anim_t += max(0.0, dt)
        if abs(self._opacity - self._target_opacity) < 0.01:
            self._opacity = self._target_opacity
            if self._opacity <= 0.0 and self.isVisible():
                self.hide()
            if self.isVisible():
                self.update()
            return
        speed = 4.2 if self._target_opacity > self._opacity else 5.0
        if self._target_opacity > self._opacity:
            self._opacity = min(self._target_opacity, self._opacity + dt * speed)
        else:
            self._opacity = max(self._target_opacity, self._opacity - dt * speed)
        self.setWindowOpacity(self._opacity)
        if self.isVisible():
            self.update()

    def position_above(self, pet_rect: QRect) -> None:
        screen = QApplication.screenAt(pet_rect.center()) or QApplication.primaryScreen()
        avail = screen.availableGeometry() if screen else QRect(0, 0, 1920, 1080)
        x = pet_rect.center().x() - self.width() // 2
        y = pet_rect.top() - self.height() + 10
        x = max(avail.left() + 8, min(avail.right() - self.width() - 8, x))
        y = max(avail.top() + 8, y)
        self.move(x, y)

    def _draw_fallback_box(self, p: QPainter, box: QRectF, theme: str) -> None:
        if theme == "night":
            fill = QColor(35, 27, 36, 232)         # #231B24 @ 91%
            outer = QColor(216, 185, 134, 240)     # #D8B986
            inner = QColor(216, 185, 134, 115)     # #D8B986 @ 45%
        else:
            fill = QColor(251, 246, 238, 238)      # #FBF6EE @ 93%
            outer = QColor(190, 152, 98, 240)      # #BE9862
            inner = QColor(106, 78, 66, 115)       # #6A4E42 @ 45%

        p.setBrush(fill)
        p.setPen(QPen(outer, 1.5))
        p.drawRoundedRect(box, 14.0, 14.0)

        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(inner, 1.0))
        p.drawRoundedRect(box.adjusted(5.5, 5.5, -5.5, -5.5), 10.0, 10.0)

    def _draw_bubble_frame(self, p: QPainter, box: QRectF, theme: str) -> None:
        # 使用高精矢量双描金框确保任意长短句都不拉伸变形，同时保留 PNG 角花/徽记质感
        self._draw_fallback_box(p, box, theme)

        # 右下角与左上/右上装饰角花（如有素材）
        flourish = self._pixmaps.get("corner_flourish_gold.png")
        if flourish:
            sz = 18
            # 左上
            p.save()
            p.setOpacity(0.75 if theme == "night" else 0.65)
            p.drawPixmap(QRectF(box.left() + 5, box.top() + 5, sz, sz), flourish, QRectF(flourish.rect()))
            # 右上（水平翻转）
            p.translate(box.right() - 5, box.top() + 5)
            p.scale(-1, 1)
            p.drawPixmap(QRectF(0, 0, sz, sz), flourish, QRectF(flourish.rect()))
            p.restore()

    def paintEvent(self, event) -> None:
        if not self._text:
            return

        theme = _resolve_theme(self._theme_mode)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        box = QRectF(
            self.MARGIN_SIDE,
            self.TOP_OVERLAP,
            self.width() - self.MARGIN_SIDE * 2,
            self.height() - self.TOP_OVERLAP - self.TAIL_HEIGHT,
        )

        # 1. 底部菱形尾尖
        tail_key = "tail_diamond_night.png" if theme == "night" else "tail_diamond_day.png"
        tail_pm = self._pixmaps.get(tail_key)
        cx = box.center().x()
        if tail_pm:
            tw, th = 22.0, 16.0
            p.drawPixmap(QRectF(cx - tw / 2, box.bottom() - 4.0, tw, th), tail_pm, QRectF(tail_pm.rect()))
        else:
            path = QPainterPath()
            path.moveTo(cx - 7, box.bottom() - 1)
            path.lineTo(cx, box.bottom() + 9)
            path.lineTo(cx + 7, box.bottom() - 1)
            path.closeSubpath()
            p.setBrush(QColor(35, 27, 36, 232) if theme == "night" else QColor(251, 246, 238, 238))
            p.setPen(QPen(QColor(216, 185, 134, 240) if theme == "night" else QColor(190, 152, 98, 240), 1.4))
            p.drawPath(path)

        # 2. 主底框 + 双层描金 + 角花
        self._draw_bubble_frame(p, box, theme)

        # 3. 悬浮角色铭牌（左上角）
        if self._speaker:
            np_fm = QFontMetrics(self._name_font)
            np_w = max(84.0, np_fm.horizontalAdvance(self._speaker) + 34.0)
            np_h = 25.0
            np_rect = QRectF(box.left() + 14.0, box.top() - 13.0, np_w, np_h)

            np_key = "nameplate_night.png" if theme == "night" else "nameplate_day.png"
            np_pm = self._pixmaps.get(np_key)
            if np_pm:
                p.drawPixmap(np_rect, np_pm, QRectF(np_pm.rect()))
            else:
                np_fill = QColor(74, 21, 33, 248) if theme == "night" else QColor(106, 78, 66, 248)
                np_border = QColor(216, 185, 134, 240) if theme == "night" else QColor(190, 152, 98, 240)
                p.setBrush(np_fill)
                p.setPen(QPen(np_border, 1.3))
                p.drawRoundedRect(np_rect, 11.0, 11.0)

            p.setFont(self._name_font)
            p.setPen(QColor(247, 240, 232) if theme == "night" else QColor(251, 246, 238))
            p.drawText(np_rect.adjusted(10, 0, -4, 0), Qt.AlignmentFlag.AlignCenter, self._speaker)

        # 4. 发光灵魂蝶 / 鎏金弯月蝶徽记（呼吸微动效）
        breath = 0.80 + 0.20 * math.sin(self._anim_t * 2.4)
        icon_key = "icon_soul_butterfly.png" if theme == "night" else "icon_crescent_butterfly.png"
        icon_pm = self._pixmaps.get(icon_key)
        if icon_pm:
            isz = 28.0
            p.save()
            p.setOpacity(breath)
            p.drawPixmap(
                QRectF(box.right() - isz - 10.0, box.top() - 14.0, isz, isz),
                icon_pm,
                QRectF(icon_pm.rect()),
            )
            p.restore()

        # 5. 正文（霞鹜文楷，居中微左对齐舒适阅读）
        p.setFont(self._body_font)
        p.setPen(QColor(247, 240, 232, 248) if theme == "night" else QColor(59, 42, 38, 248))
        text_box = box.adjusted(self.PAD_X - 4, self.PAD_Y - 2, -(self.PAD_X - 4), -(self.PAD_Y - 2))
        opt = QTextOption()
        opt.setWrapMode(QTextOption.WrapMode.WordWrap)
        opt.setAlignment(Qt.AlignmentFlag.AlignCenter)
        p.drawText(text_box, self._text, opt)

        # 6. 右下角呼吸翻页小箭头
        arrow_pm = self._pixmaps.get("next_arrow_gold.png")
        if arrow_pm:
            asz = 13.0
            bob = 1.6 * math.sin(self._anim_t * 3.8)
            p.save()
            p.setOpacity(0.55 + 0.40 * abs(math.sin(self._anim_t * 1.9)))
            p.drawPixmap(
                QRectF(box.right() - asz - 10.0, box.bottom() - asz - 6.0 + bob, asz, asz),
                arrow_pm,
                QRectF(arrow_pm.rect()),
            )
            p.restore()
