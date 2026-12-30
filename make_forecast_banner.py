# -*- coding: utf-8 -*-
import sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops
import glob, unicodedata
F=[f for f in glob.glob('/System/Library/Fonts/*.ttc') if 'W9' in f or 'W8' in f]; F9=sorted(F)[-1]
F6=[f for f in glob.glob('/System/Library/Fonts/*.ttc') if 'W7' in f][0]
K=2; W,H=1200*K,630*K
base=Image.open('/Users/haratakayuki/anime-oshi-ranking/assets/banner/base.webp').convert('RGB').resize((W,H),Image.LANCZOS)
def L(): return Image.new('L',(W,H),0)
def poly(p):
    m=L(); ImageDraw.Draw(m).polygon([(x*K,y*K) for x,y in p],fill=255); return m
def grow(m,r):  # 円形に太らせる
    return m.filter(ImageFilter.GaussianBlur(r*K)).point(lambda v:255 if v>10 else 0).filter(ImageFilter.GaussianBlur(1.2))
def line(text,cx,cy,w,h,ang,font):
    f=ImageFont.truetype(font,220); b=f.getbbox(text)
    m=Image.new('L',(b[2]-b[0],b[3]-b[1]),0); ImageDraw.Draw(m).text((-b[0],-b[1]),text,font=f,fill=255)
    m=m.resize((int(w*K),int(h*K)),Image.LANCZOS).rotate(ang,expand=True,resample=Image.BICUBIC)
    o=L(); o.paste(m,(int(cx*K-m.width/2),int(cy*K-m.height/2))); return o
def grad(top,bot,y0,y1):
    g=Image.new('RGB',(1,H))
    for y in range(H):
        t=min(1,max(0,(y/K-y0)/(y1-y0))); g.putpixel((0,y),tuple(int(a+(b-a)*t) for a,b in zip(top,bot)))
    return g.resize((W,H))
img=base.copy()
# --- 大見出し
l1a=line('次に来る',578,212,350,112,3,F9); l1b=line('アニメ',890,197,246,106,3,F9)
l2=line('予想トップ10',800,337,528,112,3,F9)
fat=lambda m:m.filter(ImageFilter.MaxFilter(5))
l1a,l1b,l2=fat(l1a),fat(l1b),fat(l2)
txt=ImageChops.lighter(ImageChops.lighter(l1a,l1b),l2)
old=poly([(408,150),(640,146),(1035,148),(1050,255),(1078,275),(1072,372),(985,404),(545,420),(520,318),(425,298),(404,250)])
body=ImageChops.lighter(grow(txt,8),old.filter(ImageFilter.GaussianBlur(8*K)).point(lambda v:255 if v>60 else 0))
clean=ImageChops.lighter(poly([(388,140),(420,128),(700,122),(955,128),(1062,150),(1100,262),(1094,388),(1000,424),(520,444),(494,400),(478,332),(420,326),(384,300),(378,230)]),poly([(470,62),(560,28),(708,14),(730,50),(704,96),(672,128),(500,124),(474,100)]))
hair=Image.new('L',(W,H),0)
import numpy as np
arr=np.asarray(base.resize((600,315))).astype(float); mk=np.asarray(clean.resize((600,315)))>0
xx=np.arange(600)
fill=arr.copy()
for y in range(315):
    r=np.where(mk[y])[0]
    if len(r):
        a,b=r[0],r[-1]; L0=np.array([48,22,98.]); R0=np.median(arr[y,min(b+2,597):min(b+12,600)],axis=0); R0=np.array([30,30,130.])*.5+R0*.5
        t=((r-a)/(max(1,b-a)))[:,None]; fill[y,r]=L0*(1-t)+R0*t
fi=Image.fromarray(fill.astype('uint8')).filter(ImageFilter.GaussianBlur(5)).resize((W,H))
img.paste(fi,mask=clean.filter(ImageFilter.GaussianBlur(5*K)))
finger=poly([(395,372),(440,333),(452,334),(450,345),(405,392)]); img.paste(base,mask=finger)
glow=grow(body,7).filter(ImageFilter.GaussianBlur(9*K)).point(lambda v:int(v*.7))
img.paste((40,150,255),mask=glow)
img.paste((255,255,255),mask=grow(body,2.6)); img.paste(grad((120,235,255),(70,200,255),130,420),mask=grow(body,1.6))
img.paste(grad((10,16,66),(6,8,44),130,420),mask=body)
sh=ImageChops.offset(grow(txt,1),0,5*K); img.paste((2,3,24),mask=sh)
pk=grad((255,64,140),(255,150,190),150,265); wh=grad((255,255,255),(205,236,255),140,270); wh2=grad((255,255,255),(205,236,255),285,390)
img.paste(pk,mask=l1a); img.paste(wh,mask=l1b); img.paste(wh2,mask=l2)
# --- 王冠を手前に戻す
cr=poly([(954,48),(965,38),(985,38),(998,52),(1036,46),(1034,28),(1048,12),(1068,14),(1078,30),(1070,52),(1100,80),(1118,62),(1138,60),(1150,74),(1146,90),(1130,96),(1110,172),(1094,177),(1062,169),(1030,159),(968,147),(966,130),(976,72),(958,66)])
img.paste(base,mask=cr.filter(ImageFilter.GaussianBlur(1)))
# --- 吹き出し
d=Image.new('L',(W,H),0); q=ImageDraw.Draw(d); q.rounded_rectangle([466*K,34*K,742*K,98*K],radius=32*K,fill=255); q.polygon([(640*K,90*K),(686*K,90*K),(668*K,118*K)],fill=255)
d=d.rotate(6,center=(604*K,66*K),resample=Image.BICUBIC)
img.paste((255,255,255),mask=grow(d,2.4)); img.paste(grad((255,82,150),(240,40,120),30,110),mask=d)
img.paste((255,255,255),mask=line('答え合わせつき',604,66,226,31,6,F9))
# --- 下の帯
st=poly([(546,456),(1108,407),(1090,494),(517,540)])
img.paste((255,255,255),mask=grow(st,1.2)); img.paste(grad((255,255,255),(236,243,255),410,540),mask=st)
A=5
img.paste((16,22,72),mask=line('放送前に予想して',778,462,300,33,A,F6))
img.paste((240,40,120),mask=line('放送後に答え合わせ',862,496,350,34,A,F6)) if 0 else None
a=line('放送前に',704,463,146,31,A,F6); b=line('10作品を予想',890,447,216,31,A,F6)
img.paste(grad((255,255,255),(236,243,255),410,540),mask=st)
img.paste((16,22,72),mask=a); img.paste((16,22,72),mask=b)
img.paste((240,40,120),mask=line('放送後に答え合わせ',803,495,372,33,A,F6))
# --- 棒グラフ・再生ボタンを手前に戻す
ch=poly([(370,478),(410,468),(418,484),(455,480),(498,436),(506,436),(504,470),(478,496),(492,500),(496,512),(540,530),(552,592),(380,616)])
img.paste(base,mask=ch.filter(ImageFilter.GaussianBlur(1)))
pb=L(); ImageDraw.Draw(pb).ellipse([1043*K,480*K,1161*K,598*K],fill=255); img.paste(base,mask=pb)
img=img.resize((1200,630),Image.LANCZOS); img.save(sys.argv[1],quality=90)
