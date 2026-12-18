"""Kamera için eşleme, tahta kaydı ve eğitmen sınamaları. Aygıt açılmaz."""
import json, sys
from oyun import Game, yasal_hamleler
from sunucu import match_physical
from egitmen import lesson,review,archive

def session(engine=False):
    g=Game()
    ok=0
    modes=[]
    try:
        for line in ('e2e4 c7c5 e4e5 d7d5 e5d6','e2e4 e7e5 g1f3 b8c6 f1c4 g8f6 e1g1','f2f3 e7e5 g2g4 d8h4'):
            g.reset()
            for i,m in enumerate(line.split()):
                prev=g.fen
                assert match_physical(g.d,g)["match"]=="same"
                child=next(x for x in yasal_hamleler(g.d) if x.hamle==m)
                for _ in range(2):
                    assert match_physical(child,g)==dict(match="move",rev=g.rev,uci=m)
                g.move(m)
                g.undo()
                assert g.fen==prev
                g.move(m)
                assert archive(g)["positions"][-1]["fen"]==g.fen
                if i>=1:assert match_physical(g.history[0],g)["match"]=="unknown"
                ok+=1
        assert "Mat" in g.state()["result"]
        g.reset()
        if engine:
            for name in ("best","position","attack","practice"):
                h=lesson(g,name)
                assert h['uci'] in g.state()['legal'] and h['engine'].startswith('Stockfish'),h['engine']
                assert h['mode']==name
                modes.append([name,h['uci'],h.get('deliberate',False)])
            g.move("e2e4")
            note=review(g)
            assert note['played']=='e2e4' and len(note['best'])>=4
        return dict(positions=ok,modes=modes,review=note["review"] if engine else None)
    finally:
        g.engine.close()

if __name__=='__main__':print(json.dumps(session('--motor' in sys.argv),ensure_ascii=False,indent=2))
