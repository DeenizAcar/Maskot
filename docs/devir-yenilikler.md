# Devir notu: yenilikler oturumu

Dal: `claude/rapor-yenilikler-13ce37`. Görev: `docs/raporlar/yenilik-onerileri.md` içindeki sunucu gerektirmeyen öneriler.

## Düzen
- PC: hepsi `maskot.py` sonundaki **yenilikler** bölümünde (`Extras`, `ExtraPage`...). Geri kalan koda yalnızca `self.extras...`
  çağrıları eklendi. Ayarlar `EXTRA_DEFAULTS` içinde; Ayarlar penceresinde "Ekstra" sekmesi.
- Maskota eklenen çizimler tek kapıdan geçer: `Extras.look(m)` → pozun son alanı → `extra_art`.
- Testler: `py -m unittest testler.test_yenilik`.

## Durum (23 Aralık 2026, limit yüzünden duruldu; yarım kod yok, hepsi commit'li)
Biten (ayrı commit'ler): Y-03, Y-05, Y-22, Y-07, Y-09, Y-11, Y-15, Y-18, Y-19, Y-24, Y-06, Y-08. Grup 1 denetiminin iki raporu kapandı.
- Android'de de var: Y-03, 05, 07, 09, 11 (bildirim düğmeleri), 15, 18, 19, 08. Yalnız PC: Y-22, Y-06 (Android'de ekran resmi
  için ayrı izin gerekir, paylaş menüsü yeterli).
- GitHub Actions son commit'te (Y-08) tümüyle yeşil: arayüz, yenilik, uyum, ağ, çekirdek, sunucu, Android derlemesi.

Sınanmayan:
- Android: yalnız Y-03 ve Y-05 emülatörde denendi. Y-07, 09, 11, 15, 18, 19, 08 yalnız derlendi.
- Y-22: `Stop` ve `Notification` gerçek Claude Code'da denenmedi, örnek veriyle sınandı. Komut sonradan değişti (haber başına ayrı
  dosya); gerçek Claude Code'daki deneme eski komutlaydı.
- Boşta işlemci/bellek (`testler/olcum.py`) ve exe boyutu ölçülmedi.

## Sıradaki adım 1: Grup 2 denetiminin bulguları
**24.12.2026, `portfolyo` dalı (push yok):** 1, 2, 3, 7 kodda zaten kapanmış; 4, 5, 6, 8, 9 ve alttaki iki doğrulanmamış iz (yutarken silinen
dosya, tam ekranda "Mesaj yaz") düzeltildi. Açık: 10 (z'lerin penceresi) ve 11 (`notify`; gerçek bir hataya yol açtığı gösterilemedi).
8 için kural: çıkarılan özel gün aksesuarı o dönem boyunca çıkarılmış kalır (`season_skipped`), Ekstra'da "Bugünkünü çıkar" / "Yeniden tak".
Y-06 ve Y-08'in PC kodu okunarak denetlendi: turda geri alınan dosya kalan kişilere gidiyordu, ekran seçerken mesaj kutusu kapanıyordu; ikisi de düzeldi.
Android: özel gün düğmesi emülatörde denendi (ağ kapalı). Yarım mesajların ayrılması ve roket/paraşüt yalnız derlendi.

Fark incelemesi (cfa66b9'a göre). Yüksek önemde bulgu yok. Android olanlar yalnız kod okumasıyla bulundu.
1. Orta, PC: pano (ve Y-06 ekran) resmi hazırlanırken mesaj gönderilirse resim sessizce kaybolur. Plan: `Extras.feeding` bayrağı,
   `send_message` ve `cant_feed` "hazırlanıyor" desin; "Maskota verdim" yutunca yazılsın; kutu kapandıysa hata `toast` ile.
2. Orta, Android: `exitFlow0` içinde `QuickActivity.left = null` son onaydan önce; gerçek "Çık" düğmesine (`askExit`) taşınmalı.
3. Orta, Android: bildirimdeki "Sessizliği bitir" eskiyip yeni sessizlik başlatabilir. Bitir/başlat ayrı eylem adı olsun, süre
   sonuna `postDelayed` konsun.
4. Orta, PC: kullanıcı yokken açık kalan saklı mesaj baloncuğu misafirin mesajını kilitler. Misafir gelince kendi baloncuğu,
   mesajı saklı bırakarak (`showing = 0`) kapansın.
5. Düşük, PC: %125 ve üstünde baloncuktaki tepkiler "cevap yaz" / "kapat" ile çakışır; ayrı satır.
6. Düşük, Android: geri seken mesaj başka kişiye yazılmış yarım yazıyla birleşir (`QuickActivity.onStop`).
7. Düşük, PC: `Extras.idle()` içinde `app.unsent` da sayılmalı (güncelleme taslağı siler).
8. Düşük, ikisi: özel günde kendi aksesuarına dönülemiyor. Atlama gün yerine dönem için olsun, "Bugünkünü çıkar" düğmesi.
9. Düşük, ikisi: "Geri ver" ve çıkışta, panodan/ekrandan verilen resmin silineceği söylenmiyor.
10. Düşük, Android: uyurken z'ler için uzayan pencere boş yerde dokunuşu yutar; z'ler gövde ızgarasındaki boş köşelere çizilsin.
11. Düşük, emin değil, Android: bildirimi yenilerken `startForeground` yerine `NotificationManager.notify(1, n)`.

Kullanarak bozma denetimi durduruldu, raporu yok. Çıktısından görülenler: 1, 5 ve 8'i o da üretti (8 için `Gun.test_gorunur_secim_ayni_kalirsa`).
Doğrulanmamış iki iz: yutma sırasında dosya silinirse `swallowed` içinde `getsize` FileNotFoundError verip ağzı açık bırakabilir;
tam ekrandayken simgeden "Mesaj yaz" kutuyu açıyor ama görünmüyor. Betikleri: `%TEMP%\maskot-denetim2b\testler\boz_*.py`.

## Sıradaki adım 2: grup 3 ve sonrası
- Y-12: başlanmadı, yalnız tasarlandı. `agmaskotu://esles?kod=...`, saf Python/Kotlin karekod (sürüm 3-M yeter), "Kod gir" bağlantıdan
  kodu ayıklasın, Android'de intent-filter. Karekodu çözen bir araçla doğrulanmalı.
- Y-14, Y-16, Y-17, Y-20: başlanmadı. Android'de Y-17 yapılamaz (başka pencereler görülemez).
- Grup 3 denetimi (Y-06 ve Y-08 de henüz denetlenmedi), sonra Y-21 ve denetimi.
- En son: `yenilik-onerileri.md` durumları, `BENIOKU.md`, ölçüm, exe boyutu, bütün testler.
- Yapılmayacak: Y-26 (Mac denenemez), Y-25 (birleştirmeden sonra), Y-01/02/04/10/13/23 (sunucu oturumu).

## Başka oturuma
- Android `launch()`/`sendMessage()` teslim edilmemiş hediyeyi ayırmıyor: dosyayla dönen maskot havada yakalanıp başkasına atılırsa
  dosya ona gider, buradaki kopya silinir (hata-listesi oturumunun konusu).
