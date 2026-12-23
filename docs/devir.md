# Devir notu

## Şu anki durum (23.12.2026)
- **"Zorla test et, optimize et, eksikleri listele, yenilik düşün" işi bitti.** Özet: `docs/raporlar/genel-ozet.md`.
- **0.8.9** derlendi: `dist/0.8.9/Maskot.exe` (16 MB, tarif `araclar/Maskot.spec`) ve `AgMaskotu-0.8.9.apk`. **GitHub'da yayında (v0.8.9, 23.12.2026).**
- Testler: çekirdek 13, ağ 50, arayüz 70, uyum 18, sunucu 42; hepsi geçiyor (`test_cekirdek.py` makine yükteyken düşebilir, tek başına çalıştır).
- Android derlemesi: `JAVA_HOME` = Android Studio `jbr` (Java 25 ile derlenmiyor), `gradlew assembleRelease`.
- **Sunucu 23.12.2026'da yayınlandı** (sürüm `9f956efb`; sorun çıkarsa `cd server`, `npx wrangler rollback 510ee92b-a8ce-453f-ac84-1fbe1f3153fc`).
- **Bekleyen onaylar:** `docs/raporlar/yenilik-onerileri.md` içinden kullanıcının seçeceği yenilikler.
- Denenmeyenler: gerçek telefon, telefonda internet üzerinden gidiş, "Yeni proje" sahnesi (`docs/raporlar/eksikler.md`).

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
