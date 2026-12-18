"""Sabit fiziksel kamerada teyitli konumdan tek yasal geçiş. Yol/etiket görmez."""
import cv2
import numpy as np
from oyun import yasal_hamleler, kare_adi

def kare(i):
    return kare_adi(*divmod(int(i),8))

def duzelt(bgr, kose):
    k=np.asarray(kose,dtype='float32')
    if not isinstance(bgr,np.ndarray) or bgr.dtype!=np.uint8 or bgr.ndim!=3 or bgr.shape[-1]!=3:
        raise ValueError('BGR kamera görüntüsü gerekli.')
    h,w=bgr.shape[:2]
    if k.shape!=(4,2) or not np.isfinite(k).all() or not cv2.isContourConvex(k) or cv2.contourArea(k,oriented=True)<.026*w*h or (k<0).any() or (k>[w,h]).any():
        raise ValueError('Dış köşeleri a8, h8, h1, a1 sırasıyla seçin.')
    m=cv2.getPerspectiveTransform(k,np.float32([[0,0],[512,0],[512,512],[0,512]]))
    return cv2.GaussianBlur(cv2.warpPerspective(bgr,m,(512,512)),(5,5),1.2)

def kanit(eski,yeni):
    # Küçük pozlama farkını, kare kenarlarını ve ince JPEG izlerini bastır.
    if eski.shape!=yeni.shape or eski.shape!=(512,512,3):raise ValueError("Boyutlar eşleşmedi.")
    diff=cv2.subtract(yeni,eski,dtype=cv2.CV_16S)
    offset=np.median(diff[::12,::12],axis=(0,1)).astype(np.int16)
    val=np.abs(diff-offset).astype('float32').mean(axis=2)
    x=val.reshape(8,64,8,64)[:,8:56,:,8:56]
    # Merkezdeki taş gövdesi, kenarlara taşan komşu figürlerden daha güçlü kanıttır.
    v=.55*x.mean((1,3))+.45*x[:,10:38,:,10:38].mean((1,3))
    v=v.ravel()
    mid=float(np.median(v))
    noise=max(1.,1.4826*float(np.median(np.abs(v-mid))))
    return np.maximum(0.,v-mid),mid,noise

def degerlendir(d,eski,yeni):
    v,mid,noise=kanit(eski,yeni)
    sirali=np.argsort(-v,kind='stable')
    top=float(v[sirali[0]])
    second=float(v[sirali[1]])
    c={'uci':None,'durum':'bekle','oy':None,'ayrim':None,'noktalar':[],
       'degisim':[{'kare':kare(i),'puan':round(float(v[i]),2)} for i in sirali[:4]],
       'zemin':round(mid,2),'gurultu':round(noise,2)}
    if top<max(6.,4*noise):
        c['durum']='ayni';return c
    if mid>15 or sum(v>max(6,top*.23,4*noise))>9:
        c['durum']='kadraj';return c
    if second<max(4.,3*noise) or second<top*.085:return c
    # Bir taş alındığında hedefin farkı, kaynak kareninkinden oldukça küçük olabilir.
    # Güçlü kanıtları doyuma ulaştırıp hamlenin değiştirmesi gereken tüm kareleri sınarız.
    s=np.log1p(v/max(3,noise*2))
    choices=[]
    for t in yasal_hamleler(d):
        ids=[i for i,(a,b) in enumerate(zip(d.izgara,t.izgara)) if a!=b]
        a=s[ids];norm=max(1e-6,float(s[sirali[:2]].mean()))
        sc=(.70*float(a.mean())+.30*float(a.min()))/norm
        if len(ids)>2:sc*=1+.14*(len(ids)-2)
        choices.append((sc,t.hamle,ids))
    if not choices:return c
    choices.sort(reverse=True)
    best,u,ii=choices[0]
    alt=choices[1][0] if len(choices)>1 else 0.
    c.update(oy=round(best,4),ayrim=round(best-alt,4),noktalar=list(map(kare,ii)))
    if min(v[ii])<max(3.,noise*2.5) or best<.70 or not any(int(i) in ii for i in sirali[:2]):
        return c
    if len(u)==5:
        c.update(durum='terfi',secenekler=[m for _,m,_ in choices if m[:4]==u[:4]])
        return c
    if best-alt<.055:
        c.update(durum='belirsiz')
        return c
    c.update(uci=u,durum='aday')
    return c
