"""Microsoft Tolga ile çevrimdışı sentetik ses deneyi. Mikrofon ve hoparlör açılmaz."""
from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import platform
import subprocess
import shutil
import time
import wave

import numpy as np
import ses
from oyun import ROOT, Game

BASE = ROOT / "ses_deney"
PS = r"""
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
Add-Type -AssemblyName System.Speech
$s=New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $s.SelectVoice('Microsoft Tolga')
    if($s.Voice.Name -ne 'Microsoft Tolga'){ throw 'Microsoft Tolga bulunamadı' }
    while($null -ne ($row=[Console]::ReadLine())) {
        $a=$row.Split(' ')
        $m=New-Object System.IO.MemoryStream
        try {
            $s.SetOutputToWaveStream($m)
            $s.Rate=[int]$a[0]
            $s.Speak([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($a[1])))
            $s.SetOutputToNull()
            [Console]::WriteLine([Convert]::ToBase64String($m.ToArray()))
        } finally { $m.Dispose() }
    }
} finally { $s.Dispose() }
"""

def synth(pairs):
    if os.name!="nt":
        raise RuntimeError("Test için Windows ve Microsoft Tolga kurulu olmalı.")
    data="".join(str(rate)+" "+base64.b64encode(txt.encode()).decode()+"\n" for txt,rate in pairs)
    command=[shutil.which("pwsh.exe") or "powershell.exe","-NoProfile","-NonInteractive","-EncodedCommand",
             base64.b64encode(PS.encode("utf-16-le")).decode()]
    r=subprocess.run(command,input=data.encode(),capture_output=True,timeout=240,
                     creationflags=subprocess.CREATE_NO_WINDOW)
    if r.returncode:
        raise RuntimeError("Microsoft Tolga açılamadı. Türkçe ses paketini kontrol edin.")
    audio=r.stdout.splitlines()
    if len(audio)!=len(pairs):
        raise RuntimeError("Eksik yapay kayıt")
    result=[]
    for b in audio:
        with wave.open(io.BytesIO(base64.b64decode(b))) as wav:
            if wav.getnchannels()!=1 or wav.getsampwidth()!=2:
                raise RuntimeError("Beklenen WAV biçimi 16 bit tek kanal.")
            x=np.frombuffer(wav.readframes(wav.getnframes()),dtype="<i2")
            y=np.interp(np.arange(0,len(x),wav.getframerate()/16000),np.arange(len(x)),x)
            # Gerçek tarayıcı işleyicisinin ön/son sessizliklerini kullanır.
            result.append(bytes(8000)+np.rint(y).astype("<i2").tobytes()+bytes(12000))
    return result


DEV=[
    ("şehir","Edirne iki Edirne dört","e2e4",""),
    ("şehir","Giresun bir Fatih üç","g1f3",""),
    ("şehir","Denizli iki Denizli dört","d2d4",""),
    ("şehir","Adana iki Adana dört","a2a4",""),
    ("şehir","Bursa bir Ceyhan üç","b1c3",""),
    ("şehir","Edirne yedi Edirne beş","e7e5","e2e4"),
    ("harf","E iki e dört","e2e4",""),
    ("harf","ge bir fe üç","g1f3",""),
    ("harf","de iki de dört","d2d4",""),
    ("harf","be bir ce üç","b1c3",""),
    ("işlem","öneri","hint",""),
    ("işlem","geri al","undo","e2e4"),
    ("yasadışı","Edirne iki Edirne beş","",""),
    ("yasadışı","Giresun bir Fatih dört","",""),
    ("geçersiz","Edirne iki Edirne dokuz","",""),
    ("geçersiz","Edirne iki Edirne dört yapma","",""),
    ("geçersiz","Edirne iki dört","",""),
    ("geçersiz","şimdi eve gidiyorum","",""),
    ("geçersiz","hayır geri alma","",""),
    ("geçersiz","Bugün hava çok güzel","","")
]

def state(path):
    game=Game()
    for u in path.split():
        game.move(u)
    return game.d,game.state()["legal"]


def old_module():
    spec=importlib.util.spec_from_file_location("eski_ses",BASE/"eski_ses.py")
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def phrase(uci, names):
    return " ".join(names[ord(s)-97] if s.isalpha() else ses.NUM[int(s)] for s in uci)


def holdout():
    # Her iki rengin başlangıçtaki tüm yasal hamleleri. Geliştirmede
    # kullanılan sesli örnekler bu listeden tamamen çıkarılır.
    rows=[]
    dev={text.lower() for _,text,_,_ in DEV}
    for path in ("","e2e4"):
        _,moves=state(path)
        for uci in sorted(moves):
            for kind,names in (("şehir",ses.CITY),("harf","a be ce de e fe ge ha".split())):
                text=phrase(uci,names)
                if text not in dev:
                    rows.append((kind,text,uci,path))
    rows.extend([
        ("şehir","Edirne dört Denizli beş","e4d5","e2e4 d7d5"),
        ("şehir","Fatih bir Ceyhan dört","f1c4","e2e4 e7e5"),
        ("şehir","Giresun sekiz Fatih altı","g8f6","e2e4 e7e5 g1f3"),
        ("şehir","Edirne bir Giresun bir","e1g1","e2e4 e7e5 g1f3 b8c6 f1c4 g8f6"),
        ("şehir","Adana beş Bursa altı","a5b6","a2a4 h7h6 a4a5 b7b5"),
        ("taşlı","at Giresun bir Fatih üç","g1f3",""),
        ("taşlı","piyon Denizli iki Denizli dört","d2d4",""),
        ("işlem","yardım","hint",""),
        ("işlem","hamle öner","hint",""),
        ("işlem","sonraki hamle","hint",""),
        ("işlem","hamleyi geri al","undo","e2e4"),
    ])
    # Bazı ifadelerin farklı tahta durumlarında aynı olmasına izin verme.
    unique={x[1].lower():x for x in rows}
    out=list(unique.values())
    for text in [
        "Edirne iki Edirne altı","Bursa bir Ceyhan dört","Denizli iki Giresun dört",
        "Hatay iki Hatay bir","Fatih bir Fatih dört","Edirne yedi Edirne altı",
        "Edirne bir Giresun bir","Giresun bir Hatay dört","Edirne iki Edirne iki",
        "at Edirne iki Edirne dört","e iki e beş","de iki de altı"
    ]:
        out.append(("yasadışı",text,"",""))
    for text in [
        "iki dört","yedi beş","iki üç","üç dört","e iki dört","e dört",
        "Edirne iki","Edirne iki Edirne","Bursa bir üç","Denizli iki Denizli sıfır",
        "Edirne iki Edirne dört değil","hayır Edirne iki Edirne dört",
        "Adana iki Adana dört oynama","Edirne iki Edirne dört iptal",
        "Edirne iki Edirne dört Denizli iki Denizli dört","bu bir oyun",
        "yeni oyun","hamle yapma","öneri istemiyorum","geri alma",
        "merhaba nasılsın","bekle biraz","bana bir çay ver","şehir şehir geziyoruz",
        "bir iki üç dört","benim adım Talha","kayıt denemesi"
    ]:
        out.append(("geçersiz",text,"",""))
    return out


def text_tests():
    # Yasal ve metin olarak bütünüyle kapsanan ifadeler.
    checks=[
        ("e2e4","e2e4",""),("E2-E4","e2e4",""),("E2 den E4 e","e2e4",""),
        ("E2’den E4’e","e2e4",""),("E İKİ E DÖRT","e2e4",""),
        ("Giresun bir Fatih üç","g1f3",""),("at g bir f üç","g1f3",""),
        ("kısa rok","e1g1","e2e4 e7e5 g1f3 b8c6 f1c4 g8f6"),
        ("uzun rok","",""),("geri al","undo","e2e4"),("öneri","hint",""),
        ("g1f4","",""),("yanlış e2e4","",""),("e2e4 oynama","",""),
        ("e iki e dört ya da d iki d dört","",""),("E2e4","","e2e4"),
        ("At e iki e dört","",""),("iki dört","",""),("e iki dört","",""),
        ("Edirne iki Edirne dört yapma","",""),("Edirne iki Edirne sıfır","","")
    ]
    for kind,text,expected,path in holdout()+DEV:
        if expected or kind=="yasadışı":checks.append((text,expected,path))
    for txt,expected,path in checks:
        board,legal=state(path)
        got=ses.resolve(board,txt,legal) or ""
        if got!=expected:raise AssertionError((txt,expected,got,path))
    for b in (b"",bytes(3199),bytes(3201),bytes(320002)):
        try:ses.recognize(b)
        except ValueError:pass
        else:raise AssertionError("Geçersiz PCM uzunluğu kabul edildi")
    return len(checks)


def score(records,branch):
    pos=[r for r in records if r["hedef"]]
    neg=[r for r in records if not r["hedef"]]
    good=sum(r[branch]==r["hedef"] for r in pos)
    miss=sum(not r[branch] for r in pos)
    bad=sum(bool(r[branch]) for r in neg)
    return dict(pozitif=len(pos),dogru=good,yanlis_ret=miss,yanlis_komut=len(pos)-good-miss,
                negatif=len(neg),yanlis_kabul=bad)


def add_noise(pcm,rng):
    x=np.frombuffer(pcm,dtype="<i2").astype(np.float64)
    rms=float(np.sqrt(np.mean(x*x)))
    y=x+rng.normal(0,rms/10,len(x))
    return np.rint(y).clip(-32768,32767).astype("<i2").tobytes()


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--cikti",type=Path,default=BASE/("kosu_"+str(time.time_ns())))
    ap.add_argument("--metin",action="store_true")
    args=ap.parse_args()
    n=text_tests()
    print("Metin testleri",n,flush=True)
    if args.metin:return
    args.cikti.mkdir(parents=True,exist_ok=False)
    legacy=old_module()
    tests=[("geliştirme",*r,-1) for r in DEV]
    tests.extend(("kontrol",*r,(-2,0,1)[i%3]) for i,r in enumerate(holdout()))
    source=synth([(r[2],r[-1]) for r in tests])
    rng=np.random.default_rng(20261214)
    pairs=list(zip(tests,source,strict=True))
    for row,audio in list(pairs):
        if row[0]=="kontrol":
            pairs.append((("20 dB",)+row[1:],add_noise(audio,rng)))
    for i in (1,3,5):
        pairs.append((("kontrol","sessiz",str(i)+" sn sessizlik","","",0),bytes(32000*i)))
    for amp in (10,100,500):
        noise=np.rint(rng.normal(0,amp,48000)).astype("<i2").tobytes()
        pairs.append((("kontrol","gürültü","Beyaz gürültü "+str(amp),"","",0),noise))
    print("Sentetik kayıtlar hazır",len(pairs),flush=True)
    out=[]
    for i,((group,kind,phrase_text,target,path,rate),audio) in enumerate(pairs):
        d,legal=state(path)
        record=dict(grup=group,tur=kind,ifade=phrase_text,hedef=target,oyun=path,hiz=rate,
                    pcm_sha256=hashlib.sha256(audio).hexdigest())
        for label,mod in (("eski",legacy),("yeni",ses)):
            tic=time.perf_counter()
            text=mod.recognize(audio)
            record[label+"_ms"]=round((time.perf_counter()-tic)*1000,2)
            record[label+"_metin"]=text
            action=mod.resolve(d,text,legal) or ""
            if action and action not in ("hint","undo") and action not in legal:
                raise AssertionError("Yasal olmayan hamle önerildi.")
            record[label]=action
        out.append(record)
        if (i+1)%30==0:print("Sınanan",i+1,flush=True)
    with (args.cikti/"deney.csv").open("w",newline="",encoding="utf8") as f:
        w=csv.DictWriter(f,fieldnames=out[0].keys())
        w.writeheader()
        w.writerows(out)
    digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    report=dict(kaynak="Microsoft Tolga tr-TR",mikrofon=False,oynatici=False,ornekleme_hz=16000,
                tohum=20261214,python=platform.python_version(),numpy=np.__version__,
                metin_test=n,gecersiz_pcm_test=4,toplam=len(out),sha256={str(p.relative_to(ROOT)):digest(p) for p in
                    [ROOT/"ses.py",ROOT/"ses_test.py",BASE/"eski_ses.py",*(x for x in (ROOT/"model"/"vosk-model-small-tr-0.3").rglob("*") if x.is_file())]})
    for group in ("geliştirme","kontrol","20 dB"):
        rr=[r for r in out if r["grup"]==group]
        sub={}
        for kind in ["genel",*sorted({r["tur"] for r in rr})]:
            rows=[r for r in rr if kind=="genel" or kind==r["tur"]]
            sub[kind]={label:score(rows,label) for label in ("eski","yeni")}
        report[group]=sub
        print(group,sub["genel"])
    ms=[r["yeni_ms"] for r in out if r["grup"]=="kontrol" and r["hedef"]]
    report["yeni_ms"]={"medyan":round(float(np.median(ms)),2),"p95":round(float(np.percentile(ms,95)),2)}
    (args.cikti/"sonuc.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(args.cikti)

if __name__=="__main__":main()
