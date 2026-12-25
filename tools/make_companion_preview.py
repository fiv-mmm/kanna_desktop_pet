"""用真实的 CompanionDialog 渲染一张「陪伴手帐」样例图（标准版）。

用法（需要 PyQt6；无显示环境会自动使用 offscreen 平台）：
    python tools/make_companion_preview.py
    python tools/make_companion_preview.py --date 2026-12-25 --out docs/previews/companion_book_sample.png

样例数据只存在于临时文件，不会读写程序真实使用的 companion.json。
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication  # noqa: E402

from companion_dialog import CompanionDialog  # noqa: E402
from companion_store import CompanionTracker  # noqa: E402
from ui_theme import init_app_font  # noqa: E402

DEFAULT_DATE = datetime.date(2026, 12, 25)
DEFAULT_OUT = ROOT / "docs" / "previews" / "companion_book_sample.png"

# (days_ago, 秒数, 段数, 首次, 末次, 最长一段, 摸头, 台词, 番茄钟数, 穿过的衣服, 标签, 最后一句台词, 片段)
SAMPLE_DAYS = [
    (0, 5400, 3, "09:00", "12:00", 2700, 5, 2, 1, ["冬日圣诞星光斗篷"], ["圣诞节"],
     "今天也辛苦了，记得早点休息哦，尼嘻嘻。",
     [("09:00", "first", "今天第一次见面"),
      ("09:42", "outfit", "换上「冬日圣诞星光斗篷」"),
      ("10:15", "pomo", "一起完成 25 分钟专注")]),
    (1, 11100, 3, "10:00", "16:00", 5100, 7, 3, 1, ["冬日圣诞星光斗篷"], [], "",
     [("14:20", "pomo", "一起完成 25 分钟专注")]),
    (2, 5400, 2, "09:30", "11:30", 3600, 3, 1, 1, ["咖啡馆侍应生服"], [], "",
     [("10:05", "pomo", "一起完成 25 分钟专注")]),
    (3, 8400, 3, "09:00", "12:00", 4200, 6, 2, 0, ["咖啡馆侍应生服"], [], "", []),
    (4, 6900, 2, "09:00", "11:30", 4800, 4, 2, 1, ["咖啡馆侍应生服"], [], "",
     [("09:50", "pomo", "一起完成 25 分钟专注")]),
    (5, 18720, 4, "11:00", "19:30", 7800, 11, 4, 0, ["私服＋驼色大衣"], [], "", []),
    (6, 23400, 5, "10:00", "21:00", 7200, 14, 5, 1, ["粉白条纹家居服", "粉色私服"], [], "",
     [("16:10", "pomo", "一起完成 25 分钟专注")]),
    (7, 13200, 4, "09:00", "15:00", 4800, 9, 3, 2, ["咖啡馆侍应生服", "粉色私服"], [], "",
     [("10:00", "pomo", "一起完成 25 分钟专注"),
      ("11:00", "pomo", "一起完成 25 分钟专注")]),
    (8, 6000, 2, "09:00", "11:00", 4200, 2, 1, 0, ["咖啡馆侍应生服"], [], "", []),
    (9, 9300, 3, "09:00", "12:30", 3900, 5, 2, 1, ["咖啡馆侍应生服"], [], "",
     [("10:30", "pomo", "一起完成 25 分钟专注")]),
    (10, 7800, 2, "09:00", "11:30", 4800, 3, 1, 0, ["咖啡馆侍应生服"], [], "", []),
    (11, 12600, 3, "12:30", "18:00", 5400, 8, 2, 0, ["粉色私服"], [], "", []),
    (12, 18000, 4, "10:00", "19:00", 7200, 12, 5, 2, ["冬日圣诞星光斗篷", "粉白条纹家居服"], ["雪天"], "",
     [("11:00", "pomo", "一起完成 25 分钟专注"),
      ("15:30", "pomo", "一起完成 25 分钟专注"),
      ("16:40", "outfit", "换上「冬日圣诞星光斗篷」")]),
    (13, 10800, 3, "09:00", "13:00", 5400, 6, 2, 2, ["私服＋驼色大衣"], ["雪天"], "",
     [("10:00", "pomo", "一起完成 25 分钟专注"),
      ("11:00", "pomo", "一起完成 25 分钟专注")]),
    (14, 4500, 2, "09:30", "11:10", 2700, 3, 1, 0, ["私服＋驼色大衣"], [], "", []),
    (15, 8400, 3, "09:00", "12:00", 3600, 4, 1, 1, ["咖啡馆侍应生服"], [], "",
     [("10:10", "pomo", "一起完成 25 分钟专注")]),
    (16, 6600, 2, "09:00", "11:20", 4500, 2, 1, 0, ["咖啡馆侍应生服"], [], "", []),
    (17, 11700, 3, "13:00", "17:30", 5100, 7, 3, 0, ["粉色私服"], [], "", []),
    (18, 16200, 4, "10:00", "18:00", 6000, 9, 4, 1, ["粉白条纹家居服", "粉色私服"], ["雪天"], "",
     [("15:20", "pomo", "一起完成 25 分钟专注")]),
    (19, 9000, 3, "09:05", "12:10", 4800, 6, 2, 2, ["咖啡馆侍应生服", "宽松白衬衫"], [], "",
     [("10:00", "pomo", "一起完成 25 分钟专注"),
      ("11:00", "pomo", "一起完成 25 分钟专注")]),
    (20, 7200, 3, "09:00", "12:30", 3600, 5, 2, 0, ["咖啡馆侍应生服"], [], "", []),
    (21, 5400, 2, "09:12", "11:00", 3300, 3, 1, 0, ["咖啡馆侍应生服"], [], "", []),
    (22, 1500, 1, "22:10", "22:35", 1500, 1, 1, 0, ["冬日圣诞星光斗篷"], [], "", []),
]


def build_sample_data(today: datetime.date) -> dict:
    days: dict[str, dict] = {}
    for (days_ago, seconds, sessions, first, last, longest, clicks, quotes,
         pomos, outfits, tags, quote_text, moments) in SAMPLE_DAYS:
        d = today - datetime.timedelta(days=days_ago)
        if d.year != today.year or d.month != today.month:
            continue
        days[d.isoformat()] = {
            "seconds": seconds,
            "sessions": sessions,
            "first": first,
            "last": last,
            "longest": longest,
            "clicks": clicks,
            "quotes": quotes,
            "pomos": pomos,
            "pomo_minutes": pomos * 25,
            "outfits": list(outfits),
            "tags": list(tags),
            "moments": [{"t": t, "kind": kind, "text": text} for t, kind, text in moments],
            "quote_text": quote_text,
        }
    return {"version": 2, "days": days}


def render_preview(today: datetime.date, out: Path) -> Path:
    app = QApplication.instance() or QApplication(sys.argv[:1])
    init_app_font(app)
    with tempfile.TemporaryDirectory(prefix="companion_preview_") as tmp:
        data_path = Path(tmp) / "companion.json"
        data_path.write_text(
            json.dumps(build_sample_data(today), ensure_ascii=False), encoding="utf-8"
        )
        dialog = CompanionDialog(CompanionTracker(data_path), today=today)
        dialog.show()
        app.processEvents()
        out.parent.mkdir(parents=True, exist_ok=True)
        if not dialog.grab().save(str(out)):
            dialog.close()
            raise RuntimeError(f"无法保存样例图：{out}")
        dialog.close()
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="渲染陪伴手帐样例图")
    parser.add_argument("--date", default=DEFAULT_DATE.isoformat(), help="样例锚定日期 YYYY-MM-DD（默认 2026-12-25）")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="输出 PNG 路径")
    args = parser.parse_args()
    try:
        today = datetime.date.fromisoformat(args.date)
    except ValueError:
        parser.error("--date 需要 YYYY-MM-DD 格式")
        return 2
    out = render_preview(today, Path(args.out)).resolve()
    print(f"preview saved: {out} ({out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
