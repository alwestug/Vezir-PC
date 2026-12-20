"""UCI varyantlarından kısa, denetlenebilir bir ders oluşturur."""
from oyun import *
import math
from functools import lru_cache

def cp(kind,n):
    return int(n) if kind=='cp' else (100000-abs(int(n)))*(1 if int(n)>0 else -1)
def short(u):return u[:2]+'–'+u[2:4]+(NAMES[u[4].upper()] if len(u)>4 else '')
def read_lines(engine,fen,legal,k=5,forced=None):
    with engine.lock:
        try:
            if not engine.p or engine.p.poll() is not None:engine._start()
            engine._send("ucinewgame")
            engine._send("setoption name MultiPV value "+str(1 if forced else min(k,len(legal))))
            engine._send("isready");engine._read("readyok",4)
            engine._send('position fen '+fen)
            engine._send('go depth 10 movetime 2200'+(' searchmoves '+forced if forced else ''))
            limit=time.monotonic()+6
            batches={}
            while True:
                line=engine.q.get(timeout=max(.1,limit-time.monotonic()))
                if line is None or time.monotonic()>limit:raise TimeoutError
                if line.startswith('bestmove'):break
                if not line.startswith('info depth ') or ' pv ' not in line or ' score ' not in line:continue
                a=line.split()
                if 'upperbound' in a or 'lowerbound' in a:continue
                pv=a[a.index('pv')+1:]
                if not pv or pv[0] not in legal:continue
                depth=int(a[2]);kind,n=a[a.index('score')+1:a.index('score')+3]
                batches.setdefault(depth,{})[pv[0]]={'uci':pv[0],'score':cp(kind,n),'kind':kind,'raw':int(n),'depth':depth,'pv':pv[:4]}
            engine._send('setoption name MultiPV value 1')
            if not batches:return []
            target=1 if forced else min(len(legal),k)
            depth=max((d for d in batches if len(batches[d])==target),default=max(batches))
            return sorted(batches[depth].values(),key=lambda a:-a['score'])
        except (OSError,RuntimeError,TimeoutError,queue.Empty,ValueError,IndexError):
            engine.close();return []

def describe(d,u):
    a=square(u);b=square(u[2:]);piece=d.izgara[a].upper()
    child=next(x for x in yasal_hamleler(d) if x.hamle==u)
    if _check(child):
        if not yasal_hamleler(child):return 'Şah mat. Rakibin hiçbir yasal cevabı kalmıyor.'
        return 'Şah çekiyor. Rakip önce şah tehdidini gidermek zorunda.'
    if piece=='K' and abs(a-b)==2:return 'Rokla şahı kenara alırken kaleyi de oyuna sokuyor.'
    if d.izgara[b]!='.':return NAMES[d.izgara[b].upper()]+' alıyor. Karşı alışları kontrol et.'
    if len(u)==5:return 'Piyonu terfi ettiriyor.'
    if piece in 'NB' and a//8 in (0,7) and b//8 not in (0,7):return 'Hafif taşı başlangıç sırasından çıkarıyor.'
    if u[2:4] in ('d4','e4','d5','e5'):return 'Merkezdeki dört kareden birine yerleşiyor.'
    return 'Rakibin en güçlü cevabını bulup sonraki hamleni planla.'
def _check(d):
    from kurallar import _sahta_mi
    return _sahta_mi(d.izgara,d.sira=='w')

def lesson(g,profile='best'):
    if profile not in ('best','position','attack','practice'):raise ValueError('Bilinmeyen ders.')
    children,_,result=g.status()
    if result:raise ValueError(result)
    by={x.hamle:x for x in children}
    rows=read_lines(g.engine,g.fen,by,7 if profile=='practice' else 4)
    if not rows:
        a=g.hint();a.update(reason=describe(g.d,a['uci']),variation=[],options=[],mode='best');return a
    top=rows[0]
    pick=top
    if profile=='practice' and abs(top['score'])<9000:
        candidates=[v for v in rows if 30<=top['score']-v['score']<=160 and v['kind']=='cp']
        if candidates:pick=min(candidates,key=lambda v:abs(top['score']-v['score']-75))
    if profile in ('attack','position') and abs(top['score'])<9000:
        def bonus(v):
            u=v['uci'];x=by[u];p=g.d.izgara[square(u)].upper()
            if profile=='attack':
                return 25*_check(x)+14*(g.d.izgara[square(u[2:])]!='.')
            return 28*(p=='K' and abs(square(u)-square(u[2:]))==2)+16*(u[2:4] in ['d4','d5','e4','e5'])+11*(p in 'NB' and u[1] in '18')
        pick=max([v for v in rows if top['score']-v['score']<=30],key=lambda v:v['score']+bonus(v))
    u=pick['uci'];side="Beyaz" if g.d.sira=='w' else "Siyah"
    reason=describe(g.d,u)
    if profile=='practice':
        reason=('Alıştırma hamlesi. En iyi yanıtı sen bul.' if pick!=top else 'Kontrollü hata adayı bulunmadı. En güçlü hamle seçildi.')
    deger=deger_sozu(f"{pick.get('kind','')} {pick.get('raw','')}",side)
    return dict(rev=g.rev,uci=u,engine="Stockfish · "+str(pick['depth'])+" kat",side=side,
        say=f"{side} için önerim. "+move_text(g.d,u)+"."+((" "+deger) if deger else ""),mode=profile,
        reason=reason,variation=pick['pv'],options=[x['uci'] for x in rows[:3]],deliberate=pick!=top and profile=='practice')

def review(g):
    if len(g.history)<2:raise ValueError("Önce bir hamle yap.")
    d=g.history[-2];played=g.d.hamle
    fen=" ".join(durum_fen(d).split()[:4])+f" {g.half[-2]} {1+(len(g.history)-2)//2}"
    legal=[x.hamle for x in yasal_hamleler(d)]
    best=read_lines(g.engine,fen,legal,1)
    actual=best if best and best[0]['uci']==played else read_lines(g.engine,fen,legal,1,played)
    if not best or not actual or actual[0]['uci']!=played:raise ValueError('Bu ders için Stockfish gerekli.')
    b,a=best[0],actual[0]
    diff=max(0,b['score']-a['score'])
    loss=diff if a['kind']==b['kind']=='cp' and a['depth']==b['depth'] else None
    grade='Motorun ilk tercihi' if b['uci']==played else 'Yakın seçenek' if diff<40 else 'Daha iyisi vardı' if diff<110 else 'Tekrar dene'
    if b['kind']=='mate' or a['kind']=='mate':
        grade='Mat fırsatı' if b['score']>0 and b['kind']=='mate' else 'Mat tehdidi'
    phrase=short(played)+' · '+grade
    if loss is not None:phrase+=' · '+str(round(loss/100,2)).replace('.',',')+' piyon farkı'
    if len(a['pv'])>1:phrase+='. Olası yanıt '+short(a['pv'][1])
    phrase+='. '+short(b['uci'])+' hamlesini incele. '+describe(d,b['uci'])
    return dict(rev=g.rev,played=played,best=b['uci'],loss=loss,grade=grade,review=phrase,answer=a['pv'][1:3],line=b['pv'])
def archive(g):
    states=[]
    for i,d in enumerate(g.history):
        fen=" ".join(durum_fen(d).split()[:4])+f" {g.half[i]} {i//2+1}"
        states.append({'ply':i,'move':d.hamle or None,'fen':fen})
    return dict(rev=g.rev,positions=states)
