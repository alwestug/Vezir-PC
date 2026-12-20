"""Yerel Türkçe mikrofon komutu. Model yalnızca açıkça verilen dizinden okunur."""
import os,sys,re,json,base64,threading,subprocess,shutil
import numpy as np
from oyun import NAMES,square,NUM,ROOT
if sys.platform=="win32" and sys.version_info[:2]==(3,12):
    sys.path.insert(0,str(ROOT/"vendor"))
CITY="adana bursa ceyhan denizli edirne fatih giresun hatay".split()
ALT=dict(zip(CITY,"abcdefgh"))
ALT.update(dict(zip("a be ce de e fe ge ha".split(),"abcdefgh")))
ALT.update({"ankara":"a","bolu":"b","candan":"c","fatsa":"f","gaziantep":"g","hakkari":"h"})
NUMS={w:str(i) for i,w in enumerate(NUM) if w}
PIECE={v.lower():k for k,v in NAMES.items()}
def normalize(s):
    return re.sub(r"\s+"," ",s.replace("İ","i").replace("I","ı").lower().replace("’","").replace("'","").strip(" .!?")).strip()
def resolve(d,txt,legal):
    txt=normalize(txt)
    if txt in ("buraya oyna","şuraya oyna","buraya","şuraya","öneriyi söyle","tekrar söyle"):return "screen-hint"
    if txt in ("sesi kapat","sessiz","sus"):return "screen-mute"
    if txt in ("öner","öneri","hamle öner","sonraki hamle","hamle önerisi","yardım"):return "hint"
    if txt in ("geri","geri al","hamleyi geri al"):return "undo"
    if txt in ("kısa rok","uzun rok"):
        row="1" if d.sira=="w" else "8"
        u="e"+row+("g" if txt=="kısa rok" else "c")+row
        if u in legal and d.izgara[square(u)].upper()=="K":return u
        return None
    if txt in legal:return txt
    txt=re.sub(r"([1-8])(den|dan|ye|ya|e|a)\b",r"\1",txt)
    txt=re.sub(r"([a-h])([1-8])",r" \1 \2 ",txt)
    words=txt.replace(","," ").replace("-"," ").split()
    expected=PIECE.get(words[0]) if words else None
    if expected: words.pop(0)
    if len(words)>2 and words[2] in ("den","dan"):words.pop(2)
    if len(words)==5 and words[4] in ("ye","ya","e","a"):words.pop()
    if len(words) not in (4,5):return None
    vals=[ALT.get(t,t) if i%2==0 else NUMS.get(t,t) for i,t in enumerate(words[:4])]
    u="".join(vals)
    if len(words)==5:u+=PIECE.get(words[4],words[4]).lower()
    if u not in legal or (expected and d.izgara[square(u)].upper()!=expected):return None
    return u

lock=threading.Lock()
model=None
grammar=None
_ACTIONS=("öner","öneri","hamle öner","sonraki hamle","hamle önerisi",
          "yardım","geri al","hamleyi geri al","kısa rok","uzun rok",
          "buraya oyna","şuraya oyna","buraya","şuraya","öneriyi söyle","tekrar söyle",
          "sesi kapat","sessiz","sus")
_STOP="yapma hayır iptal değil dokuz sıfır on oynama alma istemiyorum yanlış dur bekle".split()

def _grammars(v):
    # Her giriş ayrı bir sözcük dizisidir. Dilbilgisi, tahtada o anda
    # hangi hamlelerin yasal olduğuna bakmaz. Bu kontrol resolve'a aittir.
    def build(phrases):
        supported=[" ".join(p.split()) for p in phrases
                   if all(v.vosk_model_find_word(w)>=0 for w in p.split())]
        return json.dumps(list(dict.fromkeys(supported+["[unk]"])),ensure_ascii=False)
    cities=[f for f in ALT if len(f)>2]
    primary=[f"{f} {n}" for f in cities for n in NUMS]
    primary.extend(_ACTIONS)
    primary.extend(PIECE)
    primary.extend(_STOP)
    # Kısa harfler şehirlerle aynı gramerde birbirini bastırabiliyor.
    # Bu sözlükte 'ce', 'ge' ve 'a' yok. 'c' ve 'g' sözlükte mevcut.
    files="be c de e fe g ha".split()
    short=[f"{f} {n} {h} {n}" for f in files for h in files for n in NUMS]
    return build(primary),build(short)

def _decode(pcm,gr):
    from vosk import KaldiRecognizer
    rec=KaldiRecognizer(model,16000,gr)
    rec.SetWords(True)
    rec.AcceptWaveform(pcm)
    out=json.loads(rec.FinalResult())
    tokens=out.get("text","").split()
    conf=[float(w["conf"]) for w in out.get("result",[])]
    if len(tokens)!=len(conf) or not tokens or "[unk]" in tokens:
        return [],[]
    return tokens,conf

def recognize(pcm):
    global model,grammar
    if not 3200<=len(pcm)<=320000 or len(pcm)%2:raise ValueError("Ses çok kısa veya 10 saniyeden uzun.")
    x=np.frombuffer(pcm,dtype="<i2").astype(np.float32)
    if np.std(x)<24:
        return ""
    with lock:
        from vosk import Model,SetLogLevel
        if model is None:
            SetLogLevel(-1)
            local_model=Model(str(ROOT/"model"/"vosk-model-small-tr-0.3"))
            grammar=_grammars(local_model)
            model=local_model
        words,conf=_decode(pcm,grammar[0])
        if not words or any(w in _STOP for w in words):
            return ""
        text=" ".join(words)
        if text in _ACTIONS:
            return text if min(conf)>=.8 else ""
        core=words[1:] if words[0] in PIECE else words
        if len(core)==4 and core[0] in ALT and core[1] in NUMS and core[2] in ALT and core[3] in NUMS:
            return text if min(conf)>=.72 else ""
        # Bir şehir, ek sözcük veya tek rakam duyulduysa onu başka bir
        # hamleyle değiştirme. İkinci okumada da aynı iki rakam gerekli.
        if len(words)!=2 or not all(w in NUMS for w in words) or min(conf)<.7:
            return ""
        short,scores=_decode(pcm,grammar[1])
        if (len(short)==4 and short[1::2]==words and all(w in ALT for w in short[::2])
                and min(scores)>=.52 and sum(scores)/4>=.78):
            return " ".join(short)
        return ""
def speak_wav(text):
    if os.name=="nt":
        b=base64.b64encode(text.encode('utf8')).decode()
        script="""$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
Add-Type -AssemblyName System.Speech
$s=New-Object System.Speech.Synthesis.SpeechSynthesizer
$tr=$s.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -eq 'tr-TR' } | Select-Object -First 1
if($null -eq $tr){ throw 'tr-TR' }
$s.SelectVoice($tr.VoiceInfo.Name)
if($s.Voice.Culture.Name -ne 'tr-TR'){ throw 'tr-TR' }
$m=New-Object System.IO.MemoryStream
$s.SetOutputToWaveStream($m)
$s.Rate=-1
$s.Speak([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('"""+b+"""')))
$s.SetOutputToNull()
[Console]::OpenStandardOutput().Write($m.ToArray(),0,$m.Length)
$s.Dispose()
"""
        # Windows PowerShell, OneCore Türkçe sesini görmeyip İngilizceye
        # sessizce dönebilir. Önce PowerShell 7'yi ve Türkçe kültürü denetle.
        for exe in filter(None,(shutil.which("pwsh.exe"),shutil.which("powershell.exe"))):
            try:
                result=subprocess.run([exe,"-NoProfile","-NonInteractive","-EncodedCommand",
                    base64.b64encode(script.encode('utf-16-le')).decode()],timeout=10,
                    capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
                if result.returncode==0 and result.stdout.startswith(b"RIFF"):
                    return result.stdout
            except (OSError,subprocess.TimeoutExpired):
                continue
        raise ValueError("Türkçe ses açılamadı. Türkçe konuşma paketini ve PowerShell 7 kurulumunu kontrol edin.")
    exe=shutil.which("espeak-ng") or shutil.which("espeak")
    if not exe:raise ValueError("Türkçe ses için espeak-ng kurulmalı.")
    return subprocess.check_output([exe,"-v","tr","-s","140","--stdout",text],timeout=10)
