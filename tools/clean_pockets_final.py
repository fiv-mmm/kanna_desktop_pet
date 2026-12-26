# -*- coding: utf-8 -*-
"""精确清理已人工核对的封闭背景空隙。

口径：
- 只处理下方 POCKETS 中列出、已在 pockets_check.png 上核对为「背景空隙」的块；
  鞋口白袜（waitress/idle_chin、waitress/wink、waitress/wave 第一处）已判定为服饰，保留不动。
- 对每个 bbox：取块内近白且不透明像素，若该连通域不与图外透明背景连通，则置为透明。
- 顺带把全透明像素(a==0)的 RGB 清成 0，避免后续导出/半透明叠加时透出白底。
- UI / 图标气泡铭牌本身上的浅色属于设计元素，不做边缘去污。

用法：
    python tools/clean_pockets_final.py          # 仅统计，不改文件
    python tools/clean_pockets_final.py --apply # 就地写回
"""
import os
import sys
import numpy as np
from PIL import Image
from collections import deque

ROOT = r"D:\kanna_desktop_pet\assets"
WHITE_THR = 244
ALPHA_OPAQUE = 250

# 已核对：背景空隙（bbox = x0,y0,x1,y1，闭区间）
POCKETS = {
    r"bunny\read.png":              [[255, 75, 268, 103]],
    r"coat\drag.png":               [[199, 222, 213, 238]],
    r"pink_dress\idle_cat.png":     [[70, 294, 99, 322]],
    r"reaper\drag.png":             [[248, 73, 257, 93]],
    r"roomwear\idle_cat.png":       [[231, 145, 244, 174], [128, 209, 139, 222]],
    r"waitress\wave.png":           [[209, 322, 218, 334]],
}


def connected_to_outside(mask, w, h):
    """mask 中 True 为可通行背景；返回是否存在从四边进入的连通域。"""
    seen = np.zeros((h, w), bool)
    q = deque()
    for x in range(w):
        for y in (0, h - 1):
            if mask[y, x] and not seen[y, x]:
                seen[y, x] = True; q.append((x, y))
    for y in range(h):
        for x in (0, w - 1):
            if mask[y, x] and not seen[y, x]:
                seen[y, x] = True; q.append((x, y))
    while q:
        x, y = q.popleft()
        for dx, dy in ((1,0),(-1,0),(0,1),(0,-1)):
            nx, ny = x+dx, y+dy
            if 0 <= nx < w and 0 <= ny < h and mask[ny, nx] and not seen[ny, nx]:
                seen[ny, nx] = True; q.append((nx, ny))
    return seen


def components_inside(mask, bbox):
    """在 bbox 范围内做 4 邻域连通，返回各连通域像素坐标列表。"""
    x0, y0, x1, y1 = bbox
    sub = mask[y0:y1+1, x0:x1+1]
    h, w = sub.shape
    seen = np.zeros_like(sub, bool)
    out = []
    for sy in range(h):
        for sx in range(w):
            if sub[sy, sx] and not seen[sy, sx]:
                q = deque([(sx, sy)]); seen[sy, sx] = True; comp = []
                while q:
                    cx, cy = q.popleft(); comp.append((cx+x0, cy+y0))
                    for dx, dy in ((1,0),(-1,0),(0,1),(0,-1)):
                        nx, ny = cx+dx, cy+dy
                        if 0 <= nx < w and 0 <= ny < h and sub[ny, nx] and not seen[ny, nx]:
                            seen[ny, nx] = True; q.append((nx, ny))
                out.append(comp)
    return out


def process(path, bboxes, apply):
    im = Image.open(path).convert("RGBA")
    a = np.array(im)
    rgb = a[..., :3]
    al = a[..., 3]
    h, w = al.shape

    # 背景通行：alpha==0
    bg_mask = al == 0
    outside = connected_to_outside(bg_mask, w, h)

    cleared = 0
    for bb in bboxes:
        x0, y0, x1, y1 = bb
        white = (rgb.min(axis=2) >= WHITE_THR) & (al >= ALPHA_OPAQUE)
        for comp in components_inside(white, bb):
            ys = [p[1] for p in comp]; xs = [p[0] for p in comp]
            touches_outside = outside[min(ys):max(ys)+1, min(xs):max(xs)+1].any()
            if touches_outside:
                continue  # 与外部背景连通，属服饰/已连通部分，跳过
            for x, y in comp:
                al[y, x] = 0
                cleared += 1

    # 全透明像素 RGB 清零（避免导出透白）
    transparent = al == 0
    rgb[transparent] = 0

    if apply:
        out = a.copy()
        out[..., :3] = rgb; out[..., 3] = al
        Image.fromarray(out, "RGBA").save(path, optimize=True)
    return cleared


def main():
    apply = "--apply" in sys.argv
    total = 0
    for rel, bboxes in POCKETS.items():
        p = os.path.join(ROOT, rel)
        n = process(p, bboxes, apply)
        total += n
        print(f"{rel}: 清除 {n} 像素")
    print("合计清除:", total, "apply:", apply)


if __name__ == "__main__":
    main()
