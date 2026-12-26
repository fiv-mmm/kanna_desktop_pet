# -*- coding: utf-8 -*-
"""第二轮深挖：边缘半透明白晕 + 外围矩形白底 + 边缘近白描边。

指标：
- semi_white: 0<a<255 且 RGB 近白（白晕边缘），按是否贴外轮廓分组
- border_rect: 图最外圈是否存在不透明近白像素（残留矩形白底）
- edge_ring: 与透明像素四邻接的不透明近白像素数（外轮廓白描边）
- 同时统计 alpha 处于中间档(8~247)的像素里，偏白占比
"""
import os
from PIL import Image
import numpy as np

ROOT = r"D:\kanna_desktop_pet\assets"
EXTS = {".png", ".webp"}

def analyze(path):
    im = Image.open(path).convert("RGBA")
    a = np.array(im)
    rgb = a[..., :3].astype(np.int16)
    al = a[..., 3]
    h, w = al.shape
    near_white = rgb.min(axis=2) >= 240

    semi = (al > 0) & (al < 250)
    semi_white = int((semi & near_white).sum())

    # 外框一圈不透明近白（矩形底残留）
    frame = np.zeros((h, w), bool)
    frame[0, :] = frame[-1, :] = True
    frame[:, 0] = frame[:, -1] = True
    frame_white = int((frame & near_white & (al >= 250)).sum())

    # 与透明像素邻接的不透明近白
    transparent = al == 0
    edge_white = 0
    # 上下左右邻接透明
    neigh = np.zeros((h, w), bool)
    neigh[1:, :] |= transparent[:-1, :]
    neigh[:-1, :] |= transparent[1:, :]
    neigh[:, 1:] |= transparent[:, :-1]
    neigh[:, :-1] |= transparent[:, 1:]
    edge_white = int((neigh & near_white & (al >= 250)).sum())

    opaque = int((al >= 250).sum())
    return dict(semi_white=semi_white, frame_white=frame_white,
                edge_white=edge_white, opaque=opaque, size=(w, h))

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
    return i["frame_white"]*1000 + i["edge_white"]*10 + i["semi_white"]
rows.sort(key=score, reverse=True)

print(f"{'路径':<40}{'框边白':>7}{'轮廓白边':>8}{'半透白':>8}")
for rel, i in rows:
    if "err" in i:
        print(rel, "ERR", i["err"]); continue
    print(f"{rel:<40}{i['frame_white']:>7}{i['edge_white']:>8}{i['semi_white']:>8}")
