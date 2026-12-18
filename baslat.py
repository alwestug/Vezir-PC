"""Hazır yerel oturumu aç. İlk çalıştırmada kullanıcı penceresinde servis ver."""
from pathlib import Path
from urllib.request import build_opener, ProxyHandler
import webbrowser, sys, runpy

chess=(Path(__file__).resolve().parent/'sunucu.py').exists()
port,program,marker=(8775,'sunucu.py','Vezir') if chess else (8776,'izle.py','Nöbet')
url=f'http://127.0.0.1:{port}/'
opener=build_opener(ProxyHandler({}))
try:
    with opener.open(url,timeout=1) as resp:
        if resp.url!=url or marker not in resp.read(2048).decode('utf-8'):
            raise SystemExit(f'{port} başka bir uygulama tarafından kullanılıyor.')
except OSError:
    print('Uygulama bu pencerede çalışacak. Durdurmak için Ctrl+C.',flush=True)
    sys.argv=[program,'--open','--port',str(port)]
    runpy.run_path(str(Path(__file__).resolve().with_name(program)),run_name='__main__')
else:
    print(url)
    webbrowser.open(url)
