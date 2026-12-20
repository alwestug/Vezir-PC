from arayuz import MODULLER
"""Yalnızca geri döngü adresinde çalışan tek masa sunucusu."""
import sys, os, argparse, time, json, base64, webbrowser, threading, mimetypes
from urllib.parse import urlsplit
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from oyun import ROOT,Game,fallback,move_text,deger_sozu
from ses import resolve,recognize,speak_wav
from kurallar import _sahta_mi, yasal_hamleler
import numpy as np, cv2
from tahta import Tanima, FEN_HARFI
from takip import durum_fen
from takip_hizli import Takipci
from egitmen import lesson,review,archive,describe
from gorus import prob
from kamera_kaydi import Kayit
from ekran import EkranTani,EkranTakip
from ihlal import IhlalBekci,ihlal_analiz
import copy
app=Game()
web=ROOT/"web"
lock=threading.Lock()
camera=None
virtual=None
ekran=None
ekran_takip=None
tracks={src:Takipci(soguk_guven=0.55) for src in ("usb","sim")}
ihlal_bekci={src:IhlalBekci() for src in ("usb","sim")}
replay=Kayit()
def match_physical(position, game):
    """Görüntüden bağımsız çıkarılan taş yerleşimini son onaylı hamleyle bağla."""
    with game.lock:
        if game.d.izgara==position.izgara:
            return {"match":"same","rev":game.rev}
        moves=[child.hamle for child in game.status()[0] if child.izgara==position.izgara]
        if len(moves)==1:
            return {"match":"move","rev":game.rev,"uci":moves[0]}
        return {"match":"unknown","rev":game.rev}

def read_image(body):
    global camera,virtual,ekran,ekran_takip
    source=body.get('source','usb')
    if source not in ("usb","sim","screen"): raise ValueError("Kaynak tanınmadı.")
    data=base64.b64decode(body["jpeg"].split(",",1)[-1],validate=True)
    if not data.startswith(b'\xff\xd8'):raise ValueError('JPEG bekleniyor.')
    frame=cv2.imdecode(np.frombuffer(data,np.uint8),cv2.IMREAD_COLOR)
    if frame is None or min(frame.shape[:2])<96:raise ValueError('Görüntü okunamadı.')
    k=np.array(body["corners"],dtype=np.float32)
    if k.shape!=(4,2) or not np.isfinite(k).all() or k.min()<0 or k.max()>1 or not cv2.isContourConvex(k) or cv2.contourArea(k)<.026:
        raise ValueError('Dört köşeyi de kadraja alın ve a8, h8, h1, a1 sırasını izleyin.')
    px=k*[frame.shape[1],frame.shape[0]]
    with lock:
        if source=="screen":
            if ekran is None:ekran=EkranTani(ROOT/"model"/"ekran_taslar.npz")
            if ekran_takip is None:ekran_takip=EkranTakip()
            t=time.perf_counter()
            p=ekran.olasilik_tahta(frame,px)
            d,ok,steps,ihlal=ekran_takip.guncelle(p)
            ms=round((time.perf_counter()-t)*1000,1)
            g=[FEN_HARFI[int(i)] or "." for i in p.reshape(64,13).argmax(1)]
            return dict(source="screen",raw="".join(g),fen=durum_fen(d),tracked=bool(ok),steps=steps,
                        ms=ms,ihlal=ihlal,confidence=round(float(p.max(-1).mean())*100,1),sync=None,turn=d.sira)
        tracker=tracks[source]
        if source=="usb" and camera is None:camera=Tanima(ROOT/"model"/"satranc_kare.onnx",cpu_zorla=True)
        if source=="sim" and virtual is None:virtual=cv2.dnn.readNetFromONNX(str(ROOT/"model"/"simulator.onnx"))
        t=time.perf_counter()
        p=prob(virtual,frame,px) if source=="sim" else camera.olasilik_tahta(frame,px)
        eski=copy.deepcopy(tracker) if source=="usb" else None
        d,ok,steps=tracker.guncelle(p)
        ms=round((time.perf_counter()-t)*1000,1)
        g=[FEN_HARFI[int(i)] or "." for i in p.reshape(64,13).argmax(1)]
        raw="".join(g)
        mesaj=None
        if not ok and eski is not None and eski.durum is not None:
            mesaj=ihlal_analiz(eski.durum,raw,p.reshape(64,13))
            if mesaj:  # yanlış dizilimi takipçi hafızasına yazma; son yasal konumu koru
                tracker.__dict__.clear();tracker.__dict__.update(eski.__dict__)
                d=eski.durum
        elif (ok and eski is not None and eski.durum is not None and not steps
              and d.izgara!=eski.durum.izgara):
            mesaj=ihlal_analiz(eski.durum,raw,p.reshape(64,13))
            if mesaj:
                tracker.__dict__.clear();tracker.__dict__.update(eski.__dict__)
                d,ok,steps=eski.durum,False,[]
        if source=="usb":
            ihlal=ihlal_bekci[source].guncelle(mesaj)
        else:
            ihlal_bekci[source].guncelle(None)
            ihlal=None
    sync=match_physical(d,app) if source=="usb" and ok else None
    return dict(source=source,raw=raw,fen=durum_fen(d),tracked=bool(ok),steps=steps,ms=ms,ihlal=ihlal,
                confidence=round(float(p.max(-1).mean())*100,1),sync=sync)

def screen_hint(b):
    """Ekranda takip edilen son onaylı konum için anlık hamle önerisi (oyun kaydından bağımsız)."""
    if ekran_takip is None or ekran_takip.son is None:
        raise ValueError("Ekranda tahta henüz tanınmadı.")
    d=ekran_takip.son
    dort=" ".join(durum_fen(d).split()[:4])
    fen=dort+" 0 1"
    istenen=" ".join(str(b.get("fen","")).split()[:4])
    if istenen and istenen!=dort:
        raise ValueError("Ekran konumu değişti.")
    children=yasal_hamleler(d)
    if not children:
        raise ValueError(("Mat" if _sahta_mi(d.izgara,d.sira=="w") else "Pat")+" — öneri yok.")
    u,engine,score=app.engine.choose(fen,[t.hamle for t in children])
    if not u:u,engine=fallback(d,children),"Yerel arama · 2 yarım hamle"
    else:engine="Stockfish 19 · 11 kat"
    side="Beyaz" if d.sira=="w" else "Siyah"
    soz="Buraya oyna" if int(u[3])<=4 else "Şuraya oyna"
    say=f"{soz}: "+move_text(d,u)+". "+f"{side} için önerim. "+deger_sozu(score,side)
    return dict(fen=fen,uci=u,engine=engine,score=score,side=side,turn=d.sira,reason=describe(d,u),say=say.strip())

def process(path,b):
    global camera
    if path in ("/api/kayit","/api/kayit-ses"):
        if set(b)-{"index","rev"}:raise ValueError("Yalnız kare numarası bekleniyor.")
        with lock:
            if camera is None:camera=Tanima(ROOT/"model"/"satranc_kare.onnx",cpu_zorla=True)
            bilgi=replay.oku(b.get("index"),camera)
        if path=="/api/kayit-ses":return speak_wav(bilgi["speech"])
        return bilgi
    if path=="/api/vision":return read_image(b)
    if path=="/api/vision-reset":
        with lock:
            for tracker in tracks.values():tracker.sifirla()
            for bekci in ihlal_bekci.values():bekci.sifirla()
            if ekran_takip is not None:ekran_takip.sifirla()
        return {"ok":True}
    if path=="/api/listen":
        b["text"]=recognize(base64.b64decode(b["pcm"],validate=True))
    with app.lock:
        if path=="/api/state":return app.state()
        if path=="/api/screen-hint":return screen_hint(b)
        if app.rev!=b.get("rev"):raise ValueError("Konum değişti. Yeniden deneyin.")
        if path=="/api/new":app.reset()
        elif path=="/api/undo":app.undo()
        elif path=="/api/hint":return lesson(app,b.get('mode','best'))
        elif path=="/api/review":return review(app)
        elif path=="/api/archive":return archive(app)
        elif path=="/api/move":app.move(b['uci'])
        elif path in ("/api/listen","/api/text"):
            txt=b["text"][:120]
            return {"text":txt,"action":resolve(app.d,txt,app.state()["legal"]),"rev":app.rev}
        elif path=="/api/voice":
            from oyun import move_text
            u=b['uci']
            if u not in app.state()["legal"]:raise ValueError("Bu öneri artık geçerli değil.")
            phrase=("Beyaz" if app.d.sira=="w" else "Siyah")+" için önerim. "+move_text(app.d,u)+"."
        else:raise ValueError("Geçersiz istek.")
        if path!="/api/voice":return app.state()
    return speak_wav(phrase)

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send_blob(self,status,data,kind):
        self.send_response(status)
        self.send_header("Content-Type",kind)
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'self'; img-src 'self' data:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
        self.end_headers()
        try:self.wfile.write(data)
        except (ConnectionAbortedError,BrokenPipeError,ConnectionResetError):pass
    def respond(self,obj,status=200):self.send_blob(status,json.dumps(obj,ensure_ascii=False).encode(),"application/json; charset=utf-8")
    def valid(self):
        hosts={f"{h}:{self.server.server_port}" for h in ("127.0.0.1","localhost")}
        return self.headers.get("Host") in hosts and self.headers.get("Origin","http://"+self.headers.get("Host",""))=="http://"+self.headers.get("Host","")
    def do_GET(self):
        if not self.valid():return self.send_error(403)
        path=urlsplit(self.path).path
        if path=="/api/state":return self.respond(process(path,{}))
        if path.startswith('/') and path[1:] in MODULLER:
            return self.send_blob(200,MODULLER[path[1:]].encode('utf8'),'text/javascript; charset=utf-8')
        f=(web/("index.html" if path=="/" else path.lstrip("/"))).resolve()
        if f.parent!=web or not f.is_file() or f.suffix not in (".js",".css",".html",".svg",".txt"):return self.send_error(404)
        self.send_blob(200,f.read_bytes(),"text/javascript" if f.suffix==".js" else mimetypes.guess_type(f.name)[0])
    def do_POST(self):
        if not self.valid() or self.headers.get_content_type()!="application/json":return self.send_error(403)
        try:
            n=int(self.headers.get("Content-Length",0))
            if not 1<=n<=6_000_000:raise ValueError("İstek boyutu geçersiz.")
            b=json.loads(self.rfile.read(n))
            if not isinstance(b,dict):raise ValueError("JSON gerekli.")
            res=process(self.path,b)
            if isinstance(res,bytes):self.send_blob(200,res,"audio/wav")
            else:self.respond(res)
        except (ValueError,KeyError,TypeError,IndexError) as e:self.respond(dict(error=str(e)),400)
        except Exception as e:
            print(type(e).__name__,str(e),file=sys.stderr)
            self.respond(dict(error="Yerel işlem tamamlanamadı. Bağımlılıkları ve aygıtı kontrol edin."),500)
if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--port",type=int,default=8765)
    parser.add_argument("--open",action="store_true")
    args=parser.parse_args()
    server=ThreadingHTTPServer(("127.0.0.1",args.port),Handler)
    url=f"http://127.0.0.1:{server.server_port}/"
    print(url,flush=True)
    if args.open:webbrowser.open(url)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:app.engine.close();server.server_close()
