"""Ekran paylaşımındaki 2B satranç tahtasını okuyup yasal hamleleri izler.

Taş tanıma: chess.com ve lichess'in yaygın taş setlerinden üretilen gri şablonlarla
maskeli/alfa harmanlı normalize çapraz ilişki (NCC). Şablon bankası model/ekran_taslar.npz.
Takip: iki olası sıra varsayımı (Beyaz oynar / Siyah oynar) yarıştırılır; yasal hamleyi
açıklayabilen varsayım lider olur. Açıklanamayan güvenilir değişiklik "Bu yanlış" olarak raporlanır.
"""
from __future__ import annotations

import copy

import numpy as np

try:
    import cv2
except ImportError:  # pragma: no cover
    cv2 = None

from ihlal import IhlalBekci, ihlal_analiz
from kurallar import Durum, _sahta_mi
from takip import Takipci
from tahta import FEN_HARFI, GENISLIK, KARE


_BASLANGIC = "rnbqkbnr" + "p" * 8 + "." * 32 + "P" * 8 + "RNBQKBNR"


def _sigortalı(raw: str) -> bool:
    if len(raw) != 64:
        return False
    if raw.count("K") != 1 or raw.count("k") != 1:
        return False
    if any(x in "Pp" for x in raw[:8] + raw[56:]):
        return False
    # Sırası olmayan taraf şahta olamaz; iki sıra varsayımından biri tutmalı.
    return (not _sahta_mi(raw, True)) or (not _sahta_mi(raw, False))


class EkranTani:
    """Şablon bankasıyla 64 kareyi 13 sınıfa (boş + 12 taş) olasılıklandırır."""

    def __init__(self, model_yolu, adim: int = 2):
        veri = np.load(str(model_yolu), allow_pickle=False)
        gri = veri["gray"].astype(np.float32) / 255.0
        alfa = veri["alpha"].astype(np.float32) / 255.0
        self.etiket = veri["label"].astype(np.int32)
        self.setler = [str(x) for x in veri["set"]]
        n = len(gri)
        self.R = int(adim)
        N = KARE * KARE
        A = alfa.reshape(n, N)
        AG = (alfa * gri).reshape(n, N)
        self._AG_T = np.ascontiguousarray(AG.T)
        self._A_T = np.ascontiguousarray(A.T)
        self._sAG = AG.sum(1)
        self._sA = A.sum(1)
        self._sAG2 = (AG * AG).sum(1)
        self._sAGA = (AG * A).sum(1)
        self._sA2 = (A * A).sum(1)
        self._sinif_idx = [np.where(self.etiket == c)[0] for c in range(13)]
        self._shifts = [(dy, dx) for dy in range(-self.R, self.R + 1)
                        for dx in range(-self.R, self.R + 1)]

    # ---- taş sınıflandırma -------------------------------------------------
    def _puanlar(self, gri: np.ndarray) -> np.ndarray:
        """512x512 gri düzleştirilmiş tahta -> (64,13) sınıf skorları (0. sütun boş)."""
        C = gri.astype(np.float32) / 255.0
        R = self.R
        S = len(self._shifts)
        Cp = cv2.copyMakeBorder(C, R, R, R, R, cv2.BORDER_REPLICATE)
        bgs = np.empty(64, np.float32)
        for i in range(64):
            r, c = divmod(i, 8)
            hucre = C[r * KARE:(r + 1) * KARE, c * KARE:(c + 1) * KARE]
            kenar = np.concatenate([hucre[:3].ravel(), hucre[-3:].ravel(),
                                    hucre[:, :3].ravel(), hucre[:, -3:].ravel()])
            bgs[i] = np.median(kenar)
        P = 64 * S
        N = KARE * KARE
        Ap = np.empty((P, N), np.float32)
        mid = 0
        for r in range(8):
            for c in range(8):
                y, x = r * KARE, c * KARE
                for dy, dx in self._shifts:
                    Ap[mid] = Cp[y + R + dy:y + R + dy + KARE,
                                 x + R + dx:x + R + dx + KARE].reshape(-1)
                    mid += 1
        sumC = Ap.sum(1)
        sumC2 = np.einsum("ij,ij->i", Ap, Ap)
        varC = sumC2 - sumC * sumC / N
        dotAG = Ap @ self._AG_T
        dotA = Ap @ self._A_T
        b = bgs.repeat(S)[:, None]
        meanComp = (self._sAG[None, :] - b * self._sA[None, :]) / N
        varComp = (self._sAG2[None, :] - 2.0 * b * self._sAGA[None, :]
                   + b * b * self._sA2[None, :]) - N * meanComp * meanComp
        cov = (dotAG - b * dotA) - sumC[:, None] * meanComp
        ncc = cov / (np.sqrt(np.maximum(varC[:, None], 1e-9)
                             * np.maximum(varComp, 1e-9)) + 1e-9)
        ncc = ncc.reshape(64, S, -1).max(1)
        best = np.zeros((64, 13), np.float32)
        for c in range(1, 13):
            idx = self._sinif_idx[c]
            if len(idx):
                best[:, c] = ncc[:, idx].max(1)
        return best

    @staticmethod
    def _olasilik(best: np.ndarray) -> np.ndarray:
        """Skorları kalibre edilmiş olasılıklara çevirir (boş sınıf 0)."""
        p = np.zeros((64, 13), np.float32)
        for i in range(64):
            b = best[i].copy()
            if float(b[1:].max()) < 0.56:
                p[i, 0] = 0.97
                p[i, 1:] = 0.03 / 12.0
                continue
            b[0] = 0.45
            b[1:] = np.where(b[1:] < 0.56, 0.30, b[1:])
            z = np.exp((b - b.max()) / 0.08)
            p[i] = z / z.sum()
        return p

    def olasilik_tahta(self, goruntu_bgr: np.ndarray, koseler) -> np.ndarray:
        """Görüntü + a8,h8,h1,a1 piksel köşeleri -> (8,8,13) olasılık (a8 sol üst)."""
        if cv2 is None:
            raise RuntimeError("OpenCV gerekli.")
        k = np.asarray(koseler, dtype=np.float32)
        h, w = goruntu_bgr.shape[:2]
        if (k.shape != (4, 2) or not np.isfinite(k).all() or not cv2.isContourConvex(k)
                or cv2.contourArea(k) < 0.026 * w * h or (k < 0).any()
                or (k > [w, h]).any()):
            raise ValueError("Dört köşeyi de kadraja alın ve a8, h8, h1, a1 sırasını izleyin.")
        m = cv2.getPerspectiveTransform(
            k, np.float32([[0, 0], [GENISLIK, 0], [GENISLIK, GENISLIK], [0, GENISLIK]]))
        duz = cv2.warpPerspective(goruntu_bgr, m, (GENISLIK, GENISLIK), flags=cv2.INTER_AREA)
        gri = cv2.cvtColor(duz, cv2.COLOR_BGR2GRAY)
        return self._olasilik(self._puanlar(gri)).reshape(8, 8, 13)


class EkranTakip:
    """Ekran tahtası için çift sıra varsayımlı yasal takipçi ve ihlal bekçisi."""

    def __init__(self, tekrar: int = 2, soguk_guven: float = 0.55, izgara_esigi: int = 6):
        self.tekrar = int(tekrar)
        self.soguk = float(soguk_guven)
        self.izgara_esigi = int(izgara_esigi)
        self.sifirla()

    def sifirla(self):
        self.A = Takipci(soguk_guven=self.soguk, baslangictan=True)
        self.B = Takipci(soguk_guven=self.soguk, baslangictan=True)
        self.lider = None          # 'w' (A) / 'b' (B) / None
        self.son = None            # son onaylı yasal Durum
        self.bekci = IhlalBekci(self.tekrar)

    def _temizle(self):
        self.bekci.sifirla()

    @staticmethod
    def _guncelle(tracker, p, sira_ipucu):
        eski = copy.deepcopy(tracker)
        try:
            d, ok, steps = tracker.guncelle(p, sira_ipucu)
        except Exception:
            tracker.__dict__.clear()
            tracker.__dict__.update(eski.__dict__)
            raise
        return eski, d, ok, steps

    @staticmethod
    def _geri(tracker, eski):
        tracker.__dict__.clear()
        tracker.__dict__.update(eski.__dict__)

    def _hizala(self, tracker):
        """Takipçiyi son onaylı yasal konumdan başlat (iç durum kaymışsa)."""
        if (tracker.durum is None or tracker.durum.izgara != self.son.izgara
                or tracker.durum.sira != self.son.sira):
            tracker.sifirla()
            tracker.durum = copy.deepcopy(self.son)

    def _rapor(self, raw: str, p: np.ndarray):
        mesaj = ihlal_analiz(self.son, raw, p)
        ihlal = self.bekci.guncelle(mesaj)
        return self.son, False, [], ihlal

    def guncelle(self, olasilik):
        """(8,8,13) olasılık -> (Durum, takipte_mi, hamleler, ihlal_mesajı)."""
        p = np.asarray(olasilik, dtype=np.float32).reshape(64, 13)
        raw = "".join(FEN_HARFI[int(k)] or "." for k in p.argmax(1))
        conf = p.max(1)

        # Yeni oyun / tahta sıfırlama: çok sayıda kare değişmiş ve yeni dizilim güvenilir.
        if self.son is not None:
            son_g = "".join(self.son.izgara)
            fark = sum(1 for i in range(64) if raw[i] != son_g[i])
            if (fark and (fark > self.izgara_esigi or raw == _BASLANGIC) and fark < 64
                    and float(conf.min()) >= self.soguk and _sigortalı(raw)):
                self.sifirla()

        # ---- ilk konum: iki sıra varsayımı da denenir ---------------------------
        if self.son is None:
            eskiA, dA, okA, stepsA = self._guncelle(self.A, p, "w")
            eskiB, dB, okB, stepsB = self._guncelle(self.B, p, "b")
            if okA or okB:
                d = dA if okA else dB
                g = d.izgara
                # Sıra, şah durumundan çıkarılabiliyorsa onu kullan; değilse ilk varsayım.
                w_ok, b_ok = not _sahta_mi(g, False), not _sahta_mi(g, True)
                sira = "w" if w_ok and not b_ok else "b" if b_ok and not w_ok else d.sira
                self.son = Durum(g, sira, d.rok, -1, "")
                # İki varsayımı aynı dizilim, farklı sıra ile başlat (başlangıç konumu dahil).
                for tr, s in ((self.A, "w"), (self.B, "b")):
                    tr.sifirla()
                    tr.durum = Durum(g, s, d.rok, -1, "")
                self._temizle()
                return self.son, True, [], None
            self._geri(self.A, eskiA)
            self._geri(self.B, eskiB)
            return dA, False, [], None

        son_g = "".join(self.son.izgara)
        if raw == son_g:
            self._temizle()
            return self.son, True, [], None

        # ---- lider henüz belirlenmedi: iki varsayımı da ilerlet ---------------
        if self.lider is None:
            eskiA, dA, okA, stepsA = self._guncelle(self.A, p, "w")
            eskiB, dB, okB, stepsB = self._guncelle(self.B, p, "b")
            ilerleA = okA and dA is not None and dA.izgara != self.son.izgara and bool(stepsA)
            ilerleB = okB and dB is not None and dB.izgara != self.son.izgara and bool(stepsB)
            if ilerleA and not ilerleB:
                self.lider, self.son = "w", dA
                self._temizle()
                return dA, True, stepsA, None
            if ilerleB and not ilerleA:
                self.lider, self.son = "b", dB
                self._temizle()
                return dB, True, stepsB, None
            if ilerleA and ilerleB and dA.izgara == dB.izgara:
                self.son = dA
                self._temizle()
                return dA, True, stepsA, None
            # Açıklanamıyor: iki takipçiyi de eski hâllerine döndür ve ihlal değerlendir.
            self._geri(self.A, eskiA)
            self._geri(self.B, eskiB)
            return self._rapor(raw, p)

        # ---- lider belirli: yalnız o takipçi ilerletilir -----------------------
        tracker = self.A if self.lider == "w" else self.B
        self._hizala(tracker)
        eski, d, ok, steps = self._guncelle(tracker, p, self.lider)
        if ok and d is not None and d.izgara != self.son.izgara:
            # Yasal hamle ya da kare bazlı kanıt düzeltmesi: yeni onaylı konum.
            self.son = d
            self._temizle()
            return d, True, steps, None
        # Takipçi değişikliği açıklayamadı (d eski konumda kaldı): ihlal olabilir.
        self._geri(tracker, eski)
        return self._rapor(raw, p)


__all__ = ["EkranTani", "EkranTakip"]
