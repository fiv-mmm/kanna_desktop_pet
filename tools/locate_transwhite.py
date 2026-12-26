# -*- coding: utf-8 -*-
"""定位 alpha=0 但 RGB 仍近白的像素位置，判断是边缘残留还是内部封闭白底。"""
import os
from PIL import Image

ROOT = r"D:\kanna_desktop_pet\assets"
TARGETS = [
    r"swimwear\idle_float.png",
    r"reaper\peek_screen.png",
    r"pink_dress\idle_cat.png",
    r"xmas\idle_star.png",
    r"reaper\stretch.png",
    r"mikado\peek_cup.png",
]

for rel in TARGETS:
    p = os.path.join(ROOT, rel)
    im = Image.open(p).convert("RGBA")
    w, h = im.size
    px = im.load()
    # 统计完全透明近白像素的位置分布：按象限/是否连通到图边
    transparent_white = []
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if a == 0 and r >= 245 and g >= 245 and b >= 245:
                transparent_white.append((x, y))
    if not transparent_white:
        print(rel, "无透区白")
        continue
    xs = [p[0] for p in transparent_white]
    ys = [p[1] for p in transparent_white]
    edge = sum(1 for x, y in transparent_white if x < 3 or y < 3 or x > w - 4 or y > h - 4)
    print(f"{rel}: 透区白 {len(transparent_white)}  包围盒 x[{min(xs)},{max(xs)}] y[{min(ys)},{max(ys)}] 贴边 {edge}  尺寸 {w}x{h}")
