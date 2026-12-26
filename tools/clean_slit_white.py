# -*- coding: utf-8 -*-
"""清理发丝 / 衣物缝隙里残留的白底小块（去白底补漏）。

上一轮 clean_white_bg.py 已清掉较大的封闭白块，clean_pockets_final.py 人工核对了 6 处大空隙；
本脚本处理剩下「发丝缝隙、衣物与身体夹缝」中的细小白色残留：

  第一类（主口径）：近白不透明小块，不与外部透明背景连通，
      且外围环带同时有透明像素（>=10%）与深色线稿（>=25%）——即缝隙里的白底；
  第二类（完全封闭）：被发丝完全包围、仅极少量邻接透明的封闭白块
      （邻接透明 >0，深色环 >=40%，白色环 <=25%，排除白色衣物内部）。

人工核验后判定为「服饰本身」的白色（袖口、领口、鞋扣、雨衣、白衬衫等）列入 EXCLUDE 保留。

清理动作：
  - 命中的白块像素置为完全透明 (0, 0, 0, 0)；
  - 紧贴白块的半透明近白过渡像素一并清掉，避免残留白雾；
  - 顺带把全透明像素 (a==0) 的 RGB 归零，保证任何缩放/合成路径都不会透出白底。

用法：
    python tools/clean_slit_white.py            # 只统计，不改文件
    python tools/clean_slit_white.py --apply    # 就地清理（先备份到 assets_backup_20261226_slit/）
"""
import os
import sys
import shutil
import numpy as np
from PIL import Image
from collections import deque

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.join(BASE, "assets")
BACKUP_ROOT = os.path.join(BASE, "assets_backup_20261226_slit")
OUTFITS = [
    "waitress", "reaper", "coat", "pink_dress", "roomwear", "white_shirt",
    "bunny", "qipao", "raincoat", "swimwear", "xmas", "yukata",
]

WHITE_MIN = 236        # 近白：RGB 最小通道下限
WHITE_SAT = 14         # 近白：三通道最大差值
ALPHA_SOLID = 180      # 视为不透明
ALPHA_TRANS = 16       # 视为透明
MIN_AREA, MAX_AREA = 3, 500

# 人工核验后保留的服饰白色块（outfit/file -> [x0, y0, x1, y1]）
EXCLUDE = {
    "bunny/read.png": [[173, 214, 175, 215], [170, 207, 173, 213]],
    "bunny/yawn.png": [
        [257, 145, 263, 151], [171, 222, 173, 224], [252, 153, 264, 164],
        [261, 160, 265, 164], [264, 153, 265, 154],
    ],
    "bunny/idle_butterfly.png": [[193, 209, 196, 212]],
    "bunny/idle_paws.png": [[211, 253, 215, 259]],
    "bunny/wave.png": [[181, 211, 185, 214], [93, 212, 108, 229]],
    "bunny/drag.png": [[225, 209, 229, 212]],
    "bunny/idle_coffee.png": [[173, 262, 173, 265]],
    "waitress/wave.png": [[211, 326, 213, 329]],
    "coat/drag.png": [[214, 237, 221, 246]],
    "qipao/idle_tea.png": [[116, 215, 141, 217]],
    "raincoat/idle_butterfly.png": [[137, 262, 144, 265]],
    "raincoat/wave.png": [[86, 211, 106, 242]],
    "reaper/drag.png": [[252, 75, 259, 114]],
    "reaper/happy.png": [[143, 286, 147, 288], [194, 315, 197, 317]],
    "reaper/sleepy_rub.png": [[248, 294, 250, 295]],
    "white_shirt/drag.png": [[133, 271, 134, 277]],
}


def dilate(mask, r=1):
    for _ in range(r):
        p = np.pad(mask, 1, mode="constant", constant_values=False)
        mask = (
            p[1:-1, 1:-1] | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
            | p[:-2, :-2] | p[:-2, 2:] | p[2:, :-2] | p[2:, 2:]
        )
    return mask


def components(mask):
    h, w = mask.shape
    seen = np.zeros((h, w), bool)
    out = []
    for y in range(h):
        for x in np.flatnonzero(mask[y] & ~seen[y]):
            if seen[y, x]:
                continue
            q = deque([(y, x)])
            seen[y, x] = True
            comp = []
            while q:
                cy, cx = q.popleft()
                comp.append((cy, cx))
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        ny, nx = cy + dy, cx + dx
                        if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not seen[ny, nx]:
                            seen[ny, nx] = True
                            q.append((ny, nx))
            out.append(comp)
    return out


def outside_reach(trans):
    """从四边泛洪，返回与图外透明背景连通的透明像素。"""
    h, w = trans.shape
    reach = np.zeros((h, w), bool)
    q = deque()
    for x in range(w):
        for y in (0, h - 1):
            if trans[y, x] and not reach[y, x]:
                reach[y, x] = True
                q.append((y, x))
    for y in range(h):
        for x in (0, w - 1):
            if trans[y, x] and not reach[y, x]:
                reach[y, x] = True
                q.append((y, x))
    while q:
        cy, cx = q.popleft()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ny, nx = cy + dy, cx + dx
            if 0 <= ny < h and 0 <= nx < w and trans[ny, nx] and not reach[ny, nx]:
                reach[ny, nx] = True
                q.append((ny, nx))
    return reach


def is_excluded(rel, bbox):
    for ex in EXCLUDE.get(rel, []):
        if abs(ex[0] - bbox[0]) <= 1 and abs(ex[1] - bbox[1]) <= 1 and abs(ex[2] - bbox[2]) <= 1 and abs(ex[3] - bbox[3]) <= 1:
            return True
    return False


def find_targets(rgba):
    """返回 (目标掩码, 命中块信息列表)。"""
    rgb = rgba[..., :3].astype(int)
    al = rgba[..., 3]
    h, w = al.shape
    white = (
        (rgb.min(axis=2) >= WHITE_MIN)
        & (rgb.max(axis=2) - rgb.min(axis=2) <= WHITE_SAT)
        & (al >= ALPHA_SOLID)
    )
    trans = al <= ALPHA_TRANS
    touch = dilate(outside_reach(trans), 2)

    target = np.zeros((h, w), bool)
    hits = []
    for comp in components(white):
        n = len(comp)
        if n < MIN_AREA or n > MAX_AREA:
            continue
        if any(touch[y, x] for y, x in comp):
            continue  # 与外部背景连通：本来就已经是透明的
        ys = [y for y, x in comp]
        xs = [x for y, x in comp]
        bbox = [int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))]
        m = np.zeros((h, w), bool)
        m[ys, xs] = True
        ring = dilate(m, 2) & ~m
        ring_lum = rgb[ring].mean(axis=1)
        rd = float((ring_lum < 150).mean())
        rt = float((al[ring] <= ALPHA_TRANS).mean())
        rw = float((rgb[ring].min(axis=1) >= 225).mean())
        type1 = rt >= 0.10 and rd >= 0.25
        type2 = (not type1) and rt > 0.0 and rd >= 0.40 and rw <= 0.25
        if not (type1 or type2):
            continue
        hits.append({"n": n, "bbox": bbox, "rt": round(rt, 2), "rd": round(rd, 2), "pix": (ys, xs)})
        target |= m
    return target, hits


def find_debris(rgba):
    """检测主体之外的孤立残留：发梢外缘的白点，以及轮廓外的块状浅色碎屑。

    只处理 alpha>=40 的非主体小连通域：
      - 小点：<=6 像素、中性近白、最大 alpha>=80（发丝外缘残留白点/白雾）；
      - 块状碎屑：7~60 像素、bbox 填充率>=0.45、平均亮度>=140（排除细线状蒸汽/动态线）。
    星芒（偏黄）等彩色设计元素不命中。
    """
    rgb = rgba[..., :3].astype(int)
    al = rgba[..., 3]
    h, w = al.shape
    comps = components(al >= 40)
    target = np.zeros((h, w), bool)
    hits = []
    if len(comps) <= 1:
        return target, hits
    comps.sort(key=len, reverse=True)
    for comp in comps[1:]:
        n = len(comp)
        if n > 60:
            continue
        ys = [y for y, x in comp]
        xs = [x for y, x in comp]
        vals = rgb[ys, xs]
        mn = int(vals.min())
        sat_max = int((vals.max(axis=1) - vals.min(axis=1)).max())
        mean_lum = float(vals.mean())
        maxal = int(al[ys, xs].max())
        bbox = [int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))]
        bw = bbox[2] - bbox[0] + 1
        bh = bbox[3] - bbox[1] + 1
        fill = n / float(bw * bh)
        small_white = n <= 6 and mn >= 232 and sat_max <= 12 and maxal >= 80
        clump = 7 <= n <= 60 and fill >= 0.45 and mean_lum >= 140
        if not (small_white or clump):
            continue
        for y, x in comp:
            target[y, x] = True
        hits.append({
            "n": n, "bbox": bbox, "rt": 0.0, "rd": 0.0, "pix": (ys, xs),
            "kind": "dot" if small_white else "clump",
        })
    return target, hits


def clean_file(path, rel, apply=False):
    im = Image.open(path).convert("RGBA")
    arr = np.array(im)
    _, hits = find_targets(arr)
    hits = [h for h in hits if not is_excluded(rel, h["bbox"])]
    _, debris = find_debris(arr)
    debris = [h for h in debris if not is_excluded(rel, h["bbox"])]
    hits = hits + debris
    if not hits:
        return 0, 0
    keep_mask = np.zeros(arr.shape[:2], bool)
    for h in hits:
        ys, xs = h["pix"]
        keep_mask[ys, xs] = True
    if not keep_mask.any():
        return 0, 0
    if apply:
        out = arr.copy()
        # 命中块 + 紧贴块的半透明近白过渡像素
        halo = dilate(keep_mask, 1) & ~keep_mask
        rgb = out[..., :3].astype(int)
        near_white = (rgb.min(axis=2) >= 225) & (rgb.max(axis=2) - rgb.min(axis=2) <= 24)
        semi = (out[..., 3] > 0) & (out[..., 3] < ALPHA_SOLID)
        out[keep_mask | (halo & semi & near_white)] = 0
        # 全透明像素 RGB 归零
        out[out[..., 3] == 0] = 0
        os.makedirs(os.path.join(BACKUP_ROOT, os.path.dirname(rel)), exist_ok=True)
        bak = os.path.join(BACKUP_ROOT, rel)
        if not os.path.exists(bak):
            shutil.copy2(path, bak)
        Image.fromarray(out, "RGBA").save(path)
    return len(hits), int(keep_mask.sum())


def main():
    apply = "--apply" in sys.argv
    total_blocks = total_px = files = 0
    for outfit in OUTFITS:
        d = os.path.join(ROOT, outfit)
        if not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d)):
            if not f.lower().endswith(".png"):
                continue
            rel = f"{outfit}/{f}"
            blocks, px = clean_file(os.path.join(d, f), rel, apply=apply)
            if blocks:
                files += 1
                total_blocks += blocks
                total_px += px
                print(f"{rel:<28} blocks={blocks:<3} pixels={px}")
    print(f"命中文件: {files}  白块: {total_blocks}  像素: {total_px}  apply: {apply}")


if __name__ == "__main__":
    main()
