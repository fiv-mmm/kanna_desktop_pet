"""
独立游走的黑猫「御帝」小伴宠（纯放置氛围彩蛋）。
平时隐藏不占空间；每隔一段随机时间或手动召唤时，沿着任务栏边缘慢悠悠走过来，
在栞那脚边趴下小憩一会儿、偶尔轻甩尾巴，再悄悄溜走。
"""
import math
import random
import time

from PyQt6.QtCore import QPoint, QRect, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QApplication, QWidget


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

        self.resize(68, 52)
        self.mode = "hidden"  # hidden | walk_in | rest | walk_out
        self.facing_right = True
        self.cur_x = 0.0
        self.cur_y = 0.0
        self.target_x = 0.0
        self.exit_x = 0.0
        self.rest_until = 0.0
        self.elapsed = 0.0
        self.next_visit_at = time.monotonic() + random.uniform(1800.0, 3600.0)
        self.last_tick = time.monotonic()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(40)  # 25 FPS

    def summon(self):
        if not self.pet.isVisible():
            return
        pr = self.pet.frameGeometry()
        screen = QApplication.screenAt(pr.center()) or QApplication.primaryScreen()
        avail = screen.availableGeometry() if screen else QRect(0, 0, 1920, 1080)

        self.cur_y = float(avail.bottom() - self.height() + 4)
        # Enter from the farther edge so it walks visibly across the taskbar toward Kanna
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

        speed = 54.0  # calm strolling pace
        if self.mode == "walk_in":
            diff = self.target_x - self.cur_x
            if abs(diff) <= speed * dt:
                self.cur_x = self.target_x
                self.mode = "rest"
                self.rest_until = now_m + random.uniform(25.0, 50.0)
            else:
                self.facing_right = diff > 0
                self.cur_x += math.copysign(speed * dt, diff)
            self.move(int(round(self.cur_x)), int(round(self.cur_y)))
        elif self.mode == "rest":
            if now_m >= self.rest_until or not self.pet.isVisible():
                self.mode = "walk_out"
                self.facing_right = self.exit_x > self.cur_x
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
        w, h = self.width(), self.height()

        p.save()
        if not self.facing_right:
            p.translate(w / 2.0, 0)
            p.scale(-1.0, 1.0)
            p.translate(-w / 2.0, 0)

        fur = QColor(42, 38, 44, 248)
        outline = QColor(24, 20, 26, 230)
        ear_in = QColor(156, 114, 128, 180)
        eye_c = QColor(245, 224, 148, 235)

        # Tiny contact shadow
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 48))
        p.drawEllipse(QRectF(12, h - 8, 44, 7))

        if self.mode == "rest":
            breath = math.sin(self.elapsed * 2.2) * 1.1
            swish = math.sin(self.elapsed * 1.8) * 5.0
            # Tail curled around back
            p.setPen(QPen(fur, 5.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            tail = QPainterPath()
            tail.moveTo(16, h - 13)
            tail.cubicTo(6, h - 14 + swish, 6, h - 27 + swish * 0.6, 15, h - 26 + swish * 0.3)
            p.drawPath(tail)

            # Curled sleeping body
            p.setPen(QPen(outline, 1.2))
            p.setBrush(fur)
            p.drawEllipse(QRectF(14, h - 26 - breath * 0.4, 34, 20 + breath * 0.4))
            # Head resting forward
            p.drawEllipse(QRectF(36, h - 29, 20, 17))
            # Ears
            p.drawPolygon([QPoint(39, h - 26), QPoint(42, h - 35), QPoint(47, h - 27)])
            p.drawPolygon([QPoint(48, h - 27), QPoint(53, h - 35), QPoint(55, h - 24)])
            # Peaceful closed eyes
            p.setPen(QPen(QColor(215, 202, 208, 220), 1.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(45, h - 20, 49, h - 20)
            p.drawLine(51, h - 20, 54, h - 20)
        else:
            step = math.sin(self.elapsed * 9.0)
            bob = abs(step) * 1.8
            tail_wave = math.sin(self.elapsed * 5.0) * 5.0
            # Walking tail
            p.setPen(QPen(fur, 4.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            tail = QPainterPath()
            tail.moveTo(19, h - 20 - bob)
            tail.cubicTo(9, h - 24, 8, h - 36 + tail_wave, 15, h - 39 + tail_wave)
            p.drawPath(tail)

            # Legs
            p.setPen(QPen(fur, 4.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(int(24 + step * 3), int(h - 15 - bob), int(24 - step * 3), int(h - 6))
            p.drawLine(int(36 - step * 3), int(h - 15 - bob), int(36 + step * 3), int(h - 6))

            # Body
            p.setPen(QPen(outline, 1.2))
            p.setBrush(fur)
            p.drawEllipse(QRectF(17, h - 27 - bob, 27, 15))
            # Head
            p.drawEllipse(QRectF(36, h - 34 - bob, 19, 17))
            # Ears
            p.drawPolygon([QPoint(39, int(h - 31 - bob)), QPoint(42, int(h - 40 - bob)), QPoint(47, int(h - 32 - bob))])
            p.drawPolygon([QPoint(48, int(h - 32 - bob)), QPoint(52, int(h - 40 - bob)), QPoint(54, int(h - 30 - bob))])
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(ear_in)
            p.drawEllipse(QRectF(42, h - 36 - bob, 2.5, 3.0))
            p.drawEllipse(QRectF(50, h - 36 - bob, 2.5, 3.0))
            # Bright eyes
            p.setBrush(eye_c)
            p.drawEllipse(QRectF(45, h - 26 - bob, 3.0, 3.2))
            p.drawEllipse(QRectF(51, h - 26 - bob, 2.5, 3.0))

        p.restore()
