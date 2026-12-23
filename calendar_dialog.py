"""
星光咖啡馆主题 · 月历与备忘录窗口（升级版）：
- 支持每周 / 每月 / 每年重复备忘（按单次日期独立勾选完成）
- 顶部可选「显示农历」开关（优先调用已安装的 lunar_python / lunardate / zhdate）
- 显示阳历/农历代表节日、游戏纪念日与用户生日，选中展示栞那专属短句
- 底部展示近期临期/到期备忘快捷条，点击即可跳转对应日期
"""
from __future__ import annotations

import calendar
import datetime
from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from memo_store import (
    CATEGORIES,
    CATEGORY_COLORS,
    REMIND_OPTIONS,
    REPEAT_OPTIONS,
    collect_events_for_date,
    get_lunar_label,
    get_upcoming_memos,
    is_memo_done_on,
    load_memos,
    make_memo,
    memo_matches_date,
    save_memos,
    set_memo_done_on,
)

CALENDAR_STYLE = """
QDialog {
    background-color: #211d22;
    color: #f3ecef;
    font-size: 13px;
}
QLabel {
    color: #ede3e8;
}
QFrame#panel {
    background-color: #2a242b;
    border: 1px solid #443944;
    border-radius: 14px;
}
QFrame#eventCard {
    background-color: #342936;
    border: 1px solid #63465a;
    border-radius: 10px;
}
QFrame#memoItem {
    background-color: #312a32;
    border: 1px solid #4a3f4a;
    border-radius: 9px;
}
QFrame#editorBox {
    background-color: #241f25;
    border: 1px solid #433843;
    border-radius: 10px;
}
QFrame#upcomingBar {
    background-color: #29222a;
    border: 1px solid #443844;
    border-radius: 10px;
}
QLabel#monthTitle {
    color: #f7eef2;
    font-size: 20px;
    font-weight: bold;
    letter-spacing: 1px;
}
QLabel#subHint {
    color: #b5a3ad;
    font-size: 12px;
}
QLabel#dateHeading {
    color: #f7eef2;
    font-size: 17px;
    font-weight: bold;
}
QLabel#sectionTag {
    color: #dfafc0;
    font-size: 12px;
    font-weight: bold;
}
QLineEdit, QComboBox, QTextEdit {
    background-color: #352e36;
    color: #f6eef2;
    border: 1px solid #534654;
    border-radius: 7px;
    padding: 5px 8px;
}
QLineEdit:focus, QTextEdit:focus, QComboBox:focus {
    border: 1px solid #b8708d;
}
QPushButton {
    background-color: #463a46;
    color: #f7f0f3;
    border: 1px solid #645263;
    border-radius: 7px;
    padding: 5px 12px;
}
QPushButton:hover {
    background-color: #584858;
}
QPushButton#primaryBtn {
    background-color: #844860;
    border-color: #aa637f;
    font-weight: bold;
}
QPushButton#primaryBtn:hover {
    background-color: #9b5571;
}
QPushButton#iconBtn {
    background-color: #352c36;
    border: 1px solid #4f4250;
    border-radius: 7px;
    padding: 4px 10px;
    font-size: 14px;
}
QPushButton#iconBtn:hover {
    background-color: #4d3e4e;
}
QPushButton#dangerBtn {
    background-color: transparent;
    border: 1px solid #6f4852;
    color: #e4a3b1;
    padding: 2px 8px;
    font-size: 11px;
}
QPushButton#dangerBtn:hover {
    background-color: #5c313d;
}
QPushButton#chipBtn {
    background-color: #3a2f3c;
    border: 1px solid #5b485d;
    border-radius: 11px;
    padding: 3px 10px;
    font-size: 12px;
    color: #f1dfe6;
}
QPushButton#chipBtn:hover {
    background-color: #503f52;
}
QScrollArea {
    border: none;
    background: transparent;
}
QWidget#scrollBody {
    background: transparent;
}
QCheckBox {
    color: #f2e8ec;
    spacing: 6px;
}
"""

WEEKDAYS_ZH = ["一", "二", "三", "四", "五", "六", "日"]


class DayCell(QFrame):
    clicked = pyqtSignal(object)  # datetime.date

    def __init__(self, parent=None):
        super().__init__(parent)
        self.cell_date: datetime.date | None = None
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumSize(68, 70)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 5, 6, 5)
        lay.setSpacing(2)

        top = QHBoxLayout()
        top.setSpacing(3)
        self.num_lbl = QLabel("")
        self.num_lbl.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        top.addWidget(self.num_lbl)
        top.addStretch()

        self.dot_row = QHBoxLayout()
        self.dot_row.setSpacing(3)
        top.addLayout(self.dot_row)
        lay.addLayout(top)

        lay.addStretch()
        bottom = QHBoxLayout()
        bottom.setSpacing(3)
        self.event_lbl = QLabel("")
        self.event_lbl.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom)
        bottom.addWidget(self.event_lbl)
        bottom.addStretch()
        self.lunar_lbl = QLabel("")
        self.lunar_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom)
        bottom.addWidget(self.lunar_lbl)
        lay.addLayout(bottom)

    def set_data(
        self,
        d: datetime.date,
        in_month: bool,
        is_today: bool,
        is_selected: bool,
        events: list[dict],
        memo_count: int,
        done_count: int,
        show_lunar: bool = False,
    ):
        self.cell_date = d
        self.num_lbl.setText(str(d.day))
        is_weekend = d.weekday() >= 5
        if is_selected:
            num_color = "#fff7fa"
        elif is_today:
            num_color = "#f6c9a5"
        elif not in_month:
            num_color = "#6b5f6c"
        elif is_weekend:
            num_color = "#e6aec2"
        else:
            num_color = "#efe5ea"
        self.num_lbl.setStyleSheet(
            f"color: {num_color}; font-size: 14px; font-weight: {'bold' if (is_today or is_selected) else 'normal'};"
        )

        while self.dot_row.count():
            item = self.dot_row.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        def add_dot(color: str):
            dot = QLabel("●")
            dot.setStyleSheet(f"color: {color}; font-size: 8px;")
            self.dot_row.addWidget(dot)

        has_bday = any(e["kind"] == "birthday" for e in events)
        has_ev = any(e["kind"] != "birthday" for e in events)
        if has_bday:
            add_dot("#f09db8")
        if has_ev:
            add_dot("#c3a0ec")
        if memo_count > done_count:
            add_dot("#ecc07d")
        elif memo_count > 0:
            add_dot("#8ec9a3")

        if events:
            txt = events[0]["short"]
            if len(events) > 1:
                txt += "+"
            ev_color = "#f5b0c7" if has_bday else "#ccb1f0"
            self.event_lbl.setText(txt)
            self.event_lbl.setStyleSheet(f"color: {ev_color}; font-size: 10px;")
        elif memo_count > done_count:
            self.event_lbl.setText(f"{memo_count - done_count} 备忘")
            self.event_lbl.setStyleSheet("color: #e6c68a; font-size: 10px;")
        elif memo_count > 0:
            self.event_lbl.setText("已完成")
            self.event_lbl.setStyleSheet("color: #8ab89c; font-size: 10px;")
        else:
            self.event_lbl.setText("")

        if show_lunar:
            l_txt = get_lunar_label(d)
            l_color = "#8e7e8a" if not in_month else "#b5a0ad"
            self.lunar_lbl.setText(l_txt)
            self.lunar_lbl.setStyleSheet(f"color: {l_color}; font-size: 9px;")
        else:
            self.lunar_lbl.setText("")

        if is_selected:
            bg, border = "#5c3348", "1px solid #d98ca9"
        elif is_today:
            bg, border = "#3a2e38", "1px solid #e6b882"
        elif not in_month:
            bg, border = "#231f24", "1px solid #302a31"
        else:
            bg, border = "#302932", "1px solid #3f3540"

        self.setStyleSheet(
            f"DayCell {{ background-color: {bg}; border: {border}; border-radius: 9px; }}"
            f"DayCell:hover {{ background-color: #463544; border: 1px solid #966b81; }}"
        )

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.cell_date is not None:
            self.clicked.emit(self.cell_date)
        super().mousePressEvent(event)


class CalendarMemoDialog(QDialog):
    memos_changed = pyqtSignal()
    lunar_toggled = pyqtSignal(bool)

    def __init__(
        self,
        memos_path: Path,
        events_data: dict,
        user_birthday: str = "",
        user_birthday_name: str = "你",
        initial_date: datetime.date | None = None,
        show_lunar: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self.memos_path = memos_path
        self.events_data = events_data or {}
        self.user_birthday = user_birthday
        self.user_birthday_name = user_birthday_name or "你"
        self.show_lunar = bool(show_lunar)

        self.today = datetime.date.today()
        self.selected_date = initial_date or self.today
        self.view_year = self.selected_date.year
        self.view_month = self.selected_date.month
        self.memos: list[dict] = load_memos(self.memos_path)
        self.editing_id: str | None = None

        self.setWindowTitle("星光日历与备忘录 · 明月栞那")
        self.setStyleSheet(CALENDAR_STYLE)
        self.resize(920, 640)
        self.setMinimumSize(820, 560)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 12)
        root.setSpacing(10)

        body = QHBoxLayout()
        body.setSpacing(12)

        # ---- Left pane: Calendar grid ----
        cal_panel = QFrame()
        cal_panel.setObjectName("panel")
        cal_lay = QVBoxLayout(cal_panel)
        cal_lay.setContentsMargins(14, 12, 14, 12)
        cal_lay.setSpacing(8)

        nav = QHBoxLayout()
        prev_btn = QPushButton("‹")
        prev_btn.setObjectName("iconBtn")
        prev_btn.clicked.connect(self._prev_month)
        next_btn = QPushButton("›")
        next_btn.setObjectName("iconBtn")
        next_btn.clicked.connect(self._next_month)
        today_btn = QPushButton("回到今天")
        today_btn.clicked.connect(self._jump_today)

        self.lunar_chk = QCheckBox("显示农历")
        self.lunar_chk.setChecked(self.show_lunar)
        self.lunar_chk.toggled.connect(self._on_toggle_lunar)

        self.month_lbl = QLabel("")
        self.month_lbl.setObjectName("monthTitle")
        nav.addWidget(prev_btn)
        nav.addWidget(self.month_lbl)
        nav.addWidget(next_btn)
        nav.addStretch()
        nav.addWidget(self.lunar_chk)
        nav.addWidget(today_btn)
        cal_lay.addLayout(nav)

        legend = QLabel(
            '<span style="color:#f09db8;">●</span> 生日　'
            '<span style="color:#c3a0ec;">●</span> 节日/纪念　'
            '<span style="color:#ecc07d;">●</span> 待办备忘　'
            '<span style="color:#8ec9a3;">●</span> 已完成'
        )
        legend.setObjectName("subHint")
        cal_lay.addWidget(legend)

        wk_row = QGridLayout()
        wk_row.setSpacing(6)
        for col, name in enumerate(WEEKDAYS_ZH):
            lbl = QLabel(f"周{name}")
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            color = "#e6aec2" if col >= 5 else "#b8a7b0"
            lbl.setStyleSheet(f"color: {color}; font-size: 12px; font-weight: bold;")
            wk_row.addWidget(lbl, 0, col)
        cal_lay.addLayout(wk_row)

        self.grid_layout = QGridLayout()
        self.grid_layout.setSpacing(6)
        self.cells: list[DayCell] = []
        for idx in range(42):
            cell = DayCell()
            cell.clicked.connect(self._select_date)
            self.cells.append(cell)
            self.grid_layout.addWidget(cell, idx // 7, idx % 7)
        cal_lay.addLayout(self.grid_layout, 1)

        body.addWidget(cal_panel, 3)

        # ---- Right pane: Date details & memo CRUD ----
        side_panel = QFrame()
        side_panel.setObjectName("panel")
        side_lay = QVBoxLayout(side_panel)
        side_lay.setContentsMargins(14, 12, 14, 12)
        side_lay.setSpacing(8)

        self.date_title = QLabel("")
        self.date_title.setObjectName("dateHeading")
        side_lay.addWidget(self.date_title)

        self.event_card = QFrame()
        self.event_card.setObjectName("eventCard")
        ev_lay = QVBoxLayout(self.event_card)
        ev_lay.setContentsMargins(10, 8, 10, 8)
        ev_lay.setSpacing(4)
        self.event_name_lbl = QLabel("")
        self.event_name_lbl.setStyleSheet("color: #f4bed1; font-weight: bold; font-size: 13px;")
        self.event_quote_lbl = QLabel("")
        self.event_quote_lbl.setWordWrap(True)
        self.event_quote_lbl.setStyleSheet("color: #e9dce3; font-size: 12px;")
        ev_lay.addWidget(self.event_name_lbl)
        ev_lay.addWidget(self.event_quote_lbl)
        side_lay.addWidget(self.event_card)

        memo_hdr = QLabel("当日备忘")
        memo_hdr.setObjectName("sectionTag")
        side_lay.addWidget(memo_hdr)

        self.memo_scroll = QScrollArea()
        self.memo_scroll.setWidgetResizable(True)
        self.memo_body = QWidget()
        self.memo_body.setObjectName("scrollBody")
        self.memo_list_lay = QVBoxLayout(self.memo_body)
        self.memo_list_lay.setContentsMargins(0, 0, 4, 0)
        self.memo_list_lay.setSpacing(6)
        self.memo_scroll.setWidget(self.memo_body)
        side_lay.addWidget(self.memo_scroll, 1)

        editor = QFrame()
        editor.setObjectName("editorBox")
        ed_lay = QVBoxLayout(editor)
        ed_lay.setContentsMargins(10, 9, 10, 9)
        ed_lay.setSpacing(6)

        self.editor_title_lbl = QLabel("新增备忘")
        self.editor_title_lbl.setObjectName("sectionTag")
        ed_lay.addWidget(self.editor_title_lbl)

        self.title_input = QLineEdit()
        self.title_input.setPlaceholderText("想记下什么？（例如：交报告、买咖啡豆）")
        ed_lay.addWidget(self.title_input)

        row_meta = QHBoxLayout()
        row_meta.setSpacing(6)
        self.time_input = QLineEdit()
        self.time_input.setPlaceholderText("HH:MM 可选")
        self.time_input.setMaximumWidth(90)

        self.cat_combo = QComboBox()
        for c in CATEGORIES:
            self.cat_combo.addItem(c, c)

        self.repeat_combo = QComboBox()
        for val, label in REPEAT_OPTIONS:
            self.repeat_combo.addItem(label, val)

        self.remind_combo = QComboBox()
        for days, label in REMIND_OPTIONS:
            self.remind_combo.addItem(label, days)
        self.remind_combo.setCurrentIndex(2)

        row_meta.addWidget(self.time_input)
        row_meta.addWidget(self.cat_combo)
        row_meta.addWidget(self.repeat_combo)
        row_meta.addWidget(self.remind_combo, 1)
        ed_lay.addLayout(row_meta)

        self.note_input = QTextEdit()
        self.note_input.setPlaceholderText("补充备注（可选）")
        self.note_input.setFixedHeight(56)
        ed_lay.addWidget(self.note_input)

        btn_row = QHBoxLayout()
        self.cancel_edit_btn = QPushButton("取消编辑")
        self.cancel_edit_btn.setVisible(False)
        self.cancel_edit_btn.clicked.connect(self._reset_editor)
        self.save_btn = QPushButton("保存备忘")
        self.save_btn.setObjectName("primaryBtn")
        self.save_btn.clicked.connect(self._save_memo)
        btn_row.addStretch()
        btn_row.addWidget(self.cancel_edit_btn)
        btn_row.addWidget(self.save_btn)
        ed_lay.addLayout(btn_row)

        side_lay.addWidget(editor)
        body.addWidget(side_panel, 2)

        root.addLayout(body, 1)

        up_bar = QFrame()
        up_bar.setObjectName("upcomingBar")
        self.up_lay = QHBoxLayout(up_bar)
        self.up_lay.setContentsMargins(12, 7, 12, 7)
        self.up_lay.setSpacing(6)
        root.addWidget(up_bar)

        self._render_all()

    def _on_toggle_lunar(self, checked: bool):
        self.show_lunar = bool(checked)
        self.lunar_toggled.emit(self.show_lunar)
        self._render_calendar()
        self._render_side_panel()

    def _prev_month(self):
        if self.view_month == 1:
            self.view_year -= 1
            self.view_month = 12
        else:
            self.view_month -= 1
        self._render_calendar()

    def _next_month(self):
        if self.view_month == 12:
            self.view_year += 1
            self.view_month = 1
        else:
            self.view_month += 1
        self._render_calendar()

    def _jump_today(self):
        self.today = datetime.date.today()
        self.selected_date = self.today
        self.view_year = self.today.year
        self.view_month = self.today.month
        self._reset_editor()
        self._render_all()

    def _select_date(self, d: datetime.date):
        self.selected_date = d
        if d.year != self.view_year or d.month != self.view_month:
            self.view_year = d.year
            self.view_month = d.month
        self._reset_editor()
        self._render_all()

    def _render_all(self):
        self._render_calendar()
        self._render_side_panel()
        self._render_upcoming()

    def _render_calendar(self):
        self.month_lbl.setText(f"{self.view_year} 年 {self.view_month:02d} 月")
        cal = calendar.Calendar(firstweekday=0)
        dates = list(cal.itermonthdates(self.view_year, self.view_month))
        while len(dates) < 42:
            dates.append(dates[-1] + datetime.timedelta(days=1))

        for i, cell in enumerate(self.cells):
            d = dates[i]
            matched = [m for m in self.memos if memo_matches_date(m, d)]
            total = len(matched)
            done = sum(1 for m in matched if is_memo_done_on(m, d))
            evs = collect_events_for_date(d, self.events_data, self.user_birthday, self.user_birthday_name)
            cell.set_data(
                d=d,
                in_month=(d.month == self.view_month),
                is_today=(d == self.today),
                is_selected=(d == self.selected_date),
                events=evs,
                memo_count=total,
                done_count=done,
                show_lunar=self.show_lunar,
            )

    def _render_side_panel(self):
        wk = WEEKDAYS_ZH[self.selected_date.weekday()]
        delta = (self.selected_date - self.today).days
        rel = "今天" if delta == 0 else ("明天" if delta == 1 else (f"{delta} 天后" if delta > 1 else f"{-delta} 天前"))
        lunar_suffix = ""
        if self.show_lunar:
            lt = get_lunar_label(self.selected_date)
            if lt:
                lunar_suffix = f" · 农历{lt}"
        self.date_title.setText(f"{self.selected_date.month}月{self.selected_date.day}日 · 周{wk}{lunar_suffix}  （{rel}）")

        evs = collect_events_for_date(self.selected_date, self.events_data, self.user_birthday, self.user_birthday_name)
        if evs:
            self.event_card.setVisible(True)
            self.event_name_lbl.setText(" · ".join(e["name"] for e in evs))
            quotes = [q for e in evs for q in e.get("quotes", [])]
            self.event_quote_lbl.setText(f"栞那：{quotes[0]}" if quotes else "今天是个特别的日子呢，尼嘻嘻。")
        else:
            self.event_card.setVisible(False)

        while self.memo_list_lay.count():
            it = self.memo_list_lay.takeAt(0)
            w = it.widget()
            if w:
                w.deleteLater()

        day_memos = [m for m in self.memos if memo_matches_date(m, self.selected_date)]
        day_memos.sort(key=lambda m: (is_memo_done_on(m, self.selected_date), str(m.get("time", "99:99"))))

        if not day_memos:
            empty = QLabel("这天还没有备忘，在下方记一条吧。")
            empty.setObjectName("subHint")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setContentsMargins(0, 24, 0, 24)
            self.memo_list_lay.addWidget(empty)
        else:
            for m in day_memos:
                self.memo_list_lay.addWidget(self._make_memo_card(m))
        self.memo_list_lay.addStretch()

    def _make_memo_card(self, m: dict) -> QWidget:
        card = QFrame()
        card.setObjectName("memoItem")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(9, 7, 9, 7)
        lay.setSpacing(3)

        is_done = is_memo_done_on(m, self.selected_date)
        top = QHBoxLayout()
        chk = QCheckBox(str(m.get("title", "")))
        chk.setChecked(is_done)
        if is_done:
            chk.setStyleSheet("color: #9e9199; text-decoration: line-through;")
        chk.toggled.connect(lambda checked, mid=m["id"]: self._toggle_done(mid, checked))
        top.addWidget(chk, 1)

        cat = str(m.get("category", "日常"))
        cat_color = CATEGORY_COLORS.get(cat, "#8faed4")
        cat_lbl = QLabel(cat)
        cat_lbl.setStyleSheet(f"color: {cat_color}; font-size: 11px; font-weight: bold;")
        top.addWidget(cat_lbl)
        lay.addLayout(top)

        meta_parts = []
        if m.get("time"):
            meta_parts.append(f"🕒 {m['time']}")
        rep = str(m.get("repeat", "none"))
        if rep != "none":
            meta_parts.append(f"重复：{dict(REPEAT_OPTIONS).get(rep, '不重复')}")
        r_days = int(m.get("remind_days_before", 1))
        meta_parts.append(f"提醒：{dict(REMIND_OPTIONS).get(r_days, '当天提醒')}")
        meta_lbl = QLabel("  ·  ".join(meta_parts))
        meta_lbl.setObjectName("subHint")
        lay.addWidget(meta_lbl)

        note = str(m.get("note", "")).strip()
        if note:
            n_lbl = QLabel(note)
            n_lbl.setWordWrap(True)
            n_lbl.setStyleSheet("color: #d6c8cf; font-size: 12px;")
            lay.addWidget(n_lbl)

        acts = QHBoxLayout()
        acts.addStretch()
        edit_btn = QPushButton("编辑")
        edit_btn.setObjectName("chipBtn")
        edit_btn.clicked.connect(lambda _=False, memo=m: self._start_edit(memo))
        del_btn = QPushButton("删除")
        del_btn.setObjectName("dangerBtn")
        del_btn.clicked.connect(lambda _=False, mid=m["id"]: self._delete_memo(mid))
        acts.addWidget(edit_btn)
        acts.addWidget(del_btn)
        lay.addLayout(acts)

        return card

    def _render_upcoming(self):
        while self.up_lay.count():
            it = self.up_lay.takeAt(0)
            w = it.widget()
            if w:
                w.deleteLater()

        lbl = QLabel("近期提醒：")
        lbl.setObjectName("sectionTag")
        self.up_lay.addWidget(lbl)

        upcoming = get_upcoming_memos(self.memos, self.today, horizon_days=14)
        if not upcoming:
            none_lbl = QLabel("未来 14 天暂时没有待办备忘，可以安安静静发呆。")
            none_lbl.setObjectName("subHint")
            self.up_lay.addWidget(none_lbl)
            self.up_lay.addStretch()
            return

        for delta, occ_date, m in upcoming[:4]:
            tag = f"逾期{-delta}天" if delta < 0 else ("今天" if delta == 0 else ("明天" if delta == 1 else f"{delta}天后"))
            btn = QPushButton(f"{tag} · {m.get('title', '')[:12]}")
            btn.setObjectName("chipBtn")
            btn.clicked.connect(lambda _=False, d=occ_date: self._select_date(d))
            self.up_lay.addWidget(btn)
        self.up_lay.addStretch()

    def _start_edit(self, m: dict):
        self.editing_id = m["id"]
        self.editor_title_lbl.setText("编辑备忘")
        self.save_btn.setText("更新备忘")
        self.cancel_edit_btn.setVisible(True)
        self.title_input.setText(str(m.get("title", "")))
        self.time_input.setText(str(m.get("time", "")))
        idx_c = self.cat_combo.findData(m.get("category", "日常"))
        if idx_c >= 0:
            self.cat_combo.setCurrentIndex(idx_c)
        idx_rep = self.repeat_combo.findData(m.get("repeat", "none"))
        if idx_rep >= 0:
            self.repeat_combo.setCurrentIndex(idx_rep)
        idx_r = self.remind_combo.findData(int(m.get("remind_days_before", 1)))
        if idx_r >= 0:
            self.remind_combo.setCurrentIndex(idx_r)
        self.note_input.setPlainText(str(m.get("note", "")))

    def _reset_editor(self):
        self.editing_id = None
        self.editor_title_lbl.setText("新增备忘")
        self.save_btn.setText("保存备忘")
        self.cancel_edit_btn.setVisible(False)
        self.title_input.clear()
        self.time_input.clear()
        self.note_input.clear()

    def _save_memo(self):
        title = self.title_input.text().strip()
        if not title:
            self.title_input.setFocus()
            return
        time_str = self.time_input.text().strip()
        cat = str(self.cat_combo.currentData())
        rep = str(self.repeat_combo.currentData())
        r_days = int(self.remind_combo.currentData())
        note = self.note_input.toPlainText().strip()

        if self.editing_id:
            for m in self.memos:
                if m.get("id") == self.editing_id:
                    m["title"] = title
                    m["time"] = time_str
                    m["category"] = cat
                    m["repeat"] = rep
                    m["remind_days_before"] = r_days
                    m["note"] = note
                    m["notified"] = []
                    break
        else:
            self.memos.append(
                make_memo(
                    date_str=self.selected_date.isoformat(),
                    title=title,
                    note=note,
                    time_str=time_str,
                    category=cat,
                    remind_days_before=r_days,
                    repeat=rep,
                )
            )
        save_memos(self.memos_path, self.memos)
        self._reset_editor()
        self._render_all()
        self.memos_changed.emit()

    def _toggle_done(self, memo_id: str, done: bool):
        for m in self.memos:
            if m.get("id") == memo_id:
                set_memo_done_on(m, self.selected_date, done)
                break
        save_memos(self.memos_path, self.memos)
        self._render_all()
        self.memos_changed.emit()

    def _delete_memo(self, memo_id: str):
        self.memos = [m for m in self.memos if m.get("id") != memo_id]
        save_memos(self.memos_path, self.memos)
        if self.editing_id == memo_id:
            self._reset_editor()
        self._render_all()
        self.memos_changed.emit()
