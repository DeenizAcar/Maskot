# Bulunan hatalar ve durumları (0.8.8 → 0.8.9)

23.12.2026. Kaynak: dört alt ajanın zorlama denemeleri ve onlardan çıkan testler. Her satırın kanıtı bir test: 0.8.8'de kalıyor, 0.8.9'da geçiyor.
Sunucunun 28 maddesi (SU-01…28) ayrı: [ham-sunucu.md](ham-sunucu.md). Hepsi düzeltildi ve 23.12.2026'da canlıya alındı.

**Doğrulama (ikinci tur, 23.12.2026).** Her maddenin düzeltmesi koddan tek tek geri alındı ve testinin kalıp kalmadığına bakıldı.
Son sütun bunu gösterir: "✓" test hatayı yakalıyor. Yakalamayan testler güçlendirildi. Aynı türden kalan hatalar yeni numarayla
[aşağıda](#ikinci-turda-bulunanlar). "Koddan" yazan testler telefonda çalıştırmaz, düzeltmenin kodda durduğunu denetler.

Önem: **yüksek** = dosya kaybı, donma ya da maskotun ölmesi · **orta** = yanlış davranış · **düşük** = pürüz.

## Ağ ve güvenlik (`testler/test_ag.py`)

| No | Önem | Ne oluyordu | 0.8.9'da | Doğrulama |
|---|---|---|---|---|
| AG-01 | yüksek | Bozuk hız değeri (NaN, sonsuz) gelen maskot ekranı donduruyordu | Sınırlanıyor, bozuksa varsayılan | ✓ zayıftı, güçlendirildi |
| AG-02 | yüksek | Tek bir hata bütün maskotları sonsuza dek durduruyordu | Hata atlanıyor, döngü sürüyor | ✓ |
| AG-03 | yüksek | Arkadaş programı kapatınca maskotun geri gelmiyordu | 2 dakika sonra (en geç 45 dakikada) kendiliğinden eve dönüyor | ✓ |
| AG-04 | yüksek | Dosya gelip teslim edilmeden program kapanırsa dosya kayboluyordu | Sonraki açılışta İndirilenler'e konuyor | ✓ |
| AG-05 | yüksek | Gönderirken beklenmeyen hata olursa sonuç hiç gelmiyor, maskot kayboluyordu | Her durumda sonuç dönüyor | ✓ aynı ağdaki yol açıktı: AG-31 |
| AG-06 | yüksek | İnternetten yarım inen dosya sağlam sanılıyordu | Boyut denetleniyor, yarımsa yeniden deneniyor | ✓ |
| AG-07 | yüksek | Yarım emoji içeren tek bir mesaj ayarların kaydını kilitliyordu | Yazı temizleniyor | ✓ |
| AG-08 | yüksek | Kaydedilemeyen dosya ya da bozuk zip iki maskotu da kilitliyordu | Sahne bitiyor, ne olduğu söyleniyor | ✓ |
| AG-09 | yüksek | İkizi dönen maskotun ağzındaki **senin asıl dosyan** taşınabiliyordu | Yalnızca arkadaştan gelen dosya teslim ediliyor | ✓ |
| AG-10 | yüksek | Sunucudan bozuk arkadaş listesi gelirse kişiler siliniyordu | Bozuk liste yok sayılıyor | ✓ |
| AG-11 | orta | Hiç bitmeyen satır yollayan biri belleği doldurabiliyordu | Uzunluk ve süre sınırı var | ✓ |
| AG-12 | orta | Onay yolda kaybolunca maskot iki yerde birden oluyor, iletilen mesaj "gitmedi" görünüyordu | Onay yeniden deneniyor, ikinci geliş tanınıyor | ✓ dokunulmamış mesaj açıktı: AG-35 |
| AG-13 | orta | Ayar dosyası kilitliyken gelen maskot kayboluyordu | Kayıt sonra yineleniyor | ✓ yeniden deneme yoktu: AG-34 |
| AG-14 | orta | Windows'un kabul etmediği adlar (`CON`, `12:30.png`) sorun çıkarıyordu | Ad düzeltiliyor | ✓ aygıt adları (`CON`, `com1`) denenmiyordu, eklendi |
| AG-15 | orta | Bozuk port, şapka ya da boyut hayalet pencere bırakıyordu | Denetleniyor | ✓ |
| AG-16 | orta | "Kod oluştur / Kod gir" sunucu yavaşken pencereyi donduruyordu (20 sn'ye kadar) | Arka planda çalışıyor | ✓ |
| AG-17 | düşük | 1980'den eski tarihli dosya olan klasör paketlenemiyordu | Paketleniyor | ✓ |
| AG-18 | düşük | Geçici klasörler birikiyordu | Siliniyor | ✓ |
| AG-19 | orta | Aynı olay iki kez gelirse iki maskot oluyordu | Tek maskot | ✓ |
| AG-20 | orta | Damla damla yanıt veren biri gönderimi sonsuza dek bekletiyordu | Toplam süre sınırı var | ✓ gönderimin onayı açıktı: AG-33 |
| AG-22 | orta | Programın iç alanları dışarıdan gönderilebiliyordu | Ayıklanıyor | ✓ internet yolu denenmiyordu, eklendi |
| AG-23 | düşük | Kendi dosyan silinmişken "kişilerinde ekli mi?" deniyordu | Doğru neden yazılıyor | ✓ |
| AG-24 | orta | Elle bozulmuş ayar dosyasıyla program açılmıyordu | Bozuk değer varsayılana dönüyor | ✓ açılışta kilitli dosya açıktı: AG-38 |
| AG-25 | orta | Bir kişinin bozuk adresi öbür tarafı da engelliyordu; makine adıyla eklenen kişi tanınmıyordu | İkisi de çalışıyor | ✓ kenarda olmayan kişi açıktı: AG-36 |
| AG-26 | orta | Sürüm karşılaştırması yanılabiliyor, exe olmayan dosya güncelleme diye kurulabiliyordu | Denetleniyor | ✓ |
| AG-27 | orta | Arkadaştan gelen program dosyasında Windows uyarısı çıkmıyordu | "İnternetten geldi" işareti konuyor | ✓ klasör içi denenmiyordu, eklendi; arşivler açıktı: AG-39 |
| AG-28 | orta | Sunucu başka adrese yönlendirirse gizli anahtar oraya da gidiyordu | Yönlendirme izlenmiyor | ✓ istekler; WebSocket yolu açıktı, sunucu oturumuna bildirildi |
| AG-29 | orta | Tek bozuk olay internet bağlantısını düşürüyordu | Yalnızca o olay atlanıyor | ✓ |

## Arayüz ve sahne (`testler/test_arayuz.py`)

| No | Önem | Ne oluyordu | 0.8.9'da | Doğrulama |
|---|---|---|---|---|
| UI-01 | yüksek | Maskota tıklayıp Alt+F4: maskot yok oluyor, program ölüyordu | Çıkış sorusu geliyor | ✓ şerit ve baloncuklar denenmiyordu, eklendi; yüzde yazısı açıktı: UI-29 |
| UI-02 | yüksek | Bozuk mesaj hayalet misafir bırakıyordu | Temizleniyor | ✓ |
| UI-03 | yüksek | Ekran yükseklikleri farklıysa ya da monitör çekilirse iki maskot sonsuza dek takılıyordu | Süre dolunca teslimat bitiriliyor | ✓ |
| UI-04 | yüksek | İnen misafire bıraktığın **asıl dosyan** İndirilenler'e taşınıyordu | Dosyan yerinde kalıyor | ✓ |
| UI-05 | yüksek | Windows ölçeği %125/%150 iken Ayarlar'ın altı ve sağı kesiliyordu | Pencere içeriğe göre büyüyor | ✓ genişlik; %200'de Kaydet ekran dışındaydı: UI-33 |
| UI-06 | yüksek | Maskot inmek üzereyken mesaj yollarsan getirdiği dosya kayboluyordu | Önce teslim ediliyor | ✓ |
| UI-07 | orta | Kenar şeridi sağ üst köşedeki X düğmesine tıklamayı yutuyordu | Şerit 48 piksel aşağıdan başlıyor | ✓ |
| UI-08 | orta | Çift tık ayarları açmıyordu | Açıyor | ✓ |
| UI-09 | orta | Gitmeyen mesaj için "kutuda duruyor" deyip koymuyordu; başka kişi seçiliyken yanlış kişiye gidebilirdi | Metin ve kişi birlikte geri geliyor | ✓ |
| UI-10 | düşük | Başka bir olay yüzünden yanlışlıkla "iletildi" yazıyordu | Yalnızca o mesajın sonucu yazılıyor | ✓ |
| UI-11 | orta | Çıkarken kaydedilmemiş ayar için uyarı yoktu | "Kaydetmeden çıkılsın mı?" soruluyor | ✓ yazılmış proje adı açıktı: UI-37 |
| UI-12 | orta | "Geri ver" sormadan siliyor, misafirin dosyasını da kaybediyordu | Onay soruyor, misafirinkine dokunmuyor | ✓ yoldayken açıktı: UI-39 |
| UI-13, UI-22 | orta | Uyarı penceresi açıkken bütün maskotlar donuyordu | Donmuyor | ✓ |
| UI-14 | orta | Tam ekranda uçan dosya ve yazılar görünüyordu | Gizleniyor | ✓ tam ekranda başlayan uçuş ve klasör denenmiyordu, eklendi; sorular açıktı: UI-30 |
| UI-15 | yüksek | Silme sorusu açıkken liste değişirse **yanlış kişi** siliniyordu | Sorulan kişi siliniyor | ✓ |
| UI-16 | orta | `99999` portu, `999.1.1.1` gibi adresler kabul ediliyordu | Reddediliyor (telefonda da) | ✓ |
| UI-17 | orta | Kenardan çıkarken yutulan dosya gönderilmeden siliniyordu | Ağzında kalıyor | ✓ dönüş yolu açıktı: UI-41 |
| UI-18, UI-24 | orta | Baloncuklar üst üste biniyor, uzun mesaj ekrandan taşıyordu | Sırayla konuşuyorlar, uzun mesaj kaydırılıyor | ✓ |
| UI-19 | düşük | Meşgulken bırakılan dosyadan sonra ağız açık kalıyordu | Kapanıyor | ✓ |
| UI-20 | orta | "Claude" yazısı 1-2 piksel kayınca yeniden zıplıyor, tepedeki yazıda ekrandan taşıyordu | İkisi de yok | ✓ |
| UI-21, UI-27 | düşük | Mesaj listesi her yenilemede ağırlaşıyordu | Birikme yok | ✓ |
| UI-23 | düşük | Düğmelere klavyeyle ulaşılamıyordu | Tab, Enter ve boşluk çalışıyor | ✓ Enter ve boşluk denenmiyordu, eklendi; sekme, renk, boyut açıktı: UI-42 |
| UI-25 | orta | Sürüklerken tam ekrana geçilirse maskot havada asılı kalıyordu | Bırakılıyor | ✓ |
| UI-26 | düşük | Maskot, üstüne getirilen dosyadan kaçıyordu | Duruyor | ✓ |
| UI-28 | orta | Silip kaydetmeden yeniden eşleşilen kişi kayboluyordu | Listeye geri geliyor | ✓ |

## Android

| Önem | Ne oluyordu | 0.8.9'da | Doğrulama |
|---|---|---|---|
| yüksek | Teslim edilmeden kapanan uygulamadaki dosya siliniyordu | Açılışta İndirilenler'e konuyor | ✓ test (koddan) |
| yüksek | Arkadaş kapanınca maskot geri gelmiyordu | 2 dakika sonra dönüyor (emülatörde denendi) | ✓ test (koddan) |
| yüksek | Bozuk iç içe veri uygulamayı kapatabiliyordu | Yakalanıyor | ✓ test (koddan; ayar dosyası çalıştırılarak) |
| yüksek | Küçücük bir zip telefonun diskini doldurabilirdi | Boyut sınırı var | ✓ test (koddan) |
| yüksek | Başka bir uygulama, maskotun kendi gizli ayar dosyasını yedirebilirdi | Yalnızca paylaşılan içerik kabul ediliyor | ✓ test (koddan) |
| orta | Aynı maskot iki kez gelebiliyordu | Tek maskot, tek dosya (emülatörde denendi) | ✓ test (koddan) |
| orta | Yarım yazılan dosya İndirilenler'de kalıyordu | Siliniyor | ✓ test (koddan) |
| orta | Ekran dönünce kaydedilmemiş ayarlar siliniyordu | Korunuyor | ✓ test (koddan) |
| orta | Ekran kapalıyken de tam hızda çalışıyordu (pil) | Duruyor | ✓ test (koddan) |
| orta | Wi-Fi ↔ mobil geçişte bağlantı geç geri geliyordu | Hemen bağlanıyor | ✓ test (koddan) |
| orta | Yavaş telefonda "Maskota yedir" boşa gidiyordu | 7 saniyeye kadar bekliyor | ✓ test (koddan) |
| orta | İnternetten yarım inen dosya kabul ediliyor, onay yalnızca bir kez deneniyordu | Boyut denetleniyor, onay yineleniyor | ✓ test (koddan); `Cloud.kt` sunucu oturumunda |
| düşük | Uzun Türkçe adlı dosya kaydedilemiyordu | Ad kısaltılıyor, uzantı kalıyor | ✓ test (çalıştırılarak) |
| düşük | Android 15'te içerik durum çubuğunun altına giriyordu | Boşluk bırakılıyor | ✓ test (koddan) |

## PC ile Android uyumu (`testler/test_uyum.py`)
- UY-06 (düşük): "www." ile başlayan çok satırlı yazı PC'de bağlantı sayılıyordu. Düzeldi. Doğrulama: ✓
- Renkler, aksesuarlar, boyutlar, çizimler ve protokol alanları iki tarafta aynı; test bunu sürekli denetliyor.

## İkinci turda bulunanlar

Hepsi 0.8.9'da vardı ve düzeltildi: testi 0.8.9'un kodunda kalıyor, düzeltilmiş kodda geçiyor. Sürüm numarası değişmedi, daha yayınlanmadı.

### PC: ağ ve kayıt (`testler/test_ag.py`)

| No | Önem | Ne oluyordu | Şimdi |
|---|---|---|---|
| AG-30 | orta | Uzun ve emojili adlı dosya kaydedilemiyor, maskot geri çevriliyordu | Ad Windows'un sayımına göre kısalıyor |
| AG-31 | yüksek | Aynı ağda gönderirken beklenmeyen hata olursa maskot kayboluyordu | Her durumda sonuç dönüyor |
| AG-32 | yüksek | Disk dolunca, "aldım" denmiş dosya siliniyordu | Dosya duruyor, teslim ediliyor |
| AG-33 | orta | Onayı damla damla yollayan biri gönderimi 8 dakika bekletebiliyordu | En çok 30 saniye |
| AG-34 | orta | Yazılamayan ayar, bir sonraki değişikliğe kadar yazılmıyordu | 3 saniyede bir yeniden deneniyor |
| AG-35 | orta | Söylenip dönen mesaj, dokunulmadıysa "gitmedi" kalıyordu | "İletildi" oluyor |
| AG-36 | orta | Makine adıyla eklenip hiçbir kenara konmamış kişi tanınmıyordu | Tanınıyor; ad araması en çok 6 saniye sürüyor |
| AG-37 | düşük | Listedeki tek bozuk ad, sonraki kişilerin eklenmesini engelliyordu | Yalnızca o ad düzeltiliyor |
| AG-38 | orta | Ayar dosyası açılışta bir an kilitliyse program açılmıyordu | Bekleyip yeniden deniyor; boş ayarla üstüne yazmıyor |
| AG-39 | orta | Arşivler, betikler ve web dışı kısayollar "internetten geldi" diye işaretlenmiyordu | İşaretleniyor |

### PC: arayüz ve sahne (`testler/test_arayuz.py`)

| No | Önem | Ne oluyordu | Şimdi |
|---|---|---|---|
| UI-29 | yüksek | Gönderim yüzdesi yazısı Alt+F4 ile kapanınca döngü sürekli hata veriyordu | Yazı yeniden açılıyor |
| UI-30 | orta | Güncelleme sorusu ve hata pencereleri tam ekran oyunun üstüne açılıyordu | Tam ekran bitince, bir kez soruluyor |
| UI-31 | orta | Ekran bilgisi bir kez okunamazsa tam ekran bir daha fark edilmiyordu | Denetim sürüyor |
| UI-32 | yüksek | Adı `maskot_` ile başlayan kendi klasöründeki **asıl dosyan** İndirilenler'e taşınıyordu | Yalnızca programın geçici klasörü sayılıyor |
| UI-33 | orta | %200 ölçekte Kaydet düğmesi ekran dışında, "Yeni proje" kutusundaki yazı kesikti | İkisi de sığıyor; sığmayan sekme kaydırılıyor |
| UI-34 | yüksek | Bozuk bağlantı (`https://[abc`) iki maskotu da kilitliyordu | Dosya olarak kaydediliyor |
| UI-35 | orta | Klasör beklenmeyen hatayla paketlenemezse maskot hep meşgul kalıyordu | Bırakılıyor, neden yazılıyor |
| UI-36 | orta | Misafir, "Claude" yazısına zıplayan maskotu beklerken takılıyordu | Kendisi teslim ediyor |
| UI-37 | orta | Kendiliğinden güncelleme ve çıkış, yazılmakta olanı sormadan siliyordu | Güncelleme bekliyor, çıkış soruyor |
| UI-38 | orta | Geçmiş silinirken gelen mesaj da siliniyordu | Yalnızca sorulanlar siliniyor |
| UI-39 | orta | "Geri ver", gönderilmekte olan dosyayı siliyordu | Yoldayken yapmıyor, söylüyor |
| UI-40 | düşük | Sunucunun eksik yanıtı eşleşme penceresinde hata veriyordu | Uyarı çıkıyor |
| UI-41 | yüksek | Yoldayken yutulan dosya, maskot arkadaştan dönünce kayboluyordu | Ağzında kalıyor |
| UI-42 | düşük | Sekme, renk, boyut, aksesuar ve onay düğmeleri klavyeyle kullanılamıyordu | Tab, Enter, boşluk; özel renk Delete ile (onaylı) siliniyor |
| UI-43 | düşük | Ayarlar ve onay pencereleri bazen ekranın köşesinde açılıyordu | Hep ortada |

### Android (`testler/test_uyum.py`)

PC'de düzelen hataların telefonda kalan aynıları.

| No | Önem | Ne oluyordu | Şimdi |
|---|---|---|---|
| AN-01 | orta | Gitmeyen mesaj için, kutuda başka yazı varken de "kutuda duruyor" deniyordu (UI-09) | Doğrusu yazılıyor, kişi de seçiliyor |
| AN-02 | yüksek | "Geri ver" sormadan siliyor, arkadaştan gelen dosyayı da götürüyordu (UI-12) | Onay soruyor, gelene dokunmuyor |
| AN-03 | yüksek | Yoldayken yedirilen dosya siliniyordu (UI-17) | Yalnızca gidenler siliniyor |
| AN-04 | orta | Ağzındaki kendi dosyan da teslimatla İndirilenler'e gidiyordu (UI-04) | Yalnızca gelenler teslim ediliyor |
| AN-05 | yüksek | Teslim edilmemiş dosya, maskot yeniden gönderilince siliniyordu (UI-06) | Önce İndirilenler'e konuyor |
| AN-06 | orta | Söylenen mesaj "gitmedi" kalıyordu (AG-35) | "İletildi" oluyor |
| AN-07 | orta | Makine adıyla eklenen kişi tanınmıyordu (AG-25) | Tanınıyor |
| AN-08 | yüksek | Bozuk arkadaş listesi bütün internet kişilerini siliyordu (AG-10) | Yok sayılıyor |
| AN-09 | orta | Damla damla yollayan bağlantılar yeni gelenleri engelliyordu (AG-11, AG-20) | Satır için 30 saniye sınırı var |
| AN-10 | orta | Adı ters gösteren görünmez harfler temizlenmiyordu (AG-14) | PC ile aynı |
| AN-11 | düşük | "0.8.8-1" yeni sürüm sanılıyordu (AG-26) | PC ile aynı |
| AN-12 | yüksek | Telefonda yer kalmayınca ayar kaydı uygulamayı kapatıyordu (AG-13, AG-24) | Açık kalıyor, sonra yazıyor |
| AN-13 | orta | Tam ekranda uçan dosya görünüyordu (UI-14) | Gizleniyor |
| AN-14 | orta | Geçmiş silinirken gelen mesaj da siliniyordu (UI-38) | Yalnızca sorulanlar siliniyor |
| AN-15 | orta | Baloncuklar üst üste biniyor, uzun mesaj kesiliyordu (UI-18, UI-24) | Sırayla konuşuyorlar, mesaj kaydırılıyor |
| AN-16 | orta | Silip kaydetmeden yeniden eşleşilen kişi geri gelmiyordu (UI-28) | Geliyor |
| AN-17 | düşük | Önbellekten silinmiş dosyada "kişilerinde ekli mi?" deniyordu (AG-23) | Doğru neden yazılıyor |
| AN-18 | orta | Hedefe varamayan maskot sahneyi kilitleyebiliyordu (UI-03) | Süre dolunca sahne bitiyor |
| AN-19 | orta | Güncelleme, kaydedilmemiş ayarı sormadan siliyordu (UI-11) | Soruyor |

### Açık kalanlar (denetimde bulundu, daha düzeltilmedi)

| Önem | Ne oluyor |
|---|---|
| yüksek | Maskotun kendi getirdiği dosyayı teslim ederken gelen misafir takılı kalabiliyor; dosyası İndirilenler'e hiç inmiyor (geçici klasörde duruyor) |
| orta | Misafir tam kenardan çıkarken ona verilen dosya ya da yazı gönderilmiyor, misafirle birlikte ekrandan gidiyor (dosya diskte duruyor) |

### Başka oturuma bırakılanlar
`Cloud` sınıfı ve `Cloud.kt` sunucu oturumunun olduğu için şu bulgular ona iletildi: PC'de WebSocket yönlendirmesi, Android'de yönlendirme,
bozuk arkadaş listesi, tek bozuk olayın bağlantıyı düşürmesi ve inerken ikinci kez gelen maskot.

### Emülatörde denenenler (Android 16)

Geçti: gelen dosya ağızdaki kendi dosyandan ayrı teslim ediliyor (AN-04), "Geri ver" onayı (AN-02), söylenen mesaj "iletildi" oluyor (AN-06),
geçmiş silinirken gelen mesaj kalıyor (AN-14), tek baloncuk ve kayan uzun mesaj (AN-15), gitmeyen mesaj kutuya dönüyor (AN-01),
damla damla yollayan bağlantılar bırakılıyor (AN-09), iç içe bozuk veri, iki kez gelen maskot, teslim edilmeden kapanma, uzun Türkçe ad,
yazı boyutu değişince taslağın durması. Hiçbirinde uygulama çökmedi.

### Doğrulanamayanlar

- Gerçek telefon ve gerçek yüksek çözünürlüklü ekran: PC'de ölçek taklit edildi, Android yalnızca emülatörde çalıştı.
- Telefonda yalnızca koddan bakılanlar: tam ekran (AN-13), yeniden eşleşme (AN-16), güncelleme (AN-19), telefonda yer kalmaması (AN-12),
  ekran kapalıyken beklenen dosya, başka uygulamanın gizli dosyası, Wi-Fi'nin çok yavaşlaması.
- Android'de makine adıyla ekli kişi (AN-07): emülatörün ağında ad çözülmüyor.
