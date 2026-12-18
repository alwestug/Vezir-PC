"""Taş diziliminden yasal olmayan hamleyi bulup Türkçe 'Bu yanlış' açıklaması üretir.

Girdi: son onaylı yasal konum (Durum) ve ekrandan/kameradan okunan 64 karakterlik dizilim.
Çıktı: None (yasal ya da güvenilmez) veya kullanıcıya gösterilecek açıklama.
"""
from __future__ import annotations

from kurallar import Durum, kare_adi, yasal_hamleler

PIECE_ADI = {"K": "şah", "Q": "vezir", "R": "kale", "B": "fil", "N": "at", "P": "piyon"}
KURAL = {
    "P": "Piyon düz ilerler, çapraz kareye taş alır ve ilk sırasından iki kare gidebilir.",
    "N": "At L şeklinde (iki bir) hareket eder ve taşların üzerinden atlar.",
    "B": "Fil yalnızca çapraz hareket eder.",
    "R": "Kale yalnızca düz hareket eder.",
    "Q": "Vezir düz ve çapraz hareket eder.",
    "K": "Şah bir kare hareket eder; rok özel bir kuraldır.",
}
FEN_HARFI = ["", "P", "N", "B", "R", "Q", "K", "p", "n", "b", "r", "q", "k"]
HARF_SINIF = {h: i for i, h in enumerate(FEN_HARFI) if h}
GUVEN_ESIGI = 0.55


class IhlalBekci:
    """Aynı ihlal ard arda 'tekrar' kez görülmeden uyarı vermez (titreme/yanlış alarm önlemi)."""

    def __init__(self, tekrar: int = 2):
        self.tekrar = max(1, int(tekrar))
        self.sifirla()

    def sifirla(self):
        self.mesaj = None
        self.sayi = 0

    def guncelle(self, mesaj):
        if not mesaj:
            self.sifirla()
            return None
        if mesaj == self.mesaj:
            self.sayi += 1
        else:
            self.mesaj, self.sayi = mesaj, 1
        return mesaj if self.sayi >= self.tekrar else None


def _yol_temiz(g: tuple, r0: int, c0: int, r1: int, c1: int) -> bool:
    dr = (r1 > r0) - (r1 < r0)
    dc = (c1 > c0) - (c1 < c0)
    r, c = r0 + dr, c0 + dc
    while (r, c) != (r1, c1):
        if g[r * 8 + c] != ".":
            return False
        r += dr
        c += dc
    return True


def _geometri(g: tuple, i: int, j: int):
    """Taşın şekil/yol kuralına göre i->j oynaması mümkün mü? (şah güvenliği hariç)"""
    tas = g[i]
    if tas == ".":
        return "hareket"
    if g[j] != "." and tas.isupper() == g[j].isupper():
        return "kendi"
    p = tas.upper()
    beyaz = tas.isupper()
    r0, c0 = divmod(i, 8)
    r1, c1 = divmod(j, 8)
    dr, dc = r1 - r0, c1 - c0
    if p == "P":
        yon = -1 if beyaz else 1
        bas = 6 if beyaz else 1
        if dc == 0:
            if dr == yon and g[j] == ".":
                return True
            if dr == 2 * yon and r0 == bas and g[j] == "." and g[(r0 + yon) * 8 + c0] == ".":
                return True
            if dr == yon and g[j] != ".":
                return "piyon_duz_alma"
            return "hareket"
        if abs(dc) == 1 and dr == yon:
            if g[j] != ".":
                return True
            return "hareket"
        return "hareket"
    if p == "N":
        return True if (abs(dr), abs(dc)) in ((1, 2), (2, 1)) else "hareket"
    if p == "K":
        if dr == 0 and abs(dc) == 2:
            return "rok"
        return True if max(abs(dr), abs(dc)) == 1 else "hareket"
    duz = (dr == 0) != (dc == 0)
    capraz = abs(dr) == abs(dc) and dr != 0
    if p == "B" and not capraz:
        return "hareket"
    if p == "R" and not duz:
        return "hareket"
    if p == "Q" and not (duz or capraz):
        return "hareket"
    if not _yol_temiz(g, r0, c0, r1, c1):
        return "yol"
    return True


def _adaylar(d: Durum, raw: str, fark: list[int]):
    g = d.izgara
    out = []
    for i in fark:
        tas = g[i]
        if tas == "." or raw[i] == tas:
            continue
        for j in range(64):
            if j == i or raw[j] == ".":
                continue
            hedef = raw[j]
            if hedef.isupper() != tas.isupper():
                continue
            ayni_tur = hedef.upper() == tas.upper()
            terfi = (tas.upper() == "P" and hedef.upper() in "QRBN"
                     and ((tas.isupper() and j // 8 == 0) or (tas.islower() and j // 8 == 7)))
            if not (ayni_tur or terfi):
                continue
            if j not in fark and raw[j] == g[j]:
                continue
            out.append((i, j))
    # Kaynak ve hedefi değişmiş adaylar önce gelsin.
    out.sort(key=lambda x: (x[1] not in fark, x[0]))
    return out


def _bu_yanlis(mesaj: str) -> str:
    return mesaj if mesaj.startswith("Bu yanlış") else "Bu yanlış. " + mesaj


def ihlal_analiz(d: Durum, raw: str, probs=None, guven_esigi: float = GUVEN_ESIGI):
    """Son yasal konum d ile okunan raw dizilimi karşılaştırır.

    Güvenilir, tek bir taş hareketine benzeyen yasal olmayan değişiklikte açıklama döndürür.
    Belirsiz, düşük güvenli, çok kareli (el/engelleme) veya yasal değişiklikte None döner.
    """
    if len(raw) != 64:
        return None
    g = d.izgara
    fark = [i for i in range(64) if raw[i] != g[i]]
    if not fark:
        return None
    if probs is not None:
        p = probs.reshape(64, 13)
        for i in fark:
            cls = 0 if raw[i] == "." else HARF_SINIF.get(raw[i])
            if cls is None or float(p[i, cls]) < guven_esigi:
                return None
    if len(fark) > 4:
        return None
    adaylar = _adaylar(d, raw, fark)
    if not adaylar:
        # Tek karede taş türü değişimi satranç hamlesi değildir; tanıma hatası olabilir, uyarma.
        if len(fark) <= 1:
            return None
        # Taş türü değişmiş ya da tek hamlede açıklanamayan çok kareli değişiklik.
        bosalan = any(g[i] != "." and raw[i] != g[i] for i in fark)
        dolan = any(raw[j] != "." and raw[j] != g[j] for j in fark)
        if bosalan and dolan:
            return "Bu yanlış. Tahtadaki değişiklik geçerli bir satranç hamlesi değil."
        return None
    i, j = adaylar[0]
    tas = g[i]
    p = tas.upper()
    renk = "Beyaz" if tas.isupper() else "Siyah"
    tas_adi = PIECE_ADI[p]
    sira = "Beyaz'da" if d.sira == "w" else "Siyah'ta"
    if tas.isupper() != (d.sira == "w"):
        return f"Bu yanlış. Sıra {sira}. {renk} {tas_adi} oynatılamaz."
    k1, k2 = kare_adi(*divmod(i, 8)), kare_adi(*divmod(j, 8))
    for t in yasal_hamleler(d):
        u = t.hamle
        if u[:2] == k1 and u[2:4] == k2:
            return None  # aslında yasal; takipçi başka nedenle reddetmiş olabilir
    sonuc = _geometri(g, i, j)
    if sonuc == "kendi":
        return f"Bu yanlış. {renk} {tas_adi}, kendi taşının bulunduğu kareye gidemez."
    if sonuc == "piyon_duz_alma":
        return ("Bu yanlış. Piyon düz ilerleyerek taş alamaz. "
                "Piyon yalnızca çaprazdaki taşı alabilir.")
    if sonuc == "rok":
        return ("Bu yanlış. Bu konumda rok yapılamaz; şah tehdit altında olamaz, "
                "ara kareler boş ve kale yerinde olmalı.")
    if sonuc == "yol":
        return (f"Bu yanlış. {renk} {tas_adi}, {k1} karesinden {k2} karesine gidemez; "
                "arada başka taş var.")
    if sonuc is True:
        return ("Bu yanlış. Bu hamle şahı açıkta bırakıyor ya da şah tehdidini savuşturmuyor.")
    return (f"Bu yanlış. {renk} {tas_adi}, {k1} karesinden {k2} karesine gidemez. "
            f"{KURAL[p]}")


__all__ = ["IhlalBekci", "ihlal_analiz", "PIECE_ADI", "KURAL"]
