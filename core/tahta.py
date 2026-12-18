"""Tahta geometrisi, FEN yardımcıları ve model çalıştırıcı (kart ve PC ortak).

Yalnızca numpy + OpenCV + onnxruntime kullanır; GPL/AGPL bağımlılığı yoktur.

Fikir: Kameradaki tahta 4 köşesinden düzleştirilir (perspektif düzeltme). Düzleştirilmiş görüntü
512 px genişlik, 576 px yükseklik: alttaki 512x512 tahta, üstteki 64 px şerit en uzak sıradaki
taşların tepesi için pay. Model tek geçişte 9x8'lik bir ızgara çıkarır (64 px adım); alttaki 8 satır
64 karenin sınıfıdır (13 sınıf: boş + 12 taş). Her hücrenin görüş alanı karesini ve üstünü kapsar;
böylece uzun taşlar (vezir, şah) komşu kareye taşsa da doğru kareye atanır.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np

try:
    import cv2
except ImportError:  # degerlendir.py ve canli.py cv2 ister; testler için yumuşak hata
    cv2 = None

# Sınıf sırası test-seti/siniflar.txt ile aynıdır (0'dan başlar).
SINIFLAR = [
    "bos",
    "beyaz_piyon", "beyaz_at", "beyaz_fil", "beyaz_kale", "beyaz_vezir", "beyaz_sah",
    "siyah_piyon", "siyah_at", "siyah_fil", "siyah_kale", "siyah_vezir", "siyah_sah",
]
FEN_HARFI = ["", "P", "N", "B", "R", "Q", "K", "p", "n", "b", "r", "q", "k"]
HARFTEN_SINIF = {h: i for i, h in enumerate(FEN_HARFI) if h}

KARE = 64             # düzleştirilmiş görüntüde bir kare (px)
GENISLIK = 8 * KARE   # 512
UST_PAY = KARE        # en üst sıra taşları için pay
YUKSEKLIK = 8 * KARE + UST_PAY  # 576

# Tahtaya sabit koordinatlar: a8 (0,0), h8 (8,0), h1 (8,8), a1 (0,8)  -> (sütun, üstten satır)
_TAHTA_KOSE = np.array([[0, 0], [8, 0], [8, 8], [0, 8]], dtype=np.float64)


# --------------------------------------------------------------------------- FEN
def fen_to_izgara(fen: str) -> np.ndarray:
    """FEN'in taş yerleşimi kısmını 8x8 sınıf ızgarasına çevirir. [0,0]=a8, [7,7]=h1."""
    yerlesim = fen.split()[0]
    izgara = np.zeros((8, 8), dtype=np.int64)
    satirlar = yerlesim.split("/")
    if len(satirlar) != 8:
        raise ValueError(f"geçersiz FEN: {fen}")
    for r, satir in enumerate(satirlar):
        c = 0
        for ch in satir:
            if ch.isdigit():
                c += int(ch)
            else:
                izgara[r, c] = HARFTEN_SINIF[ch]
                c += 1
        if c != 8:
            raise ValueError(f"geçersiz FEN satırı: {satir}")
    return izgara


def izgara_to_fen(izgara: np.ndarray, sira: str = "w") -> str:
    satirlar = []
    for r in range(8):
        s, bos = "", 0
        for c in range(8):
            k = int(izgara[r, c])
            if k == 0:
                bos += 1
            else:
                if bos:
                    s += str(bos)
                    bos = 0
                s += FEN_HARFI[k]
        if bos:
            s += str(bos)
        satirlar.append(s)
    return "/".join(satirlar) + f" {sira} - - 0 1"


def fen_motor_icin_gecerli_mi(izgara: np.ndarray) -> bool:
    """Motora verilmeden önce kaba kontrol: her renkte tek şah, 1. ve 8. sırada piyon yok."""
    if int((izgara == HARFTEN_SINIF["K"]).sum()) != 1 or int((izgara == HARFTEN_SINIF["k"]).sum()) != 1:
        return False
    piyon = (izgara == HARFTEN_SINIF["P"]) | (izgara == HARFTEN_SINIF["p"])
    if piyon[0].any() or piyon[7].any():
        return False
    return True


# --------------------------------------------------------------------------- geometri
def yon_sec(koseler: np.ndarray) -> int:
    """Görüntüde kameraya en uzak kenarı (en küçük ortalama y) bulur.

    koseler: 4x2, sıra a8, h8, h1, a1 (görüntü pikseli). Dönen k: düzleştirilmiş görüntünün sol üst
    köşesi koseler[k] olur; uzak kenar üste gelir, taşların tepesi üstteki paya taşar.
    """
    ort_y = [(koseler[i, 1] + koseler[(i + 1) % 4, 1]) / 2 for i in range(4)]
    return int(np.argmin(ort_y))


def duzlestirme_matrisi(koseler: np.ndarray, k: int) -> np.ndarray:
    kaynak = np.float32([koseler[(k + i) % 4] for i in range(4)])
    hedef = np.float32([[0, UST_PAY], [GENISLIK, UST_PAY], [GENISLIK, YUKSEKLIK], [0, YUKSEKLIK]])
    return cv2.getPerspectiveTransform(kaynak, hedef)


def duzlestir(goruntu: np.ndarray, koseler: np.ndarray, k: int | None = None):
    """Görüntüyü düzleştirir; (düzleştirilmiş BGR görüntü, k, matris) döndürür."""
    koseler = np.asarray(koseler, dtype=np.float64)
    if k is None:
        k = yon_sec(koseler)
    m = duzlestirme_matrisi(koseler, k)
    duz = cv2.warpPerspective(goruntu, m, (GENISLIK, YUKSEKLIK), flags=cv2.INTER_LINEAR,
                              borderMode=cv2.BORDER_REPLICATE)
    return duz, k, m


def hucre_kare_eslemesi(k: int) -> np.ndarray:
    """Düzleştirilmiş ızgaradaki (satır, sütun) hücresinin tahtadaki (üstten satır, sütun) karşılığı.

    Dönen dizi 8x8x2: esleme[r, c] = (tahta_satiri, tahta_sutunu); tahta_satiri 0 = 8. sıra.
    """
    b0, b1, b3 = _TAHTA_KOSE[k % 4], _TAHTA_KOSE[(k + 1) % 4], _TAHTA_KOSE[(k + 3) % 4]
    esleme = np.zeros((8, 8, 2), dtype=np.int64)
    for r in range(8):
        for c in range(8):
            x, y = (c + 0.5) / 8, (r + 0.5) / 8
            u, v = b0 + x * (b1 - b0) + y * (b3 - b0)
            esleme[r, c] = (int(np.floor(v)), int(np.floor(u)))
    return esleme


def hucreden_tahtaya(hucre: np.ndarray, k: int) -> np.ndarray:
    """Düzleştirilmiş ızgara sırasındaki 8x8 diziyi tahta sırasına (a8 sol üst) çevirir."""
    esleme = hucre_kare_eslemesi(k)
    tahta = np.zeros_like(hucre)
    for r in range(8):
        for c in range(8):
            tr, tc = esleme[r, c]
            tahta[tr, tc] = hucre[r, c]
    return tahta


def tahtadan_hucreye(tahta: np.ndarray, k: int) -> np.ndarray:
    esleme = hucre_kare_eslemesi(k)
    hucre = np.zeros_like(tahta)
    for r in range(8):
        for c in range(8):
            tr, tc = esleme[r, c]
            hucre[r, c] = tahta[tr, tc]
    return hucre


def kare_merkezi_goruntude(kare: str, koseler: np.ndarray) -> tuple[int, int]:
    """'e2' gibi bir karenin merkezini orijinal kamera görüntüsünde verir (ok çizimi için)."""
    sutun = ord(kare[0]) - ord("a")
    ust_satir = 8 - int(kare[1])
    u, v = (sutun + 0.5) / 8, (ust_satir + 0.5) / 8
    kaynak = np.float32([[0, 0], [1, 0], [1, 1], [0, 1]])
    m = cv2.getPerspectiveTransform(kaynak, np.float32(koseler))
    p = cv2.perspectiveTransform(np.float32([[[u, v]]]), m)[0, 0]
    return int(p[0]), int(p[1])


# --------------------------------------------------------------------------- model
class Tanima:
    """ONNX modelini çalıştırır. Kartta TIDL hızlandırıcısı (derlenmiş dosyalar varsa), yoksa CPU."""

    def __init__(self, model_yolu: str | Path, tidl_dizini: str | Path | None = None, cpu_zorla: bool = False):
        import onnxruntime as ort

        self.hizlandirici = False
        saglayicilar = ort.get_available_providers()
        oturum_ayar = ort.SessionOptions()
        self.oturum = None
        tidl = Path(tidl_dizini) if tidl_dizini else None
        if (not cpu_zorla and tidl and tidl.is_dir() and any(tidl.rglob("*.bin"))
                and "TIDLExecutionProvider" in saglayicilar):
            secenek = {
                # edgeai-tidl-tools örneklerindeki çalışma zamanı seçenekleri (kartta DOĞRULANMADI)
                "artifacts_folder": str(tidl),
                "debug_level": 0,
            }
            try:
                self.oturum = ort.InferenceSession(
                    str(model_yolu), sess_options=oturum_ayar,
                    providers=["TIDLExecutionProvider", "CPUExecutionProvider"],
                    provider_options=[secenek, {}],
                )
                self.hizlandirici = True
            except Exception as hata:  # bozuk/uyumsuz derleme: CPU'ya düş, değerlendirme çökmesin
                print(f"UYARI: TIDL oturumu açılamadı ({hata}); CPU kullanılıyor")
        if self.oturum is None:
            self.oturum = ort.InferenceSession(str(model_yolu), sess_options=oturum_ayar,
                                               providers=["CPUExecutionProvider"])
        self.giris = self.oturum.get_inputs()[0].name

    @staticmethod
    def on_isle(duz_bgr: np.ndarray) -> np.ndarray:
        rgb = duz_bgr[:, :, ::-1].astype(np.float32)
        return np.ascontiguousarray(rgb.transpose(2, 0, 1)[None])  # 1x3x576x512, 0..255

    def calistir(self, duz_bgr: np.ndarray) -> np.ndarray:
        """Düzleştirilmiş görüntü için 8x8x13 olasılık (düzleştirilmiş ızgara sırasında)."""
        cikti = self.oturum.run(None, {self.giris: self.on_isle(duz_bgr)})[0]  # 1x13x9x8
        logit = cikti[0, :, 1:, :].transpose(1, 2, 0)  # alttaki 8 satır -> 8x8x13
        logit = logit - logit.max(axis=-1, keepdims=True)
        e = np.exp(logit)
        return e / e.sum(axis=-1, keepdims=True)

    def olasilik_tahta(self, goruntu_bgr: np.ndarray, koseler: np.ndarray) -> np.ndarray:
        """8x8x13 olasılık, tahta sırasında (a8 sol üst)."""
        duz, k, _ = duzlestir(goruntu_bgr, koseler)
        o = self.calistir(duz)
        if getattr(self, "tta", False):  # ayna ile test zamanı artırma: ağ iki kez çalışır
            o = (o + self.calistir(np.ascontiguousarray(duz[:, ::-1]))[:, ::-1]) / 2
        esleme = hucre_kare_eslemesi(k)
        tahta = np.zeros_like(o)
        tahta[esleme[..., 0], esleme[..., 1]] = o
        return tahta

    def tahta_tani(self, goruntu_bgr: np.ndarray, koseler: np.ndarray):
        """Görüntü + köşeler -> (8x8 sınıf ızgarası tahta sırasında, 8x8 güven, k)."""
        duz, k, _ = duzlestir(goruntu_bgr, koseler)
        olasilik = self.calistir(duz)
        sinif = olasilik.argmax(-1)
        guven = olasilik.max(-1)
        return hucreden_tahtaya(sinif, k), hucreden_tahtaya(guven, k), k


def etiket_oku(yol: str | Path) -> dict:
    """test-seti/etiketler/<ad>.txt dosyasını okur.

    Biçim (her satır 'anahtar değer'):
      fen   <FEN taş yerleşimi>
      sira  w|b                       (isteğe bağlı)
      koseler x1 y1 x2 y2 x3 y3 x4 y4  (a8, h8, h1, a1; 0-1 arası, görüntü boyutuna bölünmüş)
      oyun  <no>, sira_no <no>         (isteğe bağlı: aynı oyunun fotoğrafları ve çekim sırası)
    """
    bilgi: dict = {"sira": "w"}
    for satir in Path(yol).read_text(encoding="utf-8").splitlines():
        satir = satir.strip()
        if not satir or satir.startswith("#"):
            continue
        anahtar, _, deger = satir.partition(" ")
        if anahtar == "fen":
            bilgi["fen"] = deger.strip()
        elif anahtar == "sira":
            bilgi["sira"] = deger.strip()
        elif anahtar == "koseler":
            bilgi["koseler"] = np.array([float(x) for x in deger.split()], dtype=np.float64).reshape(4, 2)
        else:  # ör. 'oyun 33', 'sira_no 12' (takipli değerlendirme için fotoğraf sırası)
            bilgi[anahtar] = deger.strip()
    if "fen" not in bilgi or "koseler" not in bilgi:
        raise ValueError(f"{yol}: 'fen' ve 'koseler' satırları zorunlu")
    return bilgi


def ayar_oku(takim_dizini: Path) -> dict:
    yol = takim_dizini / "src" / "ayar.json"
    return json.loads(yol.read_text(encoding="utf-8")) if yol.is_file() else {}


def env_yol(ad: str, varsayilan: Path) -> Path:
    return Path(os.environ.get(ad, str(varsayilan)))
