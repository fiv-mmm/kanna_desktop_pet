"""栞那桌宠素材「去白底」清理脚本

做两件事：
1. 清除轮廓内部残留的纯白背景块：脖子缝、两腿之间、手臂与身体之间、杯子把手洞等
   —— 判定条件：近纯白 + 完全被不透明像素包围 + 边缘环以深色描边为主 + 形状细长
2. 消除轮廓外缘的白边/白雾：把半透明边缘像素的颜色替换为最近的不透明内部像素颜色
   （alpha 通道完全不动，只修颜色，所以不会改变造型与柔边）

用法：
    python tools/clean_white_bg.py            # 只统计，不改文件
    python tools/clean_white_bg.py --apply    # 就地清理 assets/ 下全部 PNG
"""
import os
import sys
import glob
import json
import numpy as np
from PIL import Image
from collections import deque

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")
WHITE_THR = 244        # 近白阈值（RGB 最小通道）
ALPHA_OPAQUE = 250     # 视为不透明
MIN_AREA = 30          # 残留白块最小面积（像素）
DARK_LUM = 160         # 描边亮度阈值
DARK_FRAC = 0.50       # 环上深色描边占比下限
MAX_THICK = 22         # 残留白块最大半厚度
MAX_AREA = 6000        # 残留白块最大面积（更大的当作服饰本身）


def dilate(m, r=1):
    for _ in range(r):
        p = np.pad(m, 1, mode="constant", constant_values=False)
        m = (p[1:-1, 1:-1] | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:] |
             p[:-2, :-2] | p[:-2, 2:] | p[2:, :-2] | p[2:, 2:])
    return m


def components(mask):
    h, w = mask.shape
    seen = np.zeros((h, w), bool)
    out = []
    for y in range(h):
        row = np.flatnonzero(mask[y] & ~seen[y])
        for x in row:
            if seen[y, x]:
                continue
            q = deque([(y, x)])
            seen[y, x] = True
            pix = []
            while q:
                cy, cx = q.popleft()
                pix.append(cy * w + cx)
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        ny, nx = cy + dy, cx + dx
                        if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not seen[ny, nx]:
                            seen[ny, nx] = True
                            q.append((ny, nx))
            out.append(pix)
    return out


def erode4(m):
    p = np.pad(m, 1, mode="constant", constant_values=False)
    return p[1:-1, 1:-1] & p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]


def find_pockets(rgb, al):
    h, w = al.shape
    lum = rgb.mean(axis=2)
    white = (rgb.min(axis=2) >= WHITE_THR) & (al >= ALPHA_OPAQUE)
    pockets = np.zeros((h, w), bool)
    info = []
    for pix in components(white):
        if len(pix) < MIN_AREA or len(pix) > MAX_AREA:
            continue
        idx = np.array(pix)
        ys, xs = idx // w, idx % w
        m = np.zeros((h, w), bool)
        m[ys, xs] = True
        ring = dilate(m, 2) & ~m
        if ring.sum() == 0:
            continue
        if (al[ring] == 0).any():          # 与外部背景连通 → 本来就已经抠掉了
            continue
        dark = (lum[ring] < DARK_LUM).mean()
        if dark < DARK_FRAC:
            continue
        er = erode4(m)
        thick = 0
        while er.any() and thick < 40:
            thick += 1
            er = erode4(er)
        if thick > MAX_THICK:
            continue
        pockets |= m
        info.append(dict(area=len(pix), dark=round(float(dark), 2), thick=thick,
                         bbox=[int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]))
    return pockets, info


def decontaminate(rgb, al, max_iter=12):
    """把 0<alpha<255 的像素颜色替换为最近的不透明像素颜色（多轮扩张）"""
    h, w = al.shape
    todo = (al > 0) & (al < ALPHA_OPAQUE)
    known = al >= ALPHA_OPAQUE
    if not todo.any() or not known.any():
        return rgb, 0
    n = int(todo.sum())
    color = rgb.astype(np.float32).copy()
    for _ in range(max_iter):
        if not todo.any():
            break
        added = np.zeros_like(known)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dy == 0 and dx == 0:
                    continue
                k = np.roll(np.roll(known, dy, 0), dx, 1)
                c = np.roll(np.roll(color, dy, 0), dx, 1)
                take = todo & k & ~added
                color[take] = c[take]
                added |= take
        todo &= ~added
        known = known | added
    return np.clip(np.rint(color), 0, 255).astype(np.uint8), n


def process(path, dry_run=True):
    im = Image.open(path).convert("RGBA")
    a = np.array(im)
    rgb = a[..., :3].astype(np.int16)
    al = a[..., 3].copy()

    pockets, info = find_pockets(rgb, al)
    al2 = al.copy()
    al2[pockets] = 0
    rgb2, n_semi = decontaminate(rgb, al2)

    out = a.copy()
    out[..., :3] = rgb2
    out[..., 3] = al2
    if not dry_run:
        Image.fromarray(out, "RGBA").save(path, optimize=True)
    return info, int(pockets.sum()), n_semi


def main():
    apply = "--apply" in sys.argv
    files = []
    for d in sorted(os.listdir(ROOT)):
        p = os.path.join(ROOT, d)
        if os.path.isdir(p):
            files += sorted(glob.glob(os.path.join(p, "*.png")))
    report = {}
    total_px = 0
    for f in files:
        info, px, n_semi = process(f, dry_run=not apply)
        total_px += px
        if info:
            report[os.path.relpath(f, ROOT)] = info
    print(json.dumps(report, ensure_ascii=False, indent=1))
    print("命中文件:", len(report), "白块:", sum(len(v) for v in report.values()),
          "清除像素:", total_px, "apply:", apply)


if __name__ == "__main__":
    main()
