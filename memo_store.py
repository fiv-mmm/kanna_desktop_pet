"""
备忘录与临期/到期提醒数据层（JSON 持久化，保存在 exe / pet.py 同级 memos.json）。
"""
from __future__ import annotations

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

CATEGORY_COLORS = {
    "日常": "#8faed4",
    "工作": "#d8a9ba",
    "纪念": "#c4a3e6",
    "重要": "#e8b474",
}

CATEGORIES = list(CATEGORY_COLORS.keys())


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
) -> dict:
    return {
        "id": uuid.uuid4().hex[:10],
        "date": date_str,  # YYYY-MM-DD
        "time": time_str.strip(),  # HH:MM or ""
        "title": title.strip(),
        "note": note.strip(),
        "category": category if category in CATEGORY_COLORS else "日常",
        "remind_days_before": int(remind_days_before),
        "done": False,
        "notified": [],  # e.g. ["soon:2026-12-23", "due:2026-12-24", "time:2026-12-24 14:30"]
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
    year_s = str(target_date.year)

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
    检查需要触发的提醒（每个阶段只提醒一次，温和不吵闹）。
    返回: (触发的提醒列表 [{memo, stage, message}], 是否有修改 notified)
    stage: "time" | "due" | "soon" | "overdue"
    """
    now = now or datetime.datetime.now()
    today = now.date()
    today_s = today.isoformat()
    triggered: list[dict] = []
    dirty = False

    for memo in memos:
        if memo.get("done"):
            continue
        r_days = int(memo.get("remind_days_before", 1))
        if r_days < 0:
            continue
        m_date = parse_memo_date(str(memo.get("date", "")))
        if m_date is None:
            continue

        notified = memo.setdefault("notified", [])
        delta = (m_date - today).days
        title = str(memo.get("title", "备忘事项")).strip() or "备忘事项"
        time_str = str(memo.get("time", "")).strip()

        if delta == 0:
            parsed_t = parse_memo_time(time_str)
            if parsed_t is not None:
                due_dt = datetime.datetime(today.year, today.month, today.day, parsed_t[0], parsed_t[1])
                key = f"time:{today_s} {time_str}"
                if now >= due_dt and key not in notified:
                    notified.append(key)
                    dirty = True
                    triggered.append({
                        "memo": memo,
                        "stage": "time",
                        "message": f"到点啦：{title}（{time_str}）。尼嘻嘻，我帮你盯着时间呢。",
                    })
                    continue
                # 当天提前提醒（尚未到具体时间）
                soon_key = f"due:{today_s}"
                if now < due_dt and soon_key not in notified:
                    notified.append(soon_key)
                    dirty = True
                    triggered.append({
                        "memo": memo,
                        "stage": "due",
                        "message": f"今天 {time_str} 有件备忘：「{title}」哦。",
                    })
            else:
                key = f"due:{today_s}"
                if key not in notified:
                    notified.append(key)
                    dirty = True
                    triggered.append({
                        "memo": memo,
                        "stage": "due",
                        "message": f"今天记得「{title}」哦。尼嘻嘻，慢慢处理就好。",
                    })
        elif 0 < delta <= r_days:
            key = f"soon:{today_s}:{delta}"
            if key not in notified:
                notified.append(key)
                dirty = True
                triggered.append({
                    "memo": memo,
                    "stage": "soon",
                    "message": f"还有 {delta} 天就是「{title}」啦，先给你轻轻提个醒。",
                })
        elif delta < 0 and delta >= -3:
            key = f"overdue:{today_s}"
            if key not in notified:
                notified.append(key)
                dirty = True
                triggered.append({
                    "memo": memo,
                    "stage": "overdue",
                    "message": f"「{title}」好像逾期 {-delta} 天了呢……有空再收尾也可以。",
                })

    return triggered, dirty


def get_upcoming_memos(memos: list[dict], today: datetime.date | None = None, horizon_days: int = 14) -> list[tuple[int, dict]]:
    """返回未来 horizon_days 内（含逾期 3 天内）未完成的备忘，按日期升序。"""
    today = today or datetime.date.today()
    rows: list[tuple[int, dict]] = []
    for m in memos:
        if m.get("done"):
            continue
        md = parse_memo_date(str(m.get("date", "")))
        if md is None:
            continue
        delta = (md - today).days
        if -3 <= delta <= horizon_days:
            rows.append((delta, m))
    rows.sort(key=lambda x: (x[0], str(x[1].get("time", "99:99"))))
    return rows
