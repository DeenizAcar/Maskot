# Devir: "eksikler" oturumu

Dal: `claude/rapor-eksikler-39cfb9`. Konu: `docs/raporlar/eksikler.md` içinden E-13, E-17, E-20, E-06, E-07, E-08, E-09.
Birleştirme, sürüm yükseltme ve yayın bu dalda yapılmaz.

## Şu anki durum
- **E-13, E-17, E-20 bitti** (PC ve Android). **E-06, E-07, E-08, E-09 denendi**; sonuçlar `docs/raporlar/eksikler.md` içinde.
- İki bağımsız denetim bitti; bulguların çoğu `974d7c4` ile düzeltildi. Kullanım sınırı dolduğu için iş burada **duraklatıldı**:
  yeni mesaj gelmeden düzeltmeye devam edilmeyecek.
- `974d7c4` sonrasında bütün testler geçti: arayüz 70, eksikler 34 + yeni proje 11, çekirdek 13, ağ 50, sunucu 42, uyum 19; `assembleDebug` tamam.
- Düzeltmeler yeniden incelendi: doğru bulundu, orta ya da yüksek önemde yeni sorun yok; iki düşük bulgu aşağıda (4 ve 5).
- Android'deki son düzeltmeler derlendi ama emülatörde yeniden denenmedi.

## Denetim bulguları (önem sırasıyla)
Düzeltildi (`974d7c4`):
1. Orta: telefonda, arkadaştan gelip daha teslim edilmemiş dosya "Gönder…" ya da mesajla başkasına gidip silinebiliyordu.
2. Orta: işareti kaldırılan kutu ekran okuyucuya hâlâ işaretli bildiriliyordu.
3. Orta: ayarlar açıkken çok dosya verilince "Dosya ver / Gönder / Geri ver" düğmeleri sıkışıp kayboluyordu.
4. Düşük: Ctrl+Tab mesaj kutusunda takılıyordu; kişi listesi yenilenince oklar baştan başlıyordu; renk silinince odak kayboluyordu.
5. Düşük: maskot kalkarken "Geri ver" denirse dosyasız gidiyordu; silinen kişi için "çevrimdışı" deniyordu; yoldayken "Gönder…" sessiz kalıyordu.
6. Düşük: `own_hat_send` bozuk değerleri; sürüklerken sağ tık menüsü; TalkBack'in maskotu atlama olasılığı.

Açık (düzeltilmedi):
1. Orta, `main`de de var: Android `MascotService.launch()` teslim edilmemiş hediyeyi önce kaydetmiyor; maskot o sırada kenardan
   **fırlatılırsa** dosya başkasına gider ve silinir. Kod okunarak bulundu, telefonda denenmedi. PC'deki `_launch` örnek alınabilir.
2. Düşük, `main`de de var: `sounds` gibi aç/kapa ayarında bozuk değer Ayarlar penceresinin açılmasını engelliyor (`load_config`).
3. Düşük, görünür etkisi yok: fareyle kapatılan pencerede `Access.watch` gizli bir Tcl hatası üretiyor.
4. Düşük: %150 ölçekte 1080p ekranda, ayarlar açıkken uzun adlı çok dosya verilince pencere uzuyor ve Kaydet/İptal satırı görev
   çubuğunun arkasında kalabilir (hesaplandı, ekranda görülmedi). Çözüm: `show_files`'ta 2 kısa ad ya da `fit()` sonrası pencereyi yukarı al.
5. Düşük, yalnızca görüntü: Android `rocketOff` paraşütü kapatmıyor; havadayken gönderilirse roketle paraşüt birlikte çizilir.
   Çözüm: ilk gecikmeli blokta `m.chute = false`.

## Bilinmesi gerekenler
- `own_hat` biçimi: `{"k": 1-4, "c": ["#rrggbb" | "body" | "eye"], "r": [16*k satır]}`. Android'deki okuma aynı kuralları kullanmalı.
- Sunucu `msg` içindeki ek alanları olduğu gibi geçiriyor (`MAX_MSG` 64 KB); sunucuda değişiklik gerekmedi.
- Odakla ilgili testler, aynı anda başka pencereli testler çalışırken odağı kaptırabilir; tuşlar bu yüzden yeniden denenir.
- E-06 denemesi: `Common.kt`'deki `CLOUD_URL` ve `Cloud.kt`'deki soket yalnızca geçici bir kopyada yerel sunucuya çevrildi
  (`http://10.0.2.2:8799`); repodaki kod canlı adresi ve TLS'yi kullanmaya devam ediyor.
- Emülatör çok yüklüyken klavye harf yutuyor; kod girişi denemesini telefonun ürettiği kodla yapmak daha güvenilir.
