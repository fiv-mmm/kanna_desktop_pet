# -*- coding: utf-8 -*-
import os
from PIL import Image
import numpy as np
ROOT=r"D:\kanna_desktop_pet\assets"
EXTS={".png",".webp"}
print(f"{'路径':<38}{'模式':<6}{'尺寸':<12}{'背景角点RGBA'}")
for dp,_,fs in os.walk(ROOT):
    for f in fs:
        if os.path.splitext(f)[1].lower() not in EXTS: continue
        p=os.path.join(dp,f)
        im=Image.open(p); rgba=im.convert("RGBA")
        w,h=rgba.size; px=rgba.load()
        corners=[px[0,0],px[w-1,0],px[0,h-1],px[w-1,h-1]]
        # 角点是否都不透明且偏白
        opaque_white=all(c[3]>=250 and min(c[:3])>=235 for c in corners)
        rel=os.path.relpath(p,ROOT)
        flag="  <== 角点不透明白!" if opaque_white else ""
        print(f"{rel:<38}{im.mode:<6}{str((w,h)):<12}{corners[0]}{flag}")
