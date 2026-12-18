"""Kayıttan kamera. Masadan bağımsız, sabit dokuz girdi ve ayrı takipçi."""
import base64
import hashlib
import json
import time

import cv2
import numpy as np

from oyun import ROOT, move_text, yasal_hamleler
from tahta import FEN_HARFI, duzlestir
from takip import durum_fen
from takip_hizli import Takipci

GORUNTULER = ROOT / "ornekler"
KALIBRASYON = ROOT / "deney_fiziksel" / "kamera_koseleri.json"
ADET = 9


def foto(no, bilgi):
    # Dosya adı istemciden alınmaz. Yalnız bu oyunun sabit girdileri kullanılır.
    yol = GORUNTULER / f"g000_img{no:03d}.jpg"
    if not yol.is_file():
        raise ValueError("Örnek fotoğraflar bulunamadı. Satranc_Deneyleri klasörünü Vezir’in yanına yerleştirin.")
    veri = yol.read_bytes()
    if hashlib.sha256(veri).hexdigest() != bilgi["sha256"]:
        raise ValueError("Örnek fotoğraf değişmiş. Takım paketini kontrol edin.")
    return veri


def izgara(koseler, boyut):
    """Her karenin sınırları için 9×9 nokta, a8'den h1'e."""
    m = cv2.getPerspectiveTransform(np.float32([[0,0], [8,0], [8,8], [0,8]]), np.float32(koseler))
    xy = np.float32([[(x,y) for x in range(9)] for y in range(9)])
    return (cv2.perspectiveTransform(xy, m) / boyut).round(6).tolist()


def uri(tur, veri):
    return "data:image/" + tur + ";base64," + base64.b64encode(veri).decode("ascii")


def aciklama(onceki, d, adimlar, bagli):
    if not bagli:
        return "Takip kesildi", "Konum doğrulanamadı. Hamle belirsiz."
    if onceki is None:
        return "İlk fotoğraf", "İlk fotoğraf. " + ("Beyaz" if d.sira == "w" else "Siyah") + " oynar."
    if len(adimlar) == 1 and any(c.hamle == adimlar[0] and c == d for c in yasal_hamleler(onceki)):
        taraf = "Beyaz" if onceki.sira == "w" else "Siyah"
        metin = move_text(onceki, adimlar[0])
        return taraf + " " + metin.partition(",")[0].lower(), taraf + ". " + metin + "."
    return "Hamle belirsiz", "İki fotoğraf arasında tek bir hamle doğrulanamadı."


class Kayit:
    """İstenilen kareye dek sıralı çıkarım yapar. Geri sarmak zinciri bozmaz."""
    def __init__(self):
        self.takipci = Takipci()
        self.sonuclar = []

    def oku(self, no, kamera):
        if type(no) is not int or not 0 <= no < ADET:
            raise ValueError("Geçersiz kamera karesi.")
        if len(self.sonuclar) > no:
            return self.sonuclar[no]
        if not KALIBRASYON.is_file():
            raise ValueError("Kamera kalibrasyonu bulunamadı.")
        dosyalar = json.loads(KALIBRASYON.read_text(encoding="utf-8"))
        while len(self.sonuclar) <= no:
            i = len(self.sonuclar)
            bilgi = dosyalar[i]
            veri = foto(i, bilgi)
            im = cv2.imdecode(np.frombuffer(veri, np.uint8), cv2.IMREAD_COLOR)
            boyut = [im.shape[1], im.shape[0]]
            k = np.array(bilgi["corners"], dtype=np.float32) * boyut
            duz, _, m = duzlestir(im, k)
            duz_k = cv2.perspectiveTransform(k[None], m)[0]
            puanlar = []
            onceki = self.takipci.durum
            t = time.perf_counter()
            p = kamera.olasilik_tahta(im, k)
            d, ok, adimlar = self.takipci.guncelle(p)
            ms = round((time.perf_counter()-t)*1000, 1)
            for olasilik in p.reshape(64, 13):
                ilk, ikinci = np.argsort(-olasilik, kind="stable")[:2]
                puanlar.append([FEN_HARFI[ilk] or ".", round(float(olasilik[ilk])*100, 2),
                                FEN_HARFI[ikinci] or ".", round(float(olasilik[ikinci])*100, 2)])
            baslik, ses = aciklama(onceki, d, adimlar, ok)
            self.sonuclar.append(dict(
                index=i, count=ADET, photo=uri("jpeg", veri), crop=uri("png", cv2.imencode(".png", duz)[1]),
                grid=izgara(k, boyut), cropGrid=izgara(duz_k, [duz.shape[1],duz.shape[0]]),
                raw="".join(x[0] for x in puanlar), scores=puanlar, pieces="".join(d.izgara),
                tracked=bool(ok), steps=adimlar, move=baslik, speech=ses, ms=ms,
                confidence=round(float(p.max(-1).mean())*100, 1),
                fen=" ".join(durum_fen(d).split()[:4]) if ok else None,
            ))
        return self.sonuclar[no]
