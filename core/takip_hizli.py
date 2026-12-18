"""Tam iki yarım hamle aramasında kanıtlanabilir üst sınırla dal eleme.

Bu dosyayı src/takip.py yanına koyup 'from takip_hizli import Takipci'
ile kullanın. Özgün hamle üretici, puan, sıra, kanıt ve eşitleme kodu korunur.
"""
from __future__ import annotations

import numpy as np

from kurallar import yasal_hamleler
from takip import Takipci as TamTakipci, durum_sinif

_IDX = np.arange(64)
_PAY = 0.02


class Takipci(TamTakipci):
    """Değişmeyen arayüz. Hesaplanan üst sınırın altındaki dalları açmaz."""

    _log = None

    def guncelle(self, olasilik: np.ndarray, sira_ipucu: str = "w"):
        # Sınır hesabı yalnızca deneydeki sözleşme için etkin. Diğer ayarlarda
        # ana sınıf filtre uygulamadan bütün adayları üretir.
        if (self.n == 2 and self.ceza == 1.0 and self.kucuk_terfi == 4.0
                and self.esitleme == 12.0 and olasilik.dtype in (np.float32, np.float64)
                and np.isfinite(olasilik).all()):
            self._log = np.log(np.clip(olasilik.reshape(64, 13), 1e-6, 1.0)).astype(np.float64)
        try:
            return super().guncelle(olasilik, sira_ipucu)
        finally:
            self._log = None

    def _adaylar(self, d, kaynak):
        log = self._log
        if log is None:
            yield from super()._adaylar(d, kaynak)
            return

        # Aynı kökün bütün adaylarında kaynak cezası aynıdır.
        yield d, [], kaynak
        serbest = log.max(axis=1)
        tavan = serbest.sum()
        en = log[_IDX, durum_sinif(d)].sum()
        if en > tavan - self.ceza + _PAY:
            return

        ilk = yasal_hamleler(d)
        if not ilk:
            return
        for x in ilk:
            yield x, [x.hamle], kaynak
        sinif = np.stack([durum_sinif(x) for x in ilk])
        kare = log[_IDX, sinif]
        taban = kare.sum(axis=1)
        ceza = self.kucuk_terfi * np.asarray(
            [len(x.hamle) == 5 and x.hamle[4] != 'q' for x in ilk])
        en = max(en, (taban - self.ceza - ceza).max())
        if en > tavan - 2 * self.ceza + _PAY:
            return

        # Normal hamlede bir taşın başlangıcı boşalır ve herhangi bir hedefte
        # en iyi sınıf seçilebilir. İki kazancı bağımsız en iyilemek iyimserdir.
        beyaz = ilk[0].sira == 'w'
        benim = ((sinif > 0) & (sinif <= 6)) if beyaz else (sinif > 6)
        cikis = np.where(benim, log[:, 0] - kare, -np.inf).max(axis=1)
        varis = (serbest - kare).max(axis=1)
        ust = taban + cikis + varis
        # Geçerken alma, hedefin arkasındaki piyonu da kaldırabilir.
        for i, x in enumerate(ilk):
            if x.gecerken >= 0:
                p = x.gecerken + (8 if beyaz else -8)
                ust[i] += max(0.0, log[p, 0] - kare[i, p])

        # Rokta dört kare değişir. İzin ve şah kontrollerini arama sınırında
        # gevşetmek güvenlidir. Gerçek hamleleri yine kurallar.py üretir.
        bas, sah, kale = (56, 6, 4) if beyaz else (0, 12, 10)
        for yer in ([4, 7, 6, 5], [4, 0, 2, 3]):
            k = bas + np.asarray(yer)
            rok = taban - kare[:, k].sum(axis=1) + log[k, [0, 0, sah, kale]].sum()
            ust = np.maximum(ust, rok)

        # Terfi cezasını burada yok saymak ikinci katmandaki üst sınırı artırır.
        # Eşitlikte ve kayan nokta yuvarlama payı içinde bütün adaylar korunur.
        for x, ac in zip(ilk, ust - 2 * self.ceza + _PAY >= en):
            if ac:
                for y in yasal_hamleler(x):
                    yield y, [x.hamle, y.hamle], kaynak
