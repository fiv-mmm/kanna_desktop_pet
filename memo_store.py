"""
备忘录与临期/到期提醒数据层（JSON 持久化，保存在 exe / pet.py 同级 memos.json）。
支持：
- 单次与重复备忘（不重复 / 每周 / 每月 / 每年）
- 重复备忘按单次日期独立勾选完成（done_dates）
- 可选农历日期显示（优先调用已安装的 lunar_python / lunardate，内置 2024-2035 回退表）
"""
from __future__ import annotations

import calendar
import datetime
import json
import uuid
from pathlib import Path

try:
    from lunar_python import Lunar
except ImportError:  # 允许无依赖时优雅降级到 events.json 的 dates_by_year
    Lunar = None


def lunar_event_date(ev: dict, year: int) -> str:
    """动态计算某个农历节日在公历 year 年的日期（YYYY-MM-DD）。

    支持 events.json 中 lunar_events 的两种配置：
    - lunar_rule == 'new_year_eve'：除夕 = 当年农历正月初一前一天
    - lunar_month / lunar_day：农历月日（如春节 1/1、中秋 8/15）
    计算失败或库缺失时回退到 dates_by_year 静态表。
    """
    fallback = str((ev.get("dates_by_year") or {}).get(str(year), ""))
    if Lunar is None:
        return fallback
    try:
        if ev.get("lunar_rule") == "new_year_eve":
            cny = datetime.date.fromisoformat(Lunar.fromYmd(year, 1, 1).getSolar().toYmd())
            return (cny - datetime.timedelta(days=1)).isoformat()
        m = ev.get("lunar_month")
        d = ev.get("lunar_day")
        if m is not None and d is not None:
            return Lunar.fromYmd(year, int(m), int(d)).getSolar().toYmd()
    except Exception:
        pass
    return fallback


REMIND_OPTIONS = [
    (-1, "不提醒"),
    (0, "当天提醒"),
    (1, "提前 1 天"),
    (3, "提前 3 天"),
    (7, "提前 7 天"),
]

REPEAT_OPTIONS = [
    ("none", "不重复"),
    ("weekly", "每周"),
    ("monthly", "每月"),
    ("yearly", "每年"),
]

CATEGORY_COLORS = {
    "日常": "#8faed4",
    "工作": "#d8a9ba",
    "纪念": "#c4a3e6",
    "重要": "#e8b474",
}

CATEGORIES = list(CATEGORY_COLORS.keys())

LUNAR_DAY_NAMES = [
    "", "初一", "初二", "初三", "初四", "初五", "初六", "初七", "初八", "初九", "初十",
    "十一", "十二", "十三", "十四", "十五", "十六", "十七", "十八", "十九", "二十",
    "廿一", "廿二", "廿三", "廿四", "廿五", "廿六", "廿七", "廿八", "廿九", "三十",
]
LUNAR_MONTH_NAMES = ["", "正月", "二月", "三月", "四月", "五月", "六月", "七月", "八月", "九月", "十月", "冬月", "腊月"]


def get_lunar_label(d: datetime.date) -> str:
    """返回简洁农历短标签（如 '初一'、'十五'、'正月'、'腊月'）。"""
    # 1) 尝试仓库可能安装的 lunar_python
    try:
        from lunar_python import Solar  # type: ignore
        lu = Solar.fromYmd(d.year, d.month, d.day).getLunar()
        day_i = int(lu.getDay())
        if day_i == 1:
            return str(lu.getMonthInChinese()) + "月"
        return str(lu.getDayInChinese())
    except Exception:
        pass
    # 2) 尝试 lunardate
    try:
        from lunardate import LunarDate  # type: ignore
        lu = LunarDate.fromSolarDate(d.year, d.month, d.day)
        if lu.day == 1:
            prefix = "闰" if lu.isLeapMonth else ""
            return f"{prefix}{LUNAR_MONTH_NAMES[lu.month]}"
        return LUNAR_DAY_NAMES[lu.day]
    except Exception:
        pass
    # 3) 尝试 zhdate
    try:
        from zhdate import ZhDate  # type: ignore
        lu = ZhDate.from_datetime(datetime.datetime(d.year, d.month, d.day))
        if lu.lunar_day == 1:
            return LUNAR_MONTH_NAMES[lu.lunar_month]
        return LUNAR_DAY_NAMES[lu.lunar_day]
    except Exception:
        pass
    return ""


def load_memos(path: Path) -> list[dict]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return [m for m in data if isinstance(m, dict) and m.get("date")]
    except Exception:
        pass
    return []


def save_memos(path: Path, memos: list[dict]) -> None:
    try:
        path.write_text(json.dumps(memos, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def make_memo(
    date_str: str,
    title: str,
    note: str = "",
    time_str: str = "",
    category: str = "日常",
    remind_days_before: int = 1,
    repeat: str = "none",
) -> dict:
    valid_repeat = repeat if repeat in dict(REPEAT_OPTIONS) else "none"
    return {
        "id": uuid.uuid4().hex[:10],
        "date": date_str,  # YYYY-MM-DD (start date)
        "time": time_str.strip(),  # HH:MM or ""
        "title": title.strip(),
        "note": note.strip(),
        "category": category if category in CATEGORY_COLORS else "日常",
        "remind_days_before": int(remind_days_before),
        "repeat": valid_repeat,
        "done": False,
        "done_dates": [],  # for repeating memos: ["YYYY-MM-DD", ...]
        "notified": [],  # e.g. ["soon:2026-12-23:1", "due:2026-12-24", "time:2026-12-24 14:30"]
        "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
    }


def parse_memo_date(date_str: str) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(date_str)
    except Exception:
        return None


def parse_memo_time(time_str: str) -> tuple[int, int] | None:
    s = (time_str or "").strip()
    if not s or ":" not in s:
        return None
    try:
        hh, mm = s.split(":", 1)
        h, m = int(hh), int(mm)
        if 0 <= h <= 23 and 0 <= m <= 59:
            return (h, m)
    except Exception:
        pass
    return None


def _safe_day_in_month(year: int, month: int, day: int) -> int:
    last = calendar.monthrange(year, month)[1]
    return min(day, last)


def memo_matches_date(memo: dict, target: datetime.date) -> bool:
    start = parse_memo_date(str(memo.get("date", "")))
    if start is None or target < start:
        return False
    rep = str(memo.get("repeat", "none"))
    if rep == "none":
        return target == start
    if rep == "weekly":
        return target.weekday() == start.weekday()
    if rep == "monthly":
        return target.day == _safe_day_in_month(target.year, target.month, start.day)
    if rep == "yearly":
        return (
            target.month == start.month
            and target.day == _safe_day_in_month(target.year, start.month, start.day)
        )
    return target == start


def is_memo_done_on(memo: dict, target: datetime.date) -> bool:
    if str(memo.get("repeat", "none")) == "none":
        return bool(memo.get("done"))
    return target.isoformat() in memo.get("done_dates", [])


def set_memo_done_on(memo: dict, target: datetime.date, done: bool) -> None:
    if str(memo.get("repeat", "none")) == "none":
        memo["done"] = bool(done)
        return
    ds = target.isoformat()
    dd = list(memo.get("done_dates", []))
    if done and ds not in dd:
        dd.append(ds)
    elif not done and ds in dd:
        dd.remove(ds)
    memo["done_dates"] = dd


def iter_memo_occurrences(
    memo: dict,
    start_range: datetime.date,
    end_range: datetime.date,
) -> list[datetime.date]:
    out: list[datetime.date] = []
    cur = start_range
    while cur <= end_range:
        if memo_matches_date(memo, cur):
            out.append(cur)
        cur += datetime.timedelta(days=1)
    return out


def collect_events_for_date(
    target_date: datetime.date,
    events_data: dict,
    user_birthday: str = "",
    user_birthday_name: str = "你",
) -> list[dict]:
    """返回某一天命中的所有节日/纪念日/生日条目（供日历渲染与详情卡片展示）。"""
    hits: list[dict] = []
    mmdd = target_date.strftime("%m-%d")
    ymd = target_date.strftime("%Y-%m-%d")

    bday = (user_birthday or "").strip()
    if bday and len(bday) == 5 and bday == mmdd:
        name = (user_birthday_name or "你").strip() or "你"
        b_quotes = [
            str(q).replace("{name}", name)
            for q in events_data.get("birthday_quotes", [])
            if str(q).strip()
        ]
        hits.append({
            "kind": "birthday",
            "name": f"{name}的生日",
            "short": "生日",
            "particle": "sparkle",
            "quotes": b_quotes or [f"{name}，生日快乐！尼嘻嘻，这一天我可是好好记着呢。"],
        })

    for ev in events_data.get("lunar_events", []):
        if lunar_event_date(ev, target_date.year) == ymd:
            name = str(ev.get("name", "节日"))
            hits.append({
                "kind": "lunar",
                "name": name,
                "short": name[:2],
                "particle": str(ev.get("particle", "sparkle")),
                "quotes": [str(q) for q in ev.get("quotes", []) if str(q).strip()],
            })

    for ev in events_data.get("events", []):
        if str(ev.get("date", "")).strip() == mmdd:
            name = str(ev.get("name", "节日"))
            short = name.replace("节", "")[:2] if "星光咖啡馆" not in name else "纪念"
            hits.append({
                "kind": "solar",
                "name": name,
                "short": short,
                "particle": str(ev.get("particle", "sparkle")),
                "quotes": [str(q) for q in ev.get("quotes", []) if str(q).strip()],
            })

    for ev in events_data.get("custom_events", []):
        d = str(ev.get("date", "")).strip()
        if d and d != "MM-DD" and d == mmdd:
            name = str(ev.get("name", "纪念日"))
            hits.append({
                "kind": "custom",
                "name": name,
                "short": name[:2],
                "particle": str(ev.get("particle", "sparkle")),
                "quotes": [str(q) for q in ev.get("quotes", []) if str(q).strip()],
            })

    return hits


def check_due_reminders(memos: list[dict], now: datetime.datetime | None = None) -> tuple[list[dict], bool]:
    """
    检查需要触发的提醒（支持单次与每周/每月/每年重复备忘，每个阶段只提醒一次）。
    """
    now = now or datetime.datetime.now()
    today = now.date()
    today_s = today.isoformat()
    triggered: list[dict] = []
    dirty = False

    for memo in memos:
        r_days = int(memo.get("remind_days_before", 1))
        if r_days < 0:
            continue
        start = parse_memo_date(str(memo.get("date", "")))
        if start is None:
            continue

        horizon_start = today - datetime.timedelta(days=3)
        horizon_end = today + datetime.timedelta(days=max(0, r_days))
        occ_dates = iter_memo_occurrences(memo, horizon_start, horizon_end)
        if not occ_dates:
            continue

        notified = memo.setdefault("notified", [])
        title = str(memo.get("title", "备忘事项")).strip() or "备忘事项"
        time_str = str(memo.get("time", "")).strip()

        for m_date in occ_dates:
            if is_memo_done_on(memo, m_date):
                continue
            delta = (m_date - today).days
            m_s = m_date.isoformat()

            if delta == 0:
                parsed_t = parse_memo_time(time_str)
                if parsed_t is not None:
                    due_dt = datetime.datetime(today.year, today.month, today.day, parsed_t[0], parsed_t[1])
                    key = f"time:{m_s} {time_str}"
                    if now >= due_dt and key not in notified:
                        notified.append(key)
                        dirty = True
                        triggered.append({
                            "memo": memo,
                            "stage": "time",
                            "message": f"到点啦：{title}（{time_str}）。尼嘻嘻，我帮你盯着时间呢。",
                        })
                        break
                    soon_key = f"due:{m_s}"
                    if now < due_dt and soon_key not in notified:
                        notified.append(soon_key)
                        dirty = True
                        triggered.append({
                            "memo": memo,
                            "stage": "due",
                            "message": f"今天 {time_str} 有件备忘：「{title}」哦。",
                        })
                        break
                else:
                    key = f"due:{m_s}"
                    if key not in notified:
                        notified.append(key)
                        dirty = True
                        triggered.append({
                            "memo": memo,
                            "stage": "due",
                            "message": f"今天记得「{title}」哦。尼嘻嘻，慢慢处理就好。",
                        })
                        break
            elif 0 < delta <= r_days:
                key = f"soon:{today_s}:{m_s}"
                if key not in notified:
                    notified.append(key)
                    dirty = True
                    triggered.append({
                        "memo": memo,
                        "stage": "soon",
                        "message": f"还有 {delta} 天就是「{title}」啦，先给你轻轻提个醒。",
                    })
                    break
            elif -3 <= delta < 0:
                key = f"overdue:{today_s}:{m_s}"
                if key not in notified:
                    notified.append(key)
                    dirty = True
                    triggered.append({
                        "memo": memo,
                        "stage": "overdue",
                        "message": f"「{title}」好像逾期 {-delta} 天了呢……有空再收尾也可以。",
                    })
                    break

    return triggered, dirty


def get_upcoming_memos(
    memos: list[dict],
    today: datetime.date | None = None,
    horizon_days: int = 14,
) -> list[tuple[int, datetime.date, dict]]:
    """返回未来 horizon_days 内（含逾期 3 天内）未完成的备忘发生日期，按日期升序。"""
    today = today or datetime.date.today()
    start_r = today - datetime.timedelta(days=3)
    end_r = today + datetime.timedelta(days=horizon_days)
    rows: list[tuple[int, datetime.date, dict]] = []
    for m in memos:
        for occ in iter_memo_occurrences(m, start_r, end_r):
            if is_memo_done_on(m, occ):
                continue
            delta = (occ - today).days
            rows.append((delta, occ, m))
    rows.sort(key=lambda x: (x[0], str(x[2].get("time", "99:99"))))
    return rows
