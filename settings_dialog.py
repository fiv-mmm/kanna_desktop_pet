from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from platform_win import IS_WINDOWS
from ui_theme import FONT_FAMILY, init_app_font, tray_icon
from weather import load_regions


class RegionSelector(QWidget):
    """省 / 市两级联动选择器，数据来自内置 provinces_cities.json。"""

    changed = pyqtSignal()

    def __init__(self, city: str = "", province: str = "", parent=None):
        super().__init__(parent)
        self._regions = load_regions()
        self.province_combo = QComboBox()
        self.city_combo = QComboBox()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        lay.addWidget(self.province_combo, 1)
        lay.addWidget(self.city_combo, 1)

        self.province_combo.addItem("请选择省/地区", "")
        for p in self._regions:
            self.province_combo.addItem(p.get("name", ""), p.get("name", ""))

        self.province_combo.currentIndexChanged.connect(self._on_province_changed)
        self.city_combo.currentIndexChanged.connect(lambda _: self.changed.emit())

        # 还原已保存的选择（兼容旧配置只有城市名的情况）
        target_province = (province or "").strip()
        target_city = (city or "").strip()
        if target_province:
            idx = self.province_combo.findData(target_province)
            if idx >= 0:
                self.province_combo.setCurrentIndex(idx)
                self._on_province_changed()
                cidx = self.city_combo.findData(target_city)
                if cidx >= 0:
                    self.city_combo.setCurrentIndex(cidx)
        elif target_city:
            # 旧配置无省份：尝试按城市名定位其省份
            found = False
            for p in self._regions:
                for c in p.get("children", []):
                    if c.get("name") == target_city or c.get("name", "").rstrip("市") == target_city.rstrip("市"):
                        idx = self.province_combo.findData(p.get("name", ""))
                        if idx >= 0:
                            self.province_combo.setCurrentIndex(idx)
                            self._on_province_changed()
                            cidx = self.city_combo.findData(c.get("name", ""))
                            if cidx >= 0:
                                self.city_combo.setCurrentIndex(cidx)
                        found = True
                        break
                if found:
                    break

    def _on_province_changed(self):
        self.city_combo.blockSignals(True)
        self.city_combo.clear()
        province = self.province_combo.currentData()
        for p in self._regions:
            if p.get("name") == province:
                for c in p.get("children", []):
                    self.city_combo.addItem(c.get("name", ""), c.get("name", ""))
                break
        self.city_combo.blockSignals(False)
        self.changed.emit()

    def selected(self) -> tuple[str, str]:
        """返回 (城市名, 省份名)。"""
        return str(self.city_combo.currentData() or ""), str(self.province_combo.currentData() or "")

    def set_enabled(self, enabled: bool):
        self.province_combo.setEnabled(enabled)
        self.city_combo.setEnabled(enabled)

DIALOG_STYLE = f"""
QDialog {{
    background-color: #231B24;
    color: #F7F0E8;
    font-family: "{FONT_FAMILY}";
    font-size: 13px;
}}
QLabel {{ color: #F7F0E8; }}
QLabel#sectionTitle {{
    color: #D8B986;
    font-weight: bold;
    font-size: 12px;
    padding-top: 8px;
}}
QLabel#statusNote {{ color: #C9B7AE; font-size: 12px; }}
QCheckBox {{ color: #F7F0E8; spacing: 8px; }}
QLineEdit, QSpinBox, QComboBox {{
    background-color: #2E252F;
    color: #F7F0E8;
    border: 1px solid #8A7255;
    border-radius: 6px;
    padding: 4px 8px;
}}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{ border: 1px solid #D8B986; }}
QPushButton {{
    background-color: #362B37;
    color: #F7F0E8;
    border: 1px solid #D8B986;
    border-radius: 6px;
    padding: 6px 14px;
}}
QPushButton:hover {{ background-color: #4A1521; }}
QPushButton#primaryBtn {{
    background-color: #4A1521;
    border-color: #D8B986;
    font-weight: bold;
}}
QPushButton#primaryBtn:hover {{ background-color: #66202F; }}
QPushButton#sizePresetBtn {{ padding: 4px 6px; }}
QPushButton#sizePresetBtn:checked {{
    background-color: #4A1521;
    border-color: #D8B986;
}}
QScrollArea {{ background-color: transparent; border: none; }}
QScrollBar:vertical {{
    background: #2E252F;
    width: 10px;
    border-radius: 5px;
}}
QScrollBar::handle:vertical {{
    background: #D8B986;
    border-radius: 5px;
    min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{ background: #F0D2A2; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
QSlider::groove:horizontal {{
    height: 4px;
    background: #54463F;
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    background: #D8B986;
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 7px;
}}
QComboBox QAbstractItemView {{
    background-color: #231B24;
    color: #F7F0E8;
    border: 1px solid #D8B986;
    selection-background-color: #4A1521;
}}
"""


class SettingsDialog(QDialog):
    applied = pyqtSignal(dict, bool)  # (updated_cfg, refresh_weather_now)

    def __init__(self, cfg: dict, weather_summary: str = "", parent=None):
        super().__init__(parent)
        init_app_font()
        self.cfg = dict(cfg)
        self.setWindowTitle("明月栞那 · 氛围桌宠设置")
        self.setStyleSheet(DIALOG_STYLE)
        self.setMinimumWidth(370)
        self.setMinimumHeight(420)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        screen = QApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            self.setMaximumHeight(max(420, int(avail.height() * 0.9)))
            self.setMaximumWidth(max(370, int(avail.width() * 0.9)))

        root = QVBoxLayout(self)
        root.setSpacing(10)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("settingsContent")
        content.setStyleSheet("#settingsContent { background-color: transparent; }")
        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        body = QVBoxLayout(content)
        body.setSpacing(10)
        body.setContentsMargins(2, 2, 8, 2)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        form.setVerticalSpacing(8)

        # Appearance
        sec_app = QLabel("外观与光影")
        sec_app.setObjectName("sectionTitle")
        body.addWidget(sec_app)

        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(35, 100)
        self.opacity_slider.setValue(int(round(self.cfg.get("opacity", 1.0) * 100)))
        self.opacity_lbl = QLabel(f"{self.opacity_slider.value()}%")
        self.opacity_slider.valueChanged.connect(lambda v: self.opacity_lbl.setText(f"{v}%"))
        op_row = QHBoxLayout()
        op_row.addWidget(self.opacity_slider)
        op_row.addWidget(self.opacity_lbl)
        form.addRow("整体透明度", op_row)

        size_row = QHBoxLayout()
        size_row.setSpacing(5)
        self.size_preset_btns: dict[int, QPushButton] = {}
        for label, px in (("小", 180), ("中", 240), ("大", 300)):
            btn = QPushButton(f"{label} {px}")
            btn.setObjectName("sizePresetBtn")
            btn.setCheckable(True)
            btn.setToolTip(f"显示尺寸 {px} px")
            btn.clicked.connect(lambda _checked, v=px: self._set_size_preset(v))
            self.size_preset_btns[px] = btn
            size_row.addWidget(btn)
        self.size_spin = QSpinBox()
        self.size_spin.setRange(150, 360)
        self.size_spin.setSingleStep(1)
        self.size_spin.setSuffix(" px")
        self.size_spin.setToolTip("自定义显示尺寸（150–360 px）")
        self.size_spin.setValue(int(self.cfg.get("size", 240)))
        self.size_spin.valueChanged.connect(self._sync_size_presets)
        size_row.addWidget(self.size_spin, 1)
        self._sync_size_presets(self.size_spin.value())
        form.addRow("显示尺寸", size_row)

        self.breath_chk = QCheckBox("启用轻柔呼吸起伏")
        self.breath_chk.setChecked(bool(self.cfg.get("breathing_enabled", True)))
        form.addRow("", self.breath_chk)

        self.breath_slider = QSlider(Qt.Orientation.Horizontal)
        self.breath_slider.setRange(20, 180)
        self.breath_slider.setValue(int(round(self.cfg.get("breathing_strength", 1.0) * 100)))
        form.addRow("呼吸幅度", self.breath_slider)

        self.particles_chk = QCheckBox("启用氛围粒子（蒸汽/浮尘/灵蝶/雨雪）")
        self.particles_chk.setChecked(bool(self.cfg.get("particles_enabled", True)))
        form.addRow("", self.particles_chk)

        self.density_combo = QComboBox()
        self.density_combo.addItem("轻盈 (0.6×)", 0.6)
        self.density_combo.addItem("均衡 (1.0×)", 1.0)
        self.density_combo.addItem("丰盈 (1.5×)", 1.5)
        cur_d = float(self.cfg.get("particle_density", 1.0))
        best_i = min(range(self.density_combo.count()), key=lambda i: abs(self.density_combo.itemData(i) - cur_d))
        self.density_combo.setCurrentIndex(best_i)
        form.addRow("粒子密度", self.density_combo)

        self.tint_chk = QCheckBox("昼夜光影色调随时间流转")
        self.tint_chk.setChecked(bool(self.cfg.get("time_tint_enabled", True)))
        form.addRow("", self.tint_chk)

        self.shadow_chk = QCheckBox("脚底柔和接触阴影与光标微视差")
        self.shadow_chk.setChecked(bool(self.cfg.get("contact_shadow_enabled", True)))
        form.addRow("", self.shadow_chk)

        self.clock_chk = QCheckBox("极简透明小时钟 / 倒数日")
        self.clock_chk.setChecked(bool(self.cfg.get("mini_clock_enabled", False)))
        form.addRow("", self.clock_chk)

        self.tint_slider = QSlider(Qt.Orientation.Horizontal)
        self.tint_slider.setRange(0, 100)
        self.tint_slider.setValue(int(round(self.cfg.get("time_tint_strength", 0.65) * 100)))
        form.addRow("光影强度", self.tint_slider)

        body.addLayout(form)

        # Weather & Idle & Pomodoro
        sec_env = QLabel("天气、闲置与番茄钟")
        sec_env.setObjectName("sectionTitle")
        body.addWidget(sec_env)

        env_form = QFormLayout()
        env_form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        env_form.setVerticalSpacing(8)

        self.weather_chk = QCheckBox("启用实时天气联动（免 Key）")
        self.weather_chk.setChecked(bool(self.cfg.get("weather_enabled", True)))
        env_form.addRow("", self.weather_chk)

        self.region_selector = RegionSelector(
            city=str(self.cfg.get("weather_city", "")),
            province=str(self.cfg.get("weather_province", "")),
        )
        self.region_selector.set_enabled(self.weather_chk.isChecked())
        self.weather_chk.toggled.connect(self.region_selector.set_enabled)
        env_form.addRow("天气城市", self.region_selector)

        self.weather_coat_chk = QCheckBox("下雪天自动切换驼色大衣")
        self.weather_coat_chk.setChecked(bool(self.cfg.get("weather_coat_on_snow", True)))
        env_form.addRow("", self.weather_coat_chk)

        if weather_summary:
            w_lbl = QLabel(weather_summary)
            w_lbl.setObjectName("statusNote")
            env_form.addRow("当前天气", w_lbl)

        self.hover_quotes_chk = QCheckBox("悬停极简小签（鼠标停 1.6 秒淡淡浮现）")
        self.hover_quotes_chk.setChecked(bool(self.cfg.get("hover_quotes_enabled", True)))
        env_form.addRow("", self.hover_quotes_chk)

        bday_row = QHBoxLayout()
        self.bday_edit = QLineEdit(str(self.cfg.get("user_birthday", "")))
        self.bday_edit.setPlaceholderText("MM-DD，例如 08-15")
        self.bday_name_edit = QLineEdit(str(self.cfg.get("user_birthday_name", "你")))
        self.bday_name_edit.setPlaceholderText("称呼（默认：你）")
        self.bday_name_edit.setMaximumWidth(110)
        bday_row.addWidget(self.bday_edit)
        bday_row.addWidget(self.bday_name_edit)
        env_form.addRow("我的生日", bday_row)

        self.idle_sleep_chk = QCheckBox("系统闲置自动入睡（回来自动醒来）")
        self.idle_sleep_chk.setChecked(bool(self.cfg.get("idle_sleep_enabled", True)))
        env_form.addRow("", self.idle_sleep_chk)

        self.idle_min_spin = QSpinBox()
        self.idle_min_spin.setRange(1, 60)
        self.idle_min_spin.setSuffix(" 分钟")
        self.idle_min_spin.setValue(int(self.cfg.get("idle_sleep_minutes", 5)))
        env_form.addRow("闲置阈值", self.idle_min_spin)

        pomo_row = QHBoxLayout()
        self.focus_spin = QSpinBox()
        self.focus_spin.setRange(5, 120)
        self.focus_spin.setSuffix(" 分专注")
        self.focus_spin.setValue(int(self.cfg.get("pomodoro_focus_minutes", 25)))
        self.break_spin = QSpinBox()
        self.break_spin.setRange(1, 30)
        self.break_spin.setSuffix(" 分休息")
        self.break_spin.setValue(int(self.cfg.get("pomodoro_break_minutes", 5)))
        pomo_row.addWidget(self.focus_spin)
        pomo_row.addWidget(self.break_spin)
        env_form.addRow("番茄钟", pomo_row)

        body.addLayout(env_form)

        # System behavior
        sec_sys = QLabel("系统与行为")
        sec_sys.setObjectName("sectionTitle")
        body.addWidget(sec_sys)

        self.events_chk = QCheckBox("节日与纪念日限定台词与粒子（events.json）")
        self.events_chk.setChecked(bool(self.cfg.get("events_enabled", True)))
        body.addWidget(self.events_chk)

        self.mikado_chk = QCheckBox("猫妖精「御帝」偶尔沿任务栏散步小憩")
        self.mikado_chk.setChecked(bool(self.cfg.get("mikado_cat_enabled", True)))
        body.addWidget(self.mikado_chk)

        self.peek_chk = QCheckBox("贴边闲置时半藏探头（鼠标靠近自动出来）")
        self.peek_chk.setChecked(bool(self.cfg.get("peek_enabled", True)))
        body.addWidget(self.peek_chk)

        self.fg_chk = QCheckBox("前台应用轻量感应（不截屏，只读窗口标题）")
        self.fg_chk.setChecked(bool(self.cfg.get("foreground_sense_enabled", True)))
        body.addWidget(self.fg_chk)

        self.fullscreen_chk = QCheckBox("全屏应用自动隐藏（游戏 / 视频 / PPT）")
        self.fullscreen_chk.setChecked(bool(self.cfg.get("auto_hide_fullscreen", True)))
        body.addWidget(self.fullscreen_chk)

        self.hotkey_chk = QCheckBox("全局快捷键（Ctrl+Shift+K 显隐，Ctrl+Shift+P 穿透）")
        self.hotkey_chk.setChecked(bool(self.cfg.get("hotkey_enabled", True)))
        body.addWidget(self.hotkey_chk)

        self.autostart_chk = QCheckBox("开机自动启动（Windows 登录后）")
        self.autostart_chk.setChecked(bool(self.cfg.get("autostart", False)))
        self.autostart_chk.setEnabled(IS_WINDOWS)
        body.addWidget(self.autostart_chk)

        btn_row = QHBoxLayout()
        btn_row.setContentsMargins(2, 6, 2, 2)
        btn_row.addStretch()
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("应用并保存")
        save_btn.setIcon(tray_icon("settings", 18))
        save_btn.setObjectName("primaryBtn")
        save_btn.clicked.connect(self._on_apply)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        root.addLayout(btn_row)

    def _set_size_preset(self, px: int):
        self.size_spin.blockSignals(True)
        self.size_spin.setValue(px)
        self.size_spin.blockSignals(False)
        self._sync_size_presets(px)

    def _sync_size_presets(self, value: int):
        for px, btn in self.size_preset_btns.items():
            btn.setChecked(px == value)

    def _on_apply(self):
        old_city = str(self.cfg.get("weather_city", "")).strip()
        new_city, new_province = self.region_selector.selected()
        if not new_city:
            new_city = old_city
        refresh_weather = (
            self.weather_chk.isChecked()
            and (new_city != old_city or not self.cfg.get("weather_enabled", True))
        )
        self.cfg.update(
            {
                "opacity": round(self.opacity_slider.value() / 100.0, 2),
                "size": int(self.size_spin.value()),
                "breathing_enabled": self.breath_chk.isChecked(),
                "breathing_strength": round(self.breath_slider.value() / 100.0, 2),
                "particles_enabled": self.particles_chk.isChecked(),
                "particle_density": float(self.density_combo.currentData()),
                "time_tint_enabled": self.tint_chk.isChecked(),
                "time_tint_strength": round(self.tint_slider.value() / 100.0, 2),
                "weather_enabled": self.weather_chk.isChecked(),
                "weather_city": new_city,
                "weather_province": new_province,
                # 城市变化时清除旧坐标，强制重新 geocode
                "weather_lat": None if new_city != old_city else self.cfg.get("weather_lat"),
                "weather_lon": None if new_city != old_city else self.cfg.get("weather_lon"),
                "weather_coat_on_snow": self.weather_coat_chk.isChecked(),
                "hover_quotes_enabled": self.hover_quotes_chk.isChecked(),
                "user_birthday": self.bday_edit.text().strip(),
                "user_birthday_name": self.bday_name_edit.text().strip() or "你",
                "idle_sleep_enabled": self.idle_sleep_chk.isChecked(),
                "idle_sleep_minutes": int(self.idle_min_spin.value()),
                "pomodoro_focus_minutes": int(self.focus_spin.value()),
                "pomodoro_break_minutes": int(self.break_spin.value()),
                "contact_shadow_enabled": self.shadow_chk.isChecked(),
                "parallax_enabled": self.shadow_chk.isChecked(),
                "mini_clock_enabled": self.clock_chk.isChecked(),
                "events_enabled": self.events_chk.isChecked(),
                "mikado_cat_enabled": self.mikado_chk.isChecked(),
                "peek_enabled": self.peek_chk.isChecked(),
                "foreground_sense_enabled": self.fg_chk.isChecked(),
                "auto_hide_fullscreen": self.fullscreen_chk.isChecked(),
                "hotkey_enabled": self.hotkey_chk.isChecked(),
                "autostart": self.autostart_chk.isChecked(),
            }
        )
        self.applied.emit(self.cfg, refresh_weather)
        self.accept()
