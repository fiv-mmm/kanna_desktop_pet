"""陪伴时间与陪伴记录数据层（标准版，JSON 持久化，保存在 exe / pet.py 同级 companion.json）。

记录内容：
- 时间：心跳采样累计「在场」时长、段数、首次/末次时间、最长一次陪伴；跨午夜按本地日期切分。
- 互动：点击摸头次数、听过的台词句数与最后一句台词、一起完成的专注番茄钟次数与分钟数、穿过的服装。
- 记录：当天的小片段（完成番茄钟、手动换装等）与节日/雪天等自动标签。
- 数据全部留在本机，不上传；不做排行，不做断签或每日目标；只在主动打开陪伴手帐时展示。

口径：
- 只记录桌宠「在场」的时间：窗口可见（未隐藏到托盘、未因全屏避让），且键鼠闲置未超过离开阈值（由主程序判断）。
- 心跳采样相邻两次都在场才计入间隔，单次最多计入 MAX_HEARTBEAT_CREDIT 秒；采样中断过久（休眠/卡顿）则断开片段、不补记。
- 兼容最小版（v1）数据文件：缺失的互动/记录字段按空值补齐，保存时升级为 v2。
"""
from __future__ import annotations

import datetime
import json
import os
import time
from pathlib import Path

SCHEMA_VERSION = 2
HEARTBEAT_SECONDS = 15.0        # 主程序采样间隔（秒），仅作说明；实际以主程序 QTimer 为准
MAX_HEARTBEAT_CREDIT = 45.0     # 单次采样最多计入的秒数，防止卡顿把长间隔整段算进来
SESSION_BREAK_SECONDS = 120.0   # 相邻采样间隔超过该值视为采样中断（休眠/卡死），开启新片段且不补记
SAVE_EVERY_HEARTBEATS = 4       # 约每 60 秒落盘一次
HEAT_THRESHOLDS_HOURS = (0.25, 1.0, 3.0, 6.0)  # 热力图阈值：<15 分 / <1 时 / <3 时 / <6 时 / 更多
SNOW_TAG = "雪天"               # 天气为雪时由主程序附带的标签；其余标签视为节日/纪念日
MOMENTS_MAX_PER_DAY = 12
MOMENT_TEXT_MAX = 80
QUOTE_TEXT_MAX = 80
OUTFITS_MAX_PER_DAY = 10
TAGS_MAX_PER_DAY = 6


def empty_companion() -> dict:
    return {"version": SCHEMA_VERSION, "days": {}}


def _empty_day() -> dict:
    return {
        "seconds": 0.0,
        "sessions": 0,
        "first": "",
        "last": "",
        "longest": 0.0,
        "clicks": 0,
        "quotes": 0,
        "pomos": 0,
        "pomo_minutes": 0,
        "outfits": [],
        "tags": [],
        "moments": [],
        "quote_text": "",
    }


def _parse_day(value) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def _nonneg_float(value) -> float:
    try:
        return max(0.0, float(value or 0))
    except (TypeError, ValueError):
        return 0.0


def _nonneg_int(value) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def _clean_text_list(value, limit: int, max_len: int) -> list[str]:
    out: list[str] = []
    if not isinstance(value, list):
        return out
    for item in value:
        text = str(item or "").strip()[:max_len]
        if text and text not in out:
            out.append(text)
        if len(out) >= limit:
            break
    return out


def _clean_moments(value) -> list[dict]:
    out: list[dict] = []
    if not isinstance(value, list):
        return out
    for item in value:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text", "") or "").strip()[:MOMENT_TEXT_MAX]
        if not text:
            continue
        out.append({
            "t": str(item.get("t", "") or "").strip()[:5],
            "kind": str(item.get("kind", "") or "note").strip()[:16],
            "text": text,
        })
        if len(out) >= MOMENTS_MAX_PER_DAY:
            break
    return out


def _normalize_day(raw) -> dict | None:
    """把任意来源的日记录整理成 v2 结构；无有效内容时返回 None。不修改入参。"""
    if not isinstance(raw, dict):
        return None
    rec = _empty_day()
    rec["seconds"] = _nonneg_float(raw.get("seconds"))
    rec["sessions"] = _nonneg_int(raw.get("sessions"))
    rec["first"] = str(raw.get("first", "") or "").strip()[:5]
    rec["last"] = str(raw.get("last", "") or "").strip()[:5]
    rec["longest"] = _nonneg_float(raw.get("longest"))
    rec["clicks"] = _nonneg_int(raw.get("clicks"))
    rec["quotes"] = _nonneg_int(raw.get("quotes"))
    rec["pomos"] = _nonneg_int(raw.get("pomos"))
    rec["pomo_minutes"] = _nonneg_int(raw.get("pomo_minutes"))
    rec["outfits"] = _clean_text_list(raw.get("outfits"), OUTFITS_MAX_PER_DAY, 24)
    rec["tags"] = _clean_text_list(raw.get("tags"), TAGS_MAX_PER_DAY, 16)
    rec["moments"] = _clean_moments(raw.get("moments"))
    rec["quote_text"] = str(raw.get("quote_text", "") or "").strip()[:QUOTE_TEXT_MAX]
    has_content = bool(
        rec["seconds"] > 0
        or rec["sessions"] > 0
        or rec["clicks"] > 0
        or rec["quotes"] > 0
        or rec["pomos"] > 0
        or rec["outfits"]
        or rec["tags"]
        or rec["moments"]
        or rec["quote_text"]
    )
    return rec if has_content else None


def load_companion(path: Path) -> dict:
    """读取 companion.json（兼容 v1 最小版数据）；文件缺失或损坏时返回空数据，不抛异常。"""
    data = empty_companion()
    path = Path(path)
    if not path.exists():
        return data
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return data
    if not isinstance(raw, dict) or not isinstance(raw.get("days"), dict):
        return data
    for iso, item in raw["days"].items():
        day = _parse_day(iso)
        rec = _normalize_day(item)
        if day is None or rec is None:
            continue
        data["days"][day.isoformat()] = rec
    return data


def _serializable(data: dict) -> dict:
    days = {}
    for iso, item in (data.get("days") or {}).items():
        day = _parse_day(iso)
        rec = _normalize_day(item)
        if day is None or rec is None:
            continue
        rec["seconds"] = int(round(rec["seconds"]))
        rec["longest"] = int(round(rec["longest"]))
        if rec["seconds"] <= 0 and not (
            rec["clicks"] or rec["quotes"] or rec["pomos"] or rec["moments"] or rec["outfits"] or rec["tags"]
        ):
            continue
        days[day.isoformat()] = rec
    return {"version": SCHEMA_VERSION, "days": days}


def save_companion(path: Path, data: dict) -> bool:
    """先写临时文件再原子替换，避免写盘途中崩溃留下半截 JSON。"""
    path = Path(path)
    try:
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)
        return True
    except Exception:
        return False


class CompanionTracker:
    """心跳式陪伴计时器 + 互动记录。

    - heartbeat(present, outfit_label, tags)：主程序每 15 秒调用一次；present 为 False 不计时。
    - note_click() / note_quote(text) / note_pomo(minutes) / note_outfit(label)：主程序在真实互动发生时调用。
    """

    def __init__(self, path: Path, now_mono=time.monotonic, now_wall=datetime.datetime.now):
        self.path = Path(path)
        self._now_mono = now_mono
        self._now_wall = now_wall
        self.data = load_companion(self.path)
        self._last_mono: float | None = None
        self._was_present = False
        self._session_total = 0.0       # 当前连续在场片段累计秒数（可跨天）
        self._session_days: set[str] = set()  # 当前片段已计过数的日期（用于按天统计段数）
        self._dirty = 0                 # 尚未落盘的变更次数

    # ---- 采样 ----
    def heartbeat(self, present: bool, outfit_label: str = "", tags: list[str] | None = None) -> None:
        now_mono = float(self._now_mono())
        now_wall = self._now_wall()

        if self._last_mono is None:
            # 首次采样只确立基线，不补记启动前的空白
            self._last_mono = now_mono
            self._was_present = bool(present)
            if present:
                self._begin_session()
            return

        dt = now_mono - self._last_mono
        self._last_mono = now_mono
        now_present = bool(present)

        if dt > SESSION_BREAK_SECONDS:
            # 采样中断过久（休眠 / 卡死）：不补记，并按当前状态重新开始
            self._was_present = False
            self._session_total = 0.0
            self._session_days.clear()

        if now_present and self._was_present and dt > 0:
            self._credit(min(dt, MAX_HEARTBEAT_CREDIT), now_wall)
            self._note_context(now_wall.date(), outfit_label, tags)
            self._dirty += 1
        elif now_present:
            self._begin_session()
        elif self._was_present:
            # 离开：结束当前片段
            self._session_total = 0.0
            self._session_days.clear()

        self._was_present = now_present
        if self._dirty >= SAVE_EVERY_HEARTBEATS:
            self.flush()

    def _begin_session(self) -> None:
        self._session_total = 0.0
        self._session_days.clear()

    def _credit(self, seconds: float, now_wall: datetime.datetime) -> None:
        if seconds <= 0:
            return
        start_wall = now_wall - datetime.timedelta(seconds=seconds)
        if start_wall.date() != now_wall.date():
            # 跨过午夜：按本地日期切成两段分别归日
            midnight = datetime.datetime.combine(now_wall.date(), datetime.time.min)
            before = (midnight - start_wall).total_seconds()
            if before > 0:
                self._credit_part(
                    before,
                    now_wall.date() - datetime.timedelta(days=1),
                    first_wall=start_wall,
                    last_wall=midnight - datetime.timedelta(seconds=1),
                )
            after = seconds - max(0.0, before)
            if after > 0:
                self._credit_part(after, now_wall.date(), first_wall=midnight, last_wall=now_wall)
        else:
            self._credit_part(seconds, now_wall.date(), first_wall=start_wall, last_wall=now_wall)

    def _credit_part(
        self,
        seconds: float,
        day: datetime.date,
        first_wall: datetime.datetime,
        last_wall: datetime.datetime,
    ) -> None:
        if seconds <= 0:
            return
        days = self.data.setdefault("days", {})
        iso = day.isoformat()
        rec = days.get(iso)
        if not isinstance(rec, dict):
            rec = _empty_day()
            days[iso] = rec

        if iso not in self._session_days:
            rec["sessions"] = int(rec.get("sessions", 0) or 0) + 1
            self._session_days.add(iso)
        self._session_total += seconds
        rec["seconds"] = float(rec.get("seconds", 0.0) or 0.0) + seconds
        if not rec.get("first"):
            rec["first"] = first_wall.strftime("%H:%M")
        rec["last"] = last_wall.strftime("%H:%M")
        rec["longest"] = max(float(rec.get("longest", 0.0) or 0.0), self._session_total)

    def _note_context(self, day: datetime.date, outfit_label: str = "", tags: list[str] | None = None) -> None:
        rec = (self.data.get("days") or {}).get(day.isoformat())
        if not isinstance(rec, dict):
            return
        label = str(outfit_label or "").strip()[:24]
        if label:
            outfits = rec.setdefault("outfits", [])
            if isinstance(outfits, list) and label not in outfits and len(outfits) < OUTFITS_MAX_PER_DAY:
                outfits.append(label)
        day_tags = rec.setdefault("tags", [])
        if isinstance(day_tags, list) and tags:
            for tag in tags:
                text = str(tag or "").strip()[:16]
                if text and text not in day_tags and len(day_tags) < TAGS_MAX_PER_DAY:
                    day_tags.append(text)

    # ---- 互动记录 ----
    def _day_record(self, day: datetime.date | None = None) -> dict:
        day = day or self._now_wall().date()
        days = self.data.setdefault("days", {})
        rec = days.get(day.isoformat())
        if not isinstance(rec, dict):
            rec = _empty_day()
            days[day.isoformat()] = rec
        else:
            for key, default in _empty_day().items():
                if key not in rec:
                    rec[key] = default
        return rec

    def _append_moment(self, rec: dict, kind: str, text: str, t: str | None = None) -> None:
        text = str(text or "").strip()[:MOMENT_TEXT_MAX]
        if not text:
            return
        moments = rec.get("moments")
        if not isinstance(moments, list):
            moments = []
            rec["moments"] = moments
        if len(moments) >= MOMENTS_MAX_PER_DAY:
            return
        moment = {"t": (t or self._now_wall().strftime("%H:%M"))[:5], "kind": kind[:16], "text": text}
        if moments and moments[-1].get("t") == moment["t"] and moments[-1].get("text") == moment["text"]:
            return
        moments.append(moment)

    def _mark_dirty(self) -> None:
        self._dirty += 1
        if self._dirty >= SAVE_EVERY_HEARTBEATS:
            self.flush()

    def note_click(self) -> None:
        """桌宠被点了一下（非拖拽）。"""
        rec = self._day_record()
        rec["clicks"] = int(rec.get("clicks", 0) or 0) + 1
        self._mark_dirty()

    def note_quote(self, text: str = "") -> None:
        """悬停小签/台词气泡展示了一句台词；只保留当天最后一句原文。"""
        rec = self._day_record()
        rec["quotes"] = int(rec.get("quotes", 0) or 0) + 1
        line = str(text or "").strip()[:QUOTE_TEXT_MAX]
        if line:
            rec["quote_text"] = line
        self._mark_dirty()

    def note_pomo(self, minutes: int = 25) -> None:
        """一起完成了一轮专注番茄钟。"""
        minutes = max(1, int(round(float(minutes or 1))))
        rec = self._day_record()
        rec["pomos"] = int(rec.get("pomos", 0) or 0) + 1
        rec["pomo_minutes"] = int(rec.get("pomo_minutes", 0) or 0) + minutes
        self._append_moment(rec, "pomo", f"一起完成 {minutes} 分钟专注")
        self._mark_dirty()

    def note_outfit(self, label: str) -> None:
        """手动换上了一套衣服（自动换装不记片段，由心跳采样记录当天穿过的衣服）。"""
        text = str(label or "").strip()[:24]
        if not text:
            return
        rec = self._day_record()
        outfits = rec.setdefault("outfits", [])
        if isinstance(outfits, list) and text not in outfits and len(outfits) < OUTFITS_MAX_PER_DAY:
            outfits.append(text)
        self._append_moment(rec, "outfit", f"换上「{text}」")
        self._mark_dirty()

    # ---- 落盘 / 清空 ----
    def flush(self) -> bool:
        if self._dirty <= 0:
            return True
        ok = save_companion(self.path, _serializable(self.data))
        if ok:
            self._dirty = 0
        return ok

    def clear(self) -> bool:
        """清空全部陪伴记录并立即写盘；仍在场时下一次心跳会开启新的片段。"""
        self.data = empty_companion()
        self._dirty = 0
        self._last_mono = None
        self._was_present = False
        self._session_total = 0.0
        self._session_days.clear()
        return save_companion(self.path, _serializable(self.data))


def day_record(data: dict, day: datetime.date) -> dict | None:
    """返回某一天整理后的记录副本（无记录返回 None）。"""
    days = data.get("days") if isinstance(data, dict) else None
    if not isinstance(days, dict):
        return None
    return _normalize_day(days.get(day.isoformat()))


def day_seconds(data: dict, day: datetime.date) -> float:
    rec = day_record(data, day)
    return rec["seconds"] if rec else 0.0


def summarize(data: dict, today: datetime.date | None = None) -> dict:
    """汇总陪伴数据：今日 / 本周（周一起）/ 本月 / 累计 / 平均 / 最长一次 / 互动总量。"""
    today = today or datetime.date.today()
    week_start = today - datetime.timedelta(days=today.weekday())
    month_start = today.replace(day=1)
    total = 0.0
    active_days = 0
    week_days = 0
    month_days = 0
    today_seconds = 0.0
    week_seconds = 0.0
    month_seconds = 0.0
    longest = 0.0
    longest_date = None
    first_date = None
    total_clicks = 0
    total_quotes = 0
    total_pomos = 0
    total_pomo_minutes = 0
    outfits: list[str] = []
    tags: list[str] = []
    has_snow = False
    has_event = False
    days = data.get("days") if isinstance(data, dict) else None
    if not isinstance(days, dict):
        days = {}
    for iso, raw in days.items():
        day = _parse_day(iso)
        rec = _normalize_day(raw)
        if day is None or rec is None or day > today:
            continue

        # 互动与标签：只要当天有记录就计入
        total_clicks += rec["clicks"]
        total_quotes += rec["quotes"]
        total_pomos += rec["pomos"]
        total_pomo_minutes += rec["pomo_minutes"]
        for item in rec["outfits"]:
            if item not in outfits:
                outfits.append(item)
        for tag in rec["tags"]:
            if tag == SNOW_TAG:
                has_snow = True
            else:
                has_event = True
            if tag not in tags:
                tags.append(tag)

        seconds = rec["seconds"]
        if seconds <= 0:
            continue
        total += seconds
        active_days += 1
        if first_date is None or day < first_date:
            first_date = day
        if day == today:
            today_seconds = seconds
        if week_start <= day:
            week_seconds += seconds
            week_days += 1
        if month_start <= day:
            month_seconds += seconds
            month_days += 1
        if rec["longest"] > longest:
            longest = rec["longest"]
            longest_date = day

    return {
        "today": today,
        "total_seconds": total,
        "active_days": active_days,
        "today_seconds": today_seconds,
        "week_seconds": week_seconds,
        "week_days": week_days,
        "month_seconds": month_seconds,
        "month_days": month_days,
        "avg_seconds": (total / active_days) if active_days else 0.0,
        "longest_seconds": longest,
        "longest_date": longest_date,
        "first_date": first_date,
        "today_record": day_record(data, today),
        "total_clicks": total_clicks,
        "total_quotes": total_quotes,
        "total_pomos": total_pomos,
        "total_pomo_minutes": total_pomo_minutes,
        "outfits": outfits,
        "tags": tags,
        "has_snow": has_snow,
        "has_event": has_event,
    }


def achieved_milestones(summary: dict) -> list[tuple[str, str]]:
    """已达成的小里程碑（长期、柔和、只展示不提醒；不设每日目标与断签）。"""
    s = summary if isinstance(summary, dict) else {}
    active_days = _nonneg_int(s.get("active_days"))
    total = _nonneg_float(s.get("total_seconds"))
    pomos = _nonneg_int(s.get("total_pomos"))
    clicks = _nonneg_int(s.get("total_clicks"))
    checks = [
        ("first_meet", "第一次见面", active_days >= 1),
        ("days_7", "一起走过 7 天", active_days >= 7),
        ("hours_10", "累计 10 小时", total >= 10 * 3600),
        ("first_pomo", "第一个番茄钟", pomos >= 1),
        ("pomo_10", "一起专注 10 次", pomos >= 10),
        ("clicks_100", "100 次摸头", clicks >= 100),
        ("first_snow", "一起看过雪", bool(s.get("has_snow", False))),
        ("first_event", "一起过节日", bool(s.get("has_event", False))),
        ("hours_50", "累计 50 小时", total >= 50 * 3600),
        ("days_30", "一起走过 30 天", active_days >= 30),
        ("hours_100", "累计 100 小时", total >= 100 * 3600),
    ]
    return [(key, label) for key, label, ok in checks if ok]


def month_summary(data: dict, year: int, month: int, today: datetime.date | None = None) -> dict:
    """某个月的陪伴汇总（不含未来日期），用于月报小记。"""
    today = today or datetime.date.today()
    days_count = 0
    seconds = 0.0
    sessions = 0
    longest = 0.0
    longest_date = None
    clicks = quotes = pomos = pomo_minutes = 0
    outfits: list[str] = []
    tags: list[str] = []
    days = data.get("days") if isinstance(data, dict) else None
    if not isinstance(days, dict):
        days = {}
    for iso, raw in days.items():
        d = _parse_day(iso)
        rec = _normalize_day(raw)
        if d is None or rec is None or d.year != year or d.month != month or d > today:
            continue
        clicks += rec["clicks"]
        quotes += rec["quotes"]
        pomos += rec["pomos"]
        pomo_minutes += rec["pomo_minutes"]
        for item in rec["outfits"]:
            if item not in outfits:
                outfits.append(item)
        for tag in rec["tags"]:
            if tag not in tags:
                tags.append(tag)
        if rec["seconds"] <= 0:
            continue
        days_count += 1
        seconds += rec["seconds"]
        sessions += rec["sessions"]
        if rec["longest"] > longest:
            longest = rec["longest"]
            longest_date = d
    return {
        "year": year,
        "month": month,
        "days": days_count,
        "seconds": seconds,
        "sessions": sessions,
        "longest_seconds": longest,
        "longest_date": longest_date,
        "clicks": clicks,
        "quotes": quotes,
        "pomos": pomos,
        "pomo_minutes": pomo_minutes,
        "outfits": outfits,
        "tags": tags,
        "has_snow": SNOW_TAG in tags,
        "has_event": any(t != SNOW_TAG for t in tags),
    }


def monthly_note(data: dict, year: int, month: int, today: datetime.date | None = None) -> str:
    """根据当月数据自动拼出的月报小记（模板文字，不调用 AI）。"""
    ms = month_summary(data, year, month, today)
    if ms["days"] <= 0 and not (ms["clicks"] or ms["quotes"] or ms["pomos"]):
        return "这个月还没有见面记录。等下一次她悄悄出现在屏幕角落，再慢慢写。"
    sentences: list[str] = []
    if ms["days"] > 0:
        head = f"{month} 月，我们见了 {ms['days']} 天，一起待了 {format_duration(ms['seconds'])}。"
        ld = ms["longest_date"]
        if ms["longest_seconds"] > 0 and ld is not None:
            head += f"最长的一次是 {ld.month} 月 {ld.day} 日，{format_duration(ms['longest_seconds'])}。"
        sentences.append(head)
    extras: list[str] = []
    if ms["pomos"] > 0:
        extras.append(f"一起完成了 {ms['pomos']} 个番茄钟")
    if ms["clicks"] > 0:
        extras.append(f"你摸了 {ms['clicks']} 次头")
    if ms["quotes"] > 0:
        extras.append(f"听她说了 {ms['quotes']} 句台词")
    if ms["outfits"]:
        extras.append(f"换过 {len(ms['outfits'])} 套衣服")
    events = [t for t in ms["tags"] if t != SNOW_TAG]
    if ms["has_snow"]:
        extras.append("一起看过雪")
    if events:
        extras.append("一起度过了" + "、".join(events[:3]))
    if extras:
        sentences.append("；".join(extras) + "。")
    sentences.append("这些都被安静地收着。")
    return "".join(sentences)


def format_duration(seconds: float) -> str:
    """完整时长文案：'0 分钟' / '不到 1 分钟' / '45 分钟' / '3 小时 05 分'。"""
    total = int(round(max(0.0, float(seconds or 0.0))))
    if total <= 0:
        return "0 分钟"
    if total < 60:
        return "不到 1 分钟"
    hours, mins = divmod(total // 60, 60)
    if hours <= 0:
        return f"{mins} 分钟"
    if mins == 0:
        return f"{hours} 小时"
    return f"{hours} 小时 {mins} 分"


def format_short_duration(seconds: float) -> str:
    """热力图格子内的紧凑文案：'' / '<1分' / '45分' / '2时05分'。"""
    total = int(round(max(0.0, float(seconds or 0.0))))
    if total <= 0:
        return ""
    minutes = total // 60
    if minutes < 1:
        return "<1分"
    hours, mins = divmod(minutes, 60)
    if hours <= 0:
        return f"{mins}分"
    if mins == 0:
        return f"{hours}时"
    return f"{hours}时{mins:02d}分"


def heat_level(seconds: float) -> int:
    """0=无记录，1..5 按时长递增。"""
    hours = max(0.0, float(seconds or 0.0)) / 3600.0
    if hours <= 0:
        return 0
    level = 1
    for threshold in HEAT_THRESHOLDS_HOURS:
        if hours >= threshold:
            level += 1
    return min(level, len(HEAT_THRESHOLDS_HOURS) + 1)
