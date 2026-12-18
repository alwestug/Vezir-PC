"""Ekran analizi testi: taş tanıma, yasal takip, sıra varsayımı ve 'Bu yanlış' ihlal uyarıları."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "core"))

import cv2
import numpy as np

from ekran import EkranTani, EkranTakip
from ihlal import ihlal_analiz
from kurallar import baslangic, izgaradan

FEN_HARFI = [".", "P", "N", "B", "R", "Q", "K", "p", "n", "b", "r", "q", "k"]
KOSELER = np.float32([[0, 0], [512, 0], [512, 512], [0, 512]])
START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR"
AFTER_E4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR"
AFTER_E5 = "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR"
ILLEGAL = "rnbqkb1r/pppppppp/6n1/8/4P3/8/PPPP1PPP/RNBQKBNR"  # siyah at g8-g6 (yasal değil)


def satirlar(fen):
    out = []
    for row in fen.split()[0].split("/"):
        s = ""
        for ch in row:
            s += "." * int(ch) if ch.isdigit() else ch
        out.append(s)
    return out


def tahta_uret(veri, sett, fen, isik=(238, 237, 208), koyu=(118, 150, 86)):
    """Şablon bankasındaki taşlarla 512x512 sentetik ekran tahtası çizer (BGR)."""
    esle = {(str(s), int(l)): i for i, (s, l) in enumerate(zip(veri["set"], veri["label"]))}
    img = np.zeros((512, 512, 3), np.uint8)
    rows = satirlar(fen)
    for r in range(8):
        for c in range(8):
            bg = isik if (r + c) % 2 == 0 else koyu
            img[r * 64:(r + 1) * 64, c * 64:(c + 1) * 64] = bg
            ch = rows[r][c]
            if ch == ".":
                continue
            i = esle[(sett, FEN_HARFI.index(ch))]
            g = veri["gray"][i].astype(np.float32) / 255.0
            a = veri["alpha"][i].astype(np.float32) / 255.0
            alan = img[r * 64:(r + 1) * 64, c * 64:(c + 1) * 64].astype(np.float32)
            img[r * 64:(r + 1) * 64, c * 64:(c + 1) * 64] = np.clip(
                alan * (1 - a[..., None]) + (g[..., None] * 255.0) * a[..., None], 0, 255).astype(np.uint8)
    return img


def ham(olasilik):
    return "".join(FEN_HARFI[int(k)] or "." for k in olasilik.reshape(64, 13).argmax(1))


def kurallar():
    """ihlal_analiz mesajları: her kural ihlali 'Bu yanlış' ile başlar, yasal hamle None döner."""
    d = baslangic()
    start = [list(s) for s in satirlar(START)]

    def oyna(rows, a, b):
        g = [r[:] for r in rows]
        r0, c0 = 8 - int(a[1]), ord(a[0]) - 97
        r1, c1 = 8 - int(b[1]), ord(b[0]) - 97
        g[r1][c1] = g[r0][c0]
        g[r0][c0] = "."
        return "".join("".join(r) for r in g)

    m = ihlal_analiz(d, oyna(start, "e2", "e4"))
    assert m is None, m
    m = ihlal_analiz(d, oyna(start, "b1", "b3"))
    assert m and m.startswith("Bu yanlış") and "At L şeklinde" in m, m
    m = ihlal_analiz(d, oyna(start, "c1", "g5"))
    assert m and "arada başka taş var" in m, m
    m = ihlal_analiz(d, oyna(start, "e2", "d3"))
    assert m and "Piyon düz ilerler" in m, m
    m = ihlal_analiz(d, oyna(start, "e7", "e5"))
    assert m and "Sıra Beyaz'da" in m, m
    # Piyon düz alır: beyaz piyon d2, siyah piyon d3
    d2 = izgaradan(["....k...", "........", "........", "........", "........",
                    "...p....", "...P....", "....K..."], "w")
    g = list(d2.izgara)
    g[43] = "P"
    g[51] = "."
    m = ihlal_analiz(d2, "".join(g))
    assert m and "Piyon düz ilerleyerek taş alamaz" in m, m
    # Şahı açıkta bırakma: at e2-c3, kale e8 hattı açılır
    d3 = izgaradan(["....r.k.", "........", "........", "........", "........",
                    "........", "....N...", "....K..."], "w")
    g = list(d3.izgara)
    g[52] = "."       # e2
    g[42] = "N"       # c3 -> aslında index 42 = c3 (satır 5, sütun 2)
    g[52] = "."
    m = ihlal_analiz(d3, "".join(g))
    assert m and m.startswith("Bu yanlış"), (g, m)


def main():
    veri = np.load(str(ROOT / "model" / "ekran_taslar.npz"), allow_pickle=False)
    tani = EkranTani(ROOT / "model" / "ekran_taslar.npz")
    beklenen = "".join(satirlar(START))
    for sett in sorted(set(str(x) for x in veri["set"])):
        img = tahta_uret(veri, sett, START)
        olas = tani.olasilik_tahta(img, KOSELER)
        assert ham(olas) == beklenen, (sett, ham(olas))

    def probs(fen, sett="chesscom_neo"):
        return tani.olasilik_tahta(tahta_uret(veri, sett, fen), KOSELER)

    ps, pe4, pe5, pil = probs(START), probs(AFTER_E4), probs(AFTER_E5), probs(ILLEGAL)
    assert ham(pe4) == "".join(satirlar(AFTER_E4))
    takip = EkranTakip()
    d, ok, steps, ihlal = takip.guncelle(ps)
    assert ok and steps == [] and ihlal is None and takip.son is not None
    d, ok, steps, ihlal = takip.guncelle(ps)
    assert ok and steps == [] and ihlal is None
    d, ok, steps, ihlal = takip.guncelle(pe4)
    assert ok and steps == ["e2e4"] and takip.lider == "w" and "".join(d.izgara) == "".join(satirlar(AFTER_E4))
    d, ok, steps, ihlal = takip.guncelle(pe4)
    assert ok and steps == []
    d, ok, steps, ihlal = takip.guncelle(pe5)
    assert ok and steps == ["e7e5"] and "".join(d.izgara) == "".join(satirlar(AFTER_E5))
    # Yasal olmayan değişiklik iki ardışık tutarlı karede uyarı verir.
    d, ok, steps, ihlal = takip.guncelle(pil)
    assert not ok and ihlal is None and "".join(d.izgara) == "".join(satirlar(AFTER_E5))
    d, ok, steps, ihlal = takip.guncelle(pil)
    assert not ok and ihlal and ihlal.startswith("Bu yanlış"), ihlal
    # Doğru tahta geri gelince uyarı temizlenir.
    d, ok, steps, ihlal = takip.guncelle(pe5)
    assert ok and ihlal is None
    # Yeni oyun: başlangıç dizilimi takibi sıfırlar.
    d, ok, steps, ihlal = takip.guncelle(ps)
    assert ok and "".join(d.izgara) == beklenen and ihlal is None

    # Siyahın oynadığı ilk kare (orta oyun) doğru sıra varsayımıyla izlenir.
    mid = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR"
    mid2 = "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR"
    t2 = EkranTakip()
    t2.guncelle(probs(mid))
    d, ok, steps, ihlal = t2.guncelle(probs(mid2))
    assert ok and steps == ["e7e5"], (ok, steps, ihlal)

    kurallar()
    print("ekran_test: taş tanıma 13/13 set, yasal takip, sıra varsayımı ve ihlal kuralları geçti")


if __name__ == "__main__":
    main()
