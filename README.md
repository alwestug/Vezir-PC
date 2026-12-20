# Vezir · Satranç stüdyosu (Vezir-PC)

Vezir; 3B satranç tahtası, USB kamera, fotoğraf simülatörü ve **ekran paylaşımı analizi** sunan; gerçek tahta görüntüsünden (kamera veya ekran paylaşımı) taşları tanıyıp yasal hamleleri izleyen ve **Stockfish 19** ile hamle öneren yerel bir satranç uygulamasıdır. Bu depo 20 Aralık 2026 demo sürümünü içerir (18 Aralık ekran analizi/taş tanıma/kamera FPS + 19 Aralık kamera seçici ve "öneri yalnızca oynayan tarafa" + 20 Aralık onarımlar, anlık sesli öneri ve Stockfish).

## Tanıtım videosu (60 sn, altyazılı)

`docs/demo/Vezir-Tanitim-60sn.mp4` — 1920×1080, H.264/AAC, **60,65 sn**, Türkçe anlatım (Microsoft Tolga, tr-TR TTS) ve gömülü altyazı; ayrıca `docs/demo/altyazi.srt` (SRT). Projenin neler yaptığını altı sahnede anlatır: 3B oyun + Stockfish 19 önerisi, kamera modu (gerçek tahta), ekran analizi + anlık sesli öneri, "Bu yanlış" kural uyarısı, GitHub. Sahneler uygulamanın kendi ekran görüntüleriyle (3B oyun, kamera, ekran paylaşımı, kural uyarısı, GitHub) oluşturulmuştur; bu tanıtım videosu yarışma şartnamesindeki "kesintisiz, kurgusuz canlı çalışma" demo kaydından ayrıdır.

**YouTube Shorts — 88 saniye, altyazısız:** ▶ [Satranç Koçu Vezir](https://youtube.com/shorts/MhZSR9k_h58) — 30–90 saniye demo kaydı.

## Özellikler

- **Stockfish 19 motoru (pakete dahil):** `model/stockfish.exe` (Windows x86-64, resmî Stockfish 19 sürümü, GPL-3.0; lisans `model/stockfish-COPYING.txt`). `oyun.py` motoru `STOCKFISH` ortam değişkeni, `model/stockfish(.exe)` veya PATH üzerinden bulur. **Öneri al**, **Oynat**, **Son hamlemi değerlendir**, eğitmen yaklaşımları (`En güçlü hamle`, `Konumsal oyun`, `Saldırgan oyun`, `Alıştırma · hatayı bul`) ve ekran analizindeki anlık öneri artık gerçek Stockfish analiziyle çalışır: hamle, yaklaşık skor ("Değerlendirme Beyaz lehine artı 0,3 piyon.") ve örnek devam okunur. Motor bulunamazsa uygulama yerel 2 yarım hamle aramasına düşer. `oturum_test.py --motor` dört eğitmen modunu ve hamle değerlendirmesini Stockfish ile sınar.
- **Gerçek tahtadan takip (kamera):** Kameraya gösterilen fiziksel tahtada dört dış köşe seçilir; her karede taşlar tanınır, yasal hamle takipçisi oynanan hamleyi bulur ve **"… doğrula"** düğmesiyle oyun kaydına işlenir; sıra size geldiğinde Stockfish önerisi otomatik gelir. Kural dışı dizilimde **"Bu yanlış…"** uyarısı verilir.

- **Ekran analizi:** Arayüzdeki **Ekran analizi** butonu `getDisplayMedia` ile paylaşılan ekranı alır; tahtanın dört dış köşesi (a8, h8, h1, a1) seçildikten sonra yaklaşık 350 ms'de bir okur. Dört köşe seçilince tahtanın üzerine 8×8 kılavuz ızgara ve köşe adları çizilir; ızgara tahtayla çakışmıyorsa köşeler yeniden seçilir. Okuma panelinde hücre başlıkları (`a8 · Siyah Kale`) ve taş listesi (`Beyaz: Piyon e2 · Kale a1 …`) gösterilir. Sunucu tarafında `source: "screen"` ayrı bir `EkranTakip` durumu kullanır.
- **Taş tanıma ve kural uyarısı:** chess.com (neo, classic, wood, glass, gothic, nature, modern, vintage, alpha, cases) ve lichess (cburnett, staunty, merida) setlerinden üretilmiş 156 şablonluk `model/ekran_taslar.npz` bankası; maske/alfa harmanlı NCC, ±2 kaydırma. At, fil, vezir, kral, kale ve piyon tanınır; kural ihlalinde iki ardışık tutarlı karede **“Bu yanlış…”** uyarısı verilir (`core/ihlal.py`, `IhlalBekci`). Uyarı arayüzde `#warning` bandında gösterilir ve tr-TR `speechSynthesis` ile seslendirilir.
- **Kamera FPS:** Web USB kamerada `track.getCapabilities().frameRate.max` alınıp `applyConstraints` ile desteklenen en yüksek FPS'e çekilir; `#fps` satırında raporlanır. OpenCV tarafında `usb_ses._en_iyi_goruntu()` 1080p'de 60/90/120/240 hedeflerini dener. Kamera yokken güvenli varsayılan metin gösterilir.
- **Kamera seçici:** Araç çubuğundaki **Kamera:** listesi (`#camPick`) bilgisayardaki video girişlerini gösterir (USB kamera, laptop kamerası, telefon web kamerası olarak eklenmişse telefon). Seçilen `deviceId` ile `getUserMedia` açılır; izin verildikten sonra aygıt adları dolar, yeni aygıt eklenince liste kendiliğinden yenilenir. Başlıkta açık kameranın adı yazar. Telefonu kamera yapmak için Windows Phone Link ("telefonu web kamerası olarak kullan", Android 14+) veya DroidCam/Iriun gibi bir sanal kamera uygulaması gerekir.
- **Ekran analizinde anlık sesli öneri:** Ekran paylaşımı açıkken tahta okundukça takip edilen konum değişir; sıra "Öneri: Ben" tarafındaysa `Hamleden sonra öner` ve `Sesli yanıt` açıkken arayüz kendiliğinden o konum için hamle önerisi alır (`POST /api/screen-hint`), ekranda gösterir ve tr-TR seslendirir ("Buraya oyna: Piyon, e iki, e dört. Beyaz için önerim. …"; hedef 5–8. sıradaysa "Şuraya oyna: …"). Öneri, paylaşılan ekran görüntüsünün üzerine ok ve hedef kare vurgusuyla çizilir (`#marks`). Aynı konum için tekrar konuşmaz; sıra rakipteyken susar ve öneriyi kaldırır. `Öneri al` düğmesi ekran modunda son konumu yeniden inceler, hoparlör düğmesi öneriyi tekrar okur. Dil modeli destekliyorsa mikrofonla **"buraya oyna"**, **"şuraya oyna"**, **"öneri"** denince ekran önerisi yeniden hesaplanıp okunur; **"sesi kapat"** sesli yanıtı susturur. "İki taraf" seçiliyken her sıra için öneri verir. Öneri oyun kaydından bağımsız olarak ekrandan izlenen konumdan hesaplanır (Stockfish 19 ile).
- **Öneri yalnızca oynayan tarafa:** Eğitmen kutusundaki **Öneri:** seçimi (`#mySide`: `Ben · Beyaz`, `Ben · Siyah`, `İki taraf`) ile öneri ve "Son hamlemi değerlendir" yalnızca seçilen tarafın sırasında çalışır; sıra rakipteyken bu düğmeler kilitlenir, otomatik öneri çalışmaz ve başlık `Beyaz oynar · Siz` / `Siyah oynar · Rakip` gösterir. Tercih `localStorage` (`vezir.mySide`) içinde hatırlanır.
- **Yerel sunucu:** `python sunucu.py --port 8775` → `http://127.0.0.1:8775/`. `/api/vision` (`usb`, `sim`, `screen`), `/api/vision-reset`, `/api/kayit`, `/api/state`, `/api/hint`, `/api/screen-hint`, `/api/review`, `/api/archive` uçları.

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
| `web/index.html`, `web/stil.css` | Ekran analizi butonu, kamera seçici, "Öneri: Ben" seçimi, uyarı bandı, taş listesi, FPS satırı |
| `model/ekran_taslar.npz` | 156 şablonluk ekran taş bankası (gray, alpha, label, set) |
| `model/stockfish.exe` | Stockfish 19 (Windows x86-64, GPL-3.0) — öneri, değerlendirme ve eğitmen modları |
| `model/stockfish-COPYING.txt` | Stockfish GPL-3.0 lisans metni |
| `model/satranc_kare.onnx`, `model/simulator.onnx` | Kamera ve 3B simülatör modelleri |
| `usb_ses.py`, `KameraWin.cs`, `sesli_masa.py` | USB kamera/ses yardımcıları ve ekransız masa |
| `Atif.txt` | Atıf ve lisans notları |
| `kontrol.json` | Dosya bütünlük özetleri (50 kayıt) |
| `ekran_test.py`, `takip_test.py`, `oturum_test.py`, `ses_test.py` | Testler |

## Atıf ve lisans

Ayrıntılar `Atif.txt` içindedir. Ekran taş şablonları chess.com ve lichess taş setlerinden türetilmiştir; ilgili görsellerin hakları kendi yazarlarına, chess.com ve lichess'e aittir ve bank burada yalnızca yerel ekran tanıma için saklanır. Three.js ve kural kodu lisansları `web/THREE-LICENSE.txt` ve `core/LICENSE` dosyalarındadır.

## Sınırlar

- Kamera seçici ve en yüksek FPS ayarı Chrome'da gerçek aygıtlarla sınandı (USB Camera 0c45:636d → 120 FPS, Chicony laptop kamerası → 30 FPS). Canlı ekran yakalama FPS'i ve telefon web kamerası bu sürümde ölçülmemiştir; ekran analizi sentetik görüntüler ve tarayıcı mock'u ile doğrulanmıştır.
- `source=sim` (3B tahtadan `simulator.onnx`) bazı karelerde anlamsız tahmin verebilir; kamera modeli `satranc_kare.onnx` ve ekran yolu bu sürümde test edilmiştir.
- Stockfish 19 Windows x86-64 pakete dahildir (`model/stockfish.exe`); Linux/ARM (O1 kartı) için resmî `stockfish-linux-arm64-universal` sürümü aynı klasöre `stockfish` adıyla konmalıdır. espeak-ng pakette yoktur; `/api/kayit-ses` onsuz 400 dönebilir (öneri sesi tarayıcının tr-TR `speechSynthesis`'i ile okunur).
- Stockfish GPL-3.0 lisanslı ayrı bir programdır; kaynak kodu https://github.com/official-stockfish/Stockfish adresindedir. Bu depodaki diğer dosyaların lisansları kendi dosyalarında belirtilmiştir.
- **Kamera kullanımı:** Tahta tepeden sabit kamerada, tamamı kadrajda, beyazlar altta ve başlangıç dizilişinde olmalı. Köşeler sol üst (a8) → sağ üst (h8) → sağ alt (h1) → sol alt (a1) sırasıyla tıklanır; kılavuz ızgara hizalamayı gösterir. Oyun ortasından başlayan görüntülerde takip ilk karede başlar (`soguk_guven=0.55`); rastgele oda görüntüsü tahta sanılmaz.
- **Uygulamayı normal Chrome/Edge ile açın** (`http://127.0.0.1:8775/`); gömülü tarayıcı önizlemelerinde ekran paylaşımı/kamera izinleri kısıtlı olabilir. Masaüstündeki `Vezir Baslat.bat` sunucuyu açar ve tarayıcıyı başlatır.
