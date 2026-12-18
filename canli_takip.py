"""Sabit açı için hareketin bitmesini ve yasal geçişin sürekliliğini denetle."""
import cv2
import numpy as np
from degisim import degerlendir, kanit
from oyun import yasal_hamleler, square, say_square
from degisim import kare

def ihlal(d, v):
    a,b=map(int,np.argsort(-v)[:2])
    if v[b]<max(6,.12*v[a]):return None
    for i,j in ((a,b),(b,a)):
        p,q=d.izgara[i],d.izgara[j]
        if p=='.' or p.isupper()!=(d.sira=='w'):continue
        if p.upper()=='P' and j-i==(-8 if p.isupper() else 8) and q!='.' and p.isupper()!=q.isupper():
            return ('Bu yanlış. Piyon düz ilerleyerek taş alamaz. Piyonu '+
                    say_square(kare(i))+' karesine, diğer taşı '+say_square(kare(j))+' karesine geri koy.')
    if not any({square(t.hamle),square(t.hamle[2:])}=={a,b} for t in yasal_hamleler(d)):
        return ('Bu yanlış. Bu konumda '+say_square(kare(a))+' ve '+say_square(kare(b))+
                ' arasında geçerli bir hamle yok. Sırayı ve taşları kontrol et.')


def karar(d, eski, yeni):
    r = degerlendir(d, eski, yeni)
    r['sor'] = None
    r['ihlal'] = None
    if r['durum'] in ('ayni', 'kadraj', 'terfi'):
        return r
    v, mid, noise = kanit(eski,yeni)
    if r['uci'] and r['oy'] >= .82 and r['ayrim'] >= .09:
        return r
    r['uci'] = None
    # Tepesi bir önceki sıraya taşan figürde taban ve gövdeyi birlikte tart.
    # Bu ikinci okumada kullanıcının onayı olmadan konum değiştirilmez.
    if mid > 10 or v.max() < max(10, 5*noise): return r
    uyari=ihlal(d,v)
    if uyari and 'Piyon düz' in uyari:
        r['ihlal']=uyari
        return r
    above = np.r_[np.zeros(8), v[:-8]]
    strength = np.maximum(v, .56*above)
    choices=[]
    for child in yasal_hamleler(d):
        u=child.hamle
        if len(u)!=4: continue
        a,b=square(u),square(u[2:])
        if max(v[a],v[b],above[a],above[b]) < .87*v.max():continue
        if min(v[a],v[b]) < max(1.3,noise*.95):continue
        if max(v[a],v[b]) < max(7,noise*3):continue
        if a//8==b//8 and min(v[a],v[b])<4:continue
        # Taban sinyali zayıfsa destek için yukarıdaki taş siluetini kullan.
        score=float(np.sqrt((v[a]+strength[a])*(v[b]+strength[b])))
        choices.append((score,u))
    choices.sort(reverse=True)
    if choices and choices[0][0]>10 and (len(choices)==1 or choices[0][0]>1.18*choices[1][0]):
        r['sor']=choices[0][1]
    elif uyari:r['ihlal']=uyari
    return r


class Sabit:
    def __init__(self):
        self.last=None
        self.key=None
        self.count=0

    def oku(self, d, ref, frame):
        old=self.last
        self.last=frame
        r=karar(d,ref,frame)
        moving=old is None or np.mean(cv2.absdiff(frame,old)>18)>.009
        key=(d.hamle,r['uci'],r['sor'],r['ihlal'])
        self.count=0 if moving else (self.count+1 if self.key==key else 1)
        self.key=key
        return r, (r['uci'] if self.count>=3 else None), (r['sor'] if self.count>=5 else None)
