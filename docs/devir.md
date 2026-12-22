# Devir notu

## Şu anki durum (22.12.2026)
- **Repo private** (kullanıcı istedi). Bu yüzden otomatik güncelleme çalışmıyor; program bunu elle denetlemede söylüyor.
- Son iş: kod incelemesi + düzeltmeler, birden fazla özel renk, boyut ayarı. PC'de ve emülatörde denendi.
- Derlemeler `dist/0.8.5/` içinde (gitignore'da). GitHub'daki v0.8.5 release'i **eski**, bunları içermiyor.
- Bekleyen onay: yok. Release yayınlamak her seferinde açık onay ister.

## Sıradaki fikirler
- Mesajda "görüldü" bilgisi, büyük dosyada gönderim yüzdesi, Mac sürümü (şimdilik atlandı).

## Dikkat
- Sürüm yazısı kullanıcı diyene kadar 0.9'u geçmez.
- `android/maskot-release.jks` ve `android/keystore.properties` asla gönderilmez; yedeği alınmalı (kaybolursa APK güncellenemez).
- Protokole ve ayar dosyasına yalnızca yeni, isteğe bağlı alan eklenir (maskot.py başındaki uyumluluk kuralları).
- PC ve Android'de renk, aksesuar, boyut tanımları aynı kalmalı.
- Aksesuarlar özgün çizimler olmalı; film/çizgi roman karakterlerinin tasarımları eklenmedi.
- Ölçü sabitleri (`SCALE`, `SPRITE_W`...) `set_size` ile çalışırken değişir; varsayılan parametre olarak kullanma.
