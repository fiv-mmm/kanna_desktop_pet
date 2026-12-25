"""星光咖啡馆主题 · 陪伴手帐窗口（标准版）。

只读展示 companion_store 的本机记录：
- 四张统计卡：今日 / 本周 / 本月 / 累计
- 月历热力图：按当日陪伴时长着色，点击选中某天，悬停可看明细；可翻月、回到本月
- 当天详情：标签、时长与段数、摸头/台词/番茄钟/换装互动、穿过衣服、她说过的台词、时刻片段
- 本月小记与小里程碑（模板文字，无 AI、不排行、不催促）
- 底部：最长一次陪伴、起始日期、清空记录（需二次确认）
"""
from __future__ import annotations

import calendar as pycalendar
import datetime

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from companion_store import (
    CompanionTracker,
    achieved_milestones,
    day_record,
    format_duration,
    format_short_duration,
    heat_level,
    monthly_note,
    summarize,
)
from ui_theme import FONT_FAMILY, dialogue_icon, init_app_font

WEEKDAYS_ZH = ["一", "二", "三", "四", "五", "六", "日"]
REFRESH_MS = 20_000

COMPANION_STYLE = f"""
QDialog {{
    background-color: #231B24;
    color: #F7F0E8;
    font-family: "{FONT_FAMILY}";
    font-size: 13px;
}}
QLabel {{ color: #F7F0E8; }}
QFrame#panel {{
    background-color: #2B222D;
    border: 1px solid #D8B986;
    border-radius: 12px;
}}
QFrame#statCard {{
    background-color: #2B222D;
    border: 1px solid #6B584E;
    border-radius: 10px;
}}
QFrame#miniStat {{
    background-color: #302632;
    border: 1px solid #54463F;
    border-radius: 8px;
}}
QFrame#momentItem {{
    background-color: #302632;
    border: 1px solid #4A3B40;
    border-radius: 7px;
}}
QLabel#title {{ color: #F7F0E8; font-size: 20px; font-weight: bold; }}
QLabel#statTag {{ color: #C9B7AE; font-size: 12px; }}
QLabel#statValue {{ color: #F7F0E8; font-size: 19px; font-weight: bold; }}
QLabel#statSub {{ color: #A9968F; font-size: 11px; }}
QLabel#subHint {{ color: #C9B7AE; font-size: 11px; }}
QLabel#monthTitle {{ color: #F7F0E8; font-size: 17px; font-weight: bold; }}
QLabel#legendHint {{ color: #A9968F; font-size: 11px; }}
QLabel#sectionTag {{ color: #D8B986; font-size: 12px; font-weight: bold; }}
QLabel#noteText {{ color: #E7D9CB; font-size: 12px; }}
QLabel#detailTitle {{ color: #F7F0E8; font-size: 17px; font-weight: bold; }}
QLabel#detailBig {{ color: #F7F0E8; font-size: 22px; font-weight: bold; }}
QLabel#detailSub {{ color: #C9B7AE; font-size: 12px; }}
QLabel#miniTag {{ color: #C9B7AE; font-size: 11px; }}
QLabel#miniValue {{ color: #F7F0E8; font-size: 14px; font-weight: bold; }}
QLabel#tagChip {{
    background-color: #4A1521;
    border: 1px solid #D8B986;
    border-radius: 9px;
    padding: 2px 8px;
    color: #F7F0E8;
    font-size: 11px;
}}
QLabel#milestoneChip {{
    background-color: #362B37;
    border: 1px solid #8A7255;
    border-radius: 9px;
    padding: 3px 8px;
    color: #E9D6B8;
    font-size: 11px;
}}
QLabel#quoteText {{ color: #F4BED1; font-size: 12px; }}
QLabel#momentTime {{ color: #D8B986; font-size: 11px; font-weight: bold; }}
QLabel#momentText {{ color: #E7D9CB; font-size: 12px; }}
QLabel#emptyHint {{ color: #A9968F; font-size: 12px; }}
QPushButton {{
    background-color: #362B37;
    color: #F7F0E8;
    border: 1px solid #D8B986;
    border-radius: 7px;
    padding: 5px 12px;
}}
QPushButton:hover {{ background-color: #4A1521; }}
QPushButton#iconBtn {{ padding: 3px 11px; font-size: 15px; }}
QPushButton#dangerBtn {{
    background-color: transparent;
    border: 1px solid #8A5B62;
    color: #E4A3B1;
    padding: 3px 10px;
    font-size: 11px;
}}
QPushButton#dangerBtn:hover {{ background-color: #4A1521; }}
QScrollArea {{ border: none; background: transparent; }}
QWidget#scrollBody {{ background: transparent; }}
"""

# 热力图色阶：无记录 → 5 档暖金，越久越亮
HEAT_BG = ("#261F28", "#3A2E36", "#5A4438", "#86603F", "#B48A55", "#D8B986")
HEAT_BORDER = ("#332A35", "#4A3B40", "#6D5443", "#9A7550", "#C29A63", "#D8B986")
HEAT_TEXT = ("#6F6270", "#D9C7B5", "#EBDAC4", "#F7EFE2", "#2A1D22", "#2A1D22")
HEAT_TODAY_BORDER = "#F0C8A8"
HEAT_SELECTED_BORDER = "#F7F0E8"


class HeatCell(QFrame):
    """月历热力图中的一个日期格，可点击选中。"""

    clicked = pyqtSignal(object)  # datetime.date

    def __init__(self, parent=None):
        super().__init__(parent)
        self.cell_date: datetime.date | None = None
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumSize(70, 50)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 5, 8, 5)
        lay.setSpacing(0)
        self.day_lbl = QLabel("")
        lay.addWidget(self.day_lbl)
        lay.addStretch()
        self.dur_lbl = QLabel("")
        self.dur_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom)
        lay.addWidget(self.dur_lbl)

    def set_data(
        self,
        day: datetime.date,
        in_month: bool,
        seconds: float,
        is_today: bool,
        is_selected: bool,
        record: dict | None,
    ) -> None:
        self.cell_date = day
        self.day_lbl.setText(str(day.day))

        if not in_month:
            self.setStyleSheet(
                "HeatCell { background-color: #1D171F; border: 1px solid #2A232C; border-radius: 8px; }"
            )
            self.day_lbl.setStyleSheet("color: #4E434F; font-size: 12px;")
            self.dur_lbl.setText("")
            self.setToolTip("")
            return

        level = heat_level(seconds)
        if is_selected:
            border = HEAT_SELECTED_BORDER
            border_width = "2px"
        elif is_today:
            border = HEAT_TODAY_BORDER
            border_width = "1px"
        else:
            border = HEAT_BORDER[level]
            border_width = "1px"
        self.setStyleSheet(
            f"HeatCell {{ background-color: {HEAT_BG[level]}; border: {border_width} solid {border}; border-radius: 8px; }}"
        )
        day_color = "#F7F0E8" if (is_today and level <= 2) else HEAT_TEXT[level]
        self.day_lbl.setStyleSheet(
            f"color: {day_color}; font-size: 12px; font-weight: {'bold' if is_today else 'normal'};"
        )
        self.dur_lbl.setText(format_short_duration(seconds) if seconds > 0 else "")
        self.dur_lbl.setStyleSheet(f"color: {HEAT_TEXT[level]}; font-size: 10px;")

        head = f"{day.month} 月 {day.day} 日"
        if is_today:
            head += "（今天）"
        if seconds > 0:
            parts = [f"{head} · 陪伴 {format_duration(seconds)}"]
            sessions = int(record.get("sessions", 0) or 0) if isinstance(record, dict) else 0
            if sessions > 0:
                parts.append(f"{sessions} 段")
            first = str(record.get("first", "") or "") if isinstance(record, dict) else ""
            last = str(record.get("last", "") or "") if isinstance(record, dict) else ""
            if first and last:
                parts.append(f"{first}–{last}")
            self.setToolTip(" · ".join(parts))
        else:
            self.setToolTip(f"{head} · 还没有陪伴记录")

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.cell_date is not None:
            self.clicked.emit(self.cell_date)
        super().mousePressEvent(event)


class CompanionDialog(QDialog):
    def __init__(self, tracker: CompanionTracker, parent=None, today: datetime.date | None = None):
        super().__init__(parent)
        init_app_font()
        self.tracker = tracker
        self._fixed_today = today  # 仅样例图/测试固定日期用；None 表示跟随系统日期

        now_date = self._now_date()
        self.view_year = now_date.year
        self.view_month = now_date.month
        self.selected_date = now_date

        self.setWindowTitle("陪伴手帐 · 明月栞那")
        self.setStyleSheet(COMPANION_STYLE)
        self.resize(1120, 760)
        self.setMinimumSize(1000, 680)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 12)
        root.setSpacing(10)

        # ---- Header ----
        head = QHBoxLayout()
        head.setSpacing(8)
        mark = QLabel()
        mark.setPixmap(dialogue_icon("star_sparkle_gold", 22).pixmap(22, 22))
        head.addWidget(mark)
        title = QLabel("陪伴手帐")
        title.setObjectName("title")
        head.addWidget(title)
        head.addStretch()
        hint = QLabel("不排行、不催促，只把一起待过的时间安静收在这里")
        hint.setObjectName("subHint")
        head.addWidget(hint)
        root.addLayout(head)

        # ---- Stat cards ----
        stats_row = QHBoxLayout()
        stats_row.setSpacing(10)
        self.today_val, self.today_sub = self._add_stat(stats_row, "今日陪伴")
        self.week_val, self.week_sub = self._add_stat(stats_row, "本周陪伴")
        self.month_val, self.month_sub = self._add_stat(stats_row, "本月陪伴")
        self.total_val, self.total_sub = self._add_stat(stats_row, "累计陪伴")
        root.addLayout(stats_row)

        # ---- Body: left heatmap + note / right day detail ----
        body = QHBoxLayout()
        body.setSpacing(12)

        left_lay = QVBoxLayout()
        left_lay.setSpacing(10)

        heat_panel = QFrame()
        heat_panel.setObjectName("panel")
        heat_lay = QVBoxLayout(heat_panel)
        heat_lay.setContentsMargins(14, 12, 14, 12)
        heat_lay.setSpacing(8)

        nav = QHBoxLayout()
        nav.setSpacing(8)
        prev_btn = QPushButton("‹")
        prev_btn.setObjectName("iconBtn")
        prev_btn.setToolTip("上一个月")
        prev_btn.clicked.connect(self._prev_month)
        next_btn = QPushButton("›")
        next_btn.setObjectName("iconBtn")
        next_btn.setToolTip("下一个月")
        next_btn.clicked.connect(self._next_month)
        self.month_lbl = QLabel("")
        self.month_lbl.setObjectName("monthTitle")
        back_btn = QPushButton("回到本月")
        back_btn.setIcon(dialogue_icon("star_sparkle_gold", 16))
        back_btn.clicked.connect(self._jump_current_month)
        nav.addWidget(prev_btn)
        nav.addWidget(self.month_lbl)
        nav.addWidget(next_btn)
        nav.addSpacing(4)
        nav.addWidget(back_btn)
        nav.addStretch()
        nav.addWidget(self._make_legend())
        heat_lay.addLayout(nav)

        wk_row = QGridLayout()
        wk_row.setSpacing(6)
        for col, name in enumerate(WEEKDAYS_ZH):
            lbl = QLabel(f"周{name}")
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            color = "#e6aec2" if col >= 5 else "#b8a7b0"
            lbl.setStyleSheet(f"color: {color}; font-size: 12px; font-weight: bold;")
            wk_row.addWidget(lbl, 0, col)
        heat_lay.addLayout(wk_row)

        self.grid = QGridLayout()
        self.grid.setSpacing(6)
        self.cells: list[HeatCell] = []
        for idx in range(42):
            cell = HeatCell()
            cell.clicked.connect(self._select_date)
            self.cells.append(cell)
            self.grid.addWidget(cell, idx // 7, idx % 7)
        heat_lay.addLayout(self.grid, 1)
        left_lay.addWidget(heat_panel, 1)

        note_panel = QFrame()
        note_panel.setObjectName("panel")
        note_lay = QVBoxLayout(note_panel)
        note_lay.setContentsMargins(14, 11, 14, 12)
        note_lay.setSpacing(6)
        self.note_title = QLabel("本月小记")
        self.note_title.setObjectName("sectionTag")
        note_lay.addWidget(self.note_title)
        self.note_lbl = QLabel("")
        self.note_lbl.setObjectName("noteText")
        self.note_lbl.setWordWrap(True)
        note_lay.addWidget(self.note_lbl)
        note_lay.addSpacing(2)
        self.milestone_title = QLabel("小里程碑")
        self.milestone_title.setObjectName("sectionTag")
        note_lay.addWidget(self.milestone_title)
        self.milestone_grid = QGridLayout()
        self.milestone_grid.setSpacing(6)
        note_lay.addLayout(self.milestone_grid)
        left_lay.addWidget(note_panel, 0)
        body.addLayout(left_lay, 3)

        # ---- Right: selected day detail ----
        detail_panel = QFrame()
        detail_panel.setObjectName("panel")
        detail_lay = QVBoxLayout(detail_panel)
        detail_lay.setContentsMargins(14, 12, 14, 12)
        detail_lay.setSpacing(8)

        self.detail_date_lbl = QLabel("")
        self.detail_date_lbl.setObjectName("detailTitle")
        detail_lay.addWidget(self.detail_date_lbl)

        self.tag_row = QHBoxLayout()
        self.tag_row.setSpacing(6)
        detail_lay.addLayout(self.tag_row)

        self.detail_big = QLabel("—")
        self.detail_big.setObjectName("detailBig")
        detail_lay.addWidget(self.detail_big)
        self.detail_sub = QLabel("")
        self.detail_sub.setObjectName("detailSub")
        self.detail_sub.setWordWrap(True)
        detail_lay.addWidget(self.detail_sub)

        mini_grid = QGridLayout()
        mini_grid.setSpacing(8)
        self.mini_values: dict[str, QLabel] = {}
        for i, (key, tag) in enumerate([
            ("clicks", "摸头"),
            ("quotes", "台词"),
            ("pomos", "番茄钟"),
            ("outfits", "换装"),
        ]):
            card, val_lbl = self._make_mini(tag)
            self.mini_values[key] = val_lbl
            mini_grid.addWidget(card, i // 2, i % 2)
        detail_lay.addLayout(mini_grid)

        self.outfits_lbl = QLabel("")
        self.outfits_lbl.setObjectName("detailSub")
        self.outfits_lbl.setWordWrap(True)
        detail_lay.addWidget(self.outfits_lbl)

        self.quote_lbl = QLabel("")
        self.quote_lbl.setObjectName("quoteText")
        self.quote_lbl.setWordWrap(True)
        detail_lay.addWidget(self.quote_lbl)

        moments_tag = QLabel("这一天的片段")
        moments_tag.setObjectName("sectionTag")
        detail_lay.addWidget(moments_tag)

        self.moment_scroll = QScrollArea()
        self.moment_scroll.setWidgetResizable(True)
        self.moment_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.moment_body = QWidget()
        self.moment_body.setObjectName("scrollBody")
        self.moment_lay = QVBoxLayout(self.moment_body)
        self.moment_lay.setContentsMargins(0, 0, 4, 0)
        self.moment_lay.setSpacing(6)
        self.moment_scroll.setWidget(self.moment_body)
        detail_lay.addWidget(self.moment_scroll, 1)
        body.addWidget(detail_panel, 2)

        root.addLayout(body, 1)

        # ---- Footer ----
        foot = QHBoxLayout()
        foot.setSpacing(10)
        self.longest_lbl = QLabel("")
        self.longest_lbl.setObjectName("subHint")
        self.since_lbl = QLabel("")
        self.since_lbl.setObjectName("subHint")
        foot.addWidget(self.longest_lbl)
        foot.addWidget(self.since_lbl)
        foot.addStretch()
        clear_btn = QPushButton("清空记录")
        clear_btn.setObjectName("dangerBtn")
        clear_btn.setToolTip("删除本机 companion.json 里的全部陪伴记录")
        clear_btn.clicked.connect(self._confirm_clear)
        foot.addWidget(clear_btn)
        root.addLayout(foot)

        self._refresh_timer = QTimer(self)
        self._refresh_timer.timeout.connect(self._refresh)
        self._refresh()

    def _now_date(self) -> datetime.date:
        return self._fixed_today or datetime.date.today()

    def _add_stat(self, row: QHBoxLayout, tag: str) -> tuple[QLabel, QLabel]:
        card = QFrame()
        card.setObjectName("statCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(3)
        tag_lbl = QLabel(tag)
        tag_lbl.setObjectName("statTag")
        val_lbl = QLabel("—")
        val_lbl.setObjectName("statValue")
        sub_lbl = QLabel("")
        sub_lbl.setObjectName("statSub")
        lay.addWidget(tag_lbl)
        lay.addWidget(val_lbl)
        lay.addWidget(sub_lbl)
        row.addWidget(card, 1)
        return val_lbl, sub_lbl

    def _make_mini(self, tag: str) -> tuple[QFrame, QLabel]:
        card = QFrame()
        card.setObjectName("miniStat")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(10, 7, 10, 7)
        lay.setSpacing(1)
        tag_lbl = QLabel(tag)
        tag_lbl.setObjectName("miniTag")
        val_lbl = QLabel("0")
        val_lbl.setObjectName("miniValue")
        lay.addWidget(tag_lbl)
        lay.addWidget(val_lbl)
        return card, val_lbl

    def _make_legend(self) -> QWidget:
        box = QWidget()
        lay = QHBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        less = QLabel("少")
        less.setObjectName("legendHint")
        lay.addWidget(less)
        for bg in HEAT_BG:
            sw = QLabel()
            sw.setFixedSize(13, 13)
            sw.setStyleSheet(f"background-color: {bg}; border: 1px solid #6B584E; border-radius: 3px;")
            lay.addWidget(sw)
        more = QLabel("多")
        more.setObjectName("legendHint")
        lay.addWidget(more)
        return box

    # ---- 生命周期 ----
    def showEvent(self, event):
        self._refresh()
        self._refresh_timer.start(REFRESH_MS)
        super().showEvent(event)

    def hideEvent(self, event):
        self._refresh_timer.stop()
        super().hideEvent(event)

    # ---- 月份导航与选中 ----
    def _prev_month(self):
        if self.view_month == 1:
            self.view_year -= 1
            self.view_month = 12
        else:
            self.view_month -= 1
        self._on_month_changed()

    def _next_month(self):
        if self.view_month == 12:
            self.view_year += 1
            self.view_month = 1
        else:
            self.view_month += 1
        self._on_month_changed()

    def _jump_current_month(self):
        now_date = self._now_date()
        self.view_year, self.view_month = now_date.year, now_date.month
        self.selected_date = now_date
        self._render_heatmap(today=now_date)
        self._render_note()
        self._render_detail()

    def _on_month_changed(self):
        now_date = self._now_date()
        if (self.view_year, self.view_month) == (now_date.year, now_date.month):
            self.selected_date = now_date
        else:
            self.selected_date = datetime.date(self.view_year, self.view_month, 1)
        self._render_heatmap(today=now_date)
        self._render_note()
        self._render_detail()

    def _select_date(self, d: datetime.date):
        if not isinstance(d, datetime.date):
            return
        self.selected_date = d
        if d.year != self.view_year or d.month != self.view_month:
            self.view_year, self.view_month = d.year, d.month
            self._render_heatmap()
            self._render_note()
        else:
            self._render_heatmap()
        self._render_detail()

    # ---- 渲染 ----
    def _refresh(self):
        today = self._now_date()
        summary = summarize(self.tracker.data, today)
        if not hasattr(self, "selected_date") or self.selected_date is None:
            self.selected_date = today

        # 今日
        rec = summary.get("today_record")
        if summary["today_seconds"] > 0 and isinstance(rec, dict):
            span = ""
            if rec.get("first") and rec.get("last"):
                span = f"{rec.get('first')}–{rec.get('last')}"
            seg = int(rec.get("sessions", 0) or 0)
            tail = " · ".join(p for p in (span, f"{seg} 段" if seg > 0 else "") if p)
            self.today_val.setText(format_duration(summary["today_seconds"]))
            self.today_sub.setText(tail or "今天也在场")
        else:
            self.today_val.setText(format_duration(0))
            self.today_sub.setText("今天还没见面")

        # 本周
        self.week_val.setText(format_duration(summary["week_seconds"]))
        if summary["week_seconds"] > 0:
            self.week_sub.setText(f"周一起 · 已陪伴 {summary['week_days']} 天")
        else:
            self.week_sub.setText("这一周还没开始记录")

        # 本月
        self.month_val.setText(format_duration(summary["month_seconds"]))
        if summary["month_days"] > 0:
            self.month_sub.setText(f"{today.month} 月已陪伴 {summary['month_days']} 天")
        else:
            self.month_sub.setText("这个月还没见面")

        # 累计
        self.total_val.setText(format_duration(summary["total_seconds"]))
        if summary["active_days"] > 0:
            self.total_sub.setText(
                f"共 {summary['active_days']} 天 · 平均每天 {format_duration(summary['avg_seconds'])}"
            )
        else:
            self.total_sub.setText("还等着第一次见面")

        # 底部
        ld = summary.get("longest_date")
        if summary["longest_seconds"] > 0 and ld is not None:
            self.longest_lbl.setText(
                f"最长的一次：{format_duration(summary['longest_seconds'])}（{ld.month} 月 {ld.day} 日）"
            )
        else:
            self.longest_lbl.setText("最长的一次：—")
        fd = summary.get("first_date")
        self.since_lbl.setText(f"自 {fd.isoformat()} 开始记录" if fd is not None else "还没有任何陪伴记录")

        self._render_heatmap(today=today)
        self._render_note(summary=summary)
        self._render_detail()

    def _render_heatmap(self, today: datetime.date | None = None):
        today = today or self._now_date()
        self.month_lbl.setText(f"{self.view_year} 年 {self.view_month:02d} 月")
        cal = pycalendar.Calendar(firstweekday=0)
        dates = list(cal.itermonthdates(self.view_year, self.view_month))
        while len(dates) < 42:
            dates.append(dates[-1] + datetime.timedelta(days=1))
        days = self.tracker.data.get("days") if isinstance(self.tracker.data, dict) else None
        if not isinstance(days, dict):
            days = {}
        for i, cell in enumerate(self.cells):
            d = dates[i]
            raw_rec = days.get(d.isoformat())
            rec = raw_rec if isinstance(raw_rec, dict) else None
            try:
                seconds = max(0.0, float(rec.get("seconds", 0) or 0)) if rec else 0.0
            except (TypeError, ValueError):
                seconds = 0.0
            cell.set_data(
                d,
                d.month == self.view_month,
                seconds,
                d == today,
                d == self.selected_date,
                rec,
            )

    def _render_note(self, summary: dict | None = None):
        today = self._now_date()
        is_current = (self.view_year, self.view_month) == (today.year, today.month)
        if is_current:
            self.note_title.setText("本月小记")
        elif self.view_year == today.year:
            self.note_title.setText(f"{self.view_month} 月小记")
        else:
            self.note_title.setText(f"{self.view_year} 年 {self.view_month} 月小记")
        self.note_lbl.setText(monthly_note(self.tracker.data, self.view_year, self.view_month, today))

        if summary is None:
            summary = summarize(self.tracker.data, today)
        badges = achieved_milestones(summary)

        while self.milestone_grid.count():
            item = self.milestone_grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        if not badges:
            self.milestone_title.setVisible(False)
            return
        self.milestone_title.setVisible(True)
        cols = 4
        for i, (_key, label) in enumerate(badges):
            chip = QLabel(f"✦ {label}")
            chip.setObjectName("milestoneChip")
            self.milestone_grid.addWidget(chip, i // cols, i % cols, Qt.AlignmentFlag.AlignLeft)

    def _render_detail(self):
        d = self.selected_date
        today = self._now_date()
        wk = WEEKDAYS_ZH[d.weekday()]
        if d == today:
            rel = " · 今天"
        elif d == today - datetime.timedelta(days=1):
            rel = " · 昨天"
        else:
            rel = ""
        self.detail_date_lbl.setText(f"{d.month} 月 {d.day} 日 · 周{wk}{rel}")

        # 标签行
        while self.tag_row.count():
            item = self.tag_row.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        rec = day_record(self.tracker.data, d)
        if rec is not None:
            for tag in rec["tags"]:
                chip = QLabel(f"✦ {tag}")
                chip.setObjectName("tagChip")
                self.tag_row.addWidget(chip)
        self.tag_row.addStretch()

        if rec is None:
            self.detail_big.setText("0 分钟")
            self.detail_sub.setText("这一天还没有见面记录")
            self.mini_values["clicks"].setText("0 次")
            self.mini_values["quotes"].setText("0 句")
            self.mini_values["pomos"].setText("0 个")
            self.mini_values["outfits"].setText("0 套")
            self.outfits_lbl.setText("穿过的衣服：—")
            self.quote_lbl.setVisible(False)
            self._render_moments([])
            return

        seconds = rec["seconds"]
        self.detail_big.setText(format_duration(seconds) if seconds > 0 else "0 分钟")
        if seconds > 0:
            parts = []
            if rec["first"] and rec["last"]:
                parts.append(f"{rec['first']}–{rec['last']}")
            if rec["sessions"] > 0:
                parts.append(f"{rec['sessions']} 段")
            if rec["longest"] > 0:
                parts.append(f"最长一段 {format_duration(rec['longest'])}")
            self.detail_sub.setText(" · ".join(parts))
        else:
            self.detail_sub.setText("这一天只留下了互动，没有计时记录")

        self.mini_values["clicks"].setText(f"{rec['clicks']} 次")
        self.mini_values["quotes"].setText(f"{rec['quotes']} 句")
        if rec["pomos"] > 0:
            self.mini_values["pomos"].setText(f"{rec['pomos']} 个 · {rec['pomo_minutes']} 分")
        else:
            self.mini_values["pomos"].setText("0 个")
        self.mini_values["outfits"].setText(f"{len(rec['outfits'])} 套")
        self.outfits_lbl.setText(
            "穿过的衣服：" + ("、".join(rec["outfits"]) if rec["outfits"] else "—")
        )
        if rec["quote_text"]:
            self.quote_lbl.setText(f"她说：「{rec['quote_text']}」")
            self.quote_lbl.setVisible(True)
        else:
            self.quote_lbl.setVisible(False)
        self._render_moments(rec["moments"])

    def _render_moments(self, moments: list[dict]):
        while self.moment_lay.count():
            item = self.moment_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        if not moments:
            empty = QLabel("这一天还没有留下片段。")
            empty.setObjectName("emptyHint")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setContentsMargins(0, 18, 0, 18)
            self.moment_lay.addWidget(empty)
            self.moment_lay.addStretch()
            return

        for m in moments:
            item = QFrame()
            item.setObjectName("momentItem")
            row = QHBoxLayout(item)
            row.setContentsMargins(8, 6, 8, 6)
            row.setSpacing(8)
            t_lbl = QLabel(str(m.get("t", "") or ""))
            t_lbl.setObjectName("momentTime")
            t_lbl.setFixedWidth(38)
            t_lbl.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
            txt = QLabel(str(m.get("text", "") or ""))
            txt.setObjectName("momentText")
            txt.setWordWrap(True)
            row.addWidget(t_lbl)
            row.addWidget(txt, 1)
            self.moment_lay.addWidget(item)
        self.moment_lay.addStretch()
        self.moment_scroll.verticalScrollBar().setValue(0)

    # ---- 清空 ----
    def _confirm_clear(self):
        box = QMessageBox(self)
        box.setWindowTitle("清空陪伴记录")
        box.setIcon(QMessageBox.Icon.Question)
        box.setText("确定要清空本机保存的全部陪伴记录吗？")
        box.setInformativeText("时间、互动、片段与标签都会一并删除，且无法恢复。")
        box.setStyleSheet(
            f'QMessageBox {{ background-color: #2B222D; color: #F7F0E8; font-family: "{FONT_FAMILY}"; }} '
            'QLabel { color: #F7F0E8; } '
            'QPushButton { background-color: #362B37; color: #F7F0E8; border: 1px solid #D8B986; '
            'border-radius: 7px; padding: 5px 14px; } '
            'QPushButton:hover { background-color: #4A1521; }'
        )
        clear_btn = box.addButton("清空", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is not clear_btn:
            return
        self.tracker.clear()
        self._refresh()
