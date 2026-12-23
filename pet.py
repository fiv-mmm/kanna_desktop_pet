import ctypes
import datetime
import json
import math
import random
import sys
import threading
import time
from pathlib import Path

from PyQt6.QtCore import (
    QAbstractNativeEventFilter,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    Qt,
    QTimer,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QAction,
    QActionGroup,
    QColor,
    QCursor,
    QFontMetrics,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

from ui_theme import (
    DAY_BG,
    DAY_BORDER,
    DAY_INNER,
    DAY_TEXT,
    MENU_STYLE,
    NIGHT_BG,
    NIGHT_BORDER,
    NIGHT_INNER,
    NIGHT_TEXT,
    calendar_icon,
    dialogue_icon,
    dialogue_pixmap,
    init_app_font,
    tray_icon,
    ui_font,
)
from mikado_cat import MikadoCompanion
from platform_win import (
    IS_WINDOWS,
    get_active_window_category,
    get_autostart_enabled,
    get_system_idle_seconds,
    is_fullscreen_app_active,
    set_autostart_enabled,
)
from skin_loader import OutfitPack, scan_outfit_packs
from calendar_dialog import CalendarMemoDialog
from memo_store import check_due_reminders, load_memos, lunar_event_date, save_memos
from settings_dialog import SettingsDialog
from weather import WeatherInfo, fetch_weather, geocode_city

if getattr(sys, "frozen", False):
    RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    RESOURCE_DIR = Path(__file__).resolve().parent
    BASE_DIR = RESOURCE_DIR

ASSETS_DIR = RESOURCE_DIR / "assets"
ICON_ICO_PATH = ASSETS_DIR / "app_icon.ico"
ICON_PNG_PATH = ASSETS_DIR / "app_icon.png"
CONFIG_PATH = BASE_DIR / "config.json"
QUOTES_PATH = BASE_DIR / "quotes.json"
QUOTES_FALLBACK_PATH = RESOURCE_DIR / "quotes.json"
EVENTS_PATH = BASE_DIR / "events.json"
EVENTS_FALLBACK_PATH = RESOURCE_DIR / "events.json"
SKINS_DIR = BASE_DIR / "skins"
MEMOS_PATH = BASE_DIR / "memos.json"

CANVAS_PX = 360.0
BOTTOM_MARGIN_PX = 14.0
SIDE_PAD_RATIO = 0.08
TOP_PAD_RATIO = 0.05

HOTKEY_ID_TOGGLE_VIS = 1001
HOTKEY_ID_TOGGLE_CT = 1002
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
VK_K = 0x4B
VK_P = 0x50
WM_HOTKEY = 0x0312

OUTFITS = [
    ("waitress", "咖啡馆侍应生服"),
    ("reaper", "死神服"),
    ("coat", "私服＋驼色大衣"),
    ("pink_dress", "粉色私服"),
    ("roomwear", "粉白条纹家居服"),
    ("white_shirt", "宽松白衬衫"),
]

IDLE_POSES = {
    "waitress": ["idle_coffee", "idle_doze", "idle_chin", "yawn", "read"],
    "reaper": ["idle_butterfly", "idle_cloak_doze", "idle_cat", "sleepy_rub", "scythe"],
    "coat": ["idle_mug", "idle_doze", "idle_chin", "yawn", "read"],
    "pink_dress": ["idle_calm", "idle_butterfly", "idle_cat", "sleepy_rub"],
    "roomwear": ["idle_hug_knees", "idle_nap", "idle_cat", "yawn", "pillow"],
    "white_shirt": ["idle_tea", "idle_chin", "idle_doze", "sleepy_rub"],
}

SLEEP_POSES = {
    "waitress": ["idle_doze"],
    "reaper": ["idle_cloak_doze"],
    "coat": ["idle_doze"],
    "pink_dress": ["sleepy_rub", "idle_cat"],
    "roomwear": ["idle_nap", "idle_hug_knees"],
    "white_shirt": ["idle_doze"],
}

FOCUS_POSES = {
    "waitress": ["read", "idle_coffee"],
    "reaper": ["idle_butterfly", "scythe"],
    "coat": ["read", "idle_mug"],
    "pink_dress": ["idle_calm", "idle_butterfly"],
    "roomwear": ["pillow", "idle_hug_knees"],
    "white_shirt": ["idle_tea", "idle_chin"],
}

STEAM_POSES = {"idle_coffee", "idle_mug", "idle_tea"}
REACT_BODY_POSES = ["wink", "shy", "wave"]

WEATHER_LABELS = {
    "clear": "晴",
    "cloudy": "多云/阴",
    "rain": "雨",
    "snow": "雪",
    "unknown": "暂未获取",
}

def load_app_icon() -> QIcon:
    if ICON_ICO_PATH.exists():
        icon = QIcon(str(ICON_ICO_PATH))
        if not icon.isNull():
            return icon
    if ICON_PNG_PATH.exists():
        return QIcon(str(ICON_PNG_PATH))
    return QIcon()


def load_config() -> dict:
    defaults = {
        "auto_outfit": True,
        "current_outfit": "waitress",
        "size": 240,
        "opacity": 1.0,
        "breathing_enabled": True,
        "breathing_strength": 1.0,
        "always_on_top": True,
        "click_through": False,
        "auto_hide_fullscreen": True,
        "particles_enabled": True,
        "particle_density": 1.0,
        "time_tint_enabled": True,
        "time_tint_strength": 0.65,
        "weather_enabled": True,
        "weather_city": "Taipei",
        "weather_lat": 25.033,
        "weather_lon": 121.5654,
        "weather_refresh_minutes": 30,
        "weather_coat_on_snow": True,
        "idle_sleep_enabled": True,
        "idle_sleep_minutes": 5,
        "pomodoro_focus_minutes": 25,
        "pomodoro_break_minutes": 5,
        "hover_quotes_enabled": True,
        "hover_quote_delay": 1.6,
        "contact_shadow_enabled": True,
        "parallax_enabled": True,
        "events_enabled": True,
        "user_birthday": "",
        "user_birthday_name": "你",
        "mikado_cat_enabled": True,
        "peek_enabled": True,
        "peek_idle_seconds": 90,
        "foreground_sense_enabled": True,
        "mini_clock_enabled": False,
        "calendar_show_lunar": False,
        "auto_facing": True,
        "manual_facing": "left",
        "edge_snap": True,
        "snap_threshold": 56,
        "hotkey_enabled": True,
        "autostart": False,
        "idle_min_seconds": 18,
        "idle_max_seconds": 36,
        "pos_x": None,
        "pos_y": None,
    }
    if CONFIG_PATH.exists():
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            defaults.update(data)
        except Exception:
            pass
    return defaults


def save_config(cfg: dict) -> None:
    try:
        CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def pick_auto_outfit(
    now: datetime.datetime | None = None,
    weather_kind: str = "unknown",
    snow_coat: bool = True,
    event_name: str = "",
    available: set[str] | None = None,
) -> str:
    now = now or datetime.datetime.now()
    hour = now.hour
    month = now.month
    weekday = now.weekday()

    def ok(key: str) -> bool:
        return (available is None) or (key in available)

    # 1) 节日限定服装优先
    if any(k in event_name for k in ("圣诞", "平安夜")) and ok("xmas"):
        return "xmas"
    if any(k in event_name for k in ("除夕", "春节", "元宵", "中秋", "端午", "七夕")) and ok("qipao"):
        return "qipao"

    # 2) 天气联动服装
    if snow_coat and weather_kind == "snow" and ok("coat"):
        return "coat"
    if weather_kind == "rain" and ok("raincoat"):
        return "raincoat"

    # 3) 深夜时段（周末 23:00 后彩蛋兔耳装）
    if hour >= 22 or hour < 6:
        if weekday in (4, 5) and (hour >= 23 or hour < 2) and ok("bunny"):
            return "bunny"
        return "reaper" if ok("reaper") else "waitress"

    # 4) 傍晚与睡前家居时段
    if 19 <= hour < 22:
        cand = "roomwear" if hour % 2 == 1 else "white_shirt"
        return cand if ok(cand) else "waitress"

    # 5) 盛夏（6-8 月）季节轮换
    if month in (6, 7, 8):
        if hour == 18 and ok("yukata"):
            return "yukata"
        if weekday >= 5 and 10 <= hour < 18 and weather_kind == "clear" and ok("swimwear"):
            return "swimwear"
        if weekday >= 5 and ok("yukata"):
            return "yukata"

    # 6) 秋冬（11-2 月）
    if month in (11, 12, 1, 2) and (weekday >= 5 or hour >= 16) and ok("coat"):
        return "coat"

    # 7) 春秋周末（3-5 / 9-10 月）
    if month in (3, 4, 5, 9, 10) and weekday >= 5 and ok("pink_dress"):
        return "pink_dress"

    return "waitress"


def get_time_tint_color(now: datetime.datetime | None = None, strength: float = 0.65) -> QColor:
    """返回柔和的时段色调，alpha 低且仅叠在角色像素内，避免矩形色块。"""
    now = now or datetime.datetime.now()
    h = now.hour + now.minute / 60.0
    if 5.5 <= h < 9.0:
        # 清晨柔暖米金
        color, base_a = QColor(255, 236, 206), 24
    elif 9.0 <= h < 16.5:
        # 白天清透
        return QColor(0, 0, 0, 0)
    elif 16.5 <= h < 19.5:
        # 黄昏橘粉
        color, base_a = QColor(255, 192, 162), 34
    else:
        # 深夜微冷月光蓝紫
        color, base_a = QColor(140, 162, 224), 40
    color.setAlpha(int(round(max(0.0, min(1.0, strength)) * base_a)))
    return color


class AmbientParticle:
    def __init__(self, kind: str, w: int, h: int, mirrored: bool = False):
        self.kind = kind
        self.reset(w, h, mirrored=mirrored, initial=True)

    def reset(self, w: int, h: int, mirrored: bool = False, initial: bool = False):
        if self.kind == "steam":
            sx = random.uniform(0.36, 0.48)
            if mirrored:
                sx = 1.0 - sx
            self.x = w * sx
            self.y = h * random.uniform(0.56, 0.66) if not initial else h * random.uniform(0.32, 0.64)
            self.vx = random.uniform(-4.0, 5.0) * (-1.0 if mirrored else 1.0)
            self.vy = random.uniform(-22.0, -13.0)
            self.life = 0.0
            self.max_life = random.uniform(1.8, 3.0)
            self.size = random.uniform(4.5, 9.0)
        elif self.kind == "butterfly":
            self.x = random.uniform(w * 0.10, w * 0.90)
            self.y = random.uniform(h * 0.12, h * 0.78)
            self.vx = random.uniform(-10.0, 10.0)
            self.vy = random.uniform(-8.0, 6.0)
            self.phase = random.uniform(0, math.tau)
            self.life = 0.0 if not initial else random.uniform(0, 4.0)
            self.max_life = random.uniform(5.0, 9.0)
            self.size = random.uniform(3.5, 6.2)
        elif self.kind == "rain":
            self.x = random.uniform(0, w * 1.15)
            self.y = random.uniform(-h * 0.4, h) if initial else random.uniform(-18, -4)
            self.vx = random.uniform(-42.0, -28.0)
            self.vy = random.uniform(210.0, 290.0)
            self.life = 0.0
            self.max_life = 2.0
            self.size = random.uniform(9.0, 15.0)
        elif self.kind == "snow":
            self.x = random.uniform(0, w)
            self.y = random.uniform(-12, h) if initial else random.uniform(-12, -2)
            self.vx = random.uniform(-8.0, 8.0)
            self.vy = random.uniform(20.0, 42.0)
            self.phase = random.uniform(0, math.tau)
            self.life = 0.0
            self.max_life = 12.0
            self.size = random.uniform(2.0, 4.2)
        elif self.kind == "sparkle":
            angle = random.uniform(0, math.tau)
            speed = random.uniform(28.0, 72.0)
            self.x = w * 0.5
            self.y = h * 0.56
            self.vx = math.cos(angle) * speed
            self.vy = math.sin(angle) * speed - 22.0
            self.life = 0.0
            self.max_life = random.uniform(0.8, 1.5)
            self.size = random.uniform(2.8, 5.2)
        else:  # warm dust mote
            self.x = random.uniform(w * 0.12, w * 0.88)
            self.y = random.uniform(h * 0.10, h * 0.82)
            self.vx = random.uniform(-4.5, 4.5)
            self.vy = random.uniform(-5.5, -1.5)
            self.life = 0.0 if not initial else random.uniform(0, 4.0)
            self.max_life = random.uniform(4.0, 8.0)
            self.size = random.uniform(1.8, 3.6)

    def update(self, dt: float, w: int, h: int, mirrored: bool = False):
        self.life += dt
        if self.kind == "butterfly":
            self.x += (self.vx + math.sin(self.life * 2.3 + self.phase) * 9.0) * dt
            self.y += (self.vy + math.cos(self.life * 1.9 + self.phase) * 6.0) * dt
        elif self.kind == "steam":
            self.x += (self.vx + math.sin(self.life * 3.0) * 6.0) * dt
            self.y += self.vy * dt
            self.size += dt * 3.5
        elif self.kind == "snow":
            self.x += (self.vx + math.sin(self.life * 1.5 + self.phase) * 10.0) * dt
            self.y += self.vy * dt
        elif self.kind == "rain":
            self.x += self.vx * dt
            self.y += self.vy * dt
        elif self.kind == "sparkle":
            self.x += self.vx * dt
            self.y += self.vy * dt
            self.vy += 45.0 * dt
        else:
            self.x += self.vx * dt
            self.y += self.vy * dt

        if self.kind == "sparkle":
            return  # one-shot burst
        out_of_bounds = (
            self.life >= self.max_life
            or (self.kind in ("rain", "snow") and self.y > h + 10)
            or (self.kind not in ("rain", "snow") and (self.y < 6 or self.x < 4 or self.x > w - 4))
        )
        if out_of_bounds:
            self.reset(w, h, mirrored=mirrored)


class HotkeyFilter(QAbstractNativeEventFilter):
    """Windows 全局热键监听（Ctrl+Shift+K 显隐，Ctrl+Shift+P 穿透）。"""

    def __init__(self, on_toggle_vis, on_toggle_ct):
        super().__init__()
        self.on_toggle_vis = on_toggle_vis
        self.on_toggle_ct = on_toggle_ct

    def nativeEventFilter(self, eventType, message):
        if IS_WINDOWS and eventType in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            msg = ctypes.wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY:
                if msg.wParam == HOTKEY_ID_TOGGLE_VIS:
                    self.on_toggle_vis()
                    return True, 0
                if msg.wParam == HOTKEY_ID_TOGGLE_CT:
                    self.on_toggle_ct()
                    return True, 0
        return False, 0


NIGHT_OUTFITS = {"reaper", "xmas", "qipao", "bunny"}


def bubble_theme_for(outfit: str, now: datetime.datetime | None = None) -> str:
    """按 UI_DESIGN_SPEC 选择星夜深色 / 午后亮色气泡主题。"""
    now = now or datetime.datetime.now()
    if outfit in NIGHT_OUTFITS or now.hour >= 19 or now.hour < 6:
        return "night"
    return "day"


class HoverQuoteBubble(QWidget):
    """星光咖啡馆描金对话气泡：昼夜双主题、灵蝶/弯月角标、铭牌、金角花与菱形指针。"""

    ML, MT, MR, MB = 30, 30, 16, 22
    PAD_X, PAD_Y = 40, 22
    MAX_TEXT_W = 220
    FONT_PX = 14
    LINE_H = 22
    LETTER_SPACING = 0.4
    FRAME_W, FRAME_H = 640.0, 176.0
    FRAME_LEFT, FRAME_RIGHT = 80.0, 560.0
    TOP_H, MID_H, BOT_H = 56.0, 80.0, 40.0
    TAIL_L, TAIL_R = 280.0, 360.0

    def __init__(self):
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
        self._theme = "night"
        self._with_nameplate = False
        self._is_reminder = False
        self._opacity = 0.0
        self._target_opacity = 0.0
        self._breath_phase = 0.0
        self._rise = 0.0
        self._base_pos: QPoint | None = None

    @classmethod
    def _text_font(cls):
        font = ui_font(10.5)
        font.setPixelSize(cls.FONT_PX)
        return font

    def _line_w(self, text: str, fm: QFontMetrics) -> float:
        return fm.horizontalAdvance(text) + self.LETTER_SPACING * max(0, len(text) - 1)

    def _wrap_text(self, text: str, fm: QFontMetrics, max_w: float) -> list[str]:
        lines: list[str] = []
        cur = ""
        for ch in text:
            if ch == "\n":
                lines.append(cur)
                cur = ""
                continue
            cand = cur + ch
            if cur and self._line_w(cand, fm) > max_w:
                lines.append(cur)
                cur = ch
            else:
                cur = cand
        if cur:
            lines.append(cur)
        lines = lines or [""]

        # 两行时在标点处寻找更均衡的断句，避免末行只剩一两个字
        if len(lines) == 2 and len(text) <= 40:
            cur_diff = abs(self._line_w(lines[0], fm) - self._line_w(lines[1], fm))
            best = None
            for i, ch in enumerate(text):
                if ch in "，。？！、；：…" and 0 < i < len(text) - 1:
                    a, b = text[:i + 1], text[i + 1:]
                    wa, wb = self._line_w(a, fm), self._line_w(b, fm)
                    if max(wa, wb) <= max_w:
                        diff = abs(wa - wb)
                        if best is None or diff < best[0]:
                            best = (diff, [a, b])
            if best is not None and best[0] < cur_diff:
                lines = best[1]
        return lines

    def set_quote(
        self,
        text: str,
        theme: str = "night",
        nameplate: bool = False,
        reminder: bool = False,
    ):
        self._text = text
        self._theme = "night" if theme == "night" else "day"
        self._with_nameplate = bool(nameplate)
        self._is_reminder = bool(reminder)
        font = self._text_font()
        fm = QFontMetrics(font)
        lines = self._wrap_text(text, fm, self.MAX_TEXT_W)
        max_line_w = max(self._line_w(line, fm) for line in lines)
        box_w = int(min(self.MAX_TEXT_W, max(150, max_line_w)) + self.PAD_X * 2)
        box_h = int(max(54, len(lines) * self.LINE_H + self.PAD_Y * 2))
        self.resize(box_w + self.ML + self.MR, box_h + self.MT + self.MB)
        self.update()

    def fade_in(self):
        self._target_opacity = 1.0
        self._rise = 6.0
        if not self.isVisible():
            self.setWindowOpacity(0.0)
            self.show()

    def fade_out(self):
        self._target_opacity = 0.0

    def step_fade(self, dt: float):
        if self.isVisible():
            self._breath_phase += dt
            if self._rise > 0:
                self._rise = max(0.0, self._rise - dt * 27.0)
                if self._base_pos is not None:
                    self.move(self._base_pos.x(), self._base_pos.y() - int(round(self._rise)))
            self.update()
        if abs(self._opacity - self._target_opacity) < 0.01:
            self._opacity = self._target_opacity
            if self._opacity <= 0.0 and self.isVisible():
                self.hide()
            return
        speed = 4.2 if self._target_opacity > self._opacity else 5.0
        if self._target_opacity > self._opacity:
            self._opacity = min(self._target_opacity, self._opacity + dt * speed)
        else:
            self._opacity = max(self._target_opacity, self._opacity - dt * speed)
        self.setWindowOpacity(self._opacity)

    def position_above(self, pet_rect: QRect):
        screen = QApplication.screenAt(pet_rect.center()) or QApplication.primaryScreen()
        avail = screen.availableGeometry() if screen else QRect(0, 0, 1920, 1080)
        x = pet_rect.center().x() - self.width() // 2
        y = pet_rect.top() - self.height() + 8
        x = max(avail.left() + 8, min(avail.right() - self.width() - 8, x))
        y = max(avail.top() + 8, y)
        self._base_pos = QPoint(x, y)
        self.move(x, y - int(round(self._rise)))

    def _draw_frame(self, p: QPainter, box: QRectF):
        """按实例图分段伸缩 640x176 底框：四角卷草、右下箭头与底部菱形保持原样不拉伸。"""
        night = self._theme == "night"
        src = dialogue_pixmap("bubble_night_velvet.png" if night else "bubble_day_cream.png")
        bg = NIGHT_BG if night else DAY_BG
        border = NIGHT_BORDER if night else DAY_BORDER
        inner = NIGHT_INNER if night else DAY_INNER
        if src.isNull():
            p.setBrush(bg)
            p.setPen(QPen(border, 1.5))
            p.drawRoundedRect(box, 12.0, 12.0)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(inner, 1.0))
            p.drawRoundedRect(box.adjusted(6, 6, -6, -6), 8.0, 8.0)
            return

        x, y, tw, th = box.left(), box.top(), box.width(), box.height()
        right_w = self.FRAME_W - self.FRAME_RIGHT
        center_w = tw - self.FRAME_LEFT - right_w
        if center_w <= 0:
            p.drawPixmap(box, src)
            return

        t_h = min(self.TOP_H, th * 0.36)
        b_h = min(self.BOT_H, th * 0.38)
        m_h = max(0.0, th - t_h - b_h)
        if m_h <= 0.0:
            t_h, b_h, m_h = th * 0.55, th * 0.45, 0.0
        src_top, src_mid, src_bot = self.TOP_H, self.MID_H, self.BOT_H
        tail_w = self.TAIL_R - self.TAIL_L
        ext_w = tw / 2.0 - tail_w / 2.0 - self.FRAME_LEFT

        def blit(dx, dy, dw, dh, sx, sy, sw, sh):
            if dw > 0 and dh > 0 and sw > 0 and sh > 0:
                p.drawPixmap(QRectF(dx, dy, dw, dh), src, QRectF(sx, sy, sw, sh))

        # 顶带：左右卷草角固定、中段水平拉伸
        blit(x, y, self.FRAME_LEFT, t_h, 0, 0, self.FRAME_LEFT, src_top)
        blit(x + self.FRAME_LEFT, y, center_w, t_h, self.FRAME_LEFT, 0, self.FRAME_RIGHT - self.FRAME_LEFT, src_top)
        blit(x + tw - right_w, y, right_w, t_h, self.FRAME_RIGHT, 0, right_w, src_top)
        # 中带：左右竖边框 + 纯色中段
        blit(x, y + t_h, self.FRAME_LEFT, m_h, 0, src_top, self.FRAME_LEFT, src_mid)
        blit(x + self.FRAME_LEFT, y + t_h, center_w, m_h, self.FRAME_LEFT, src_top, self.FRAME_RIGHT - self.FRAME_LEFT, src_mid)
        blit(x + tw - right_w, y + t_h, right_w, m_h, self.FRAME_RIGHT, src_top, right_w, src_mid)
        # 底带：下角卷草 + 左右延伸 + 中央菱形指针原宽居中
        by = y + t_h + m_h
        sy_bot = src_top + src_mid
        blit(x, by, self.FRAME_LEFT, b_h, 0, sy_bot, self.FRAME_LEFT, src_bot)
        blit(x + self.FRAME_LEFT, by, ext_w, b_h, self.FRAME_LEFT, sy_bot, self.TAIL_L - self.FRAME_LEFT, src_bot)
        blit(x + tw / 2.0 - tail_w / 2.0, by, tail_w, b_h, self.TAIL_L, sy_bot, tail_w, src_bot)
        blit(x + tw / 2.0 + tail_w / 2.0, by, ext_w, b_h, self.TAIL_R, sy_bot, self.FRAME_RIGHT - self.TAIL_R, src_bot)
        blit(x + tw - right_w, by, right_w, b_h, self.FRAME_RIGHT, sy_bot, right_w, src_bot)

    def paintEvent(self, event):
        p = QPainter(self)
        self._paint_content(p)
        p.end()

    def _paint_content(self, p: QPainter):
        if not self._text:
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        night = self._theme == "night"
        text_color = NIGHT_TEXT if night else DAY_TEXT
        box = QRectF(self.ML, self.MT, self.width() - self.ML - self.MR, self.height() - self.MT - self.MB)

        # 一体化描金底框（含四角卷草、右下箭头、底部菱形指针）
        self._draw_frame(p, box)

        # 左上角灵蝶 / 弯月蝶饰（3.6s 微呼吸，与铭牌左端略微交叠）
        badge = dialogue_pixmap("icon_soul_butterfly.png" if night else "icon_crescent_butterfly.png", 46)
        breath = 0.78 + 0.22 * (0.5 + 0.5 * math.sin(self._breath_phase * 2 * math.pi / 3.6))
        p.setOpacity(breath)
        p.drawPixmap(int(box.left() - 26), int(box.top() - 24), badge)
        p.setOpacity(1.0)

        # 铭牌仅在备忘提醒 / 节日 / 生日时叠显
        if self._with_nameplate:
            np_x, np_y = int(box.left() + 14), int(box.top() - 11)
            p.drawPixmap(np_x, np_y, dialogue_pixmap("nameplate_night.png" if night else "nameplate_day.png", (84, 22)))
            np_font = ui_font(8)
            np_font.setPixelSize(11)
            p.setFont(np_font)
            p.setPen(QColor(NIGHT_TEXT))
            p.drawText(QRectF(np_x, np_y, 84, 22), Qt.AlignmentFlag.AlignCenter, "明月栞那")

        # 右下角外侧淡金星芒
        p.setOpacity(0.95 if self._is_reminder else 0.8)
        p.drawPixmap(int(box.right() - 12), int(box.bottom() - 12), dialogue_pixmap("star_sparkle_gold.png", 24))
        p.setOpacity(1.0)

        # 备忘提醒态：叠加底框右下小箭头的呼吸闪烁
        if self._is_reminder:
            blink = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(self._breath_phase * 2 * math.pi / 1.6))
            p.setOpacity(blink)
            p.drawPixmap(int(box.right() - 48), int(box.bottom() - 42), dialogue_pixmap("next_arrow_gold.png", 18))
            p.setOpacity(1.0)

        # 正文：13–14px、1.6× 行高、+0.4px 字距、居中排版
        font = self._text_font()
        p.setFont(font)
        p.setPen(QColor(text_color))
        fm = QFontMetrics(font)
        lines = self._wrap_text(self._text, fm, self.MAX_TEXT_W)
        for i, line in enumerate(lines):
            w = self._line_w(line, fm)
            x = box.left() + (box.width() - w) / 2.0
            y = box.top() + self.PAD_Y + i * self.LINE_H + fm.ascent()
            for ch in line:
                p.drawText(QPointF(x, y), ch)
                x += fm.horizontalAdvance(ch) + self.LETTER_SPACING


class KannaDesktopPet(QWidget):
    weather_updated = pyqtSignal(object)

    def __init__(self, app_icon: QIcon):
        super().__init__()
        init_app_font(QApplication.instance())
        self.app_icon = app_icon
        self.cfg = load_config()
        # Sync autostart flag with real registry state on Windows
        if IS_WINDOWS:
            self.cfg["autostart"] = get_autostart_enabled()

        self.outfit_packs: dict[str, OutfitPack] = {}
        self.outfit_order: list[str] = []
        self.sprites: dict[str, dict[str, QPixmap]] = {}
        self._load_all_sprites()

        self.events_data = self._load_events()
        self.active_event: dict | None = self._find_today_event()

        self.weather = WeatherInfo(city=str(self.cfg.get("weather_city", "")))
        self.outfit = self.cfg.get("current_outfit", "waitress")
        if self.outfit not in self.sprites:
            self.outfit = "waitress"
        if self.cfg.get("auto_outfit", True):
            event_name = str(self.active_event.get("name", "")) if self.active_event else ""
            self.outfit = pick_auto_outfit(
                weather_kind=self.weather.kind,
                snow_coat=bool(self.cfg.get("weather_coat_on_snow", True)),
                event_name=event_name,
                available=set(self.sprites.keys()),
            )

        self.pet_size = int(self.cfg.get("size", 240))
        self.current_state = self._default_idle_for(self.outfit)
        self.prev_pixmap: QPixmap | None = None
        self.fade_alpha = 1.0
        self.prev_mirrored = False
        self.mirrored = False

        self.pressing = False
        self.dragging = False
        self.press_global = QPoint()
        self.drag_offset = QPoint()
        self.last_drag_x = 0
        self.drag_tilt = 0.0
        self.target_tilt = 0.0
        self.bounce_t = 1.0
        self.snap_anim_t = 1.0
        self.snap_start = QPoint()
        self.snap_target = QPoint()
        self.react_until = 0.0
        self.next_idle_at = time.monotonic() + self._rand_idle_delay()
        self.next_auto_check = time.monotonic() + 60.0
        self.next_weather_check = time.monotonic() + 2.0
        self.next_env_poll = time.monotonic() + 1.0
        self.last_tick = time.monotonic()
        self.elapsed = 0.0

        # Idle auto-sleep & fullscreen auto-hide flags
        self.system_sleeping = False
        self.hidden_by_user = False
        self.hidden_by_fullscreen = False

        # Silent Pomodoro state: "off" | "focus" | "break"
        self.pomo_mode = "off"
        self.pomo_start = 0.0
        self.pomo_duration = 0.0
        self.sparkles: list[AmbientParticle] = []

        self.weather_updated.connect(self._on_weather_updated)

        self._apply_window_flags()
        self.resize(self.pet_size, self.pet_size)
        self.setWindowOpacity(float(self.cfg.get("opacity", 1.0)))
        self._place_initial_window()
        self._update_facing_from_position(immediate=True)

        self.particles: list[AmbientParticle] = []
        self._rebuild_particles()

        self.tray: QSystemTrayIcon | None = None
        self.tray_menu: QMenu | None = None
        self._setup_tray()

        self.quotes = self._load_quotes()
        self.last_quote = ""
        self.hover_active = False
        self.hover_started_at = 0.0
        self.quote_shown = False
        self.quote_bubble = HoverQuoteBubble()
        self.last_interaction_at = time.monotonic()
        self.peeking_side: str | None = None  # 'left' | 'right' | None
        self.peek_base_x = 0
        self.fg_category = 'other'
        self.parallax_x = 0.0
        self.parallax_y = 0.0
        self.mikado = MikadoCompanion(self)

        self.settings_dialog: SettingsDialog | None = None
        self.calendar_dialog: CalendarMemoDialog | None = None
        self.reminder_bubble_until = 0.0
        self.memo_timer = QTimer(self)
        self.memo_timer.timeout.connect(self._check_memo_reminders)
        self.memo_timer.start(60_000)
        QTimer.singleShot(6_000, self._check_memo_reminders)
        self._hotkeys_registered = False
        self._hotkey_filter: HotkeyFilter | None = None
        if self.cfg.get("hotkey_enabled", True):
            self._register_hotkeys()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(33)  # ~30 FPS

    # ---------- System hotkeys ----------
    def _register_hotkeys(self):
        if not IS_WINDOWS or self._hotkeys_registered:
            return
        try:
            u32 = ctypes.windll.user32
            u32.RegisterHotKey(None, HOTKEY_ID_TOGGLE_VIS, MOD_CONTROL | MOD_SHIFT, VK_K)
            u32.RegisterHotKey(None, HOTKEY_ID_TOGGLE_CT, MOD_CONTROL | MOD_SHIFT, VK_P)
            self._hotkey_filter = HotkeyFilter(
                on_toggle_vis=self.toggle_visibility,
                on_toggle_ct=lambda: self._toggle_click_through(not self.cfg.get("click_through", False)),
            )
            QApplication.instance().installNativeEventFilter(self._hotkey_filter)
            self._hotkeys_registered = True
        except Exception:
            pass

    def _unregister_hotkeys(self):
        if not IS_WINDOWS or not self._hotkeys_registered:
            return
        try:
            u32 = ctypes.windll.user32
            u32.UnregisterHotKey(None, HOTKEY_ID_TOGGLE_VIS)
            u32.UnregisterHotKey(None, HOTKEY_ID_TOGGLE_CT)
            if self._hotkey_filter is not None:
                QApplication.instance().removeNativeEventFilter(self._hotkey_filter)
            self._hotkeys_registered = False
        except Exception:
            pass

    # ---------- Weather ----------
    def _refresh_weather_async(self, force_geocode: bool = False):
        if not self.cfg.get("weather_enabled", True):
            return
        city = str(self.cfg.get("weather_city", "Taipei")).strip()
        province = str(self.cfg.get("weather_province", "")).strip()
        lat = self.cfg.get("weather_lat")
        lon = self.cfg.get("weather_lon")

        def worker():
            nonlocal lat, lon, city
            if force_geocode or lat is None or lon is None:
                geo = geocode_city(city, province=province)
                if geo is not None:
                    lat, lon, resolved = geo
                    city = resolved
                    self.cfg["weather_lat"] = lat
                    self.cfg["weather_lon"] = lon
                    self.cfg["weather_city"] = city
                    self.cfg["weather_province"] = province
                    save_config(self.cfg)
            if lat is not None and lon is not None:
                info = fetch_weather(lat, lon, city=city)
                self.weather_updated.emit(info)

        threading.Thread(target=worker, daemon=True).start()

    def _on_weather_updated(self, info: WeatherInfo):
        self.weather = info
        if self.cfg.get("auto_outfit", True):
            event_name = str(self.active_event.get("name", "")) if self.active_event else ""
            desired = pick_auto_outfit(
                weather_kind=self.weather.kind,
                snow_coat=bool(self.cfg.get("weather_coat_on_snow", True)),
                event_name=event_name,
                available=set(self.sprites.keys()),
            )
            if desired != self.outfit and not self.dragging:
                self.switch_outfit(desired, manual=False)
        self._update_tray_tooltip()

    def _weather_summary_text(self) -> str:
        if not self.cfg.get("weather_enabled", True):
            return "已关闭"
        label = WEATHER_LABELS.get(self.weather.kind, "暂未获取")
        if self.weather.temp_c is not None:
            return f"{self.weather.city} · {label} {self.weather.temp_c:.0f}°C"
        return f"{self.weather.city or self.cfg.get('weather_city', '')} · {label}"

    # ---------- Tray ----------
    def _setup_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(self.app_icon, self)
        self._update_tray_tooltip()
        self.tray.activated.connect(self._on_tray_activated)
        self.tray_menu = QMenu()
        self.tray_menu.setStyleSheet(MENU_STYLE)
        self.tray_menu.aboutToShow.connect(lambda: self._populate_menu(self.tray_menu, from_tray=True))
        self.tray.setContextMenu(self.tray_menu)
        self.tray.show()

    def _update_tray_tooltip(self):
        if self.tray is None:
            return
        parts = ["明月栞那 · 桌面宠物"]
        if self.pomo_mode != "off":
            rem = max(0, int(self.pomo_duration - (time.monotonic() - self.pomo_start)))
            mm, ss = divmod(rem, 60)
            tag = "专注" if self.pomo_mode == "focus" else "休息"
            parts.append(f"{tag} {mm:02d}:{ss:02d}")
        if self.cfg.get("weather_enabled", True) and self.weather.kind != "unknown":
            wtxt = WEATHER_LABELS.get(self.weather.kind, "")
            t = f"{self.weather.temp_c:.0f}°C" if self.weather.temp_c is not None else ""
            parts.append(f"{wtxt} {t}".strip())
        self.tray.setToolTip(" | ".join(parts))

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason):
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.toggle_visibility()

    def toggle_visibility(self):
        if self.isVisible():
            self.hidden_by_user = True
            self.quote_shown = False
            self.quote_bubble.hide()
            self.hide()
        else:
            self.hidden_by_user = False
            self.hidden_by_fullscreen = False
            self.show()
            self.raise_()
            self.trigger_action("wave", duration=2.0)

    # ---------- Assets & Geometry ----------
    def _load_quotes(self) -> dict:
        for path in (QUOTES_PATH, QUOTES_FALLBACK_PATH):
            if path.exists():
                try:
                    return json.loads(path.read_text(encoding="utf-8"))
                except Exception:
                    pass
        return {}

    def _pick_context_quote(self) -> str:
        pool: list[str] = []
        outfit_lines = list(self.quotes.get("outfits", {}).get(self.outfit, []))
        pack = self.outfit_packs.get(self.outfit)
        if pack and pack.extra_quotes:
            outfit_lines.extend(pack.extra_quotes)
        pool.extend(outfit_lines)
        moments = self.quotes.get("moments", {})
        weather_map = self.quotes.get("weather", {})
        hour = datetime.datetime.now().hour

        if self.cfg.get("events_enabled", True) and self.active_event and self.active_event.get("quotes") and random.random() < 0.55:
            pool = list(self.active_event["quotes"]) + outfit_lines[:2]
        elif self.fg_category == "media_game" and (hour >= 23 or hour < 4) and random.random() < 0.55:
            pool = moments.get("late_night", []) + outfit_lines[:2]
        elif self.current_state == "happy":
            pool = moments.get("headpat", []) + outfit_lines[:3]
        elif self.pomo_mode == "focus" and random.random() < 0.45:
            pool = moments.get("pomodoro_focus", []) + outfit_lines[:2]
        elif self.pomo_mode == "break" and random.random() < 0.55:
            pool = moments.get("pomodoro_break", []) + outfit_lines[:2]
        elif self.cfg.get("weather_enabled", True) and self.weather.kind in weather_map and random.random() < 0.35:
            pool = weather_map[self.weather.kind] + outfit_lines[:2]
        elif (hour >= 23 or hour < 4) and random.random() < 0.4:
            pool = moments.get("late_night", []) + outfit_lines[:3]
        elif 6 <= hour < 10 and random.random() < 0.35:
            pool = moments.get("morning", []) + outfit_lines[:3]

        if not pool:
            return ""
        choices = [q for q in pool if q != self.last_quote] or pool
        picked = random.choice(choices)
        self.last_quote = picked
        return picked

    def enterEvent(self, event):
        self.hover_active = True
        self.hover_started_at = time.monotonic()
        self.last_interaction_at = time.monotonic()
        if self.peeking_side is not None:
            self._end_peek()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.hover_active = False
        if time.monotonic() >= self.reminder_bubble_until:
            self.quote_shown = False
            if hasattr(self, "quote_bubble"):
                self.quote_bubble.fade_out()
        super().leaveEvent(event)

    def _load_all_sprites(self):
        packs = scan_outfit_packs(ASSETS_DIR, SKINS_DIR)
        self.outfit_packs = {p.key: p for p in packs}
        self.outfit_order = [p.key for p in packs]
        self.sprites = {p.key: p.sprites for p in packs}

    def reload_skins(self):
        prev_key = self.outfit
        self._load_all_sprites()
        if prev_key in self.sprites:
            self.outfit = prev_key
        elif self.outfit_order:
            self.outfit = self.outfit_order[0]
        if self.current_state not in self.sprites.get(self.outfit, {}):
            self.current_state = self._default_idle_for(self.outfit)
        self.trigger_action("wave", duration=1.8)

    def _load_events(self) -> dict:
        for path in (EVENTS_PATH, EVENTS_FALLBACK_PATH):
            if path.exists():
                try:
                    return json.loads(path.read_text(encoding="utf-8"))
                except Exception:
                    pass
        return {}

    def _find_today_event(self) -> dict | None:
        now = datetime.datetime.now()
        today_md = now.strftime("%m-%d")
        today_ymd = now.strftime("%Y-%m-%d")

        # 1) User birthday (highest priority)
        bday = str(self.cfg.get("user_birthday", "")).strip()
        if bday and bday == today_md:
            bname = str(self.cfg.get("user_birthday_name", "你")).strip() or "你"
            raw_quotes = self.events_data.get("birthday_quotes", [])
            quotes = [str(q).replace("{name}", bname) for q in raw_quotes if str(q).strip()]
            return {"date": bday, "name": f"{bname}的生日", "particle": "sparkle", "quotes": quotes}

        # 2) Custom events (supports MM-DD or YYYY-MM-DD)
        for item in self.events_data.get("custom_events", []):
            d = str(item.get("date", "")).strip()
            if d in (today_md, today_ymd):
                return item

        # 3) Lunar representative festivals (auto-computed for any year)
        for item in self.events_data.get("lunar_events", []):
            if lunar_event_date(item, now.year) == today_ymd:
                return item

        # 4) Fixed solar holidays & game anniversaries
        for item in self.events_data.get("events", []):
            if str(item.get("date", "")).strip() == today_md:
                return item
        return None

    def _default_idle_for(self, outfit: str) -> str:
        pack = self.outfit_packs.get(outfit)
        candidates = pack.idle_poses if pack else IDLE_POSES.get(outfit, [])
        for c in candidates:
            if c in self.sprites.get(outfit, {}):
                return c
        keys = list(self.sprites.get(outfit, {}).keys())
        return keys[0] if keys else ""

    def _rand_idle_delay(self) -> float:
        lo = float(self.cfg.get("idle_min_seconds", 18))
        hi = float(self.cfg.get("idle_max_seconds", 36))
        return random.uniform(min(lo, hi), max(lo, hi))

    def _bottom_margin(self) -> int:
        return int(round(self.height() * (BOTTOM_MARGIN_PX / CANVAS_PX)))

    def _side_margin(self) -> int:
        return int(round(self.width() * SIDE_PAD_RATIO))

    def _top_margin(self) -> int:
        return int(round(self.height() * TOP_PAD_RATIO))

    def _current_screen_rect(self, point: QPoint | None = None) -> QRect:
        ref = point if point is not None else self.frameGeometry().center()
        screen = QApplication.screenAt(ref) or QApplication.primaryScreen()
        if screen is not None:
            return screen.availableGeometry()
        return QRect(0, 0, 1920, 1080)

    def _clamp_and_snap_point(self, top_left: QPoint, apply_snap: bool = True) -> QPoint:
        w, h = self.width(), self.height()
        center = QPoint(top_left.x() + w // 2, top_left.y() + h // 2)
        avail = self._current_screen_rect(center)

        side_m = self._side_margin()
        top_m = self._top_margin()
        bot_m = self._bottom_margin()

        min_x = avail.left() - side_m
        max_x = avail.right() - w + 1 + side_m
        min_y = avail.top() - top_m
        max_y = avail.bottom() - h + 1 + bot_m

        x = max(min_x, min(max_x, top_left.x()))
        y = max(min_y, min(max_y, top_left.y()))

        if apply_snap and self.cfg.get("edge_snap", True):
            thresh = int(self.cfg.get("snap_threshold", 56))
            if abs(x - min_x) <= thresh:
                x = min_x
            elif abs(x - max_x) <= thresh:
                x = max_x
            if abs(y - max_y) <= int(thresh * 1.25):
                y = max_y

        return QPoint(x, y)

    def _update_facing_from_position(self, immediate: bool = False):
        if not self.cfg.get("auto_facing", True):
            new_mirrored = self.cfg.get("manual_facing", "left") == "right"
        else:
            center = self.frameGeometry().center()
            avail = self._current_screen_rect(center)
            new_mirrored = center.x() < avail.center().x()

        if new_mirrored != self.mirrored:
            if not immediate:
                self.prev_pixmap = self.sprites.get(self.outfit, {}).get(self.current_state)
                self.prev_mirrored = self.mirrored
                self.fade_alpha = 0.0
            self.mirrored = new_mirrored
            for p in getattr(self, "particles", []):
                if p.kind == "steam":
                    p.reset(self.width(), self.height(), mirrored=self.mirrored)

    def _apply_window_flags(self):
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if self.cfg.get("always_on_top", True):
            flags |= Qt.WindowType.WindowStaysOnTopHint
        if self.cfg.get("click_through", False):
            flags |= Qt.WindowType.WindowTransparentForInput
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents,
            bool(self.cfg.get("click_through", False)),
        )
        if not self.app_icon.isNull():
            self.setWindowIcon(self.app_icon)

    def _place_initial_window(self):
        px, py = self.cfg.get("pos_x"), self.cfg.get("pos_y")
        if px is not None and py is not None:
            pt = self._clamp_and_snap_point(QPoint(int(px), int(py)), apply_snap=True)
            self.move(pt)
        else:
            self.reset_to_corner()

    def reset_to_corner(self):
        avail = self._current_screen_rect()
        x = avail.right() - self.width() + 1 + self._side_margin()
        y = avail.bottom() - self.height() + 1 + self._bottom_margin()
        self.move(QPoint(x, y))
        self._update_facing_from_position(immediate=True)
        self._save_position()
        self.hidden_by_user = False
        if not self.isVisible():
            self.show()

    def _save_position(self):
        self.cfg["pos_x"] = self.x()
        self.cfg["pos_y"] = self.y()
        save_config(self.cfg)

    def _rebuild_particles(self):
        w, h = self.pet_size, self.pet_size
        d = max(0.3, float(self.cfg.get("particle_density", 1.0)))
        self.particles = [
            *[AmbientParticle("steam", w, h, mirrored=self.mirrored) for _ in range(max(2, round(5 * d)))],
            *[AmbientParticle("dust", w, h, mirrored=self.mirrored) for _ in range(max(2, round(6 * d)))],
            *[AmbientParticle("butterfly", w, h, mirrored=self.mirrored) for _ in range(max(2, round(4 * d)))],
            *[AmbientParticle("rain", w, h) for _ in range(max(6, round(16 * d)))],
            *[AmbientParticle("snow", w, h) for _ in range(max(4, round(12 * d)))],
        ]

    # ---------- States & Pomodoro ----------
    def _set_state(self, state: str, crossfade: bool = True):
        outfit_map = self.sprites.get(self.outfit, {})
        if state not in outfit_map:
            return
        if state == self.current_state and self.fade_alpha >= 0.99:
            return
        if crossfade:
            self.prev_pixmap = outfit_map.get(self.current_state)
            self.prev_mirrored = self.mirrored
            self.fade_alpha = 0.0
        else:
            self.prev_pixmap = None
            self.fade_alpha = 1.0
        self.current_state = state

    def switch_outfit(self, outfit: str, manual: bool = False):
        if outfit not in self.sprites:
            return
        prev = self.sprites.get(self.outfit, {}).get(self.current_state)
        self.outfit = outfit
        if manual:
            self.cfg["auto_outfit"] = False
            self.cfg["current_outfit"] = outfit
            save_config(self.cfg)
        self.prev_pixmap = prev
        self.prev_mirrored = self.mirrored
        self.fade_alpha = 0.0
        greeting = (
            "wave"
            if "wave" in self.sprites[outfit]
            else ("wink" if "wink" in self.sprites[outfit] else self._default_idle_for(outfit))
        )
        self.current_state = greeting
        self.react_until = time.monotonic() + 2.0
        self.next_idle_at = time.monotonic() + self._rand_idle_delay()
        self.update()

    def trigger_action(self, action_key: str, duration: float = 2.6):
        outfit_map = self.sprites.get(self.outfit, {})
        if action_key not in outfit_map:
            fallbacks = {
                "wave": ["wink", "happy"],
                "yawn": ["sleepy_rub", "idle_doze", "idle_nap", "idle_cloak_doze"],
                "shy": ["wink", "happy"],
            }
            for fb in fallbacks.get(action_key, []):
                if fb in outfit_map:
                    action_key = fb
                    break
        if action_key in outfit_map:
            self._set_state(action_key, crossfade=True)
            self.react_until = time.monotonic() + duration
            self.update()

    def start_pomodoro(self, mode: str):
        self.pomo_mode = mode
        self.pomo_start = time.monotonic()
        if mode == "focus":
            self.pomo_duration = float(self.cfg.get("pomodoro_focus_minutes", 25)) * 60.0
            cands = [p for p in FOCUS_POSES.get(self.outfit, []) if p in self.sprites.get(self.outfit, {})]
            if cands:
                self._set_state(cands[0], crossfade=True)
            self.react_until = 0.0
        elif mode == "break":
            self.pomo_duration = float(self.cfg.get("pomodoro_break_minutes", 5)) * 60.0
            self.trigger_action("happy", duration=2.4)
        else:
            self.pomo_duration = 0.0
            self._next_idle_pose()
        self._update_tray_tooltip()

    def _spawn_sparkle_burst(self):
        w, h = self.width(), self.height()
        self.sparkles = [AmbientParticle("sparkle", w, h) for _ in range(18)]

    def _start_snap_to(self, target: QPoint):
        self.snap_start = self.pos()
        self.snap_target = target
        if self.snap_start == self.snap_target:
            self.snap_anim_t = 1.0
            self._update_facing_from_position()
            self._save_position()
        else:
            self.snap_anim_t = 0.0

    # ---------- Main loop ----------
    def _tick(self):
        now_m = time.monotonic()
        dt = min(0.1, max(0.001, now_m - self.last_tick))
        self.last_tick = now_m
        self.elapsed += dt

        if self.fade_alpha < 1.0:
            self.fade_alpha = min(1.0, self.fade_alpha + dt / 0.32)

        if self.bounce_t < 1.0:
            self.bounce_t = min(1.0, self.bounce_t + dt / 0.45)

        if self.snap_anim_t < 1.0:
            self.snap_anim_t = min(1.0, self.snap_anim_t + dt / 0.22)
            ease = 1.0 - (1.0 - self.snap_anim_t) ** 3
            nx = int(round(self.snap_start.x() + (self.snap_target.x() - self.snap_start.x()) * ease))
            ny = int(round(self.snap_start.y() + (self.snap_target.y() - self.snap_start.y()) * ease))
            self.move(nx, ny)
            if self.snap_anim_t >= 1.0:
                self._update_facing_from_position()
                self._save_position()

        self.drag_tilt += (self.target_tilt - self.drag_tilt) * min(1.0, dt * 10.0)
        if not self.dragging:
            self.target_tilt = 0.0

        # Periodic environment polling (fullscreen auto-hide + idle sleep + pomodoro tooltip)
        if now_m >= self.next_env_poll:
            self.next_env_poll = now_m + 1.0
            self._poll_environment()
            if self.pomo_mode != "off":
                self._update_tray_tooltip()

        # Weather refresh
        if self.cfg.get("weather_enabled", True) and now_m >= self.next_weather_check:
            interval = max(10, int(self.cfg.get("weather_refresh_minutes", 30))) * 60.0
            self.next_weather_check = now_m + interval
            self._refresh_weather_async()

        # Silent Pomodoro phase completion (no modal popup — gentle sparkle + pose)
        if self.pomo_mode != "off" and now_m - self.pomo_start >= self.pomo_duration:
            finished_mode = self.pomo_mode
            self._spawn_sparkle_burst()
            if finished_mode == "focus":
                self.start_pomodoro("break")
            else:
                self.start_pomodoro("off")
                self.trigger_action("wave", duration=2.8)

        if not self.dragging and not self.system_sleeping:
            if self.react_until > 0 and now_m >= self.react_until:
                self.react_until = 0.0
                self._next_idle_pose()
            elif self.react_until == 0 and now_m >= self.next_idle_at:
                self._next_idle_pose()

        if self.cfg.get("auto_outfit", True) and not self.dragging and now_m >= self.next_auto_check:
            self.next_auto_check = now_m + 60.0
            event_name = str(self.active_event.get("name", "")) if self.active_event else ""
            desired = pick_auto_outfit(
                weather_kind=self.weather.kind,
                snow_coat=bool(self.cfg.get("weather_coat_on_snow", True)),
                event_name=event_name,
                available=set(self.sprites.keys()),
            )
            if desired != self.outfit:
                self.switch_outfit(desired, manual=False)

        if self.cfg.get("particles_enabled", True) and self.isVisible():
            for p in self.particles:
                p.update(dt, self.width(), self.height(), mirrored=self.mirrored)

        if self.sparkles:
            for sp in self.sparkles:
                sp.update(dt, self.width(), self.height(), mirrored=self.mirrored)
            self.sparkles = [sp for sp in self.sparkles if sp.life < sp.max_life]

        # Hover minimalist quote bubble (zero proactive popup)
        if self.cfg.get("hover_quotes_enabled", True) and self.isVisible() and not self.dragging:
            delay = float(self.cfg.get("hover_quote_delay", 1.6))
            if self.hover_active and not self.quote_shown and (now_m - self.hover_started_at >= delay):
                line = self._pick_context_quote()
                if line:
                    self.quote_bubble.set_quote(
                        line,
                        theme=bubble_theme_for(self.outfit),
                        nameplate=bool(self.active_event),
                        reminder=False,
                    )
                    self.quote_bubble.position_above(self.frameGeometry())
                    self.quote_bubble.fade_in()
                    self.quote_shown = True
            elif self.quote_shown:
                self.quote_bubble.position_above(self.frameGeometry())
        elif self.quote_shown:
            self.quote_shown = False
            self.quote_bubble.fade_out()
        self.quote_bubble.step_fade(dt)

        # Subtle cursor parallax offset (±4px max)
        if self.cfg.get("parallax_enabled", True) and not self.dragging and self.isVisible():
            cpos = QCursor.pos()
            center = self.frameGeometry().center()
            tx = max(-4.0, min(4.0, (cpos.x() - center.x()) / 180.0))
            ty = max(-2.5, min(2.5, (cpos.y() - center.y()) / 240.0))
        else:
            tx, ty = 0.0, 0.0
        self.parallax_x += (tx - self.parallax_x) * min(1.0, dt * 6.0)
        self.parallax_y += (ty - self.parallax_y) * min(1.0, dt * 6.0)

        if self.isVisible():
            self.update()

    def _start_peek_if_at_edge(self):
        if self.peeking_side is not None or self.dragging or not self.isVisible():
            return
        avail = self._current_screen_rect()
        side_m = self._side_margin()
        min_x = avail.left() - side_m
        max_x = avail.right() - self.width() + 1 + side_m
        offset = int(self.width() * 0.40)
        if abs(self.x() - min_x) <= 6:
            self.peeking_side = "left"
            self.peek_base_x = self.x()
            self._start_snap_to(QPoint(min_x - offset, self.y()))
        elif abs(self.x() - max_x) <= 6:
            self.peeking_side = "right"
            self.peek_base_x = self.x()
            self._start_snap_to(QPoint(max_x + offset, self.y()))

    def _end_peek(self):
        if self.peeking_side is None:
            return
        target_x = self.peek_base_x
        self.peeking_side = None
        self._start_snap_to(QPoint(target_x, self.y()))

    def _poll_environment(self):
        # 1) Fullscreen auto-hide
        if self.cfg.get("auto_hide_fullscreen", True) and not self.hidden_by_user:
            own_hwnd = int(self.winId()) if self.isVisible() else 0
            fs = is_fullscreen_app_active(own_hwnd=own_hwnd)
            if fs and not self.hidden_by_fullscreen:
                self.hidden_by_fullscreen = True
                self.hide()
            elif not fs and self.hidden_by_fullscreen:
                self.hidden_by_fullscreen = False
                self.show()

        # 3) Foreground window lightweight category sensing (title keywords only)
        if self.cfg.get("foreground_sense_enabled", True):
            own_hwnd = int(self.winId()) if self.isVisible() else 0
            self.fg_category = get_active_window_category(own_hwnd=own_hwnd)
        else:
            self.fg_category = "other"

        # 4) Edge peek idle hide
        if self.cfg.get("peek_enabled", True) and not self.dragging and self.pomo_mode == "off":
            peek_wait = float(self.cfg.get("peek_idle_seconds", 90))
            if time.monotonic() - self.last_interaction_at >= peek_wait and not self.hover_active:
                self._start_peek_if_at_edge()

        if self.cfg.get("idle_sleep_enabled", True) and not self.dragging and self.pomo_mode != "focus":
            idle_sec = get_system_idle_seconds()
            threshold = max(60, int(self.cfg.get("idle_sleep_minutes", 5)) * 60)
            if idle_sec >= threshold and not self.system_sleeping:
                self.system_sleeping = True
                cands = [p for p in SLEEP_POSES.get(self.outfit, []) if p in self.sprites.get(self.outfit, {})]
                if cands:
                    self._set_state(cands[0], crossfade=True)
            elif idle_sec < 3.0 and self.system_sleeping:
                self.system_sleeping = False
            self.last_interaction_at = time.monotonic()
            if self.peeking_side is not None:
                self._end_peek()
                wake_pose = "sleepy_rub" if "sleepy_rub" in self.sprites.get(self.outfit, {}) else "yawn"
                self.trigger_action(wake_pose, duration=2.4)

    def _next_idle_pose(self):
        pack = self.outfit_packs.get(self.outfit)
        if self.pomo_mode == "focus" or (self.cfg.get("foreground_sense_enabled", True) and self.fg_category == "work" and random.random() < 0.65):
            base_list = pack.focus_poses if pack else FOCUS_POSES.get(self.outfit, [])
        else:
            base_list = pack.idle_poses if pack else IDLE_POSES.get(self.outfit, [])
        candidates = [s for s in base_list if s in self.sprites.get(self.outfit, {})]
        if candidates:
            choices = [s for s in candidates if s != self.current_state] or candidates
            self._set_state(random.choice(choices), crossfade=True)
        self.next_idle_at = time.monotonic() + self._rand_idle_delay()

    # ---------- Rendering ----------
    def _draw_sprite_with_tint(self, painter: QPainter, pix: QPixmap, target_rect: QRectF, mirrored: bool):
        tint = (
            get_time_tint_color(strength=float(self.cfg.get("time_tint_strength", 0.65)))
            if self.cfg.get("time_tint_enabled", True)
            else QColor(0, 0, 0, 0)
        )
        # Render to a small temp pixmap only when tinting is active so tint stays strictly inside sprite alpha
        if tint.alpha() > 0:
            temp = QPixmap(pix.size())
            temp.fill(Qt.GlobalColor.transparent)
            tp = QPainter(temp)
            tp.drawPixmap(0, 0, pix)
            tp.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceAtop)
            tp.fillRect(temp.rect(), tint)
            tp.end()
            draw_pix = temp
        else:
            draw_pix = pix

        if not mirrored:
            painter.drawPixmap(target_rect, draw_pix, QRectF(draw_pix.rect()))
        else:
            painter.save()
            painter.translate(target_rect.center().x(), 0)
            painter.scale(-1.0, 1.0)
            painter.translate(-target_rect.center().x(), 0)
            painter.drawPixmap(target_rect, draw_pix, QRectF(draw_pix.rect()))
            painter.restore()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        w, h = self.width(), self.height()
        cur_pix = self.sprites.get(self.outfit, {}).get(self.current_state)
        if not cur_pix:
            return

        scale_x = 1.0
        scale_y = 1.0
        if self.bounce_t < 1.0:
            amp = math.sin(self.bounce_t * math.pi * 2.5) * (1.0 - self.bounce_t) * 0.06
            scale_x = 1.0 + amp
            scale_y = 1.0 - amp
        elif not self.dragging and self.cfg.get("breathing_enabled", True):
            b_strength = float(self.cfg.get("breathing_strength", 1.0))
            period = 4.8 if self.system_sleeping else 3.8
            breath = math.sin(self.elapsed * (math.tau / period)) * 0.5 + 0.5
            scale_y = 1.0 + breath * 0.017 * b_strength
            scale_x = 1.0 - breath * 0.006 * b_strength

        anchor_y = h - self._bottom_margin()

        # Soft breathing contact shadow under her feet
        if self.cfg.get("contact_shadow_enabled", True) and not self.dragging:
            sw = w * (0.48 - (scale_y - 1.0) * 0.8)
            sh = max(6.0, h * 0.045)
            shadow_grad = QRadialGradient(w * 0.5, anchor_y + 1.0, sw * 0.55)
            shadow_grad.setColorAt(0.0, QColor(24, 18, 22, 66))
            shadow_grad.setColorAt(1.0, QColor(24, 18, 22, 0))
            painter.setBrush(shadow_grad)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QRectF((w - sw) * 0.5, anchor_y - sh * 0.55, sw, sh))

        painter.save()
        if self.dragging:
            painter.translate(w / 2.0, h * 0.22)
            painter.rotate(self.drag_tilt)
            painter.translate(-w / 2.0, -h * 0.22)
        else:
            painter.translate(w / 2.0 + self.parallax_x, anchor_y + self.parallax_y)
            painter.scale(scale_x, scale_y)
            painter.translate(-w / 2.0, -anchor_y)

        target_rect = QRectF(0, 0, w, h)
        if self.prev_pixmap is not None and self.fade_alpha < 1.0:
            painter.setOpacity(1.0 - self.fade_alpha)
            self._draw_sprite_with_tint(painter, self.prev_pixmap, target_rect, self.prev_mirrored)
        painter.setOpacity(self.fade_alpha)
        self._draw_sprite_with_tint(painter, cur_pix, target_rect, self.mirrored)
        painter.restore()

        # Subtle bottom glowing arc for silent Pomodoro timer
        if self.pomo_mode != "off" and self.pomo_duration > 0:
            progress = max(0.0, min(1.0, (time.monotonic() - self.pomo_start) / self.pomo_duration))
            bar_w = w * 0.56
            bar_x = (w - bar_w) / 2.0
            bar_y = h - max(4, self._bottom_margin() // 2)
            painter.setOpacity(0.85)
            painter.setPen(QPen(QColor(255, 255, 255, 55), 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawLine(int(bar_x), int(bar_y), int(bar_x + bar_w), int(bar_y))
            accent = QColor(145, 215, 255, 220) if self.pomo_mode == "focus" else QColor(255, 214, 165, 220)
            painter.setPen(QPen(accent, 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawLine(int(bar_x), int(bar_y), int(bar_x + bar_w * (1.0 - progress)), int(bar_y))
            painter.setOpacity(1.0)

        if self.cfg.get("particles_enabled", True) and not self.dragging:
            self._paint_particles(painter)

        if self.cfg.get("mini_clock_enabled", False) and not self.dragging:
            now_dt = datetime.datetime.now()
            clock_txt = now_dt.strftime("%H:%M")
            cd = self.events_data.get("countdown", {})
            if cd.get("enabled") and cd.get("date"):
                try:
                    target_d = datetime.date.fromisoformat(str(cd["date"]))
                    days = (target_d - now_dt.date()).days
                    if days >= 0:
                        clock_txt = f"{clock_txt} · {cd.get('label', '倒计时')} {days}天"
                except Exception:
                    pass
            fm = painter.fontMetrics()
            tw = fm.horizontalAdvance(clock_txt) + 14
            pill = QRectF((w - tw) * 0.5, 4.0, tw, 19.0)
            painter.setOpacity(0.76)
            painter.setBrush(QColor(34, 30, 35, 175))
            painter.setPen(QPen(QColor(222, 186, 199, 90), 0.8))
            painter.drawRoundedRect(pill, 9.0, 9.0)
            painter.setPen(QColor(246, 238, 241, 240))
            painter.drawText(pill, Qt.AlignmentFlag.AlignCenter, clock_txt)
            painter.setOpacity(1.0)

        if self.sparkles:
            self._paint_sparkles(painter)

    def _paint_particles(self, painter: QPainter):
        hour = datetime.datetime.now().hour
        is_night = self.outfit == "reaper" or hour >= 20 or hour < 6
        show_steam = self.current_state in STEAM_POSES
        wkind = self.weather.kind if self.cfg.get("weather_enabled", True) else "unknown"

        for p in self.particles:
            ratio = p.life / max(p.max_life, 0.01)
            alpha = math.sin(ratio * math.pi)
            if p.kind == "steam" and show_steam:
                painter.setOpacity(alpha * 0.34)
                grad = QRadialGradient(p.x, p.y, p.size)
                grad.setColorAt(0.0, QColor(255, 250, 245, 210))
                grad.setColorAt(1.0, QColor(255, 250, 245, 0))
                painter.setBrush(grad)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawEllipse(QRectF(p.x - p.size, p.y - p.size, p.size * 2, p.size * 2))
            elif p.kind == "rain" and wkind == "rain":
                painter.setOpacity(0.28)
                painter.setPen(QPen(QColor(185, 215, 248, 200), 1.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.drawLine(int(p.x), int(p.y), int(p.x - p.size * 0.22), int(p.y + p.size))
            elif p.kind == "snow" and wkind == "snow":
                painter.setOpacity(0.68)
                painter.setBrush(QColor(250, 252, 255, 225))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawEllipse(QRectF(p.x - p.size * 0.5, p.y - p.size * 0.5, p.size, p.size))
            elif p.kind == "butterfly" and is_night:
                painter.setOpacity(alpha * 0.72)
                wing = abs(math.sin(self.elapsed * 7.5 + p.phase)) * 0.75 + 0.25
                s = p.size
                glow = QRadialGradient(p.x, p.y, s * 2.2)
                glow.setColorAt(0.0, QColor(125, 225, 255, 160))
                glow.setColorAt(1.0, QColor(125, 225, 255, 0))
                painter.setBrush(glow)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawEllipse(QRectF(p.x - s * 2.2, p.y - s * 2.2, s * 4.4, s * 4.4))
                painter.setBrush(QColor(175, 240, 255, 230))
                path = QPainterPath()
                path.moveTo(p.x, p.y)
                path.cubicTo(p.x - s * wing, p.y - s, p.x - s * 1.3 * wing, p.y + s * 0.4, p.x, p.y + s * 0.3)
                path.cubicTo(p.x + s * 1.3 * wing, p.y + s * 0.4, p.x + s * wing, p.y - s, p.x, p.y)
                painter.drawPath(path)
            elif p.kind == "dust" and not is_night and wkind not in ("rain", "snow"):
                painter.setOpacity(alpha * 0.42)
                painter.setBrush(QColor(255, 246, 220, 220))
                painter.setPen(QPen(QColor(255, 238, 195, 100), 0.5))
                painter.drawEllipse(QRectF(p.x - p.size, p.y - p.size, p.size * 2, p.size * 2))

        painter.setOpacity(1.0)

    def _paint_sparkles(self, painter: QPainter):
        for sp in self.sparkles:
            a = max(0.0, 1.0 - sp.life / max(sp.max_life, 0.01))
            painter.setOpacity(a * 0.9)
            painter.setBrush(QColor(255, 236, 170, 235))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QRectF(sp.x - sp.size * 0.5, sp.y - sp.size * 0.5, sp.size, sp.size))
        painter.setOpacity(1.0)

    # ---------- Input ----------
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.pressing = True
            self.dragging = False
            self.system_sleeping = False
            self.last_interaction_at = time.monotonic()
            if self.peeking_side is not None:
                self._end_peek()
            self.snap_anim_t = 1.0
            self.press_global = event.globalPosition().toPoint()
            self.drag_offset = self.press_global - self.pos()
            self.last_drag_x = self.press_global.x()
            event.accept()
        elif event.button() == Qt.MouseButton.RightButton:
            menu = QMenu(self)
            menu.setStyleSheet(MENU_STYLE)
            self._populate_menu(menu, from_tray=False)
            menu.exec(event.globalPosition().toPoint())
            event.accept()

    def mouseMoveEvent(self, event):
        if not self.pressing:
            return
        cur = event.globalPosition().toPoint()
        if not self.dragging and (cur - self.press_global).manhattanLength() > 6:
            self.dragging = True
            self.react_until = 0.0
            self.quote_shown = False
            self.quote_bubble.fade_out()
            self._set_state("drag", crossfade=False)
        if self.dragging:
            dx = cur.x() - self.last_drag_x
            self.last_drag_x = cur.x()
            self.target_tilt = max(-10.0, min(10.0, -dx * 0.55))
            self.move(cur - self.drag_offset)
            self._update_facing_from_position()
        event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.pressing:
            if self.dragging:
                self.dragging = False
                self.target_tilt = 0.0
                self.bounce_t = 0.0
                snapped = self._clamp_and_snap_point(self.pos(), apply_snap=True)
                self._start_snap_to(snapped)
                self._next_idle_pose()
            else:
                y_ratio = event.position().y() / max(self.height(), 1)
                if y_ratio < 0.52:
                    self.trigger_action("happy", duration=2.6)
                else:
                    avail = [p for p in REACT_BODY_POSES if p in self.sprites.get(self.outfit, {})]
                    if avail:
                        self.trigger_action(random.choice(avail), duration=2.4)
            self.pressing = False
            event.accept()

    # ---------- Context / Tray Menu ----------
    def _populate_menu(self, menu: QMenu, from_tray: bool = False):
        menu.clear()
        menu.setStyleSheet(MENU_STYLE)

        def add_act(parent, text, icon=None, checkable=False, checked=False):
            action = QAction(text, parent)
            if icon is not None:
                action.setIcon(icon)
            if checkable:
                action.setCheckable(True)
                action.setChecked(checked)
            parent.addAction(action)
            return action

        def add_sub(title, icon=None):
            sub = menu.addMenu(f"{title}  ›")
            sub.setStyleSheet(MENU_STYLE)
            if icon is not None:
                sub.setIcon(icon)
            return sub

        vis_label = "隐藏桌宠" if self.isVisible() else "显示桌宠"
        vis_act = add_act(menu, vis_label, tray_icon("hide"))
        vis_act.triggered.connect(self.toggle_visibility)

        if from_tray or self.cfg.get("click_through", False):
            ct_act = add_act(menu, "鼠标穿透（Ctrl+Shift+P）", tray_icon("pin"), True, bool(self.cfg.get("click_through", False)))
            ct_act.triggered.connect(self._toggle_click_through)

        menu.addSeparator()

        auto_act = add_act(menu, "自动换装（按时段/季节/天气）", tray_icon("outfit"), True, bool(self.cfg.get("auto_outfit", True)))
        auto_act.triggered.connect(self._toggle_auto_outfit)

        outfit_menu = add_sub("手动换装", tray_icon("outfit"))
        outfit_group = QActionGroup(outfit_menu)
        outfit_group.setExclusive(True)
        for key in self.outfit_order:
            pack = self.outfit_packs[key]
            label = f"{pack.label}（外部皮肤）" if pack.is_external else pack.label
            act = add_act(outfit_menu, label, checkable=True,
                          checked=self.outfit == key and not self.cfg.get("auto_outfit", True))
            act.triggered.connect(lambda checked, k=key: self.switch_outfit(k, manual=True))
            outfit_group.addAction(act)

        outfit_menu.addSeparator()
        reload_act = add_act(outfit_menu, "刷新皮肤包（扫描 skins/）", calendar_icon("repeat"))
        reload_act.triggered.connect(self.reload_skins)

        if self.cfg.get("mikado_cat_enabled", True):
            cat_act = add_act(menu, "召唤黑猫「御帝」散步", dialogue_icon("icon_crescent_butterfly"))
            cat_act.triggered.connect(self.mikado.summon)

        act_menu = add_sub("触发动作", dialogue_icon("corner_flourish_gold"))
        for label, key in [
            ("摸头开心", "happy"),
            ("调皮眨眼", "wink"),
            ("打哈欠 / 揉眼", "yawn"),
            ("害羞脸红", "shy"),
            ("挥手打招呼", "wave"),
            ("切换随机待机", "__idle__"),
        ]:
            a = QAction(label, act_menu)
            if key == "__idle__":
                a.triggered.connect(lambda: self._next_idle_pose())
            else:
                a.triggered.connect(lambda checked, k=key: self.trigger_action(k, duration=3.2))
            act_menu.addAction(a)

        # Silent Pomodoro submenu
        pomo_menu = add_sub("无打扰番茄钟", dialogue_icon("star_sparkle_gold"))
        focus_min = int(self.cfg.get("pomodoro_focus_minutes", 25))
        break_min = int(self.cfg.get("pomodoro_break_minutes", 5))
        if self.pomo_mode != "off":
            rem = max(0, int(self.pomo_duration - (time.monotonic() - self.pomo_start)))
            mm, ss = divmod(rem, 60)
            info_act = QAction(f"进行中：{'专注' if self.pomo_mode == 'focus' else '休息'} 剩余 {mm:02d}:{ss:02d}", pomo_menu)
            info_act.setEnabled(False)
            pomo_menu.addAction(info_act)
            stop_act = add_act(pomo_menu, "停止计时", tray_icon("quit"))
            stop_act.triggered.connect(lambda: self.start_pomodoro("off"))
            pomo_menu.addSeparator()
        start_f = add_act(pomo_menu, f"开始专注（{focus_min} 分钟）", calendar_icon("reminder"))
        start_f.triggered.connect(lambda: self.start_pomodoro("focus"))
        start_b = add_act(pomo_menu, f"开始休息（{break_min} 分钟）", calendar_icon("daily"))
        start_b.triggered.connect(lambda: self.start_pomodoro("break"))

        facing_menu = add_sub("朝向镜像", tray_icon("scale"))
        facing_group = QActionGroup(facing_menu)
        facing_group.setExclusive(True)
        for mode_label, mode_val in [
            ("自动（朝向屏幕中央）", "auto"),
            ("固定朝左", "left"),
            ("固定朝右（镜像）", "right"),
        ]:
            fa = QAction(mode_label, facing_menu)
            fa.setCheckable(True)
            if mode_val == "auto":
                fa.setChecked(self.cfg.get("auto_facing", True))
            else:
                fa.setChecked(not self.cfg.get("auto_facing", True) and self.cfg.get("manual_facing") == mode_val)
            fa.triggered.connect(lambda checked, m=mode_val: self._set_facing_mode(m))
            facing_group.addAction(fa)
            facing_menu.addAction(fa)

        quote_act = add_act(menu, "悬停极简小签", dialogue_icon("icon_soul_butterfly"), True,
                            bool(self.cfg.get("hover_quotes_enabled", True)))
        quote_act.triggered.connect(lambda checked: self._toggle_hover_quotes(checked))

        snap_act = add_act(menu, "贴边吸附（任务栏/左右边）", tray_icon("pin"), True,
                           bool(self.cfg.get("edge_snap", True)))
        snap_act.triggered.connect(self._toggle_edge_snap)

        menu.addSeparator()

        if self.cfg.get("weather_enabled", True):
            w_act = add_act(menu, f"天气：{self._weather_summary_text()}（点击刷新）", tray_icon("weather"))
            w_act.triggered.connect(lambda: self._refresh_weather_async(force_geocode=False))

        cal_act = add_act(menu, "星光日历与备忘录…", tray_icon("calendar"))
        cal_act.triggered.connect(self.open_calendar)

        settings_act = add_act(menu, "设置面板…", tray_icon("settings"))
        settings_act.triggered.connect(self.open_settings)

        top_act = add_act(menu, "始终置顶", tray_icon("pin"), True, bool(self.cfg.get("always_on_top", True)))
        top_act.triggered.connect(self._toggle_top)

        reset_act = add_act(menu, "回到右下角", tray_icon("scale"))
        reset_act.triggered.connect(self.reset_to_corner)

        menu.addSeparator()
        quit_act = add_act(menu, "退出", tray_icon("quit"))
        quit_act.triggered.connect(self.quit_app)

    def open_calendar(self):
        if self.calendar_dialog is not None and self.calendar_dialog.isVisible():
            self.calendar_dialog.raise_()
            self.calendar_dialog.activateWindow()
            return
        dlg = CalendarMemoDialog(
            memos_path=MEMOS_PATH,
            events_data=self.events_data,
            user_birthday=str(self.cfg.get("user_birthday", "")),
            user_birthday_name=str(self.cfg.get("user_birthday_name", "你")),
            show_lunar=bool(self.cfg.get("calendar_show_lunar", False)),
            parent=None,
        )
        dlg.setWindowIcon(self.app_icon)
        dlg.memos_changed.connect(self._check_memo_reminders)
        dlg.lunar_toggled.connect(self._on_calendar_lunar_toggled)
        self.calendar_dialog = dlg
        dlg.show()

    def _on_calendar_lunar_toggled(self, checked: bool):
        self.cfg["calendar_show_lunar"] = bool(checked)
        save_config(self.cfg)

    def _check_memo_reminders(self):
        if not MEMOS_PATH.exists():
            return
        memos = load_memos(MEMOS_PATH)
        triggered, dirty = check_due_reminders(memos)
        if dirty:
            save_memos(MEMOS_PATH, memos)
        if not triggered:
            return
        item = triggered[0]
        msg = item["message"]
        if len(triggered) > 1:
            msg = f"{msg}（另有 {len(triggered) - 1} 条临期提醒）"
        self.quote_bubble.set_quote(
            msg,
            theme=bubble_theme_for(self.outfit),
            nameplate=True,
            reminder=True,
        )
        self.quote_bubble.position_above(self.geometry())
        self.quote_bubble.fade_in()
        self.quote_shown = True
        self.reminder_bubble_until = time.monotonic() + 9.0
        QTimer.singleShot(9_200, lambda: (
            self.quote_bubble.fade_out()
            if (not self.hover_active and time.monotonic() >= self.reminder_bubble_until)
            else None
        ))
        self._spawn_sparkle_burst()
        if hasattr(self, "tray") and self.tray.isVisible():
            try:
                self.tray.showMessage("星光日历提醒 · 明月栞那", msg, QSystemTrayIcon.MessageIcon.Information, 6000)
            except Exception:
                pass

    def open_settings(self):
        if self.settings_dialog is not None and self.settings_dialog.isVisible():
            self.settings_dialog.raise_()
            self.settings_dialog.activateWindow()
            return
        dlg = SettingsDialog(self.cfg, weather_summary=self._weather_summary_text(), parent=None)
        dlg.setWindowIcon(self.app_icon)
        dlg.applied.connect(self._apply_settings)
        self.settings_dialog = dlg
        dlg.show()

    def _apply_settings(self, new_cfg: dict, refresh_weather_now: bool):
        old_size = self.pet_size
        old_auto = bool(self.cfg.get("autostart", False))
        old_hk = bool(self.cfg.get("hotkey_enabled", True))
        self.cfg.update(new_cfg)
        save_config(self.cfg)

        self.setWindowOpacity(float(self.cfg.get("opacity", 1.0)))
        if int(self.cfg.get("size", 240)) != old_size:
            self._change_size(int(self.cfg["size"]))
        self.active_event = self._find_today_event()
        self._rebuild_particles()

        new_auto = bool(self.cfg.get("autostart", False))
        if IS_WINDOWS and new_auto != old_auto:
            set_autostart_enabled(new_auto)

        new_hk = bool(self.cfg.get("hotkey_enabled", True))
        if new_hk and not old_hk:
            self._register_hotkeys()
        elif not new_hk and old_hk:
            self._unregister_hotkeys()

        if refresh_weather_now:
            self._refresh_weather_async(force_geocode=True)
        self._update_tray_tooltip()
        self.update()

    def _toggle_click_through(self, checked: bool):
        self.cfg["click_through"] = checked
        save_config(self.cfg)
        pos = self.pos()
        was_visible = self.isVisible()
        self._apply_window_flags()
        self.move(pos)
        if was_visible:
            self.show()

    def _set_facing_mode(self, mode: str):
        if mode == "auto":
            self.cfg["auto_facing"] = True
        else:
            self.cfg["auto_facing"] = False
            self.cfg["manual_facing"] = mode
        save_config(self.cfg)
        self._update_facing_from_position(immediate=False)

    def _toggle_hover_quotes(self, checked: bool):
        self.cfg["hover_quotes_enabled"] = checked
        save_config(self.cfg)
        if not checked:
            self.quote_shown = False
            self.quote_bubble.fade_out()

    def _toggle_edge_snap(self, checked: bool):
        self.cfg["edge_snap"] = checked
        save_config(self.cfg)
        if checked:
            self._start_snap_to(self._clamp_and_snap_point(self.pos(), apply_snap=True))

    def _toggle_auto_outfit(self, checked: bool):
        self.cfg["auto_outfit"] = checked
        save_config(self.cfg)
        if checked:
            event_name = str(self.active_event.get("name", "")) if self.active_event else ""
            self.switch_outfit(
                pick_auto_outfit(
                    weather_kind=self.weather.kind,
                    snow_coat=bool(self.cfg.get("weather_coat_on_snow", True)),
                    event_name=event_name,
                    available=set(self.sprites.keys()),
                ),
                manual=False,
            )

    def _toggle_top(self, checked: bool):
        self.cfg["always_on_top"] = checked
        save_config(self.cfg)
        pos = self.pos()
        was_visible = self.isVisible()
        self._apply_window_flags()
        self.move(pos)
        if was_visible:
            self.show()

    def _change_size(self, new_size: int):
        old_bottom = self.y() + self.height()
        old_cx = self.x() + self.width() // 2
        self.pet_size = new_size
        self.cfg["size"] = new_size
        save_config(self.cfg)
        self.resize(new_size, new_size)
        raw = QPoint(old_cx - new_size // 2, old_bottom - new_size)
        self.move(self._clamp_and_snap_point(raw, apply_snap=True))
        self._update_facing_from_position(immediate=True)
        self._rebuild_particles()

    def quit_app(self):
        self._unregister_hotkeys()
        self._save_position()
        if hasattr(self, "mikado"):
            self.mikado.hide()
        if hasattr(self, "quote_bubble"):
            self.quote_bubble.hide()
        if self.tray is not None:
            self.tray.hide()
        QApplication.quit()

    def closeEvent(self, event):
        self._save_position()
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    init_app_font(app)
    app.setQuitOnLastWindowClosed(False)
    icon = load_app_icon()
    if not icon.isNull():
        app.setWindowIcon(icon)
    pet = KannaDesktopPet(icon)
    pet.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
