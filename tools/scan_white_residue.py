# -*- coding: utf-8 -*-
"""扫描 assets 下素材图的白底残留情况。

判定口径（仅做诊断，不改图）：
- 无 alpha：整图视为白底嫌疑。
- 有 alpha：统计半透明/透明区域内的近白像素，以及边缘白晕。
- 近白：RGB 三通道均 >= 245（白晕/白底残留）；同时记录 >= 235 的宽松档。
"""
import os
from collections import deque
from PIL import Image

ROOT = r"D:\kanna_desktop_pet\assets"
EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def analyze(path):
    img = Image.open(path)
    has_alpha = img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)
    rgba = img.convert("RGBA")
    w, h = rgba.size
    px = rgba.load()

    opaque = semi = transparent = 0
    white_opaque = white_semi = white_trans = 0
    # 近白阈值
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            near_white = r >= 245 and g >= 245 and b >= 245
            if a == 0:
                transparent += 1
                if near_white:
                    white_trans += 1
            elif a < 255:
                semi += 1
                if near_white:
                    white_semi += 1
            else:
                opaque += 1
                if near_white:
                    white_opaque += 1

    # 边缘白晕：与完全透明像素相邻的不透明/半透明近白像素
    edge_white = 0
    if has_alpha:
        for y in range(h):
            for x in range(w):
                r, g, b, a = px[x, y]
                if a == 0:
                    continue
                if not (r >= 245 and g >= 245 and b >= 245):
                    continue
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < w and 0 <= ny < h and px[nx, ny][3] == 0:
                        edge_white += 1
                        break

    total = w * h
    return {
        "size": (w, h),
        "alpha": has_alpha,
        "opaque": opaque,
        "semi": semi,
        "transparent": transparent,
        "white_opaque": white_opaque,
        "white_semi": white_semi,
        "white_trans": white_trans,
        "edge_white": edge_white,
        "total": total,
    }


def main():
    rows = []
    for dirpath, _, files in os.walk(ROOT):
        for f in files:
            ext = os.path.splitext(f)[1].lower()
            if ext not in EXTS:
                continue
            p = os.path.join(dirpath, f)
            try:
                info = analyze(p)
            except Exception as e:
                rows.append((p, None, str(e)))
                continue
            rows.append((p, info, None))

    # 按问题严重度排序：无 alpha > 边缘白晕 > 半透明近白 > 透明区近白
    def score(item):
        _, info, err = item
        if err or info is None:
            return -1
        if not info["alpha"]:
            return 1_000_000
        return (info["edge_white"] * 100 + info["white_semi"] * 10 + info["white_trans"])

    rows.sort(key=score, reverse=True)

    print(f"{'相对路径':<55} {'alpha':<6} {'边白':>5} {'半透白':>6} {'透区白':>6} {'不透白':>6}")
    print("-" * 95)
    for p, info, err in rows:
        rel = os.path.relpath(p, ROOT)
        if err:
            print(f"{rel:<55} ERR {err}")
            continue
        flag = "" if info["alpha"] else "  [无通道!]"
        print(f"{rel:<55} {str(info['alpha']):<6} {info['edge_white']:>5} "
              f"{info['white_semi']:>6} {info['white_trans']:>6} {info['white_opaque']:>6}{flag}")


if __name__ == "__main__":
    main()
