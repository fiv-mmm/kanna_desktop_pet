# -*- coding: utf-8 -*-
"""统计 alpha=0 但 RGB 近白的像素（透明底色残留），并按文件汇总，判断是否需要清底色。"""
import os
from PIL import Image
ROOT = r"D:\kanna_desktop_pet\assets"
EXTS = {".png",".webp"}
rows=[]
for dp,_,fs in os.walk(ROOT):
    for f in fs:
        if os.path.splitext(f)[1].lower() not in EXTS: continue
        p=os.path.join(dp,f)
        im=Image.open(p).convert("RGBA"); w,h=im.size; px=im.load()
        tw=0; semi_white=0
        for y in range(h):
            for x in range(w):
                r,g,b,a=px[x,y]
                if r>=245 and g>=245 and b>=245:
                    if a==0: tw+=1
                    elif a<255: semi_white+=1
        if tw or semi_white:
            rows.append((os.path.relpath(p,ROOT),tw,semi_white))
rows.sort(key=lambda r:r[1],reverse=True)
print(f"{'路径':<40}{'透底白':>8}{'半透白':>8}")
for r,t,s in rows:
    print(f"{r:<40}{t:>8}{s:>8}")
print("文件数:",len(rows),"透底白合计:",sum(r[1] for r in rows))
