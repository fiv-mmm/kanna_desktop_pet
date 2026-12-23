"""独立游走的猫妖精「御帝（ミカド / Mikado）」小伴宠（纯放置氛围彩蛋）。

按《星光咖啡馆与死神之蝶》原作猫妖精（ケット・シー / Cait Sith）设定绘制的
9 动作透明素材：暖灰毛 + 奶白胸肚/爪尖 + 金色小王冠 + 黑外红里小斗篷 + 红色领结 + 琥珀金眼。
平时隐藏不占空间；每隔一段随机时间或手动召唤时，沿任务栏边缘慢悠悠走过来，
在栞那脚边端坐 / 品咖啡 / 查账本 / 打盹，偶尔伸懒腰、追灵蝶或探头，再悄悄溜走。
"""
from __future__ import annotations

import datetime
import math
import os
import random
import sys
import time
from pathlib import Path

from PyQt6.QtCore import QRect, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QPainter, QPixmap, QTransform
from PyQt6.QtWidgets import QApplication, QWidget

POSES = (
    "sit_proud",
    "scepter_stand",
    "sip_coffee",
    "sleep_curled",
    "walk_strut",
    "ledger_check",
    "stretch",
    "chase_butterfly",
    "peek_cup",
)
WALK_FRAMES = ("walk_1", "walk_2")

DAY_REST_POSES = (
    "sit_proud", "sit_proud", "sip_coffee", "ledger_check",
    "stretch", "chase_butterfly", "peek_cup",
)


def _resource_base() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    return Path(__file__).resolve().parent


class MikadoCompanion(QWidget):
    def __init__(self, pet_widget: QWidget):
        super().__init__()
        self.pet = pet_widget
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        self.mode = "hidden"  # hidden | walk_in | rest | walk_out
        self.facing_right = True
        self.cur_x = 0.0
        self.cur_y = 0.0
        self.target_x = 0.0
        self.exit_x = 0.0
        self.rest_until = 0.0
        self.pose_until = 0.0
        self.entrance_until = 0.0
        self.pose = "sit_proud"
        self.elapsed = 0.0
        self.next_visit_at = time.monotonic() + random.uniform(1800.0, 3600.0)
        self.last_tick = time.monotonic()
        self._pixmaps: dict[tuple[str, bool], QPixmap] = {}

        # 按栞那身高的 35%–40% 缩放，并随设置面板尺寸变化更新
        self._apply_size()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(40)  # 25 FPS

    def _apply_size(self) -> None:
        pet_size = int(getattr(self.pet, "pet_size", 240) or 240)
        side = max(80, min(116, int(round(pet_size * 0.38))))
        if self.size().width() != side:
            self.resize(side, side)
            self._pixmaps.clear()

    def _get_pixmap(self, pose: str, flip: bool) -> QPixmap:
        key = (pose, flip)
        cached = self._pixmaps.get(key)
        if cached is not None:
            return cached
        side = self.width()
        src_path = _resource_base() / "assets" / "mikado" / f"{pose}.png"
        src = QPixmap(str(src_path))
        if not src.isNull():
            pix = src.scaled(
                side, side,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            if flip:
                pix = pix.transformed(QTransform().scale(-1.0, 1.0), Qt.TransformationMode.SmoothTransformation)
        else:
            pix = QPixmap(side, side)
            pix.fill(Qt.GlobalColor.transparent)
        self._pixmaps[key] = pix
        return pix

    def _pick_rest_pose(self) -> str:
        now = datetime.datetime.now()
        # 深夜蜷缩打盹
        if now.hour >= 22 or now.hour < 6:
            return "sleep_curled" if random.random() < 0.72 else "sit_proud"
        # 专注番茄钟期间认真查账本
        if getattr(self.pet, "pomo_mode", "off") == "focus":
            return "ledger_check" if random.random() < 0.75 else "sit_proud"
        return random.choice(DAY_REST_POSES)

    def summon(self):
        if not self.pet.isVisible():
            return
        self._apply_size()
        pr = self.pet.frameGeometry()
        screen = QApplication.screenAt(pr.center()) or QApplication.primaryScreen()
        avail = screen.availableGeometry() if screen else QRect(0, 0, 1920, 1080)

        self.cur_y = float(avail.bottom() - self.height() + 4)
        # 从距离较远的一侧入场，沿任务栏走向栞那
        enter_from_left = pr.center().x() >= avail.center().x()
        if enter_from_left:
            self.cur_x = float(avail.left() - self.width() - 10)
            self.target_x = float(max(avail.left() + 12, pr.left() - self.width() + 26))
            self.exit_x = float(avail.left() - self.width() - 14)
            self.facing_right = True
        else:
            self.cur_x = float(avail.right() + 10)
            self.target_x = float(min(avail.right() - self.width() - 12, pr.right() - 26))
            self.exit_x = float(avail.right() + 14)
            self.facing_right = False

        now_m = time.monotonic()
        self.entrance_until = now_m + 1.2
        self.pose = "scepter_stand"
        self.move(int(round(self.cur_x)), int(round(self.cur_y)))
        self.mode = "walk_in"
        self.show()

    def dismiss(self):
        self.mode = "hidden"
        self.hide()
        self.next_visit_at = time.monotonic() + random.uniform(2400.0, 4800.0)

    def _tick(self):
        now_m = time.monotonic()
        dt = min(0.1, max(0.001, now_m - self.last_tick))
        self.last_tick = now_m
        self.elapsed += dt

        enabled = bool(self.pet.cfg.get("mikado_cat_enabled", True))
        if not enabled:
            if self.mode != "hidden":
                self.dismiss()
            return

        if self.mode == "hidden":
            if self.pet.isVisible() and now_m >= self.next_visit_at:
                self.summon()
            return

        self._apply_size()
        speed = 54.0  # 从容的绅士步
        if self.mode == "walk_in":
            diff = self.target_x - self.cur_x
            if abs(diff) <= speed * dt:
                self.cur_x = self.target_x
                self.mode = "rest"
                self.pose = self._pick_rest_pose()
                self.rest_until = now_m + random.uniform(25.0, 50.0)
                self.pose_until = now_m + random.uniform(5.0, 9.0)
            else:
                self.facing_right = diff > 0
                self.cur_x += math.copysign(speed * dt, diff)
                self.pose = "scepter_stand" if now_m < self.entrance_until else "walk_strut"
            self.move(int(round(self.cur_x)), int(round(self.cur_y)))
        elif self.mode == "rest":
            if now_m >= self.pose_until:
                self.pose = self._pick_rest_pose()
                self.pose_until = now_m + random.uniform(5.0, 9.0)
            if now_m >= self.rest_until or not self.pet.isVisible():
                self.mode = "walk_out"
                self.facing_right = self.exit_x > self.cur_x
                self.pose = "walk_strut"
        elif self.mode == "walk_out":
            diff = self.exit_x - self.cur_x
            if abs(diff) <= speed * dt:
                self.dismiss()
                return
            self.cur_x += math.copysign(speed * dt, diff)
            self.move(int(round(self.cur_x)), int(round(self.cur_y)))

        self.update()

    def paintEvent(self, event):
        if self.mode == "hidden":
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        w, h = self.width(), self.height()

        # 淡淡的脚底接触阴影
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 42))
        p.drawEllipse(QRectF(w * 0.18, h - 7, w * 0.64, 6))

        # 走路状态按约 5.2 fps 交替两帧，配合轻微上下起伏，避免单张图「脚不动」
        pose = self.pose
        bob = 0.0
        if pose == "walk_strut":
            idx = int(self.elapsed * 5.2) % len(WALK_FRAMES)
            pose = WALK_FRAMES[idx]
            bob = -2.0 if idx == 1 else 0.0
            if not (_resource_base() / "assets" / "mikado" / f"{pose}.png").exists():
                pose = "walk_strut"
                bob = 0.0
        pix = self._get_pixmap(pose, flip=not self.facing_right)
        p.drawPixmap(0, int(round(bob)), pix)
