"""Kural motoru, yerel UCI istemcisi ve masa başı oturumu."""
import sys, os, shutil, subprocess, re, time, threading, queue
from pathlib import Path
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT/'core'))
from kurallar import baslangic, yasal_hamleler, _sahta_mi, kare_adi
from takip import durum_fen

NAMES = dict(zip("KQRBNP",["Şah","Vezir","Kale","Fil","At","Piyon"]))
NUM = ["","bir","iki","üç","dört","beş","altı","yedi","sekiz"]
FILES = ["a","be","ce","de","e","fe","ge","ha"]
def square(s): return 8*(8-int(s[1]))+ord(s[0])-97
def say_square(s): return f"{FILES[ord(s[0])-97]} {NUM[int(s[1])]}"
def move_text(d,u):
    p=d.izgara[square(u)].upper()
    if p=="K" and u[0]=='e' and u[2] in 'gc':
        return "Kısa rok" if u[2]=='g' else "Uzun rok"
    return f"{NAMES[p]}, {say_square(u)}, {say_square(u[2:])}" + (f", terfi {NAMES[u[4].upper()]}" if len(u)==5 else "")

def deger_sozu(score, side):
    """Stockfish skorunu ('cp 26', 'mate 3') Türkçe değerlendirme cümlesine çevirir."""
    try:
        tur, deger = str(score).split()[:2]
        n = int(deger)
    except (ValueError, TypeError):
        return ""
    if tur == "cp":
        p = n / 100.0
        if abs(p) < 0.05:
            return "Değerlendirme eşit."
        return f"Değerlendirme {side} lehine {'artı' if p > 0 else 'eksi'} {abs(p):.1f} piyon.".replace(".", ",")
    if tur == "mate":
        return f"{side} {abs(n)} hamlede mat edebilir." if n > 0 else f"{side} mat tehdidi altında."
    return ""


def engine_args():
    for a in [os.getenv("STOCKFISH"),ROOT/"model"/"stockfish",ROOT/"model"/"stockfish.exe",shutil.which("stockfish"),"/usr/games/stockfish"]:
        if a and Path(a).is_file(): return [str(a)]
    if os.name=="nt" and shutil.which("wsl.exe"):
        for f in [ROOT.parent/"sf_x86"/"stockfish-sf17.1-x86",Path.home()/"Desktop"/"ChatGPT_T3_Yarisma"/"Satranc"/"sf_x86"/"stockfish-sf17.1-x86", Path.home()/"Desktop"/"Claude"/"03_T3_Gemstone"/"satranc"/"sf_x86"/"stockfish-sf17.1-x86"]:
            if f.is_file():
                f=f.resolve()
                return ["wsl.exe","-d","Ubuntu-22.04","-e","/mnt/"+f.drive[0].lower()+f.as_posix()[2:]]
    return []

class UCI:
    def __init__(self):
        self.p=None
        self.lock=threading.Lock()
    def _send(self,text):
        self.p.stdin.write(text+"\n")
        self.p.stdin.flush()
    def _read(self,prefix,timeout):
        end=time.monotonic()+timeout
        score=""
        while time.monotonic()<end:
            line=self.q.get(timeout=max(.01,end-time.monotonic()))
            if line is None: raise RuntimeError('UCI kapandı')
            if line.startswith("info ") and " score " in line: score=" ".join(line.split(" score ")[1].split()[:2])
            if line.startswith(prefix):return line,score
        raise TimeoutError
    def _start(self):
        args=engine_args()
        if not args: raise FileNotFoundError
        self.p=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,encoding='utf8',errors='replace',creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        self.q=queue.Queue()
        def pump(proc,q):
            for line in proc.stdout: q.put(line.strip())
            q.put(None)
        threading.Thread(target=pump,args=(self.p,self.q),daemon=True).start()
        self._send("uci")
        self._read("uciok",10)
        self._send("setoption name Threads value 1")
        self._send("setoption name Hash value 16")
    def choose(self,fen,legal):
        with self.lock:
            try:
                if not self.p or self.p.poll() is not None:self._start()
                self._send("ucinewgame")
                self._send("isready")
                self._read("readyok",3)
                self._send("position fen "+fen)
                self._send("go depth 11 movetime 1300")
                line,score=self._read("bestmove",5)
                u=line.split()[1]
                if u not in legal:raise ValueError
                return u,"Stockfish",score
            except (OSError,RuntimeError,queue.Empty,TimeoutError,IndexError,ValueError):
                self.close()
                return None,"",""
    def close(self):
        if self.p:
            try:self._send("quit"); self.p.wait(timeout=1)
            except Exception:self.p.kill()
            self.p=None

def fallback(d,children):
    values = dict(zip('KQRBNP.',(0,900,500,330,320,100,0)))
    def score(t):
        return sum((1 if a.isupper()==(d.sira=="w") else -1)*(values[a.upper()]+(10 if i in (27,28,35,36) else 0)) for i,a in enumerate(t.izgara) if a!='.')
    def minimax(t):
        replies=yasal_hamleler(t)
        if not replies:return 100000 if _sahta_mi(t.izgara,t.sira=="w") else 0
        return min(map(score,replies))
    return max(children, key=minimax).hamle

def key(d):
    ep=d.gecerken
    if ep>=0 and not any(square(t.hamle[2:])==ep and d.izgara[square(t.hamle)].upper()=="P" for t in yasal_hamleler(d)):
        ep=-1
    return d.izgara,d.sira,d.rok,ep
def material(g):
    extras=[(i,p.upper()) for i,p in enumerate(g) if p not in ".Kk"]
    if not extras:return True
    if len(extras)==1:return extras[0][1] in 'BN'
    return all(p=='B' for i,p in extras) and len({(i//8+i%8)%2 for i,p in extras})==1

class Game:
    def __init__(self):
        self.lock=threading.RLock()
        self.engine=UCI()
        self.rev=0
        self.reset()
    def reset(self):
        self.history=[baslangic()]
        self.half=[0]
        self.keys=[key(self.d)]
        self.rev+=1
    @property
    def d(self):return self.history[-1]
    @property
    def fen(self):return " ".join(durum_fen(self.d).split()[:4])+f" {self.half[-1]} {1+(len(self.history)-1)//2}"
    def status(self):
        d=self.d
        check=_sahta_mi(d.izgara,d.sira=="w")
        children=yasal_hamleler(d)
        result=''
        if not children:
            result=("Mat · "+("Siyah" if d.sira=="w" else "Beyaz")+" kazandı") if check else "Pat · Berabere"
        elif material(d.izgara):result="Yetersiz taş · Berabere"
        elif self.half[-1]>=150: result="75 hamle · Berabere"
        elif self.keys.count(self.keys[-1])>=5:result="Beş tekrar · Berabere"
        return ([] if result else children),check,result
    def state(self):
        children,check,result=self.status()
        return dict(fen=self.fen,rev=self.rev,turn=self.d.sira,legal=[t.hamle for t in children],check=check,result=result,last=self.d.hamle or None,moves=[t.hamle for t in self.history[1:]],claim=self.half[-1]>=100 or self.keys.count(self.keys[-1])>=3)
    def undo(self):
        if len(self.history)>1:
            self.history.pop();self.half.pop();self.keys.pop();self.rev+=1
    def move(self,u):
        t=next((x for x in self.status()[0] if x.hamle==u),None)
        if not t: raise ValueError("Bu konumda bu hamle yapılamaz.")
        d=self.d
        reset=d.izgara[square(u)].upper()=="P" or d.izgara[square(u[2:])]!="."
        self.half.append(0 if reset else self.half[-1]+1)
        self.history.append(t);self.keys.append(key(t));self.rev+=1
    def hint(self):
        children,_,result=self.status()
        if result:raise ValueError(result)
        u,engine,score=self.engine.choose(self.fen,[t.hamle for t in children])
        if not u:u,engine=fallback(self.d,children),"Yerel arama · 2 yarım hamle"
        side="Beyaz" if self.d.sira=="w" else "Siyah"
        return dict(rev=self.rev,uci=u,engine=engine,score=score,side=side,say=f"{side} için önerim. "+move_text(self.d,u)+".")
