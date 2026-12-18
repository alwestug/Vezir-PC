"""Ekransız Vezir denemesi. Yalnız yerel ses, USB kamera ve mevcut masa."""
import os
os.environ.setdefault("OPENCV_VIDEOIO_MSMF_ENABLE_HW_TRANSFORMS", "0")
import base64
import ctypes
import collections
import json
import shutil
import subprocess
import threading
import time
import urllib.request
import winsound
import numpy as np
import cv2
import ses
from ses_test import PS
from usb_ses import Mikrofon, kamera
from oyun import ROOT, Game, move_text
from tahta import Tanima
from degisim import duzelt, degerlendir
from canli_takip import Sabit

now = time.monotonic
stop = threading.Event()
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
status_file = ROOT / 'sesli_durum.json'
info = {}
mutex = threading.Lock()


def durum(**values):
    with mutex:
        info.update(values)
        info['saniye'] = int(time.time())
        try:
            status_file.write_text(json.dumps(info, ensure_ascii=False), encoding='utf8')
        except OSError:
            pass


def api(action, **args):
    req = urllib.request.Request('http://127.0.0.1:8775/api/' + action,
                                 json.dumps(args).encode(), {'Content-Type': 'application/json'})
    with opener.open(req, timeout=18) as response:
        return json.load(response)


def konum():
    state = api('state')
    game = Game()
    for u in state['moves']:
        game.move(u)
    if game.fen != state['fen']:
        raise ValueError('Konum uyuşmuyor')
    return state, game


class Ses:
    def __init__(self):
        args = [shutil.which('pwsh.exe') or 'powershell.exe', '-NoProfile',
                '-NonInteractive', '-EncodedCommand', base64.b64encode(PS.encode('utf-16-le')).decode()]
        self.proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        self.son = ''

    def soyle(self, metin):
        print(metin,flush=True)
        self.son = metin
        durum(ses='konuşuyor')
        try:
            self.proc.stdin.write(b'0 ' + base64.b64encode(metin.encode()) + b'\n')
            self.proc.stdin.flush()
            wav = base64.b64decode(self.proc.stdout.readline())
            if not wav.startswith(b'RIFF'):
                raise OSError('Ses')
        except (OSError, ValueError):
            try: wav = ses.speak_wav(metin)
            except ValueError:
                durum(ses="Türkçe ses yok")
                return
        winsound.PlaySound(wav, winsound.SND_MEMORY | winsound.SND_NODEFAULT)
        durum(ses='çaldı')
        time.sleep(.23)

    def close(self):
        self.proc.stdin.close()
        try:
            self.proc.wait(timeout=1)
        except subprocess.TimeoutExpired:
            self.proc.terminate()


def hazirla():
    from vosk import Model, SetLogLevel
    SetLogLevel(-1)
    ses.model = Model(str(ROOT / 'model/vosk-model-small-tr-0.3'))
    ses.grammar = ses._grammars(ses.model)
    extended = json.loads(ses.grammar[0]) + ['evet', 'tamam', 'kapat', 'tekrar', 'bitir', 'tahta', 'kamera', 'kamera aç']
    ses.grammar = (json.dumps(extended, ensure_ascii=False), ses.grammar[1])


def komut(pcm, game):
    words, conf = ses._decode(pcm, ses.grammar[0])
    if len(words) == 1 and min(conf) >= .74:
        cmd = words[0]
        if cmd in ('dur', 'kapat', 'bitir'): return 'stop'
        if cmd in ('evet', 'tamam') and min(conf) >= .86: return 'yes'
        if cmd in ('hayır', 'iptal'): return 'no'
        if cmd == 'tekrar': return 'repeat'
        if cmd in ('tahta','kamera'): return 'board'
    if words == ['kamera','aç'] and min(conf) >= .70: return 'board'
    return ses.resolve(game.d, ses.recognize(pcm), game.state()['legal'])


def dinle(sure, teklif):
    # 50 ms bloklar. Seslendirme sırasında giriş kapalı, diske kayıt yok.
    mic = Mikrofon()
    durum(ses='dinliyor')
    son = now() + sure
    pre = collections.deque(maxlen=6)
    data, quiet, active = [], 0, 0
    floor = 65.
    try:
        while not stop.is_set() and (now() < son or (data and now()<son+6)):
            if teklif(): return None
            chunk = mic.read()
            if not chunk: continue
            level = float(np.frombuffer(chunk, '<i2').std())
            loud = level > max(95., floor * 2.5)
            if not data:
                if not loud: floor = .92 * floor + .08 * level
                pre.append(chunk)
                active = active + 1 if loud else 0
                if active >= 2:
                    data.extend(pre)
                elif active == 0 and teklif():
                    return None
            else:
                data.append(chunk)
                quiet = 0 if loud else quiet + 1
                if quiet >= 13 or len(data) >= 116:
                    return b''.join(data)
    finally:
        mic.close()
    return None


class PaylasimliKamera:
    def __init__(self):
        self.p = subprocess.Popen([str(ROOT/'KameraWin.exe')],stdout=subprocess.PIPE,
                                  creationflags=subprocess.CREATE_NO_WINDOW)

    def read(self):
        import struct
        h=self.p.stdout.read(8)
        if len(h)!=8:return False,None
        w,y=struct.unpack('<II',h)
        if not (0<w<=4096 and 0<y<=4096):return False,None
        b=self.p.stdout.read(w*y*4)
        if len(b)!=w*y*4:return False,None
        return True,cv2.cvtColor(np.frombuffer(b,np.uint8).reshape(y,w,4),cv2.COLOR_BGRA2BGR)

    def release(self):
        self.p.stdout.close()
        try:self.p.wait(timeout=.5)
        except subprocess.TimeoutExpired:self.p.terminate()


class Goz:
    def __init__(self):
        self.bilgi = 'Kamera hazırlanıyor.'
        self.yeni = None
        self.aday = None
        self.uyari = False
        self.ihlal = None
        self.sor = None
        self.sabit = Sabit()
        self.ref = None
        self.kose = None
        self.game = None
        self.lock = threading.Lock()
        self.ara = threading.Event()
        self.ara.set()

    def sifirla(self, game):
        with self.lock:
            self.game = game
            self.ref = self.yeni = self.aday = self.kose = None
        self.ara.set()

    def tara(self,frame):
        from pc_kose import sec
        if getattr(self,'elle',None) is None:
            self.elle=sec(frame,stop)
        return self.elle

    def izle(self):
        self.net = Tanima(ROOT/'model/satranc_kare.onnx', cpu_zorla=True)
        durum(model='yüklendi')
        while not stop.is_set():
            if not self.ara.wait(.25): continue
            self.ara.clear()
            for mf in (None, True, False):
                cap = None
                try:
                    self.elle=None
                    cap = PaylasimliKamera() if mf is None else kamera(mf)
                    bad = 0
                    prev = None
                    clean = None
                    count = 0
                    last = 0.
                    while not stop.is_set():
                        ok, frame = cap.read()
                        if not ok or frame is None or frame.std() < 6 or frame.mean() < 6:
                            bad += 1
                            if bad >= 5 or not ok: break
                            continue
                        bad = 0
                        if now()-last < (.7 if self.kose is None else .22): continue
                        last = now()
                        with self.lock:
                            if self.kose is None:
                                self.bilgi = 'Kamera açık. Görüntüde dört köşeyi seç.'
                                durum(kamera='tahta aranıyor')
                                k = self.tara(frame)
                                if k is None:
                                    prev = None
                                    continue
                                if prev is None or np.max(abs(k-prev)) > 11:
                                    prev = k
                                    clean = duzelt(frame,k)
                                    continue
                                current=duzelt(frame,k)
                                if clean is None or cv2.absdiff(current,clean).mean()>4:
                                    clean=current
                                    prev=k
                                    continue
                                self.kose = (prev+k)/2
                                self.ref = duzelt(frame,self.kose)
                                self.bilgi = 'Tahtayı buldum. Bir hamle yap ve elini çek.'
                                durum(kamera='izleniyor')
                                prev = None
                                continue
                            self.yeni = duzelt(frame, self.kose)
                            sonuc,u,self.sor = self.sabit.oku(self.game.d,self.ref,self.yeni)
                            self.ihlal=sonuc['ihlal'] if self.sabit.count>=5 else None
                            if self.ihlal and self.sabit.count==5:
                                self.uyari=True
                                durum(gecersiz=self.ihlal)
                            elif u or self.sor or sonuc['durum']=='ayni':
                                self.sorun=None
                                self.uyari=False
                            elif getattr(self,'sorun',None) is None:
                                self.sorun=now()
                            elif now()-self.sorun>4:
                                self.uyari=True
                                self.sorun=now()+22
                            if info.get('takip')!=sonuc['durum'] or now()-info.get('olcum',0)>2:
                                durum(takip=sonuc['durum'],olcum=now(),fark=sonuc['degisim'],oy=sonuc['oy'],ayrim=sonuc['ayrim'])
                            self.aday = u
                            if u and self.sabit.count==3:durum(son_aday=u)
                except (OSError, cv2.error, ValueError) as exc:
                    durum(kamera_hata=type(exc).__name__)
                finally:
                    if cap is not None: cap.release()
                if stop.is_set(): return
            self.aday = self.kose = self.ref = None
            self.bilgi = 'Kameradan görüntü alamadım. Bağlantıyı kontrol edip, kamera aç diyebilirsin. Sesle oynayabilirsin.'
            durum(kamera='görüntü yok')

    def onayla(self, game, u):
        with self.lock:
            self.game = game
            if u in (self.aday,self.sor) and self.yeni is not None:
                self.ref = self.yeni
            elif self.kose is not None:
                self.kose = self.ref = None
            self.aday = None
            self.sor = None
            self.sabit = Sabit()


def kapat_tusu():
    # Yalnızca Ctrl+Alt+Q kısayolunu kontrol et.
    while not stop.wait(.12):
        if all(ctypes.windll.user32.GetAsyncKeyState(k)&0x8000 for k in (0x11,0x12,0x51)):
            stop.set()


def main():
    durum(pid=os.getpid(), oturum='başlıyor', kamera='açılıyor')
    state, game = konum()
    voice = Ses()
    say = voice.soyle
    eye = Goz()
    eye.game = game
    threading.Thread(target=kapat_tusu,daemon=True).start()
    thread = threading.Thread(target=eye.izle,daemon=True)
    thread.start()
    try:
        hazirla()
        say('Vezir hazır. Kamerayı kontrol ediyorum.')
        durum(oturum='açık')
        until = now()+15*60
        pending, ignore, expire, told = None, None, 0., ''
        if state['moves'] and not state['result']:
            hint=api('hint',rev=state['rev'])
            durum(motor=hint['engine'],oneri=hint['uci'])
            say('Son hamle. '+move_text(game.history[-2],state['last'])+'. '+hint['say'])
        while not stop.is_set() and now()<until:
            if pending and now()>expire:
                ignore, pending = pending, None
                say('Onay gelmedi. Hamleyi kaydetmedim.')
            if eye.aday is None and eye.sor is None: ignore = None
            def haber():
                return not pending and (eye.uyari or eye.aday and eye.aday!=ignore or eye.sor and eye.sor!=ignore or
                    info['kamera'] in ('izleniyor','görüntü yok') and info['kamera']!=told)
            pcm = dinle(min(25, max(.1, (expire if pending else until)-now())), haber)
            if stop.is_set(): break
            if pending and now() > expire: continue
            if not pcm:
                if not haber(): continue
                if eye.sor and not eye.aday and eye.sor in state['legal']:
                    pending=eye.sor
                    say(move_text(game.d,pending)+'. Doğru mu? Evet veya hayır de.')
                    expire=now()+15
                    continue
                if eye.uyari and not eye.aday:
                    eye.uyari=False
                    say(eye.ihlal or 'Hamleyi net göremedim. Elini çek veya hamleyi şehir adlarıyla söyle.')
                    continue
                if not eye.aday or eye.aday == ignore:
                    told = info['kamera']
                    say(eye.bilgi)
                    continue
                cmd = eye.aday
                if cmd and cmd in state['legal']:
                    pending=cmd
                    cmd='yes'
                else:
                    continue
            else:
                cmd = komut(pcm,game)
            if not cmd: continue
            if cmd == 'stop': break
            if cmd == 'repeat':
                say(voice.son)
                continue
            if cmd == 'board':
                if info['kamera'] == 'görüntü yok':
                    durum(kamera='açılıyor')
                    told = ''
                    eye.ara.set()
                    say('Kamerayı tekrar deniyorum.')
                else:
                    say(eye.bilgi)
                continue
            if cmd == 'no':
                ignore, pending = pending, None
                say('İptal ettim.')
                continue
            if cmd == 'yes' and not pending: continue
            if cmd not in ('hint','yes'):
                if cmd == 'undo' and not state['moves']:
                    say('Henüz hamle yok.')
                    continue
                if cmd != 'undo' and cmd not in state['legal']: continue
                pending = cmd
                phrase = 'Son hamleyi geri alayım mı?' if cmd=='undo' else move_text(game.d,cmd)+'. Doğru mu?'
                say(phrase+' Evet veya hayır de.')
                expire = now()+25
                continue
            try:
                if cmd == 'yes':
                    u, pending = pending, None
                    if u=='undo':
                        api('undo', rev=state['rev'])
                        state, game = konum()
                        eye.sifirla(game)
                        say('Geri aldım. Taşı yerine koy.')
                        continue
                    ad=move_text(game.d,u)
                    api('move',rev=state['rev'],uci=u)
                    state, game = konum()
                    eye.onayla(game,u)
                    until=now()+15*60
                    durum(hamle_sayisi=len(state['moves']),son_hamle=u)
                    winsound.Beep(740,90)
                if state['result']:
                    say(state['result'])
                else:
                    hint = api('hint',rev=state['rev'])
                    durum(motor=hint['engine'],oneri=hint['uci'])
                    say((ad+'. ' if cmd=='yes' else '')+hint['say'])
            except (OSError,ValueError):
                state,game = konum()
                pending = None
                eye.sifirla(game)
                say('Masayı tekrar okudum. Lütfen yeniden dene.')
        stop.set()
        say('Sesli deneme bitti.')
    finally:
        stop.set()
        voice.close()
        thread.join(3)
        durum(oturum='kapalı',ses='kapalı',kamera='kapalı')


if __name__ == '__main__':
    try:
        main()
    except Exception as err:
        durum(oturum='hata', hata=type(err).__name__)
        raise

