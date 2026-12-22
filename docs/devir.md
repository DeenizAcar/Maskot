# Devir notu

## Şu anki durum (23.12.2026)
- **Yapılan iş: "zorla test et, optimize et, eksikleri listele, yenilik düşün"** (kullanıcı 22.12 gecesi istedi, alt ajanlarla).
  - [x] PC çekirdeği: çizim `Layer` (UpdateLayeredWindow) + poz deposu, uyarlanan döngü (`tick`/`step`/`wake`), gerçek zamana bağlı
    fizik (60 adım/sn), ekran okumada yalnızca değişen yer (`ScreenReader`), ağır modüller sonradan yükleniyor.
  - [ ] Beş alt ajan ayrı alanları sınıyor: ağ/güvenlik, arayüz, sunucu, Android, uyum/dağıtım/yenilik. Raporları `docs/raporlar/ham-*.md`,
    testleri `testler/`. Sunucu ve Android ajanları kendi klasörlerinde düzeltme de yapıyor; PC düzeltmelerini ana oturum yapıyor.
  - [ ] Sonra: bulguları doğrula, `maskot.py`'yi düzelt, `testler/`i çalıştır, `testler/olcum.py` ile önce/sonra ölç, raporları bitir,
    exe + APK derle.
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
