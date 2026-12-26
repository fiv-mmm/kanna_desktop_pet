# -*- coding: utf-8 -*-
"""背景连通域分析：从图边泛洪，区分【外围背景】与【主体内部封闭区域】。

对每张 PNG 输出：
- 外围背景近白像素（应抠除的白边/白晕/残留白底）
- 主体内部 alpha=0 近白像素（封闭空隙，谨慎处理）
- 内部是否存在整块不透明白色背景（与主体颜色不符）
"""
import os
from collections import deque
from PIL import Image

ROOT = r"D:\kanna_desktop_pet\assets"
EXTS = {".png", ".webp"}


def flood(mask, w, h):
    """mask: True 表示可进入（背景侧）。返回从四边连通到的集合 bool 矩阵。"""
    seen = [[False] * w for _ in range(h)]
    q = deque()
    for x in range(w):
        for y in (0, h - 1):
            if mask[y][x] and not seen[y][x]:
                seen[y][x] = True; q.append((x, y))
    for y in range(h):
        for x in (0, w - 1):
            if mask[y][x] and not seen[y][x]:
                seen[y][x] = True; q.append((x, y))
    while q:
        x, y = q.popleft()
        for dx, dy in ((1,0),(-1,0),(0,1),(0,-1)):
            nx, ny = x+dx, y+dy
            if 0 <= nx < w and 0 <= ny < h and mask[ny][nx] and not seen[ny][nx]:
                seen[ny][nx] = True; q.append((nx, ny))
    return seen


def analyze(path):
    im = Image.open(path).convert("RGBA")
    w, h = im.size
    px = im.load()
    # 背景侧：alpha==0，或近白半透明（白晕边缘）
    bg_mask = [[False] * w for _ in range(h)]
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            near_white = r >= 240 and g >= 240 and b >= 240
            if a == 0 or (a < 255 and near_white):
                bg_mask[y][x] = True
    bg = flood(bg_mask, w, h)

    outer_white = inner_transwhite = inner_white_opaque = 0
    inner_white_boxes = []
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            near_white = r >= 245 and g >= 245 and b >= 245
            if not near_white:
                continue
            if bg[y][x]:
                outer_white += 1
            elif a == 0:
                inner_transwhite += 1
            else:
                inner_white_opaque += 1
    return dict(size=(w, h), outer=outer_white, inner_trans=inner_transwhite,
                inner_opaque_white=inner_white_opaque)


def main():
    rows = []
    for dp, _, fs in os.walk(ROOT):
        for f in fs:
            if os.path.splitext(f)[1].lower() not in EXTS:
                continue
            p = os.path.join(dp, f)
            try:
                rows.append((os.path.relpath(p, ROOT), analyze(p)))
            except Exception as e:
                rows.append((os.path.relpath(p, ROOT), {"err": str(e)}))

    def score(r):
        i = r[1]
        if "err" in i: return -1
        return i["outer"] * 10 + i["inner_trans"] + i["inner_opaque_white"]
    rows.sort(key=score, reverse=True)

    print(f"{'路径':<42} {'外围白':>7} {'内部透白':>8} {'内部不透白':>9}")
    print("-" * 72)
    for rel, i in rows:
        if "err" in i:
            print(rel, "ERR", i["err"]); continue
        print(f"{rel:<42} {i['outer']:>7} {i['inner_trans']:>8} {i['inner_opaque_white']:>9}")


if __name__ == "__main__":
    main()
