"""Yeni makinede görüntü boyutuna göre elle dört dış köşe seçimi."""
import cv2
import numpy as np
from degisim import duzelt

def sec(frame, stop):
    h,w=frame.shape[:2]
    scale=min(1.0,1160/w,700/h)
    im=cv2.resize(frame,None,fx=scale,fy=scale)
    name='Vezir - 4 dis kose'
    pts=[]
    def click(event,x,y,flags,param):
        if event==cv2.EVENT_LBUTTONDOWN and len(pts)<4:pts.append((x,y))
        if event==cv2.EVENT_RBUTTONDOWN and pts:pts.pop()
    cv2.namedWindow(name,cv2.WINDOW_AUTOSIZE)
    cv2.setMouseCallback(name,click)
    msg=''
    try:
        while not stop.is_set():
            view=im.copy()
            if pts:cv2.polylines(view,[np.int32(pts)],len(pts)==4,(0,255,255),2)
            for p in pts:cv2.circle(view,p,6,(0,255,255),-1)
            label=('a8','h8','h1','a1','ENTER')[len(pts)]
            view=cv2.copyMakeBorder(view,0,62,0,0,cv2.BORDER_CONSTANT)
            cv2.putText(view,'a8 > h8 > h1 > a1    Sirada: '+label,(8,len(view)-37),0,.57,(0,255,255),1,cv2.LINE_AA)
            cv2.putText(view,msg or 'Sag tik: geri    R: sifirla    Esc: kapat',(8,len(view)-12),0,.5,(255,255,255),1,cv2.LINE_AA)
            cv2.imshow(name,view)
            key=cv2.waitKey(40)&255
            if key==27 or cv2.getWindowProperty(name,cv2.WND_PROP_VISIBLE)<1:
                stop.set()
                return None
            if key in (82,114):pts.clear();msg=''
            if key in (10,13) and len(pts)==4:
                k=np.float32(pts)/scale
                try:duzelt(frame,k)
                except ValueError:
                    pts.clear()
                    msg='Koseleri saat yonunde yeniden secin.'
                    continue
                return k
    finally:
        try:cv2.destroyWindow(name)
        except cv2.error:pass
