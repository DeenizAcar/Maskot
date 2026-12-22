# Devir notu

## Şu anki durum (23.12.2026)
- **Yapılan iş: "zorla test et, optimize et, eksikleri listele, yenilik düşün"** (kullanıcı 22.12 gecesi istedi, alt ajanlarla).
  - [x] PC çekirdeği: çizim `Layer` (UpdateLayeredWindow) + poz deposu, uyarlanan döngü (`tick`/`step`/`wake`), gerçek zamana bağlı
    fizik (60 adım/sn), ekran okumada yalnızca değişen yer (`ScreenReader`), ağır modüller sonradan yükleniyor.
  - [x] Sunucu: 28 düzeltme, `node testler/test_sunucu.mjs` 42/42. **Yayınlanmadı** (`wrangler deploy` onay ister). Rapor: `docs/raporlar/ham-sunucu.md`.
  - [x] PC ağ/teslim/kayıt (yarım dosya, "12:30.png" 0 bayt kalması, bozuk zip kilidi, yarım emoji, NaN, onay yeniden deneme, `sid`):
    `test_cekirdek.py` 13/13 (makine yükteyken zamanlama yüzünden düşebiliyor, tek başına çalıştır).
  - [ ] **Limit yüzünden ara verildi, dört ajan yarıda durduruldu.** Android değişiklikleri (`android/`) derleniyor ama telefonda/emülatörde
    benim tarafımdan DENENMEDİ, farkı da baştan sona okunmadı. `test_ag.py`, `test_arayuz.py`, `test_uyum.py` ajanlardan yarım kaldı.
  - [ ] PC'de sırada (`py testler/test_ag.py`; AG no'ları dosyanın başında): AG-03 arkadaş kapanınca maskot eve dönsün, AG-04 teslimden önce
    kapanınca dosya kurtarılsın, AG-09 ikiz dönünce kendi dosyam taşınmasın, AG-10 bozuk arkadaş listesi kişileri silmesin,
    AG-12 dönen maskotun mesajı "gitmedi" olmasın, AG-15/24 şapka/ayar liste gelirse, AG-16 kod oluştur/gir arka planda,
    AG-17 1980 öncesi tarihli dosya, AG-18 geçici klasör artığı, AG-19 aynı msgId, AG-20 damla damla yanıt, AG-22 "_" alanları,
    AG-23 doğru neden, AG-25 makine adı, AG-26 sürüm karşılaştırma + exe denetimi, AG-28 yönlendirmede anahtar.
    Teste uyarlanacak: `save_files` artık (kaydedilen, hata) döner; `websocket` artık bool; indirme 2+5 sn arayla yeniden dener.
  - [ ] Sonra: `test_arayuz.py`/`test_uyum.py` bulguları, Android'i emülatörde dene, sakin makinede `testler/olcum.py`, son raporlar +
    yenilik listesi (kullanıcı istedi, henüz yok), exe + APK (JAVA_HOME = Android Studio jbr; Java 25 ile derlenmiyor).
- Ölçüm başlangıcı (0.8.8): boşta %6–7 işlemci (tek çekirdek), "Claude" taramasıyla %19–25.
- Sunucu değişirse yayınlamak (`wrangler deploy`) **kullanıcı onayı ister**.

### Önceki durum (22.12.2026)
- **Repo private** (kullanıcı istedi). Bu yüzden otomatik güncelleme çalışmıyor; program bunu elle denetlemede söylüyor.
- GitHub'da yayında olan son sürüm: **v0.8.8** (0.8.7 ayrıca yayınlanmadı, yenilikleri bunun içinde).
- Önceki iş: **0.8.7**, derlendi ve denendi (`dist/0.8.7/`): "görüldü" bilgisi (`say_id` → dönüşte `said`+`seen`),
  gönderim yüzdesi, gidememe nedeni, tam ekranda bekleyen mesaj, telefonda Kime listesinin tazelenmesi.
- `araclar/maskot-guncelle.ps1`: masaüstündeki "Maskot Güncelle" kısayolu; dist'teki en yeni exe'yi kurar.
- **0.8.8** (`dist/0.8.8/`, yayında): kendi PNG aksesuarları (`load_own_hats`, `%APPDATA%\AgMaskotu\aksesuarlar`). Kullanıcının
  verdiği üç çizim orada; repoya ve release'e girmez, karşı tarafa gönderilmez. Android'de bu özellik yok.
- Bekleyen onay: yok. Release yayınlamak her seferinde açık onay ister.

## Sıradaki fikirler
- Güncellemeyi kendi Cloudflare sunucumuzdan dağıtmak (repo gizliyken de otomatik güncelleme); Mac sürümü (şimdilik atlandı).

## Dikkat
- Sürüm yazısı kullanıcı diyene kadar 0.9'u geçmez.
- `android/maskot-release.jks` ve `android/keystore.properties` asla gönderilmez; yedeği alınmalı (kaybolursa APK güncellenemez).
- Protokole ve ayar dosyasına yalnızca yeni, isteğe bağlı alan eklenir (maskot.py başındaki uyumluluk kuralları).
- PC ve Android'de renk, aksesuar, boyut tanımları aynı kalmalı.
- Aksesuarlar özgün çizimler olmalı; film/çizgi roman karakterlerinin tasarımları eklenmedi.
- Ölçü sabitleri (`SCALE`, `SPRITE_W`...) `set_size` ile çalışırken değişir; varsayılan parametre olarak kullanma.
