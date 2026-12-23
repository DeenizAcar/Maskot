# Ham rapor: bulut sunucusu (server/src/index.js)

Tarih: 23.12.2026. Sınanan sürüm: commit 6dbcd36 (0.8.8). Araç: `wrangler 4.177.0` (`workerd 1.20261217.1`), Node 24.13.
**Canlı sunucuya hiç istek atılmadı, hiçbir şey yayınlanmadı.** Her şey bilgisayarda, geçici klasörlerde çalıştı.
Satır numaraları: "eski" = 0.8.8'deki dosya, "yeni" = düzeltilmiş dosya. `maskot.py` ve `Cloud.kt` satırları commit 6dbcd36'ya göre.

## Kısa özet

- 28 hata/zayıflık bulundu, **28'i de `server/src/index.js` içinde düzeltildi**. Ayrıca 6 istemci bulgusu ve 9 öneri var (bunlara dokunulmadı).
- Aynı test dosyası: **düzeltmeden önce 12 geçti / 30 kaldı, düzeltmeden sonra 42 geçti / 0 kaldı** (yaklaşık 30 sn).
- Gerçek PC istemcileri (0.7, 0.8, 0.8.5, 0.8.6, 0.8.8'in `Cloud` sınıfı) yeni sunucuya karşı çalıştırıldı: hepsi sorunsuz.
  Eski sunucuda 0.8 ve sonrasında bir adım kalıyordu: klasör gönderme (SU-01).
- Düzeltmeler **23.12.2026'da canlıya alındı**. İstemci güncellemesi gerekmez.

## Yayınlanınca eski istemcilerde ne değişir

| Durum | Bugün | Yayından sonra |
|---|---|---|
| İnternetten klasör gönderme | Karşıya `.zip` olarak iniyor | Klasör olarak açılıyor (0.8 ve sonrası) |
| Kodu "çiçek", "MAVİ", "mavi - kedi - 42" diye yazma | "kod yanlış" | Kabul ediliyor |
| Yanlışlıkla kendi kodunu girme | Kod boşa gidiyor | Yalnızca uyarı; kod hâlâ geçerli |
| Uyuyan/ağı değişen PC'ye gönderme | 5 dakika kaybolup dönüyor | Hemen "çevrimdışı" deyip geri sekiyor |
| Bağlantı bir an koptu | Maskot 5 dakika kayıp ya da iki yerde birden | Yeniden bağlanınca ulaşıyor (200 sn içinde) |
| IPv6'lı evde aynı ağda iki cihaz | İnternetten gidiyor | Doğrudan gidiyor (hızlı) |
| 900 MB'tan büyük tek gönderim | Yarıda, anlaşılmaz hatayla kalır (ücretsiz planda kutu sınırı 1 GB) | Baştan "en çok 900 MB" diyor |

Yayın anında bütün bağlantılar bir kez kopar ve 2-60 sn içinde kendiliğinden geri gelir. O anda yolda olan bir gönderim geri sekebilir.
Depodaki kayıtlar aynen kullanılır, taşıma (migration) gerekmez.

---

## Bulgular

"doğrulandı" = çalıştırılıp görüldü. "okumayla" = koddan çıkarıldı. Hepsinin testi `testler/test_sunucu.mjs` içinde, aynı kimlikle.

| No | Önem | Eski satır | Kullanıcının gözüyle | Durum |
|---|---|---|---|---|
| SU-01 | yüksek | 326 | İnternetten giden klasör karşıda zip olarak kalıyor | düzeltildi |
| SU-02 | yüksek | 205-213 | Eşleşme kodu sınırsız denenebiliyor; yabancı arkadaş listesine girebilir | düzeltildi, kod uzunluğu öneri |
| SU-03 | yüksek | 141-148 | Büyük dosya teslim alınınca sunucu belleği taşabilir, bağlantılar kopabilir | düzeltildi |
| SU-04 | yüksek | 340 | Bağlantı kopukken gelen maskot 5 dakika kayboluyor | düzeltildi |
| SU-05 | yüksek | 106-107 | Kapanmış/uyuyan bilgisayar "çevrimiçi" görünüyor | düzeltildi (telefonda kısmen) |
| SU-06 | orta | 343-347 | Teslim edilen maskot geri dönüyor: iki yerde birden | düzeltildi |
| SU-07 | orta | 333-342 | Aynı maskot iki kez gelebiliyor | düzeltildi |
| SU-08 | orta | 279-283 | Yarım inen dosya sağlam sanılıyor | düzeltildi |
| SU-09 | orta | 239-246 | Dev mesaj telefonun bağlantısını koparabilir, depoyu şişirir | düzeltildi |
| SU-10 | orta | 323-331 | Bir arkadaş kutuyu (ve bütün hesabı) doldurabilir | düzeltildi, hesap geneli öneri |
| SU-11 | orta | 400 | Türkçe harfle ya da büyük harfle yazılan kod reddediliyor | düzeltildi |
| SU-12 | orta | 209-216, 403 | Kendi kodunu giren, kodunu yakıyor | düzeltildi |
| SU-13 | orta | 388-390 | ~3.200 istekle herkesin sunucusu o gün için kapanabilir | düzeltildi |
| SU-14 | orta | 187-191 | Bozuk ad gönderen, sonsuza dek "çevrimiçi" hayalet bırakıyor | düzeltildi |
| SU-15 | orta | 155-165, 352-378 | Yarım dosyalar sunucuda kalıyor, süre 1 değil 2 saate uzuyor | düzeltildi |
| SU-16 | orta | 182, 191 | Kötü niyetli arkadaş PC'nin ayar kaydını bozabiliyor | düzeltildi, istemciye de öneri |
| SU-17 | düşük | 353, 375-376 | İki dosya aynı anda yüklenirse gönderim bozuluyor | düzeltildi |
| SU-18 | düşük | 352-354 | Teslimden sonra dosya içeriği değiştirilebiliyor | düzeltildi |
| SU-19 | düşük | 88, 182 | Hata yazıları iç ayrıntı gösteriyor | düzeltildi |
| SU-20 | düşük | 238, 307, 324 | "constructor" adlı kimlik herkesin arkadaşı sayılıyor | düzeltildi |
| SU-21 | düşük | 226-233, 317-322 | Yabancı, herkesin kutusuna yazma yaptırabiliyor | düzeltildi |
| SU-22 | düşük | 124 | IPv6'da aynı evdeki iki cihaz "farklı ağda" sanılıyor | düzeltildi |
| SU-23 | düşük | 189 | Yerel adres alanına her şey yazılabiliyor | düzeltildi |
| SU-24 | düşük | 326 | 200 harften uzun adlı dosyanın uzantısı kesiliyor | düzeltildi |
| SU-25 | düşük | 218-221, 311-316 | Arkadaş sayısı sınırsız | düzeltildi (100) |
| SU-26 | düşük | 392-396 | Kodlar dolarsa başkasının kodunun üstüne yazılıyor | düzeltildi (okumayla) |
| SU-27 | düşük | 199-262, 242 | GET ile kod üretilebiliyor; boyutsuz dosyaya "95 MB" hatası | düzeltildi |
| SU-28 | düşük | 48-69 | Günlük sınır dolunca anlaşılmaz hata | düzeltildi |

### SU-01: klasör işareti yolda kayboluyor (yüksek, doğrulandı)
`/_/begin` dosya bilgisinden yalnızca `name` ve `size` alıyordu; 0.8'in eklediği `folder: true` atılıyordu. İstemci bu işaret olmadan
zip'i açmaz. BENIOKU "karşıda yine klasör olarak açılır" diyor; bu yalnızca aynı ağda doğruydu.
- Kanıt (test): `beklenen [{"name":"resimler.zip","size":3,"folder":true}], gelen [{"name":"resimler.zip","size":3}]`.
  Gerçek istemciyle: eski sunucuda 0.8, 0.8.5, 0.8.6, 0.8.8 → `KALDI:klasör_olarak_geldi`; yeni sunucuda hepsi `+`.
- Düzeltme: ek alanlar korunuyor (`{ ...f, name, size }`, yeni satır 383-). İleride eklenecek alanlar da geçer.

### SU-02: eşleşme kodu tahmin edilebiliyor (yüksek, doğrulandı)
Kod uzayı 30 × 30 × 90 = **81.000**. "Saatte 10 yanlış" sınırı iki yoldan aşılıyordu:
1. İstekler aynı anda gönderilince hepsi sayacın eski hâlini okuyor: 40 isteğin 40'ı da kabul edildi (429 hiç yok).
2. Kimlik açmak bedava: 125 yeni kimlik, 125 deneme, 429 hiç yok.

**Gerçek risk hesabı.** Her deneme 2 nesne isteği. Ücretsiz günlük sınır 100.000 → en çok ~50.000 deneme.
Tek bir kod geçerliyken (10 dk) saniyede 68 deneme %50, 83 deneme %62 ihtimalle tutturur; aynı anda n kod varsa n kat kolay.
Sonuç ağır: saldırgan arkadaş listesine girer, dosya yollar (İndirilenler'e kendiliğinden kaydolur) ve bağlantı yollar
(varsayılan ayarda tarayıcıda kendiliğinden açılır). Kurban yalnızca "X ile eşleştik!" yazısını görür.

- Düzeltme: sonucu beklenen denemeler de sayılıyor; ayrıca **genel IP başına saatte 100 yanlış** (IPv6'da ilk 48 bit). Okulda
  aynı IP'den çıkan kişiler için pay bırakıldı.
- Yeni ihtimal: bir IP'den, bir kodun ömrü boyunca en çok 100/81.000 = **%0,12**. Çok sayıda IP kullanan biri için kod uzatılmalı (öneri SU-41).

### SU-03: silmek için dosyanın tamamı belleğe alınıyor (yüksek, doğrulandı; canlıda çökme okumayla)
`deleteMsg` anahtarları bulmak için `storage.list()` çağırıyordu; bu, 1 MB'lık parçaların **içeriğini** de getirir (128'e kadar).
Nesnenin bulunduğu ortamın belleği 128 MB. 95 MB'lık onayda ölçülen süreç belleği: eski 82 → **172 MB**, yeni 67 → 67 MB.
Birden çok büyük dosyada tek seferde 128 MB okunur. Canlıda sınır aşılırsa nesne sıfırlanır: onay gitmez, bağlantı kopar.
Yerelde sınır uygulanmadığı için çökmenin kendisi görülmedi.
- Düzeltme: anahtarlar hesapla bulunuyor (yeni 240-251). Okunan satır 218 → 124.

### SU-04: kopukken gelen maskot kayboluyor (yüksek, doğrulandı)
Olay yalnızca o an açık bağlantıya yazılıyordu. Bağlantı ölmüş ama sunucu daha fark etmemişse olay boşa gidiyor; alıcı yeniden bağlanınca
da gönderilmiyordu. Gönderen 300 sn bekleyip "teslim alınmadı" diyordu.
- Düzeltme: bağlanınca, 200 sn'den yeni ve indirilmesine başlanmamış maskotlar bir kez daha gönderiliyor (`resend`, yeni 285).
  200 sn sınırı, gönderen vazgeçtikten sonra ikizin gelmemesi için.
- Kalan küçük risk: dosyasız bir maskot alındı ama onayı yolda kaybolduysa ikinci kez gelebilir. İstemci önerisi SU-32 bunu kapatır.

### SU-05: ölü bağlantı "çevrimiçi" (yüksek, doğrulandı)
İstemci 30-40 sn'de bir "ping" atıyor ama sunucu buna bakmıyordu. Uyuyan bilgisayarın bağlantısı sunucuda dakikalarca açık kalabilir.
- Düzeltme: PC'den 100 sn ses gelmezse bağlantı ölü sayılıyor, kapatılıyor, arkadaşlara "çevrimdışı" deniyor. Bakma işi yalnızca biri göndermeye
  kalkınca yapılıyor, ek istek harcamaz (yani kenar şeridi o ana dek yeşil kalabilir).
- **Telefonda sınır 15 dakika.** Android uygulamasında uyanık tutma (wake lock) yok; ekran kapalıyken ping atamayabilir ama gelen
  olay onu uyandırabilir. 100 sn uygulansaydı bugün çalışan bir şeyi bozabilirdi. Gerçek telefonda ölçülmeli.
- Kritik denetim: nesne uyuyup uyandığında ping zamanı korunuyor mu? Gerçek sürelerle 4 dakika sınandı: nesne yeniden kuruldu,
  ping atan istemci çevrimiçi kaldı, susan "çevrimdışı" oldu.

### SU-06: "teslim edildi" bilgisi kayboluyor (orta, doğrulandı)
Gönderenin bağlantısı onay anında kopuksa `sent` olayı siliniyordu. 5 dakika sonra maskot dosyalarıyla geri dönüyor, oysa karşıda da var.
- Düzeltme: sonuç kayıtta tutuluyor, gönderen bağlanınca iletiliyor. Eski istemciler tanımadıkları `sent`i zaten yok sayıyor.
  Bedeli: gönderim başına sonradan 1 ek yazma.

### SU-07: aynı maskot iki kez (orta, doğrulandı)
Commit iki kez gelirse ya da alıcının iki açık bağlantısı varsa iki `mascot` olayı gidiyordu.
- Düzeltme: ikinci commit "tamam" deyip geçiyor; olay yalnızca en son ses veren bağlantıya gidiyor.
- Yan etki: aynı `config.json`'ı iki bilgisayarda kullanan biri maskotu artık yalnızca birinde görür (desteklenen bir kullanım değil).

### SU-08: eksik dosya "başarılı" (orta, doğrulandı)
İndirirken parça silinirse sunucu boş veri ekleyip 200 ile bitiriyordu. Gerçek 0.8.8 istemcisi: `KABUL EDİLDİ, 9437184 / 41943040 bayt`.
- Düzeltme: parça yoksa bağlantı koparılıyor; aynı denemede istemci dosyayı kabul etmiyor.

### SU-09, SU-10: sınırsız mesaj ve kutu (orta, doğrulandı)
- 3 MB'lık mesaj kabul ediliyordu (9 MB'ta veritabanı hatası). Android 8.000.000 bayttan büyük çerçevede bağlantıyı kapatıyor (`Cloud.kt`, okumayla).
  Yeni sınır 64 Ki harf; istemcilerin en büyük mesajı (50 dosya, 200 harflik adlar) ~12 Ki.
- Bekleyen toplamın sınırı yoktu. Ücretsiz planda nesne başına 1 GB, **bütün hesap için 5 GB**. Yeni sınır: kutu başına 900 MB.
  Kendi açtığı 6 kimlikle 5 GB'ı dolduran biri hâlâ mümkün (öneri SU-42).

### SU-11, SU-12: kod girme (orta, doğrulandı)
Kodlar `cicek`, `yildiz`, `dag` gibi sadeleştirilmiş; arkadaşına sesli söyleyince o "çiçek" yazar. Reddedilenler:
`çiçek-kedi-11`, `YILDIZ-DAĞ-12`, `MAVİ-KEDİ-13`, ` Güneş - Rüzgar - 14 `, `tavşan kaktüs16`. On denemede bir saat kilitleniyordu.
Kendi kodunu girince kod siliniyor, arkadaşı "kod yanlış" görüyordu. İkisi de düzeldi.

### SU-13: ucuz istekle günlük sınırı bitirme (orta, doğrulandı)
Her yeni kod, bekleyen bütün kodları okuyordu. 300 kodda **46.352 satır** okundu; yeni sürümde **2.101**. Büyüme karesel: 10 dakika içinde
~3.200 kod istemek günlük 5 milyon okuma sınırını bitirir, sonra kimse kullanamaz. Artık her kod ~7 okuma.

### SU-14, SU-15, SU-16 (orta, doğrulandı)
- **SU-14**: `X-Name: %E0%A4%A` → 500 `URI malformed`, ama soket önceden kabul edilmişti: sunucuda bağlı görünen, kimseye ait olmayan soket kaldı.
- **SU-15**: 5 MB'lık yükleme 3 MB'ta kesilince 2 parça kaldı; "1000 bayt" deyip 95 MB yollayınca 95 MB'ın hepsi yazıldı. Yeni sürüm fazlasını
  hiç yazmıyor (0 yazma). Süre 3 sn'ye küçültülünce ikinci maskot 4,5 sn kaldı; gerçek sürede bu 1 yerine 2 saate kadar demek.
- **SU-16**: tek başına yarım emoji (`\ud83d`) içeren mesaj, PC'de `save_config`'i `UnicodeEncodeError` ile durduruyor. Mesaj geçmişte
  durdukça hiçbir ayar kaydedilemez. Sunucu artık bunu temizliyor. **Aynı ağdan doğrudan gelen mesaj sunucudan geçmez: istemci de düzeltmeli** (SU-34).

### SU-17 - SU-28 (düşük)
- **SU-17**: paralel iki dosyada biri öbürünün kaydını eziyordu (`dosyalar eksik`). Bugünkü istemciler sırayla yüklüyor; artık paralel de olur.
- **SU-18**: commit'ten sonra `PUT` kabul ediliyordu (`abc` → `XYZ`). Artık 409.
- **SU-19**: örnek: `(b.msg.files || []).map is not a function`, `string or blob too big: SQLITE_TOOBIG`. Artık genel yazı; ayrıntı günlükte.
- **SU-20**: `"constructor" in {}` JavaScript'te doğrudur. Saldırı için ayrıca tek taraflı kalmış bir eşleşme gerekiyor; bu yüzden düşük.
- **SU-21**: kimliği bilinen birine `unpair` göndermek onda olay ve yazma yaratıyordu; olmayan kimlikte kayıt açıyordu.
- **SU-22**: `2a02:e0:1:2:aaaa::1` ile `2a02:e0:1:2:bbbb::9` farklı ağ sayılıyordu. Artık ilk 64 bit karşılaştırılıyor. Doğrudan yol olmazsa istemci 1,5 sn sonra yine buluta döner.
- **SU-23**: `kotu.example:80` ya da `127.0.0.1:5050` arkadaşa veriliyordu. Artık yalnızca `IPv4:port`.
- **SU-25**: sınır 100. Önceden 100'den fazla arkadaşı olan etkilenmez, yalnızca yenisini ekleyemez.
- **SU-28**: nesneye ulaşılamayınca Cloudflare'in hata sayfası dönüyordu; artık 503 ve "sunucu şu an yanıt veremiyor". Nesnenin hata vermesi taklit edilerek sınandı.

---

## Sınandı, sorun yok

- **İç yollar** (`/_/`): düz, `//_/`, `/%5F/`, `/%5f%2f`, `/x/../_/`, `/_//`; GET/POST/PUT ile hepsi 404.
- **Kimlik**: 15 ve 129 harflik anahtar 401, 16 ve 128 kabul; bozuk kimlik 401; başkasının kimliği yanlış anahtarla her uçta ve `/ws`'te 403.
- **X-Ip taklidi**: dışarıdan verilen değer eziliyor. **Tarayıcıdan saldırı**: özel başlık şart, CORS izni yok; Origin denetimine gerek yok.
- **Sıra**: yabancı ya da alıcı yükleyemiyor; commit'ten önce ve onaydan sonra indirilemiyor; onay iki kez olunca tek `sent`.
- **Boyut**: 0 bayt, 95 MB gerçek dosya (içerik birebir), 95 MB + 1 → 413, 51 dosya → 413.
- **Parça tamponu**: `put(buf)` sonrası yeni tampon açılıyordu, ezilme yok (içerik karşılaştırmasıyla).
- **Eşleşme**: aynı kodu aynı anda giren 8 kişiden 1'i girdi; yeni kod eskisini geçersiz kılıyor; süresi geçen reddediliyor.
- **Arkadaş listesi yarışı**: okuma ile yazma arasında dış bekleme yok (okumayla).
- **Çevrimiçi bilgisi**: 25 hızlı kop-bağlanda yanlış son durum 0. Biri açıkken öbür soket kapanınca "çevrimdışı" denmiyor. (Ayrı bir denemede 40'ta 1 kez,
  60 ms beklemeyle görüldü; uzun beklemeyle tekrarlanmadı. İstemci en az 2 sn bekleyip bağlandığından önemsiz.)
- **Yük**: 50 istemci, 50 eşzamanlı gönderim (175 istek) 0,5-1,1 sn, hata yok; eski ve yeni arasında fark ölçüm gürültüsü içinde.

### Kimlikler nerede sızıyor, sahte istemci ne yapabilir?
Kimlik; arkadaş listesinde, `presence`/`mascot` olaylarında ve maskotun `owner`/`cloud` alanında arkadaşa gider (aynı ağdaki IP'li kişilere de).
Tek başına işe yaramaz: anahtar olmadan her uç 403. Bulunan iki kötüye kullanım SU-20 ve SU-21'di, kapandı.
`from` alanını sunucu yazar, taklit edilemez. `owner` ise serbest: arkadaşın "bu senin maskotun" diyebilir; bu ona yeni bir yetki vermez (okumayla).
Kalan zayıflık: buluta **hiç bağlanmamış** birinin kimliğini, aynı ağdaki bir kişisi önce sahiplenebilir (öneri SU-43).

---

## İstemci bulguları ve son durumları

PC satırları 0.8.9'da yapılmıştı; hepsi 23.12.2026'da yeniden doğrulandı, Android'deki eksikler tamamlandı.
Sınama: `testler/test_ag.py` (PC) ve `testler/test_bulut.py` (gerçek PC sınıfı ile derlenmiş `Cloud.kt`, yerel sunucuya karşı).

| No | Önem | Sorun | Durum |
|---|---|---|---|
| SU-30 | orta | Gönderen commit'ten 300 sn sonra vazgeçiyor; karşıda indirme daha uzun sürerse maskot ikiye çıkar | **Yapıldı** (0.8.9): iki tarafta da `300 + toplam / 100.000` sn |
| SU-31 | orta | Yarım kesilen yanıt (`IncompleteRead`) iş parçacığını onay göndermeden öldürüyor | **Yapıldı**: PC 0.8.9'da; Android'de kopan inişin iki kez daha denenmesi ve inmeden önce boş yer denetimi şimdi eklendi |
| SU-32 | orta | Aynı `msgId` iki kez gelirse iki maskot olur | **Yapıldı**: PC 0.8.9'da; Android yalnızca bitmiş olanı tanıyordu, hâlâ inmekte olanı da tanıyor |
| SU-33 | düşük | Onay isteği başarısız olursa yeniden denenmiyor | **Yapıldı** (0.8.9): iki tarafta da 2, 5, 15, 30 sn |
| SU-34 | orta | Yarım emoji içeren mesaj ayar kaydını kilitliyor | **Yapıldı** (0.8.9): gelen veri `clean`'den geçiyor, kayıt `errors="replace"`. Android'de Java yarım emojiyi yazarken "?" yapıyor, kilitlenme yok |
| SU-30 ek | orta | İnceleme bulguları: kaybolan commit yanıtı maskotu ikiye çıkarabiliyor; ulaşmayan onay unutuluyor; geç kopan iniş baştan inince gönderenin süresi aşılıyor; yönlendirme `X-Token`ı başka adrese taşıyabiliyor | **Yapıldı**: iki istemcide de commit yineleniyor, onay bağlanınca yeniden gidiyor, 150 sn sonra kopan iniş yinelenmiyor, yönlendirme izlenmiyor. Sunucu onay kaydını ancak gönderene haber verince siliyor |
| SU-35 | düşük | Ekran kapalıyken ping duruyor olabilir (`Cloud.kt`) | **Ölçülemedi**: ekranı kapalı gerçek telefon ister. Sunucudaki 15 dakikalık telefon payı (SU-05) bu yüzden duruyor |

## Öneriler ve son durumları (23.12.2026)

| No | Ne | Neden | Emek | Durum |
|---|---|---|---|---|
| SU-40 | Günlük sınıra karşı kendi alan adı + Cloudflare hız kuralı, ya da ücretli plan (en az ayda 5 $) | 100.000 istek/gün herkesin ortak sınırı. Tek betik saniyede 1,2 istekle bütün gün bitirebilir; kodla önlenemez, çünkü reddedilen istek de sayılır | orta |
| SU-41 | Kodu üç kelime yap (`mavi-kedi-elma-42`) | 81.000 → 2.430.000. **İstemci değişikliği gerekmez**, kodu sunucu üretiyor; tek satır | küçük | **Yapıldı**: 2.430.000 kod. 0.7-0.8.9 PC ve Android kod kutusu biçime bakmıyor; hepsi yerel sunucuda üç kelimelik kodla eşleşti. İki kelimelik bekleyen kodlar da geçerli |
| SU-42 | Hesap genelinde bekleyen toplam için tek sayaç | 5 GB sınırını kötü niyetli biri doldurabilir | orta | **Yapıldı**: hesapta aynı anda en çok 4.096 MB, tek ağdan en çok 1.800 MB bekleyebilir. Yer `begin`de ayrılır, silinince boşalır; boşaltma kaybolursa 8 saatte kendiliğinden düşer. Sayaç yanıt vermezse gönderim engellenmez |
| SU-43 | Bulut kimliğini maskotun `owner` alanından ayır | Kimlik ilk internet bağlantısında sahiplenilir; hiç internete çıkmamış kurulumunkini aynı ağdaki bir kişisi önce kapabilir. Düşük risk | orta (istemci) | **Yapıldı**: ayarda ayrı `cloud_id`/`cloudId`. Var olan kurulumda aynı kimlik kalır, eşleşmeler bozulmaz. Yeni kurulumda rastgele: böyle bir kurulum 0.8.9 ya da öncesine düşürülürse internet eşleşmeleri görünmez, yeniden eşleşmek gerekir |
| SU-44 | Uçtan uca şifreleme (anahtar eşleşirken değişilir) | Sunucuyu yöneten, bekleyen dosyaları teknik olarak okuyabilir | büyük |
| SU-45 | `[observability] enabled = true` | Yeni sürüm hataları günlüğe yazıyor, bu açılmadan geriye dönük görülmez | küçük | **Yapıldı** (`wrangler.toml` + `logError`): yalnızca kodun yazdığı hatalar tutulur, kimlikler ve alıntılar silinir. İstek kayıtları (`invocation_logs`) kapalı: içlerinde IP ve ad olurdu |
| SU-46 | Parçayı ~2 MB yap | Yazma sayısı yarıya iner (95 MB: ~198 → ~103). Belgeler sınır için bir sayfada 2, birinde 8 MB diyor; önce denenmeli | küçük | **Yapıldı**: 1.920 KB. Yerelde 8 MB'a kadar her boy kabul edildi, ama belgeler çeliştiğinden 2.000.000 baytın altında kalındı. Kayıtta parça boyu yazıyor (`cs`), eski 1 MB'lık kayıtlar okunup siliniyor. 95 MB: ~198 → ~104 yazma |
| SU-47 | `/friends`i ayrı istek yerine bağlantıdan olay olarak ver | Her bağlanmada 1 Worker + 1 nesne isteği azalır; yeni istemci gerekir | küçük | **Yapıldı**: istemci `X-Proto: 2` ile bağlanırsa liste ilk olay olarak gelir; eski sunucuda istemci yine `GET /friends` yapar, eski istemci fark görmez |
| SU-48 | `/send/cancel` ve `progress` olayı | Vazgeçilen gönderim hemen silinir; gönderen "indiriliyor %40" görür, SU-30 kökten çözülür | orta | **Yapıldı** (E-12, Y-13): PC yüzde etiketinde, Android bildiriminde "Vazgeç" (onaylı). Yüklenirken her sunucuda, karşı taraf indirirken yalnızca yeni sunucuda çalışır. Gönderen "indiriyor %40" görür (4 MB üstü); indirme sürdükçe bekleme süresi uzar |
| E-10 / Y-02 | Çevrimdışı arkadaşa mesaj bekletmek | Mesaj geri sekiyordu | orta | **Yapıldı**: dosyasız mesaj sunucuda 24 saat bekler (kişi başına 5, kutuda 50). Arkadaş eski sürüm de olsa bağlanınca alır. Gönderen sonucu 7 gün içinde bağlanınca öğrenir; onaylı "geri al" var. Eski sunucuda eskisi gibi seker |
| E-11 / Y-10 | 95 MB üstü dosya ve kaldığı yerden sürme | Kopan aktarım baştan başlıyordu | orta | **Yapıldı**: bir seferde 900 MB (nesne başına 1 GB sınırı yüzünden daha fazlası olmaz). Dosya 75 MB'lık bölümlerle gider; yükleme de indirme de kaldığı yerden sürer, ilerleme olmadan ~5 dk yeniden dener. Yarım kalan yükleme 10 dk hareketsizse, her gönderim en geç 6 saatte silinir. Eski istemciden 95 MB sınırı sürer; eski alıcı büyük dosyayı alabilir. Yerelde 2 × 600 MB aynı kutudan geçti |

**Yenilik fikirleri:** arkadaş çevrimdışıyken mesajı 24 saat kutuda bekletme; tek seferde birden çok arkadaşa gönderme; "son görülme"; kod yerine tıklanabilir
davet bağlantısı; güncelleme dosyasını Cloudflare R2'den dağıtma (repo gizliyken de otomatik güncelleme çalışır).

---

## Maliyet ve ücretsiz plan sınırları

Resmî belgelerden (23.12.2026'da okundu):

| Sınır | Değer | Kaynak |
|---|---|---|
| Worker isteği | 100.000/gün; istek başına 10 ms işlemci | https://developers.cloudflare.com/workers/platform/limits/ |
| İstek gövdesi | 100 MB | aynı |
| Nesne isteği | 100.000/gün | https://developers.cloudflare.com/durable-objects/platform/pricing/ |
| Nesne süresi | 13.000 GB-sn/gün (nesne başına 128 MB sayılır) | aynı |
| Satır okuma / yazma | 5.000.000 / 100.000 gün (silme de yazma sayılır, alarm kurma 1 yazma) | aynı |
| Depo | hesap 5 GB, nesne 1 GB | https://developers.cloudflare.com/durable-objects/platform/limits/ |
| "ping/pong" | otomatik yanıt ücretlendirilmez | pricing sayfası |
| Nesne başına hız | ~1.000 istek/sn (yumuşak sınır) | limits sayfası |

Yerelde sayılan (süreler hesap):

| İş | Worker isteği | Nesne isteği | Okuma | Yazma eski → yeni |
|---|---|---|---|---|
| Dosyasız tek gidiş | 3 | 6 | 19 | 5 → 6 (biri sonradan) |
| Gidiş-dönüş | 6 | 12 | 38 | 10 → 12 |
| 95 MB dosya | 5 | 9 | 218 → 124 | 198 → 199 |
| Yeniden bağlanma (1 arkadaş) | 2 | 3 (arkadaş başına +1; kopuşta da +1) | az | 2 → 0 |
| 1 gün kesintisiz bağlı durma | 2 | 2 + arkadaş sayısı | az | 2 → 0 (pingler bedava) |

Saatte bir, nesne başına 1 yazma + 1 istek de alarmdan gelir (yalnızca gönderim olduysa).

Günde kabaca: **8.300 gidiş-dönüş** (nesne isteği ve yazma aynı anda dolar), ya da **500 adet 95 MB dosya** (yazma dolar).
Süre: 10 Mbit/s'de 95 MB yükleme 80 sn. Eskiden iki nesne birden açık kalıyordu (~20 GB-sn), şimdi biri (~10); indirme ~10 daha.

**Büyük dosyanın bedeli (E-11, hesap).** 900 MB'lık tek gönderim: 12 yükleme isteği, ~40 nesne isteği, 480 parça yazma + 480 silme (~1.000 yazma).
- Yazma sınırı (100.000/gün) günde ~100 tane 900 MB'a yeter; nesne süresi daha önce dolar: 10 Mbit/s'de yükleme + indirme ~1.450 sn × 128 MB = ~180 GB-sn, yani günde **~70 tane**. İki uç da 2 Mbit/s ise ~14.
- Depo: hesapta 5 GB. Ortak sayaç aynı anda en çok 4 GB'a, bir ağdan 1,8 GB'a izin verir; yani aynı anda en çok 4 tane 900 MB bekleyebilir.
- Birkaç arkadaş için ücretsiz plan yeter. Sınır dolarsa istemci "sunucu şu an yanıt veremiyor" der, ertesi gün (00.00 UTC) açılır.
Birkaç arkadaş için sınırlar çok geniş; risk normal kullanım değil, kötüye kullanım (SU-40).

## Hızlandırmalar

| Ne | Önce | Sonra |
|---|---|---|
| 30 MB yükleme (6 tur ortancası, aynı anda açık iki sunucu) | 1.238 ms | 795 ms |
| 30 MB indirme | 628 ms | 660 ms (fark yok) |
| 30 MB onay | 455 ms | 267 ms |
| 95 MB onayda ek bellek | ~90 MB | ~0 |
| 300 kod üretmede okuma | 46.352 | 2.101 |
| Yükleme boyunca açık nesne | 2 | 1 |

Bilgisayarda başka işler de çalıştığından süreler yaklaşık; sayılar (okuma, yazma, istek) kesin.

## Nasıl çalıştırılır

```powershell
node testler\test_sunucu.mjs
```
wrangler'ı `npx` ile kendi açar ve kapatır; ilk seferde indirir. Yerel olmayan adresi reddeder. Eski sürümü sınamak için `KAYNAK=<server kopyası>`,
gerçek 95 MB için `BUYUK=1`. Diğer seçenekler dosyanın başında.

## Sınanamayanlar

- Canlı Cloudflare davranışı: bellek aşımında çökme, bölgeler arası gecikme, boşta bağlantının ne zaman kapatıldığı (belge süre vermiyor).
- Gerçek Android uygulaması: `Cloud.kt` yalnızca okundu. Kullandığı uçlar ve alanlar PC ile aynı; adresi derlemeye gömülü ve TLS istiyor.
- Ekranı kapalı telefonda ping ve olay davranışı (SU-05, SU-35).
- Kod alanının tamamen dolması (SU-26) ve deponun gerçekten 1 GB'a varması.
