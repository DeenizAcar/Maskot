# Ağ Maskotu

Görev çubuğunda gezen küçük bir yaratık. Dosyayı yutar, arkadaşının ekranına taşır.

## Kontroller
- **Sürükle, bırak**: fırlatır. **Tıkla**: zıplar ve küçük **mesaj kutusu** açılır (Ekstra ayarlarından kapatılır).
  **Misafire tıkla**: ❤ 😂 👍 tepki ver, evine dönünce sahibine gösterir.
- **Yukarı fırlat**: düşerken paraşüt açılır, görev çubuğuna süzülür.
- **Dosyayı maskotun üstüne sürükle**: ağzını açar, yutar, yanakları şişer (birden çok dosya da olur).
- **Sağ ya da sol kenardan fırlat**: ayarlarda o tarafa kim seçiliyse ona gider.
  Kenardaki şerit: **yeşil** = ulaşılıyor, **gri** = ulaşılamıyor (geri seker), **koyu** = kimse seçilmemiş.
- **Sağ tık**: ayarlar penceresi. Ağzında dosya varken **"kime gitsin?"** menüsü açılır: sağa ya da sola atanmamış
  bir arkadaşına da ayar değiştirmeden gönderirsin (telefonda: maskota **basılı tut**). Fareyle uğraşmadan
  Ayarlar → Genel'deki **Dosya ver…** ve **Gönder…** düğmeleri de aynı işi yapar.

- **Görev çubuğundaki simge** (PC) ya da **bildirimdeki düğmeler** (telefon): gizle, sessize al, çık.

## Karşı tarafta ne oluyor
1. Senin maskotun ekranına girer (yüksekten gelirse paraşütle iner).
2. Onun maskotuyla görev çubuğunda buluşur, ağzını açıp dosyayı ona fırlatır.
3. Onun maskotu dosyayı başının üstünde taşır, yanında beliren klasöre bırakır.
4. Dosya **İndirilenler**'e kaydedilir (aynı adda dosya varsa `ad (1).jpg` olur, üzerine yazılmaz).
   Klasöre ya da çıkan yazıya tıklayınca Dosya Gezgini'nde açılır.
5. Senin maskotun koşarak geldiği kenardan çıkar ve sana geri döner.

Onun maskotu ekranda değilse (o da bir yere gitmişse) senin maskotun dosyayı klasöre kendisi koyar.

Dosyasız giden (ya da teslimatı biten) maskot karşı ekranda **10 saniye** kimse ona dokunmazsa
(sürükleme, tıklama, dosya bırakma) rokete binip evine uçar. Eve ulaşamazsa 20 saniye sonra tekrar dener.
Maskotun arkadaşındayken onun programı kapanırsa 2 dakika sonra kendiliğinden eve döner.

Gönderim 1 saniyeden uzun sürerse yüzdesi görünür (PC'de kenarda, telefonda bildirimde). Gönderilemezse nedeni yazılır.
İnternetten bir seferde en çok 900 MB gider (0.8.9 ve öncesinde dosya başına 95 MB); bağlantı koparsa kaldığı yerden sürer. Tam ekrandayken gelen dosyalar kaydedilir ama kendiliğinden açılmaz.

## Birden fazla monitör
Maskot tüm monitörlerde dolaşır: ekranlar arasında yürür, her ekranda o ekranın görev çubuğunun üstüne iner
(yükseklik farkı büyükse aradaki geçiş duvar gibidir). Gönderme şeritleri en soldaki ve en sağdaki
monitörün dış kenarındadır. Monitör takıp çıkarınca kendini ayarlar.

## Ne yutabilir
- **Dosyalar**
- **Klasörler**: otomatik zip'lenir, karşıda (PC ve telefon) yine klasör olarak İndirilenler'e açılır.
- **Sürüklenen yazı**: `.txt` dosyası olur (ilk kelimeler dosya adı).
- **Sürüklenen bağlantı** (adres çubuğundan, ya da telefonda Chrome'da Paylaş > "Maskota yedir"): karşıya varınca
  doğrudan tarayıcıda açılır (PC ve telefon; ayarlardan kapatılabilir, o zaman `.url` olarak İndirilenler'e kaydedilir).

- **Panodaki resim, dosya ya da yazı**: mesaj kutusunda **Panodakini yedir** (PC'de Ctrl+V de olur).
- **Ekrandan bir parça** (PC): **Ekrandan yedir…** de, alanı seç; maskot resme girmez.

Panodan ve ekrandan verilen resim ile sürüklenen yazı yalnızca maskotun ağzındadır: geri alırken ya da programdan çıkarken
silineceği adıyla sorulur.

Ağzında dosya taşıyan maskotun başında sarı bir **ünlem** durur (sende de, karşıya vardığında da), teslim edince kaybolur.

## "Claude" yazısına zıplama (PC)
Maskot birkaç saniyede bir ekranı Windows'un kendi yazı tanımasıyla okur. Ekranda **yeni** bir "Claude"
yazısı belirince üstüne zıplar ve yazı durdukça orada kalır (en çok 30 sn). Yazı kaybolunca ya da sen onu
tutup alınca iner. Ekran görüntüsü sadece bellekte işlenir; kaydedilmez, hiçbir yere gönderilmez.
Ayarlardan kapatılabilir.

## Tam ekranda gizlenme
Önde tam ekran bir şey varken (oyun, tam ekran video, F11, sunum) maskot, kenar şeritleri, klasör, baloncuk
ve yazılar görünmez; tam ekrandan çıkınca geri gelir. Büyütülmüş (maximize) pencere tam ekran sayılmaz.
Telefonda durum çubuğunu gizleyen uygulamalar (video, oyun) tam ekran sayılır.

## Yeni proje baloncuğu (sadece PC)
Ayarlarda **"Yeni proje" baloncuğu kendiliğinden çıksın** işaretliyse (varsayılan: kapalı) program açılır açılmaz maskotun başının sağ üstünde konuşma baloncuğu çıkar; dokunulmazsa 5 dakika sonra kapanır, 2 dakika sonra yine çıkar. Ayar kapalıyken de istediğin an açmak
için maskota **orta tık** yap ya da ayarlarda **Yeni proje…** düğmesine bas. Baloncuğa repo adını yazıp
**Enter**'a ya da **➤**'ye basınca, onayından sonra maskot ekranda zıplaya zıplaya şunları yapar:
1. Görev çubuğundaki Chrome'a zıplar, `github.com/new` sayfasını açar, adı harf harf yazar,
   **Create repository**'ye basar (repo herkese açık olur).
2. **Set up in Desktop**'a basar, GitHub Desktop'ın önerdiği klasöre (`C:\GitHub\<ad>`) **Clone** eder.
3. Görev çubuğundaki Claude'a zıplar, **Code** sekmesine geçer ve yeni reponun klasörünü açar.

Düğmeler Windows UI Automation ile bulunup basılır; fare imleci oynamaz ama ad yazılırken klavyeye
gerçekten tuş gönderilir, o sırada başka pencereye geçme. Durdurmak için maskota tıkla.
Türkçe harfler sadeleştirilir, boşluklar `-` olur. Gerekenler: Chrome'da GitHub oturumu, GitHub Desktop,
Claude masaüstü uygulaması ve `py -m pip install uiautomation`. Bunlardan biri yoksa baloncuk kendiliğinden çıkmaz.

## Otomatik güncelleme
Repo herkese açık olduğu sürece çalışır; gizli yapılırsa program yeni sürümü göremez.

Program açılışta ve 6 saatte bir GitHub'daki [son sürüme](https://github.com/DeenizAcar/Maskot/releases/latest)
bakar. Daha yeni bir sürüm varsa notlarını gösterip sorar; "Güncelle" denirse:
- **PC**: `Maskot.exe` indirilir, eskisi `Maskot.exe.old` yapılıp yenisi yerine konur, program yeniden başlar.
- **Android**: `.apk` indirilir, Android'in yükleyicisi açılır (aynı imza → ayarlar silinmez), sonra maskot kendiliğinden açılır.

Maskot arkadaşındayken ya da teslimat sürerken güncelleme beklenir. Yeni sürüm yayınlamak için:
GitHub'da `v0.6` gibi bir etiketle Release açıp `Maskot.exe` ve `AgMaskotu-x.y.apk` eklemek yeterli.

## Kodla eşleşme (aynı ağda ya da farklı ağlarda)
Ayarlarda **Kod oluştur**'a bas: `mavi-kedi-elma-42` gibi bir kod çıkar (10 dakika geçerli, tek kullanımlık).
Arkadaşın kendi ayarlarında **Kod gir**'e basıp yazınca ikiniz de birbirinizin kişilerine eklenirsiniz
(boş bir kenara kendiliğinden konur). Maskot ve dosyalar [Cloudflare](https://workers.cloudflare.com)'daki küçük
sunucumuz üzerinden gider (`server/` klasörü); dosyalar teslim alınınca sunucudan silinir, alınmazsa 1 saatte silinir.
Sunucu ikinizi aynı ağda görürse maskot yine eskisi gibi **doğrudan** gider (okulda yan yana: hızlı).
Kenar şeridi arkadaş çevrimiçiyse yeşildir. Silince eşleşme iki taraftan da kalkar.

IP adresiyle kişi ekleme 0.8.11'de kalktı. Öyle eklenmiş kişiler listeden çıkar (bir kez söylenir); kodla yeniden eşleşin.

## Mesaj gönderme
Ayarlarda **Mesaj** bölümünde kişiyi seç, mesajını yaz (en çok 500 harf), **Gönder ➤**'e bas (PC'de Ctrl+Enter da olur).
Maskotun başında bir zarfla zıplar, roketle o tarafa uçar, arkadaşının ekranında yere inip mesajı bir
konuşma baloncuğunda söyler, sonra evine döner. Baloncuktaki **↩ cevap yaz** cevap ekranını o kişiyle açar.
İnternetten eşleştiğin arkadaşın çevrimdışıysa maskotun mesajı **posta kutusuna bırakıp** döner: mesaj sunucuda 24 saat bekler, arkadaşın
açınca söylenir (kişi başına en çok 5 mesaj; dosya bekletilmez). Bekleyeni **Son mesajlar**'daki **geri al** ile silebilirsin.
Ulaşılamazsa maskot **geri seker**; mesajın kaybolmaz, yazdığın kutuya geri konur.
**Son mesajlar** listesinde gidenler (✓ iletildi / ✓✓ görüldü / ⏳ açılınca iletilecek / ✗ gitmedi) ve gelenler görünür; **Geçmişi temizle** onay ister.
Ağzında dosya varken mesaj gönderirsen önce sorar: dosyalar da mesajla birlikte gider.
**Görüldü**: arkadaşın baloncuğa dokunursa (kapatma, cevap yazma, bağlantı açma) maskotun dönünce "✓✓ görüldü" olur;
kendiliğinden kapanırsa "iletildi" kalır. İki tarafta da 0.8.7 gerekir. Tam ekrandayken gelen mesaj, tam ekrandan çıkınca söylenir.
Mesajdaki bağlantılar (baloncukta ve **Son mesajlar**'da) mavi ve tıklanabilir; tarayıcıda açılır, baloncuk kapanmaz.
`https://` yazmasan da olur: `youtube.com/watch?v=...` gibi adresler de bağlantı sayılır (maskota sürüklenen ya da paylaşılan yazıda da).

**Birkaç kişiye**: mesaj kutusundaki **Birkaç kişi…** ile seçersin; maskot sırayla hepsine uğrar, yarıda bitirmek için ona tıkla.

## Rahatsız etme, uyku, özel günler (Ayarlar → Ekstra)
- **Rahatsız etme** (30 dakika, 1 saat, 3 saat): gelen maskot görünmeden evine döner, getirdiği mesaj ve dosya saklanır;
  süre bitince maskotun gösterir. Maskot gizliyken de böyledir.
- **Uyku**: 10 dakika (gece 2 dakika) dokunulmayınca uyur, gece tulum giyer; dokununca ya da biri gelince uyanır.
- **Özel günler**: 24 Aralık - 1 Ocak yılbaşı şapkası, 21 Mart çiçek tacı, doğum gününde pasta. **Bugünkünü çıkar** dersen
  o dönem bitene kadar kendi aksesuarı kalır.
- **Claude habercisi** (PC): Claude Code işini bitirince ya da izin bekleyince maskot zıplayıp haber verir.
- **Gelenler** (telefonda **Son gelenler**): son 30 dosya kimden geldi; adına tıkla, açılır.

## Görünüm: renk, aksesuar, ad, ses
- **Renk**: hazır renkler ya da **+** ile istediğin renk (gözler koyu renklerde açık olur). Eklediğin özel renkler
  saklanır (en çok 12), birine tıklayınca ona geçer. Silmek için PC'de sağ tıkla, telefonda basılı tut; onay sorar.
- **Boyut**: Küçük / Normal / Büyük. Sadece kendi ekranındaki maskotları (misafirler dahil) etkiler.
- **Aksesuar**: silindir şapka, kep, taç, parti şapkası, fiyonk, güneş gözlüğü.
- **Kendi aksesuarın** (PC): Ayarlar → Görünüm → "Kendi aksesuarlarım…" klasörüne şeffaf PNG koy, maskotu kapatıp aç.
  Ölçü 12x16 ya da 16x16 (veya tam 2-4 katı): üst 7 satır başın üstü, alt 9 satır gövde ve bacaklar. `#d97757` maskotun kendi
  rengi, `#1a1a1a` göz olur. Arkadaşın görmez; görmesini istersen aynı yerdeki **Kendi çizdiğim aksesuar arkadaşımda da
  görünsün** kutusunu işaretle (varsayılan kapalı; çizim yalnızca maskotunla birlikte gider, telefonda da görünür).
  62'den çok rengi olan çizimde birbirine yakın renkler arkadaşında birleşir.
- **Ad**: maskotunun adı (en çok 20 harf), mesaj baloncuğunda görünür.
- Renk, aksesuar ve ad arkadaşının ekranında da görünür (eski sürümler görmezden gelir).
- **Sesler**: yutma, fırlatma, gelme, mesaj ve zıplamada kısa, kısık 8-bit sesler (ayardan kapatılır).
- Havada uçarken ya da paraşütle inerken çevresinde görünmez bir yakalama payı olur: tam üstüne basmasan da tutarsın.
- Teslimatta iki maskot birbirine koşarak buluşur.
- Hareketler: yere inince basıklaşır, zıplarken uzar, sert inişte toz kalkar, dururken nefes alır, etrafına bakınır.

## Klavye ve ekran okuyucu
- **Ayarları klavyeyle açmak** (PC): programı bir kez daha çalıştır; açık olan maskot ayarlarını öne getirir.
- **Ctrl+Tab** sekme değiştirir, **Tab** denetimler arasında gezer, **oklar** renk, boyut, aksesuar ve sekmelerde seçim yapar,
  **Enter** / **Boşluk** basar, **Delete** seçili kişiyi (onayla) siler, **Esc** vazgeçer.
- Düğmeler, kutular, renkler ve uyarılar Windows ekran okuyucularına (Ekran Okuyucusu, NVDA) ve TalkBack'e adıyla bildirilir.
  Telefonda maskota çift dokunmak ayarları, çift dokunup basılı tutmak dosya göndermeyi açar.

## Ayarlar (sağ tık / çift dokun)
PC'de sekmeli pencere (**Kişiler, Mesaj, Gelenler, Görünüm, Genel, Ekstra**), telefonda kartlar halinde tek ekran:
- **Kod oluştur / Kod gir**: arkadaşınla eşleşme
- Kişiler: adını düzenle / sil; **Sola atınca** ve **Sağa atınca**: kime gideceği
- Mesaj gönderme ve son mesajlar
- Renk, boyut, aksesuar, ad (önizlemeyle; İptal edersen eski haline döner)
- **Windows açılınca başlat** / **Telefon açılınca başlat**, **Sesler**, **Gelen bağlantıları tarayıcıda hemen aç** (hepsi varsayılan açık)
- PC: **"Claude" yazısına zıplasın** (açık), **"Yeni proje" baloncuğu kendiliğinden çıksın** (kapalı)
- Maskotun ağzındaki dosyaları geri verme (asılları yerinde kalır; yalnızca maskotta duran varsa silineceğini adıyla söyler)
- **Maskotu kapat**

Kaydedilmemiş değişiklik ya da gönderilmemiş mesaj varken kapatırsan (ya da programdan çıkarsan) önce sorar.
Program zaten açıkken bir daha açılırsa ikinci kopya başlamaz, açık olan öne gelip ayarları gösterir.

**Güvenlik:** sadece kişilerinde ekli adreslerden maskot ve dosya kabul edilir. Arkadaşın da seni
eklemeli; eklemezse maskotun "beni almadı" deyip geri seker.

## Kurulum
```powershell
py -m pip install tkinterdnd2 uiautomation websocket-client pillow winrt-runtime winrt-Windows.Media.Ocr winrt-Windows.Graphics.Imaging winrt-Windows.Storage.Streams winrt-Windows.Globalization winrt-Windows.Foundation winrt-Windows.Foundation.Collections
```
```powershell
py maskot.py
```
İlk açılışta ayarlar açılır: **Kod oluştur / Kod gir** ile arkadaşınla eşleş, sağ ya da sol tarafa ata. Windows Güvenlik Duvarı
sorarsa izin ver (port 5050): aynı ağdayken dosyalar doğrudan gider. İzin vermezsen sunucu üzerinden gider.

### Aynı PC'de iki kopyayla deneme
`config_a.json` ve `config_b.json` hazır (5050 ve 5051). İkisini aç, birinde kod oluşturup öbüründe gir:
```powershell
start pyw "maskot.py --config config_a.json"
```
```powershell
start pyw "maskot.py --config config_b.json"
```

### Testler ve derleme
`testler/` klasöründe; hiçbiri gerçek ayarlarına, İndirilenler'e ya da canlı sunucuya dokunmaz. Raporlar: `docs/raporlar/genel-ozet.md`.
```powershell
py testler\test_ag.py
```
```powershell
py -m unittest testler.test_arayuz
```
```powershell
py -m unittest testler.test_eksikler testler.test_yeni_proje
```
exe (sürüm numarasını değiştir):
```powershell
py -m PyInstaller --noconfirm --clean --distpath dist/0.8.11 araclar/Maskot.spec
```

## Nasıl çalışıyor
- **Pencereler**: her maskot, klasör, uçan dosya ayrı bir kenarlıksız, şeffaf, hep üstte pencere.
- **Sürükle-bırak**: `tkinterdnd2` (Windows'un OLE sürükle-bırakını Tk'ya bağlar).
- **Ağ**: her kopya hem dinler (sunucu) hem gönderir. Maskot geçerken tek bağlantıda önce bir JSON
  satırı (`owner`, `y`, `vx`, `vy`, `files: [{name, size}]`), sonra dosyaların baytları gider.
  Alıcı hepsini aldıysa `ok` döner; dönmezse maskot geri seker, dosya kaybolmaz.
- **Kimlik**: her kurulumun `config.json` içinde rastgele bir `id`'si var. Gelen maskotun `owner`'ı
  benim id'mse "benim maskotum eve döndü", değilse misafirdir.
- **İnternet**: `server/` (Cloudflare Worker + Durable Objects). Her kurulumun sunucuda bir posta kutusu
  var; istemci ona WebSocket ile bağlı kalır, olaylar (gelen maskot, eşleşme, çevrimiçi) oradan gelir,
  dosyalar HTTP ile 1 MB'lık parçalar hâlinde gider. Kimlik: `config.json`'daki `id` + gizli `token`.
  Sunucuyu kurmak: `cd server` → `npx wrangler deploy`.
- **Sahne**: teslimat, sırayla tetiklenen küçük adımlar (`walk_to(x, then=...)`, `fly_doc(..., then=...)`).

## Telif ve lisans
Telif Hakkı © 2026 DeenizAcar. **Tüm hakları saklıdır.**
Kodun burada görünmesi kullanım izni değildir: izinsiz kopyalanamaz, değiştirilemez,
başka adla yayınlanamaz ya da dağıtılamaz. Uygulamayı yalnızca
[resmî sürüm sayfasından](https://github.com/DeenizAcar/Maskot/releases) indirip kişisel olarak
kullanabilirsin. Ayrıntılar: [LICENSE](LICENSE).

Resmî APK her zaman aynı imzayla imzalanır; başka yerden gelen "Ağ Maskotu" APK'ları resmî değildir
ve kurulu uygulamanın üstüne güncelleme olarak kurulamaz.
