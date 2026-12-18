"""Windows x64, Python 3.12. İlk açılışta uygulamaya özel ortam hazırlar."""
import sys, os, subprocess, hashlib, json, shutil, tempfile, zipfile
from pathlib import Path
from urllib.request import urlopen

root = Path(__file__).resolve().parent
chess = (root / 'sunucu.py').is_file()
python = root / '.venv' / 'Scripts' / 'python.exe'
os.chdir(root)

def verify():
    for path,digest in json.loads((root/'kontrol.json').read_text('utf8')).items():
        f=root/path
        if not f.is_file() or hashlib.sha256(f.read_bytes()).hexdigest()!=digest:
            raise RuntimeError('Eksik veya değişmiş dosya '+path+'. ZIP dosyasını yeni bir klasöre çıkarın.')

def dependencies():
    if os.name!='nt' or sys.maxsize<2**32 or sys.version_info[:2]!=(3,12):
        raise RuntimeError('Windows ve 64 bit Python 3.12 gerekli. Kurulum sonrası py -3.12 CALISTIR.py yazın.')
    if not python.exists():
        print('Uygulama için bu klasörde .venv oluşturuluyor.')
        subprocess.run([sys.executable,'-m','venv',str(python.parents[1])],check=True)
    needs=(root/'requirements.txt').read_bytes()
    stamp=python.parents[1]/'paketler.txt'
    if not stamp.exists() or stamp.read_bytes()!=needs:
        print('İlk kurulum için internet gerekiyor. Bağımlılıklar PyPI üzerinden kuruluyor.')
        subprocess.run([str(python),'-m','pip','--disable-pip-version-check','install','-r','requirements.txt'],check=True)
        stamp.write_bytes(needs)

def vosk_model():
    folder='vosk-model-small-tr-0.3'
    base=root/'model'/folder
    hashes=json.loads((root/'vosk_kontrol.json').read_text('utf8'))
    def valid():
        return all((base/k).is_file() and hashlib.sha256((base/k).read_bytes()).hexdigest()==v for k,v in hashes.items())
    if valid():return True
    z=root/(folder+'.zip')
    if not z.exists() and input('Türkçe mikrofon için Vosk modelini şimdi indir? [E/h] ').strip().lower() not in ('','e','evet'):
        return False
    try:
        with tempfile.TemporaryDirectory(dir=root) as td:
            if not z.exists():
                z=Path(td)/z.name
                with urlopen('https://alphacephei.com/vosk/models/'+z.name,timeout=60) as src, z.open('wb') as dst:
                    shutil.copyfileobj(src,dst)
            with zipfile.ZipFile(z) as archive:
                for k,v in hashes.items():
                    data=archive.read(folder+'/'+k)
                    if hashlib.sha256(data).hexdigest()!=v: raise ValueError('Vosk dosyası eşleşmedi '+k)
                    target=base/k
                    target.parent.mkdir(parents=True,exist_ok=True)
                    target.write_bytes(data)
        return valid()
    except Exception as e:
        print('Türkçe mikrofon kurulamadı.',e,'Kılavuzdaki modeli kullanabilirsiniz.')
        return False

def compile_camera():
    cs=root/'KameraWin.cs'
    exe=root/'KameraWin.exe'
    if exe.is_file() and exe.stat().st_mtime>=cs.stat().st_mtime:return
    win=Path(os.environ['WINDIR'])
    fw=win/'Microsoft.NET'/'Framework64'/'v4.0.30319'
    refs=[fw/'System.Runtime.dll',fw/'System.Runtime.InteropServices.WindowsRuntime.dll']
    refs+=list((win/'System32'/'WinMetadata').glob('Windows.*.winmd'))
    subprocess.run([str(fw/'csc.exe'),'/nologo','/out:'+str(exe),*['/reference:'+str(r) for r in refs],str(cs)],check=True)

def main():
    verify()
    dependencies()
    script='baslat.py'
    if chess:
        mode=input('1  3B oyun ve USB kamera    2  Sesli otomatik masa    3  Mikrofonlu 3B oyun    [1] ').strip()
        if mode in ('2','3'):
            if vosk_model() and mode=='2':
                try: compile_camera()
                except (OSError,subprocess.CalledProcessError) as e:print('Windows okuyucu derlenemedi. OpenCV denenecek.',e)
                script='otomatik.py'
            elif mode=='2':
                print('Mikrofon modeli yok. 3B oyun açılacak.')
        sf=next(iter(sorted((root/'model').glob('stockfish*.exe'))),None)
        if sf:os.environ['STOCKFISH']=str(sf)
        elif not os.environ.get('STOCKFISH'):print('Stockfish bulunamazsa yerel iki yarım hamlelik arama kullanılır.')
    subprocess.run([str(python),'-B','-X','utf8',script],check=True)

if __name__=='__main__':
    try:main()
    except KeyboardInterrupt:pass
    except Exception as e:
        print('Başlatma tamamlanamadı.',e)
        input('Hata bilgisini not alın. Kapatmak için Enter.')
        raise SystemExit(1)
