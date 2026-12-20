"""Oyun takibi: model olasılıklarını yasal hamlelerle kısıtlayarak çözme (takımın özgün katkısı).

Sorun: tek fotoğraftan tanımada tek bir yanlış kare bile FEN'i bozar.
Fikir: Oyun yasal hamlelerle ilerler. Elimizdeki konum varsayımlarından 0, 1 ya da 2 yarım hamle
ötedeki TÜM yasal konumlar aday olarak üretilir; her aday, modelin 64 karedeki log-olasılıklarının
toplamıyla puanlanır (her yarım hamle küçük bir ceza alır). En yüksek puanlı aday seçilir:
  * modelin tek tek kare hataları yasal bir konuma "çekilerek" düzelir;
  * sıra, rok ve geçerken alma hakları kendiliğinden bilinir (Stockfish için gerekli);
  * YENİDEN EŞİTLEME: modelin serbest tahmini, yalnız 64 karenin hepsinden eminse, cezalı bir aday
    olarak yarışır (ör. oyun sırasında tahta yeniden dizilirse);
  * KARE BAZINDA KANIT: model bir karede takibin söylediğinin tersini art arda ve emin biçimde
    görürse (sönümlü kanıt toplamı eşiği aşarsa) o kare düzeltilir;
  * KOPMADA HAFIZA: en iyi yasal aday serbest tahminden çok kötüyse (kayıp eşiği) o fotoğrafta
    serbest tahmin verilir, ama son güvenilir konum unutulmaz: sonraki fotoğraflar hem ondan hem
    serbest tahminden açıklanmaya çalışılır (eller/bulanıklık gibi tek fotoğraflık bozulmalar).
Ayarlar (kayıp eşiği 12, eşitleme cezası 12, hafıza 3, kanıt eşiği 12, güven eşiği 0,6) yalnız
DOĞRULAMA oyunlarında (6, 47, 58) seçildi: köşelere 0 / %2 / %3 / %4 / %5 yapay kayma eklenmiş
doğrulama olasılıklarında, gürültüsüz doğruluk 1,0 kalmak şartıyla ortalama takipli FEN doğruluğunu
en yükseğe çıkaran koordinat taraması (docs/ablasyon.md).
Önceki konum hiçbir zaman gerçek etiketten alınmaz: zincir yalnız sistemin kendi kararlarıyla
ilerler (başlangıç konumu ilk fotoğrafa uyuyorsa oradan başlar).
"""
from __future__ import annotations

import numpy as np

from kurallar import Durum, _sahta_mi, baslangic, izgaradan, yasal_hamleler
from tahta import FEN_HARFI

HARF_SINIF = {h: i for i, h in enumerate(FEN_HARFI) if h}
HARF_SINIF["."] = 0
_BASLANGIC = "rnbqkbnr" + "p" * 8 + "." * 32 + "P" * 8 + "RNBQKBNR"


def durum_sinif(d: Durum) -> np.ndarray:
    return np.array([HARF_SINIF[x] for x in d.izgara], dtype=np.int64)


def durum_fen(d: Durum) -> str:
    satirlar = []
    for r in range(8):
        s, bos = "", 0
        for x in d.izgara[r * 8:(r + 1) * 8]:
            if x == ".":
                bos += 1
            else:
                s += (str(bos) if bos else "") + x
                bos = 0
        satirlar.append(s + (str(bos) if bos else ""))
    ep = "-" if d.gecerken < 0 else "abcdefgh"[d.gecerken % 8] + str(8 - d.gecerken // 8)
    return f"{'/'.join(satirlar)} {d.sira} {d.rok or '-'} {ep} 0 1"


def _gecerli(d: Durum) -> bool:
    g = d.izgara
    if g.count("K") != 1 or g.count("k") != 1:
        return False
    if any(x in "Pp" for x in g[:8] + g[56:]):
        return False
    return not _sahta_mi(g, d.sira == "b")  # sırası olmayan taraf şahta olamaz


def _makul(d: Durum) -> bool:
    """Dayanaksız (soğuk) başlangıçta ek sağlamlık: satranç dizilimine benzemeli.
    Rastgele bir sahne/oda görüntüsünün 64 kareye dağıttığı onlarca taş buraya takılır."""
    g = "".join(d.izgara)
    for k in "KQRBNP":
        if g.count(k) > 16:
            return False
    for k in "kqrbnp":
        if g.count(k) > 16:
            return False
    if g.count("P") > 8 or g.count("p") > 8:
        return False
    if g.count("K") != 1 or g.count("k") != 1:
        return False
    return 2 <= sum(g.count(x) for x in "KQRBNP") + sum(g.count(x) for x in "kqrbnp") <= 32


class Takipci:
    def __init__(self, en_fazla_yarim_hamle: int = 2, hamle_cezasi: float = 1.0,
                 kayip_esigi: float = 12.0, esitleme_cezasi: float = 12.0, hafiza: int = 3,
                 kanit_esigi: float = 12.0, kanit_sonum: float = 0.7, guven_esigi: float = 0.6,
                 kucuk_terfi_cezasi: float = 4.0, soguk_guven: float = 1.01, baslangictan: bool = True):
        self.soguk_guven = soguk_guven  # dayanaksız başlangıç için her karede gereken en düşük olasılık (>1: kapalı)
        self.kucuk_terfi = kucuk_terfi_cezasi  # vezir dışı terfi nadirdir: ek önsel ceza
        self.kanit_esigi = kanit_esigi   # bir karede biriken çelişki kanıtı bunu aşarsa kare düzeltilir
        self.kanit_sonum = kanit_sonum   # eski kanıtın her fotoğrafta çarpıldığı katsayı
        self.guven_esigi = guven_esigi   # serbest tahmine güvenmek için her karenin en düşük olasılığı
        self.n = en_fazla_yarim_hamle
        self.ceza = hamle_cezasi
        self.esik = kayip_esigi
        self.esitleme = esitleme_cezasi
        self.hafiza = hafiza
        self.baslangictan = baslangictan
        self.sifirla()

    def sifirla(self):
        self.durum: Durum | None = None      # son kabul edilen (güvenilir) konum
        self.kayip_sayisi = 0                # art arda kaç fotoğraf açıklanamadı
        self.serbest_son: list[Durum] = []   # son kopmadaki serbest tahmin, iki sırayla (ikinci varsayım)
        self.son_hamleler: list[str] = []
        self.kanit = np.zeros(64)

    def _kanit_duzelt(self, d: Durum, logp: np.ndarray, serbest: np.ndarray, emin: np.ndarray) -> Durum:
        """Kare bazında kanıt biriktirme: model bir karede takibin söylediğinden farklı bir şeyi art
        arda ve emin biçimde görüyorsa o kare modelin dediğine çevrilir (zincire girmiş hatayı söker)."""
        sinif = durum_sinif(d)
        fark = logp[np.arange(64), serbest] - logp[np.arange(64), sinif]  # >= 0
        fark = np.where(emin & (serbest != sinif), fark, 0.0)
        self.kanit = self.kanit * self.kanit_sonum + fark
        duzelt = np.nonzero(self.kanit > self.kanit_esigi)[0]
        if len(duzelt) == 0:
            return d
        g = list(d.izgara)
        for i in duzelt:
            g[i] = FEN_HARFI[int(serbest[i])] or "."
        yeni = izgaradan(["".join(g[r * 8:(r + 1) * 8]) for r in range(8)], d.sira)
        yeni = Durum(yeni.izgara, d.sira, "".join(x for x in d.rok if x in yeni.rok), -1, d.hamle)
        if not _gecerli(yeni):
            return d
        self.kanit[duzelt] = 0.0
        return yeni

    def _adaylar(self, d: Durum, kaynak: int):
        katman = [(d, [])]
        yield d, [], kaynak
        for _ in range(self.n):
            yeni = []
            for x, yol in katman:
                for y in yasal_hamleler(x):
                    yeni.append((y, yol + [y.hamle]))
            for y, yol in yeni:
                yield y, yol, kaynak
            katman = yeni

    def guncelle(self, olasilik: np.ndarray, sira_ipucu: str = "w"):
        """olasilik: 8x8x13 (tahta sırası, a8 sol üst). Dönen: (Durum, takipte_mi, hamleler)."""
        logp = np.log(np.clip(olasilik.reshape(64, 13), 1e-6, 1.0))
        serbest = logp.argmax(1)
        serbest_puan = float(logp.max(1).sum())
        emin = olasilik.reshape(64, 13).max(1) >= self.guven_esigi
        idx = np.arange(64)
        satirlar = ["".join(FEN_HARFI[k] or "." for k in serbest[r * 8:(r + 1) * 8]) for r in range(8)]
        sira = self.durum.sira if self.durum is not None else sira_ipucu
        serbest_d = izgaradan(satirlar, sira)
        # serbest tahminin sırası bilinmez: kopma/eşitlemeden sonra iki sıra da denenir; eşitlikte
        # sıranın değiştiği seçenek önde (arada en az bir yarım hamle geçmiş olması beklenir)
        ters = "b" if sira == "w" else "w"
        serbest_iki = [x for x in (izgaradan(satirlar, ters), serbest_d) if _gecerli(x)]

        # Yeni oyun: tahta başlangıç dizilimine döndüyse zinciri sıfırla (eski konumdan 2 yarım
        # hamlede başlangıca ulaşılamaz; aksi hâlde takip birkaç kare "doğrulanamadı" der).
        if self.durum is not None:
            serbest_metin = "".join(FEN_HARFI[int(k)] or "." for k in serbest)
            if serbest_metin == _BASLANGIC and "".join(self.durum.izgara) != _BASLANGIC:
                self.sifirla()

        if self.durum is None and self.baslangictan:
            b = baslangic()
            if float(logp[idx, durum_sinif(b)].sum()) > serbest_puan - self.esik:
                self.durum = b
        if self.durum is None and serbest_iki and \
                (olasilik.reshape(64, 13).max(1) >= self.soguk_guven).all():
            # dayanak yok (oyun ortadan başladı ya da takip tamamen koptu): ağ her kareden eminse
            # takip bu tahminden başlar; sıra yanlış seçildiyse 2 yarım hamlelik arama düzeltir.
            # Soğuk başlangıçta ayrıca dizilimin satranç gibi görünmesi şart (_makul).
            uygun = [x for x in serbest_iki if _makul(x)]
            if uygun:
                self.durum = uygun[-1]
                self.serbest_son = uygun[:-1]

        varsayimlar = ([(self.durum, 0)] if self.durum is not None else []) + [(x, 1) for x in self.serbest_son]
        if varsayimlar:
            adaylar = []
            for v, i in varsayimlar:
                adaylar.extend(self._adaylar(v, i))
            siniflar = np.stack([durum_sinif(a) for a, _, _ in adaylar])         # A x 64
            puan = logp[idx[None, :], siniflar].sum(1)
            puan = puan - self.ceza * np.array([len(y) for _, y, _ in adaylar])
            puan = puan - self.kucuk_terfi * np.array(
                [sum(len(h) == 5 and h[4] != "q" for h in y) for _, y, _ in adaylar])
            puan = puan - self.esitleme * np.array([k for _, _, k in adaylar])  # 2. varsayım cezalı
            # yeniden eşitleme adayı: serbest tahmin (yalnız iki şahlı, uç sırada piyonsuz ise)
            if self.durum is not None and emin.all():
                for x in serbest_iki:
                    adaylar.append((x, [], 2))
                    puan = np.append(puan, serbest_puan - self.esitleme)
            en = int(puan.argmax())
            if puan[en] > serbest_puan - self.esik:
                d, yol, _ = adaylar[en]
                d = self._kanit_duzelt(d, logp, serbest, emin)
                self.durum, self.son_hamleler = d, yol
                self.kayip_sayisi, self.serbest_son = 0, []
                return d, True, yol

        # açıklanamadı: bu fotoğrafta serbest tahmin; son güvenilir konum 'hafiza' kadar saklanır
        self.kayip_sayisi += 1
        self.serbest_son = serbest_iki
        if self.kayip_sayisi > self.hafiza:
            self.durum = serbest_iki[0] if serbest_iki else None
            self.serbest_son = serbest_iki[1:]
            self.kanit[:] = 0.0  # zincir değişti: eski karelerin kanıtı artık geçersiz
        self.son_hamleler = []
        # dönen konum da iç tercihle aynı sırayla (sıranın değiştiği seçenek önde) verilir
        return (serbest_iki[0] if serbest_iki else serbest_d), False, []
