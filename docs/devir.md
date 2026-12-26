# Devir notu

## Şu anki durum (26.12.2026): 0.8.11 derlendi, yayınlanmadı
- **Tam ekranda gizlenme (PC):** büyütülmüş tarayıcı ikinci monitörde tam ekran olunca `IsZoomed` doğru kalıyor, Windows'un bildirimi de
  yalnız ana monitörde geliyor; maskot gizlenmiyordu. Kural artık `covers_monitor`. Gerçek Chrome ile iki monitörde algı denendi.
- **IP ile bağlanma kalktı (PC ve Android):** adresle kişi ekleme, "Adresim", IP kişilerini yoklama silindi. Eski IP kişileri ayarda `ip_contacts`'a
  taşınır ve bir kez söylenir. **Kaldı:** kodla eşleşmiş iki kişi aynı ağdaysa doğrudan gönderim (`Cloud.lan`, port 5050); adresi sunucu bildirir.
- **Testler:** hepsi geçti (uyum 56, arayüz, yenilik, eksikler, birleşim, yeni proje, ağ, çekirdek, bulut). Odak isteyen testler yan yana koşunca kalabiliyor, tek başına geçiyor.
  Emülatörde (ağ kapalı) kişi kartı, ad düzenleme ve IP kişisi geçişi denendi.
  **Denenmedi:** derlenmiş exe'nin tam ekranda gizlenmesi (güvenlik duvarı sorusu öndeydi), gerçek telefon, iki cihaz.
- **Çıktılar:** `dist/0.8.11/Maskot.exe`, `dist/0.8.11/AgMaskotu-0.8.11.apk` (versionCode 15, imza öncekiyle aynı).
- **Bekleyen onay:** 0.8.11'in GitHub Release olarak yayınlanması. PC'de "Maskot Güncelle" kısayolu dist'tekini hemen kurar.

### 24.12.2026 (0.8.11'in içinde)
- **Yapıldı (PC ve Android):** yenilikler grup 2 denetiminin kalan bulguları (4, 5, 6, 8, 9, 10) ve eksikler listesinin 1, 2, 5. maddeleri:
  - Sen yokken açık kalan saklı mesaj baloncuğu misafirin mesajını bekletmiyor; saklı mesaj sonra yeniden çıkıyor.
  - Büyük yazı ölçeğinde (%125+) tepkiler "cevap yaz" / "kapat" ile çakışmıyor.
  - Özel gün aksesuarı "Bugünkünü çıkar" ile çıkarılıyor; atlama gün değil dönem için (`same_season` / `sameSeason`).
  - Yalnızca maskotta duran dosya (pano, ekran, sürüklenen/paylaşılan yazı) geri verirken ve çıkarken adıyla soruluyor
    (`only_here` / `FileUtil.onlyHere`); böyle dosya varken güncelleme beklenir.
  - Android'de başka kişilere yazılmış yarım mesajlar birbirine eklenmiyor (`QuickActivity.keep`).
  - Android'de uyurken ve sessizken pencere uzamıyor: ay ve z'ler gövdenin boş köşesinde, sol kenarda sağ köşede.
  - Bozuk aç/kapa ayarı Ayarlar'ı kilitlemiyor; yutarken silinen dosya hata vermiyor; tam ekranda simgeden "Mesaj yaz" ayarları açıyor.
- **Testler:** yerelde hepsi geçti (arayüz 99, yenilik 107, eksikler 34, birleşim 7, uyum 56, ağ, çekirdek); yeni testlerin PC olanları eski kodda kalıyor.
  Emülatörde (canlıya bağlanmayan kopya) uyku, "Bugünkünü çıkar", geri verme ve çıkış soruları denendi. **Denenmedi:** gerçek telefon, iki cihaz.

### 0.8.10 (23.12.2026)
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
1. Birleşmede görülen: misafir kenardan çıkarken ona verilen dosya onunla gidiyor (dosya diskte kalır).
2. Yenilikler grup 2 denetiminden yalnız 11 kaldı (emin değil, bildirim yenileme); Y-06 ve Y-08'in denetimi.
3. Başlanmayan yenilikler: Y-12, Y-14, Y-16, Y-17, Y-20, Y-21. Şifreleme: SU-40, SU-44, Y-01.
4. E-11 (büyük dosya) ve performans işinin ikinci denetimi.
5. %150 ölçekte uzun ad listesi.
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
