# -*- coding: utf-8 -*-
"""检测孤立浅色小斑点：在不透明前景内，被一圈透明/深色包围的近白小块，面积小、不与主体白区相连。"""
import os
import numpy as np
from PIL import Image
from collections import deque
ROOT=r"D:\kanna_desktop_pet\assets"
EXTS={".png",".webp"}

def components(mask):
    h,w=mask.shape; seen=np.zeros_like(mask,bool); out=[]
    for y in range(h):
        for x in np.flatnonzero(mask[y]&~seen[y]):
            if seen[y,x]: continue
            q=deque([(y,x)]); seen[y,x]=True; comp=[]
            while q:
                cy,cx=q.popleft(); comp.append((cy,cx))
                for dy in(-1,0,1):
                    for dx in(-1,0,1):
                        ny,nx=cy+dy,cx+dx
                        if 0<=ny<h and 0<=nx<w and mask[ny,nx] and not seen[ny,nx]:
                            seen[ny,nx]=True; q.append((ny,nx))
            out.append(comp)
    return out

rows=[]
for dp,_,fs in os.walk(ROOT):
    for f in fs:
        if os.path.splitext(f)[1].lower() not in EXTS: continue
        p=os.path.join(dp,f)
        im=Image.open(p).convert("RGBA"); a=np.array(im)
        rgb=a[...,:3].astype(int); al=a[...,3]
        white=(rgb.min(axis=2)>=242)&(al>=250)
        small_isolated=0
        for comp in components(white):
            if 3<=len(comp)<=60:
                ys=[c[0] for c in comp]; xs=[c[1] for c in comp]
                # 周围一圈是否多为透明
                y0,y1,x0,x1=min(ys),max(ys),min(xs),max(xs)
                pad=2
                y0=max(0,y0-pad);y1=min(al.shape[0]-1,y1+pad);x0=max(0,x0-pad);x1=min(al.shape[1]-1,x1+pad)
                ring=al[y0:y1+1,x0:x1+1]
                trans_frac=(ring==0).mean()
                if trans_frac>0.5:
                    small_isolated+=1
        if small_isolated:
            rows.append((os.path.relpath(p,ROOT),small_isolated))
rows.sort(key=lambda r:r[1],reverse=True)
print("疑似孤立浅色斑点:")
for r,n in rows: print(f"  {r}: {n}")
print("合计文件:",len(rows))
