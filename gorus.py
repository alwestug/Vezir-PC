"""Vezir'e özgü RGB sınıflandırıcı için perspektif düzeltilmiş 64 yerel örnek."""
import cv2, numpy as np
from tahta import duzlestir,hucre_kare_eslemesi
def patches(frame,corners):
    im,k,_=duzlestir(frame,corners)
    # Kare başına 24x24. Bakış yönündeki üst kareyi de kısmen tut.
    a=cv2.resize(im,(192,216),interpolation=cv2.INTER_AREA)
    a=cv2.copyMakeBorder(a,0,0,2,2,cv2.BORDER_REPLICATE)
    xy=hucre_kare_eslemesi(k)
    X=np.empty((64,3,44,28),dtype=np.uint8)
    for r,c in np.ndindex((8,8)):
        i,j=xy[r,c]
        X[8*i+j]=a[4+r*24:48+r*24,24*c:28+24*c].transpose(2,0,1)
    return X
def prob(net,im,corners):
    a=patches(im,corners)
    net.setInput((a.astype(np.float32)-128)/128)
    v=net.forward().reshape(8,8,13)
    p=np.exp(v-v.max(axis=2,keepdims=True))
    return p/p.sum(axis=2,keepdims=True)
