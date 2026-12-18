"""Gerçek görüntüden ayrı, deterministik sinyal ve kural sınaması."""
import json
from canli_takip import Sabit
from oyun import Game,ROOT,square
import numpy as np

def dene(moves,changes):
    game=Game()
    for u in moves.split(): game.move(u)
    a=np.full((512,512,3),65,np.uint8)
    b=a.copy()
    for name,mag in changes.items():
        row,col=divmod(square(name),8)
        b[row*64:row*64+64,col*64:col*64+64]+=mag
    takip=Sabit()
    for _ in range(7):r,u,s=takip.oku(game.d,a,b)
    return [u,s,r['ihlal']]

if __name__=='__main__':
    line='d2d4 d7d5 c2c4 e7e6 d1a4 c8d7 a4c2 c7c5 d4c5'
    res={'at':dene(line,{'b8':42,'c6':62}),
         'zayif_at':dene(line,{'b8':2,'c6':86,'c5':21,'c7':5}),
         'duz_alma':dene(line+' b8c6',{'c5':42,'c6':56}),
         'uc_kare':dene('',{'e2':52,'e5':61}),
         'normal':dene('',{'e2':52,'e4':61}),
         'sabit':dene('',{}),
         'tek_kare':dene('',{'e2':57})}
    print(json.dumps(res,ensure_ascii=False))
    assert res['at'][0]=='b8c6' and res['zayif_at'][:2]==[None,'b8c6']
    assert 'Piyon düz' in res['duz_alma'][2] and res['uc_kare'][2]
    assert res['normal'][0]=='e2e4'
    assert not any(res['tek_kare']+res['sabit'])
    (ROOT/'deney'/'takip_kural.json').write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf8')
