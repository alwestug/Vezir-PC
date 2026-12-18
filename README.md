# Vezir · Satranç stüdyosu (Vezir-PC)

Vezir; 3B satranç tahtası, USB kamera, fotoğraf simülatörü ve **ekran paylaşımı analizi** sunan yerel bir satranç uygulamasıdır. Bu depo 18 Aralık 2026 demo öncesi sürümü içerir.

## Özellikler

- **Ekran analizi:** Arayüzdeki **Ekran analizi** butonu `getDisplayMedia` ile paylaşılan ekranı alır; tahtanın dört dış köşesi (a8, h8, h1, a1) seçildikten sonra yaklaşık 350 ms'de bir okur. Okuma panelinde hücre başlıkları (`a8 · Siyah Kale`) ve taş listesi (`Beyaz: Piyon e2 · Kale a1 …`) gösterilir. Sunucu tarafında `source: "screen"` ayrı bir `EkranTakip` durumu kullanır.
- **Taş tanıma ve kural uyarısı:** chess.com (neo, classic, wood, glass, gothic, nature, modern, vintage, alpha, cases) ve lichess (cburnett, staunty, merida) setlerinden üretilmiş 156 şablonluk `model/ekran_taslar.npz` bankası; maske/alfa harmanlı NCC, ±2 kaydırma. At, fil, vezir, kral, kale ve piyon tanınır; kural ihlalinde iki ardışık tutarlı karede **“Bu yanlış…”** uyarısı verilir (`core/ihlal.py`, `IhlalBekci`). Uyarı arayüzde `#warning` bandında gösterilir ve tr-TR `speechSynthesis` ile seslendirilir.
- **Kamera FPS:** Web USB kamerada `track.getCapabilities().frameRate.max` alınıp `applyConstraints` ile desteklenen en yüksek FPS'e çekilir; `#fps` satırında raporlanır. OpenCV tarafında `usb_ses._en_iyi_goruntu()` 1080p'de 60/90/120/240 hedeflerini dener. Kamera yokken güvenli varsayılan metin gösterilir.
- **Yerel sunucu:** `python sunucu.py --port 8775` → `http://127.0.0.1:8775/`. `/api/vision` (`usb`, `sim`, `screen`), `/api/vision-reset`, `/api/kayit`, `/api/state`, `/api/hint`, `/api/archive` uçları.

## Kurulum ve çalıştırma

Windows 64 bit, Python 3.12+ (geliştirme: Python 3.14, numpy 2.4, OpenCV 5.1, onnxruntime 1.32). Bağımlılıklar `requirements.txt` içindedir. İlk kurulum için `CALISTIR.py` (kendi `.venv` ortamını kurar) veya doğrudan:

```powershell
python sunucu.py --port 8775
```

Tarayıcıda `http://127.0.0.1:8775/` adresini açın. Ekran analizi için tarayıcının ekran paylaşımı iznini vermesi gerekir.

## Testler

```powershell
python ekran_test.py     # 13 taş seti, yasal takip, sıra varsayımı, ihlal mesajları
python takip_test.py     # canlı takip / "Piyon düz" senaryoları
python oturum_test.py    # oyun oturumu ve pozisyonlar
```

`CALISTIR.py` başlangıçta `kontrol.json` içindeki SHA-256 özetleriyle dosya bütünlüğünü doğrular; değişen dosyaların özetleri güncellenmelidir (bu sürümde 50 kayıt).

## Dizin yapısı

| Yol | Görev |
|---|---|
| `sunucu.py` | Yerel HTTP sunucusu, `/api/vision` ekran/USB yolları, ihlal alanları |
| `core/ekran.py` | `EkranTani` (NCC sınıflandırıcı) ve `EkranTakip` (çift hipotez, ihlal bekçisi) |
| `core/ihlal.py` | `ihlal_analiz`, `IhlalBekci`, Türkçe kural mesajları |
| `core/kurallar.py`, `core/tahta.py`, `core/takip.py` | Kural motoru, tahta ve kamera takipçisi |
| `arayuz.py` | Gömülü ön yüz (`MODULLER`: `app.js`, `board.js`, `kayit.js`, three.js) |
| `web/index.html`, `web/stil.css` | Ekran analizi butonu, uyarı bandı, taş listesi, FPS satırı |
| `model/ekran_taslar.npz` | 156 şablonluk ekran taş bankası (gray, alpha, label, set) |
| `model/satranc_kare.onnx`, `model/simulator.onnx` | Kamera ve 3B simülatör modelleri |
| `usb_ses.py`, `KameraWin.cs`, `sesli_masa.py` | USB kamera/ses yardımcıları ve ekransız masa |
| `Atif.txt` | Atıf ve lisans notları |
| `kontrol.json` | Dosya bütünlük özetleri (50 kayıt) |
| `ekran_test.py`, `takip_test.py`, `oturum_test.py`, `ses_test.py` | Testler |

## Atıf ve lisans

Ayrıntılar `Atif.txt` içindedir. Ekran taş şablonları chess.com ve lichess taş setlerinden türetilmiştir; ilgili görsellerin hakları kendi yazarlarına, chess.com ve lichess'e aittir ve bank burada yalnızca yerel ekran tanıma için saklanır. Three.js ve kural kodu lisansları `web/THREE-LICENSE.txt` ve `core/LICENSE` dosyalarındadır.

## Sınırlar

- Fiziksel USB kamera bağlı olmadığı için gerçek maksimum kamera FPS'i ve canlı ekran yakalama FPS'i bu sürümde ölçülmemiştir; tarayıcı mock'u ve sentetik ekran görüntüleriyle doğrulama yapılmıştır.
- `source=sim` (3B tahtadan `simulator.onnx`) bazı karelerde anlamsız tahmin verebilir; kamera modeli `satranc_kare.onnx` ve ekran yolu bu sürümde test edilmiştir.
- Stockfish ve espeak-ng bu pakette dağıtılmaz; `/api/review` ve `/api/kayit-ses` onlar olmadan 400 dönebilir.
