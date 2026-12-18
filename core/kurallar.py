"""Küçük, bağımsız satranç kuralları (yasal hamle üretimi). Takımın kendi kodu, MIT.

GPL-3.0 lisanslı python-chess'e bağımlı olmamak için yazıldı. Yalnız takip algoritmasının ihtiyacı
olan kadarını yapar: rok, geçerken alma, terfi, şahı açıkta bırakan hamlelerin elenmesi.
Izgara: 8x8 karakter dizisi, [0][0]=a8, [7][7]=h1; boş kare ".".
"""
from __future__ import annotations

from dataclasses import dataclass, field

AT = [(-2, -1), (-2, 1), (-1, -2), (-1, 2), (1, -2), (1, 2), (2, -1), (2, 1)]
SAH = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
FIL_Y = [(-1, -1), (-1, 1), (1, -1), (1, 1)]
KALE_Y = [(-1, 0), (1, 0), (0, -1), (0, 1)]


def beyaz_mi(t: str) -> bool:
    return t.isupper()


def kare_adi(r: int, c: int) -> str:
    return "abcdefgh"[c] + str(8 - r)


@dataclass(frozen=True)
class Durum:
    izgara: tuple  # 64 karakterlik tuple (satır satır)
    sira: str = "w"
    rok: str = "KQkq"   # kalan rok hakları
    gecerken: int = -1  # geçerken alınabilecek kare (r*8+c) ya da -1
    hamle: str = field(default="", compare=False)  # bu duruma getiren hamle (uci)

    def t(self, r: int, c: int) -> str:
        return self.izgara[r * 8 + c]


def baslangic() -> Durum:
    s = "rnbqkbnr" + "p" * 8 + "." * 32 + "P" * 8 + "RNBQKBNR"
    return Durum(tuple(s))


def izgaradan(satirlar: list[str], sira: str = "w") -> Durum:
    """8 satırlık karakter listesinden durum; rok hakları şah/kale yerinde ise varsayılır."""
    g = tuple("".join(satirlar))
    rok = ""
    if g[60] == "K":
        rok += ("K" if g[63] == "R" else "") + ("Q" if g[56] == "R" else "")
    if g[4] == "k":
        rok += ("k" if g[7] == "r" else "") + ("q" if g[0] == "r" else "")
    return Durum(g, sira, rok, -1)


def saldiri_altinda(g: tuple, r: int, c: int, beyaz_saldiriyor: bool) -> bool:
    def var(rr, cc, harfler):
        return 0 <= rr < 8 and 0 <= cc < 8 and g[rr * 8 + cc] in harfler

    piyon = "P" if beyaz_saldiriyor else "p"
    yon = 1 if beyaz_saldiriyor else -1  # beyaz piyon aşağıdan (r+1) saldırır
    if var(r + yon, c - 1, piyon) or var(r + yon, c + 1, piyon):
        return True
    at, sah = ("N", "K") if beyaz_saldiriyor else ("n", "k")
    if any(var(r + dr, c + dc, at) for dr, dc in AT):
        return True
    if any(var(r + dr, c + dc, sah) for dr, dc in SAH):
        return True
    for yonler, harfler in ((FIL_Y, "BQ" if beyaz_saldiriyor else "bq"),
                            (KALE_Y, "RQ" if beyaz_saldiriyor else "rq")):
        for dr, dc in yonler:
            rr, cc = r + dr, c + dc
            while 0 <= rr < 8 and 0 <= cc < 8:
                x = g[rr * 8 + cc]
                if x != ".":
                    if x in harfler:
                        return True
                    break
                rr += dr
                cc += dc
    return False


def _sahta_mi(g: tuple, beyaz: bool) -> bool:
    k = "K" if beyaz else "k"
    if k not in g:
        return True  # şahsız pozisyon: geçersiz kabul
    i = g.index(k)
    return saldiri_altinda(g, i // 8, i % 8, not beyaz)


def yasal_hamleler(d: Durum) -> list[Durum]:
    g, beyaz = d.izgara, d.sira == "w"
    sonuc: list[Durum] = []
    benim = str.isupper if beyaz else str.islower

    def ekle(r0, c0, r1, c1, yeni_tas=None, gecerken_al=False, rok_kale=None):
        if g[r1 * 8 + c1] in "Kk":  # şah alınamaz (yasa dışı konumda bile aday üretme)
            return
        lst = list(g)
        tas = lst[r0 * 8 + c0]
        lst[r0 * 8 + c0] = "."
        lst[r1 * 8 + c1] = yeni_tas or tas
        if gecerken_al:
            lst[r0 * 8 + c1] = "."
        if rok_kale:
            (kr0, kc0), (kr1, kc1) = rok_kale
            lst[kr1 * 8 + kc1] = lst[kr0 * 8 + kc0]
            lst[kr0 * 8 + kc0] = "."
        yg = tuple(lst)
        if _sahta_mi(yg, beyaz):
            return
        rok = d.rok
        for kare, harf in ((60, "KQ"), (4, "kq"), (63, "K"), (56, "Q"), (7, "k"), (0, "q")):
            if r0 * 8 + c0 == kare or r1 * 8 + c1 == kare:
                rok = "".join(x for x in rok if x not in harf)
        ep = -1
        if tas in "Pp" and abs(r1 - r0) == 2:
            ep = ((r0 + r1) // 2) * 8 + c0
        uci = kare_adi(r0, c0) + kare_adi(r1, c1) + ((yeni_tas or "").lower() if yeni_tas else "")
        sonuc.append(Durum(yg, "b" if beyaz else "w", rok, ep, uci))

    for i, tas in enumerate(g):
        if tas == "." or not benim(tas):
            continue
        r, c = divmod(i, 8)
        p = tas.upper()
        if p == "P":
            yon, bas_sira, son_sira = (-1, 6, 0) if beyaz else (1, 1, 7)
            terfi = ["Q", "R", "B", "N"] if beyaz else ["q", "r", "b", "n"]
            r1 = r + yon
            if 0 <= r1 < 8 and g[r1 * 8 + c] == ".":
                for t in (terfi if r1 == son_sira else [None]):
                    ekle(r, c, r1, c, t)
                if r == bas_sira and g[(r + 2 * yon) * 8 + c] == ".":
                    ekle(r, c, r + 2 * yon, c)
            for dc in (-1, 1):
                c1 = c + dc
                if not (0 <= c1 < 8 and 0 <= r1 < 8):
                    continue
                hedef = g[r1 * 8 + c1]
                if hedef != "." and not benim(hedef):
                    for t in (terfi if r1 == son_sira else [None]):
                        ekle(r, c, r1, c1, t)
                elif r1 * 8 + c1 == d.gecerken:
                    ekle(r, c, r1, c1, gecerken_al=True)
        elif p in "NK":
            for dr, dc in (AT if p == "N" else SAH):
                r1, c1 = r + dr, c + dc
                if 0 <= r1 < 8 and 0 <= c1 < 8:
                    hedef = g[r1 * 8 + c1]
                    if hedef == "." or not benim(hedef):
                        ekle(r, c, r1, c1)
        else:
            yonler = (FIL_Y if p == "B" else KALE_Y if p == "R" else FIL_Y + KALE_Y)
            for dr, dc in yonler:
                r1, c1 = r + dr, c + dc
                while 0 <= r1 < 8 and 0 <= c1 < 8:
                    hedef = g[r1 * 8 + c1]
                    if hedef == ".":
                        ekle(r, c, r1, c1)
                    else:
                        if not benim(hedef):
                            ekle(r, c, r1, c1)
                        break
                    r1 += dr
                    c1 += dc

    # rok
    satir = 7 if beyaz else 0
    sah = "K" if beyaz else "k"
    kale = "R" if beyaz else "r"
    if g[satir * 8 + 4] == sah and not saldiri_altinda(g, satir, 4, not beyaz):
        kisa, uzun = ("K", "Q") if beyaz else ("k", "q")
        if (kisa in d.rok and g[satir * 8 + 7] == kale and g[satir * 8 + 5] == "." and g[satir * 8 + 6] == "."
                and not saldiri_altinda(g, satir, 5, not beyaz)):
            ekle(satir, 4, satir, 6, rok_kale=((satir, 7), (satir, 5)))
        if (uzun in d.rok and g[satir * 8 + 0] == kale and all(g[satir * 8 + x] == "." for x in (1, 2, 3))
                and not saldiri_altinda(g, satir, 3, not beyaz)):
            ekle(satir, 4, satir, 2, rok_kale=((satir, 0), (satir, 3)))
    return sonuc


def perft(d: Durum, derinlik: int) -> int:
    if derinlik == 0:
        return 1
    return sum(perft(x, derinlik - 1) for x in yasal_hamleler(d))


if __name__ == "__main__":
    # Bilinen perft değerleri: başlangıç 20, 400, 8902
    b = baslangic()
    print([perft(b, n) for n in (1, 2, 3)])
