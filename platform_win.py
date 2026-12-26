"""
Windows 平台轻量原生辅助模块（闲置检测、全屏避让、开机自启、前台窗口类别轻量感应）。
不截屏、不联网，在非 Windows 环境下自动安全降级为空操作。
"""
import sys
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"
APP_REG_NAME = "KannaDesktopPet"

WORK_KEYWORDS = (
    "visual studio", "vscode", "code -", "pycharm", "intellij", "webstorm",
    "word", "excel", "powerpoint", "notion", "obsidian", "typora", "pdf",
    "acrobat", "wps", "terminal", "powershell", "cmd", "git bash", "figma",
)
MEDIA_GAME_KEYWORDS = (
    "bilibili", "youtube", "netflix", "steam", "epic games", "potplayer",
    "vlc", "mpv", "twitch", "douyu", "huya", "genshin", "star rail", "minecraft",
)

if IS_WINDOWS:
    import ctypes
    from ctypes import wintypes
    import winreg

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

    class RECT(ctypes.Structure):
        _fields_ = [
            ("left", ctypes.c_long),
            ("top", ctypes.c_long),
            ("right", ctypes.c_long),
            ("bottom", ctypes.c_long),
        ]

    class MONITORINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("rcMonitor", RECT),
            ("rcWork", RECT),
            ("dwFlags", wintypes.DWORD),
        ]


def get_system_idle_seconds() -> float:
    if not IS_WINDOWS:
        return 0.0
    try:
        lii = LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
        if user32.GetLastInputInfo(ctypes.byref(lii)):
            millis = (kernel32.GetTickCount() - lii.dwTime) & 0xFFFFFFFF
            return millis / 1000.0
    except Exception:
        pass
    return 0.0


def get_active_window_category(own_hwnd: int = 0) -> str:
    """仅读取前台窗口标题关键词判断场景：'work' | 'media_game' | 'other'（不截屏、零隐私风险）。"""
    if not IS_WINDOWS:
        return "other"
    try:
        hwnd = user32.GetForegroundWindow()
        if not hwnd or hwnd == own_hwnd:
            return "other"
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return "other"
        buf = ctypes.create_unicode_buffer(min(length + 1, 256))
        user32.GetWindowTextW(hwnd, buf, len(buf))
        title = buf.value.lower()
        if any(k in title for k in WORK_KEYWORDS):
            return "work"
        if any(k in title for k in MEDIA_GAME_KEYWORDS):
            return "media_game"
    except Exception:
        pass
    return "other"


def is_fullscreen_app_active(own_hwnd: int = 0) -> bool:
    if not IS_WINDOWS:
        return False
    try:
        hwnd = user32.GetForegroundWindow()
        if not hwnd or hwnd == own_hwnd:
            return False

        class_buf = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, class_buf, 64)
        if class_buf.value in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
            return False

        if user32.IsIconic(hwnd) or not user32.IsWindowVisible(hwnd):
            return False

        rect = RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return False

        monitor = user32.MonitorFromWindow(hwnd, 2)
        if not monitor:
            return False
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if not user32.GetMonitorInfoW(monitor, ctypes.byref(mi)):
            return False

        mr = mi.rcMonitor
        tol = 2
        return (
            rect.left <= mr.left + tol
            and rect.top <= mr.top + tol
            and rect.right >= mr.right - tol
            and rect.bottom >= mr.bottom - tol
        )
    except Exception:
        return False


def _autostart_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{Path(sys.executable).resolve()}"'
    script = Path(__file__).resolve().parent / "pet.py"
    exe = Path(sys.executable).resolve()
    pythonw = exe.with_name("pythonw.exe")
    launcher = pythonw if pythonw.exists() else exe
    return f'"{launcher}" "{script}"'


def get_autostart_enabled() -> bool:
    if not IS_WINDOWS:
        return False
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0,
            winreg.KEY_READ,
        ) as key:
            winreg.QueryValueEx(key, APP_REG_NAME)
            return True
    except FileNotFoundError:
        return False
    except Exception:
        return False


def get_autostart_command() -> str | None:
    """读取注册表中登记的开机自启命令；未启用时返回 None。"""
    if not IS_WINDOWS:
        return None
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0,
            winreg.KEY_READ,
        ) as key:
            value, _ = winreg.QueryValueEx(key, APP_REG_NAME)
            return str(value)
    except Exception:
        return None


def refresh_autostart_command() -> bool:
    """已启用开机自启时，把注册表命令刷新为当前程序路径（移动 exe/目录后仍然有效）。"""
    if not IS_WINDOWS:
        return False
    current = get_autostart_command()
    if current is None:
        return False
    if current == _autostart_command():
        return True
    return set_autostart_enabled(True)


def set_autostart_enabled(enabled: bool) -> bool:
    if not IS_WINDOWS:
        return False
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            if enabled:
                winreg.SetValueEx(key, APP_REG_NAME, 0, winreg.REG_SZ, _autostart_command())
            else:
                try:
                    winreg.DeleteValue(key, APP_REG_NAME)
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False
