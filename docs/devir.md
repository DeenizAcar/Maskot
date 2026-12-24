# Devir notu

## Şu anki durum (23.12.2026, 0.8.10)
- **0.8.10 yayında (GitHub v0.8.10):** ayrı dallarda biten beş iş (performans, hata listesi, eksikler, sunucu, yenilikler) `main`'de birleşti.
  Çıktılar: `dist/0.8.10/Maskot.exe`, `dist/0.8.10/AgMaskotu-0.8.10.apk` (versionCode 14, imza öncekiyle aynı).
- **Sunucu yayında:** sürüm `6c9841a5`. Sorun çıkarsa `cd server`, `npx wrangler rollback 9f956efb-7e02-4d3a-92b5-78ff6555dc8c`
  (eski koda dönülürse posta kutusunda bekleyen mesajlar teslim edilmez).
- **Testler:** GitHub Actions her push'ta hepsini koşar (`.github/workflows/testler.yml`). Yerelde: arayüz 98, uyum + ağ 109, sunucu 58, bulut 9.
  `test_cekirdek` makine yükteyken yerelde ara ara kalıyor, tek başına ve GitHub'da geçiyor.
- **Denendi:** exe 12 sn açık kaldı; APK emülatörde ağ kapalıyken açıldı, servis çalıştı. **Denenmedi:** gerçek telefon, 0.8.10'un iki cihaz arasında
  internetten gidiş gelişi, yeni özelliklerin elle kullanımı.
- **Bekleyen onay:** yok.
- Android derlemesi: `JAVA_HOME` = Android Studio `jbr` (Java 25 ile derlenmiyor), `gradlew assembleRelease`.

### Sıradaki işler (kullanıcı "sonra devam ederiz" dedi)
Ayrıntılar: `docs/devir-yenilikler.md`, `devir-sunucu.md`, `devir-eksikler.md`, `devir-hata-listesi.md`, `devir-performans.md`.
1. ~~Misafir kenardan çıkarken ona verilen dosya onunla gidiyor.~~ `portfolyo` dalında düzeldi (24.12.2026, push yok).
2. Yenilikler grup 2 denetiminden yalnız 10 ve 11 açık (gerisi `portfolyo` dalında düzeldi, 24.12.2026); Y-06 ve Y-08'in PC'si denetlendi, Android'deki Y-08 yalnız göz ucuyla.
3. Başlanmayan yenilikler: Y-12, Y-14, Y-16, Y-17, Y-20, Y-21. Şifreleme: SU-40, SU-44, Y-01.
4. E-11 (büyük dosya) ve performans işinin ikinci denetimi.
5. ~~Bozuk bir aç/kapa ayarı varsa Ayarlar açılmıyor~~ (`portfolyo` dalında düzeldi); ~~%150 ölçekte uzun ad listesi~~ (adlar kısaldı, ekranda görülmedi); ~~Android'de roket ve paraşüt çizimi~~ (`portfolyo` dalında).
6. ~~`BENIOKU.md`'ye 0.8.10'un yeni özellikleri~~ (`portfolyo` dalında yazıldı).
7. Canlı sunucuda denemeden kalan uydurma `bbbb…` kimliği duruyor (zararsız).
8. `android/maskot-release.jks` ve şifresinin yedeğini kullanıcı almalı.

### Önceki sürüm (0.8.9, 23.12.2026)
- "Zorla test et, optimize et, eksikleri listele, yenilik düşün" işi. Özet: `docs/raporlar/genel-ozet.md`.

### Önceki durum (22.12.2026)
- Repo o gün private idi; **23.12.2026'da kullanıcı isteğiyle yeniden public yapıldı** (geçmiş tarandı, gizli bilgi yok). Otomatik güncelleme çalışıyor.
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
