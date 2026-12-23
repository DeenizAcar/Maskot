# Bulunan hatalar ve durumları (0.8.8 → 0.8.9)

23.12.2026. Kaynak: dört alt ajanın zorlama denemeleri ve onlardan çıkan testler. Her satırın kanıtı bir test: 0.8.8'de kalıyor, 0.8.9'da geçiyor.
Sunucunun 28 maddesi (SU-01…28) ayrı: [ham-sunucu.md](ham-sunucu.md). Onlar kodda düzeltildi ama **sunucu henüz yayınlanmadı**.

Önem: **yüksek** = dosya kaybı, donma ya da maskotun ölmesi · **orta** = yanlış davranış · **düşük** = pürüz.

## Ağ ve güvenlik (`testler/test_ag.py`)

| No | Önem | Ne oluyordu | 0.8.9'da |
|---|---|---|---|
| AG-01 | yüksek | Bozuk hız değeri (NaN, sonsuz) gelen maskot ekranı donduruyordu | Sınırlanıyor, bozuksa varsayılan |
| AG-02 | yüksek | Tek bir hata bütün maskotları sonsuza dek durduruyordu | Hata atlanıyor, döngü sürüyor |
| AG-03 | yüksek | Arkadaş programı kapatınca maskotun geri gelmiyordu | 2 dakika sonra (en geç 45 dakikada) kendiliğinden eve dönüyor |
| AG-04 | yüksek | Dosya gelip teslim edilmeden program kapanırsa dosya kayboluyordu | Sonraki açılışta İndirilenler'e konuyor |
| AG-05 | yüksek | Gönderirken beklenmeyen hata olursa sonuç hiç gelmiyor, maskot kayboluyordu | Her durumda sonuç dönüyor |
| AG-06 | yüksek | İnternetten yarım inen dosya sağlam sanılıyordu | Boyut denetleniyor, yarımsa yeniden deneniyor |
| AG-07 | yüksek | Yarım emoji içeren tek bir mesaj ayarların kaydını kilitliyordu | Yazı temizleniyor |
| AG-08 | yüksek | Kaydedilemeyen dosya ya da bozuk zip iki maskotu da kilitliyordu | Sahne bitiyor, ne olduğu söyleniyor |
| AG-09 | yüksek | İkizi dönen maskotun ağzındaki **senin asıl dosyan** taşınabiliyordu | Yalnızca arkadaştan gelen dosya teslim ediliyor |
| AG-10 | yüksek | Sunucudan bozuk arkadaş listesi gelirse kişiler siliniyordu | Bozuk liste yok sayılıyor |
| AG-11 | orta | Hiç bitmeyen satır yollayan biri belleği doldurabiliyordu | Uzunluk ve süre sınırı var |
| AG-12 | orta | Onay yolda kaybolunca maskot iki yerde birden oluyor, iletilen mesaj "gitmedi" görünüyordu | Onay yeniden deneniyor, ikinci geliş tanınıyor |
| AG-13 | orta | Ayar dosyası kilitliyken gelen maskot kayboluyordu | Kayıt sonra yineleniyor |
| AG-14 | orta | Windows'un kabul etmediği adlar (`CON`, `12:30.png`) sorun çıkarıyordu | Ad düzeltiliyor |
| AG-15 | orta | Bozuk port, şapka ya da boyut hayalet pencere bırakıyordu | Denetleniyor |
| AG-16 | orta | "Kod oluştur / Kod gir" sunucu yavaşken pencereyi donduruyordu (20 sn'ye kadar) | Arka planda çalışıyor |
| AG-17 | düşük | 1980'den eski tarihli dosya olan klasör paketlenemiyordu | Paketleniyor |
| AG-18 | düşük | Geçici klasörler birikiyordu | Siliniyor |
| AG-19 | orta | Aynı olay iki kez gelirse iki maskot oluyordu | Tek maskot |
| AG-20 | orta | Damla damla yanıt veren biri gönderimi sonsuza dek bekletiyordu | Toplam süre sınırı var |
| AG-22 | orta | Programın iç alanları dışarıdan gönderilebiliyordu | Ayıklanıyor |
| AG-23 | düşük | Kendi dosyan silinmişken "kişilerinde ekli mi?" deniyordu | Doğru neden yazılıyor |
| AG-24 | orta | Elle bozulmuş ayar dosyasıyla program açılmıyordu | Bozuk değer varsayılana dönüyor |
| AG-25 | orta | Bir kişinin bozuk adresi öbür tarafı da engelliyordu; makine adıyla eklenen kişi tanınmıyordu | İkisi de çalışıyor |
| AG-26 | orta | Sürüm karşılaştırması yanılabiliyor, exe olmayan dosya güncelleme diye kurulabiliyordu | Denetleniyor |
| AG-27 | orta | Arkadaştan gelen program dosyasında Windows uyarısı çıkmıyordu | "İnternetten geldi" işareti konuyor |
| AG-28 | orta | Sunucu başka adrese yönlendirirse gizli anahtar oraya da gidiyordu | Yönlendirme izlenmiyor |
| AG-29 | orta | Tek bozuk olay internet bağlantısını düşürüyordu | Yalnızca o olay atlanıyor |

## Arayüz ve sahne (`testler/test_arayuz.py`)

| No | Önem | Ne oluyordu | 0.8.9'da |
|---|---|---|---|
| UI-01 | yüksek | Maskota tıklayıp Alt+F4: maskot yok oluyor, program ölüyordu | Çıkış sorusu geliyor |
| UI-02 | yüksek | Bozuk mesaj hayalet misafir bırakıyordu | Temizleniyor |
| UI-03 | yüksek | Ekran yükseklikleri farklıysa ya da monitör çekilirse iki maskot sonsuza dek takılıyordu | Süre dolunca teslimat bitiriliyor |
| UI-04 | yüksek | İnen misafire bıraktığın **asıl dosyan** İndirilenler'e taşınıyordu | Dosyan yerinde kalıyor |
| UI-05 | yüksek | Windows ölçeği %125/%150 iken Ayarlar'ın altı ve sağı kesiliyordu | Pencere içeriğe göre büyüyor |
| UI-06 | yüksek | Maskot inmek üzereyken mesaj yollarsan getirdiği dosya kayboluyordu | Önce teslim ediliyor |
| UI-07 | orta | Kenar şeridi sağ üst köşedeki X düğmesine tıklamayı yutuyordu | Şerit 48 piksel aşağıdan başlıyor |
| UI-08 | orta | Çift tık ayarları açmıyordu | Açıyor |
| UI-09 | orta | Gitmeyen mesaj için "kutuda duruyor" deyip koymuyordu; başka kişi seçiliyken yanlış kişiye gidebilirdi | Metin ve kişi birlikte geri geliyor |
| UI-10 | düşük | Başka bir olay yüzünden yanlışlıkla "iletildi" yazıyordu | Yalnızca o mesajın sonucu yazılıyor |
| UI-11 | orta | Çıkarken kaydedilmemiş ayar için uyarı yoktu | "Kaydetmeden çıkılsın mı?" soruluyor |
| UI-12 | orta | "Geri ver" sormadan siliyor, misafirin dosyasını da kaybediyordu | Onay soruyor, misafirinkine dokunmuyor |
| UI-13, UI-22 | orta | Uyarı penceresi açıkken bütün maskotlar donuyordu | Donmuyor |
| UI-14 | orta | Tam ekranda uçan dosya ve yazılar görünüyordu | Gizleniyor |
| UI-15 | yüksek | Silme sorusu açıkken liste değişirse **yanlış kişi** siliniyordu | Sorulan kişi siliniyor |
| UI-16 | orta | `99999` portu, `999.1.1.1` gibi adresler kabul ediliyordu | Reddediliyor (telefonda da) |
| UI-17 | orta | Kenardan çıkarken yutulan dosya gönderilmeden siliniyordu | Ağzında kalıyor |
| UI-18, UI-24 | orta | Baloncuklar üst üste biniyor, uzun mesaj ekrandan taşıyordu | Sırayla konuşuyorlar, uzun mesaj kaydırılıyor |
| UI-19 | düşük | Meşgulken bırakılan dosyadan sonra ağız açık kalıyordu | Kapanıyor |
| UI-20 | orta | "Claude" yazısı 1-2 piksel kayınca yeniden zıplıyor, tepedeki yazıda ekrandan taşıyordu | İkisi de yok |
| UI-21, UI-27 | düşük | Mesaj listesi her yenilemede ağırlaşıyordu | Birikme yok |
| UI-23 | düşük | Düğmelere klavyeyle ulaşılamıyordu | Tab, Enter ve boşluk çalışıyor |
| UI-25 | orta | Sürüklerken tam ekrana geçilirse maskot havada asılı kalıyordu | Bırakılıyor |
| UI-26 | düşük | Maskot, üstüne getirilen dosyadan kaçıyordu | Duruyor |
| UI-28 | orta | Silip kaydetmeden yeniden eşleşilen kişi kayboluyordu | Listeye geri geliyor |

## Android

| Önem | Ne oluyordu | 0.8.9'da |
|---|---|---|
| yüksek | Teslim edilmeden kapanan uygulamadaki dosya siliniyordu | Açılışta İndirilenler'e konuyor |
| yüksek | Arkadaş kapanınca maskot geri gelmiyordu | 2 dakika sonra dönüyor (emülatörde denendi) |
| yüksek | Bozuk iç içe veri uygulamayı kapatabiliyordu | Yakalanıyor |
| yüksek | Küçücük bir zip telefonun diskini doldurabilirdi | Boyut sınırı var |
| yüksek | Başka bir uygulama, maskotun kendi gizli ayar dosyasını yedirebilirdi | Yalnızca paylaşılan içerik kabul ediliyor |
| orta | Aynı maskot iki kez gelebiliyordu | Tek maskot, tek dosya (emülatörde denendi) |
| orta | Yarım yazılan dosya İndirilenler'de kalıyordu | Siliniyor |
| orta | Ekran dönünce kaydedilmemiş ayarlar siliniyordu | Korunuyor |
| orta | Ekran kapalıyken de tam hızda çalışıyordu (pil) | Duruyor |
| orta | Wi-Fi ↔ mobil geçişte bağlantı geç geri geliyordu | Hemen bağlanıyor |
| orta | Yavaş telefonda "Maskota yedir" boşa gidiyordu | 7 saniyeye kadar bekliyor |
| orta | İnternetten yarım inen dosya kabul ediliyor, onay yalnızca bir kez deneniyordu | Boyut denetleniyor, onay yineleniyor |
| düşük | Uzun Türkçe adlı dosya kaydedilemiyordu | Ad kısaltılıyor, uzantı kalıyor |
| düşük | Android 15'te içerik durum çubuğunun altına giriyordu | Boşluk bırakılıyor |

## PC ile Android uyumu (`testler/test_uyum.py`)
- UY-06 (düşük): "www." ile başlayan çok satırlı yazı PC'de bağlantı sayılıyordu. Düzeldi.
- Renkler, aksesuarlar, boyutlar, çizimler ve protokol alanları iki tarafta aynı; test bunu sürekli denetliyor.
