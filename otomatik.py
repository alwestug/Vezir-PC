"""Windows'ta tek masayı başlat. Çalışan oyuna ve ses oturumuna dokunma."""
import ctypes, json, os, subprocess, sys, time
from pathlib import Path
from urllib.request import build_opener, ProxyHandler

root = Path(__file__).resolve().parent
opener = build_opener(ProxyHandler({}))

def state():
    try:
        with opener.open("http://127.0.0.1:8775/api/state", timeout=2) as resp:
            result = json.load(resp)
        if not all(k in result for k in ('fen','moves','legal','rev')):
            raise RuntimeError('8775 portunu başka bir uygulama kullanıyor.')
        return result
    except OSError:
        return None

def active():
    try:
        s=json.loads((root/'sesli_durum.json').read_text(encoding='utf8'))
        if s.get('oturum') not in ('açık','başlıyor') or time.time()-s['saniye']>60:
            return False
        kernel=ctypes.windll.kernel32
        kernel.OpenProcess.restype=ctypes.c_void_p
        handle=kernel.OpenProcess(0x1000,False,s['pid'])
        if not handle:return False
        code=ctypes.c_ulong()
        valid=kernel.GetExitCodeProcess(ctypes.c_void_p(handle),ctypes.byref(code))
        kernel.CloseHandle(ctypes.c_void_p(handle))
        return bool(valid and code.value==259)
    except (ValueError,OSError,KeyError):
        return False

def launch():
    if active():
        print('Vezir zaten açık.')
        return
    if state() is None:
        server=subprocess.Popen([sys.executable,'-B','-X','utf8','sunucu.py','--port','8775'],
            cwd=root,creationflags=subprocess.CREATE_NO_WINDOW)
        for _ in range(30):
            if state() is not None: break
            if server.poll() is not None:raise RuntimeError('Vezir sunucusu açılamadı.')
            time.sleep(.3)
        else: raise RuntimeError('Sunucu yanıt vermedi.')
    import usb_ses
    names=usb_ses.kameralar()
    if not names: raise RuntimeError("Windows'ta bir kamera bulunamadı.")
    for i,n in enumerate(names): print(i+1,n)
    i=int(input("Kamera numarası [1] ") or "1")-1
    if not 0<=i<len(names):raise ValueError("Geçersiz kamera")
    os.environ['VEZIR_KAMERA']=names[i]
    print("Görüntüde sırayla a8, h8, h1, a1 dış köşelerine tıklayın. Enter ile onaylayın.")
    from sesli_masa import main
    main()

if __name__=='__main__':
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.CreateMutexW.restype=ctypes.c_void_p
    lock=kernel.CreateMutexW(None,False,'Local\\VezirSesliMasa8775')
    if lock and ctypes.get_last_error()!=183: launch()
