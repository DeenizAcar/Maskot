# Devir notu: sunucu oturumu

Dal: `claude/rapor-sunucu-633943`. Görev: `docs/raporlar/ham-sunucu.md` içindeki açık maddeler ve sunucu gerektiren yenilikler.
Sınırlar: `wrangler deploy` yok, canlıya istek yok, `main`e birleştirme ve sürüm değişikliği yok.

## Şu anki durum (23.12.2026)
- [x] 1. SU-30…SU-35: doğrulandı, Android eksikleri tamamlandı. SU-35 gerçek telefon ister.
- [x] 2. SU-41, SU-45, SU-46, SU-47
- [x] 3. SU-42, SU-43, SU-48, E-10 (iki alt ajan inceledi, bulgular kapatıldı)
- [x] 4a. E-11 (bölümlü yükleme, kaldığı yerden sürme)
- [ ] 4b. SU-44: tasarım `docs/sifreleme-tasarimi.md`, alt ajan incelemesi, sonra kod
- [ ] 5. Y-01 ve SU-40 yalnızca öneri, yayın kontrol listesi

## Sınamak
- `node testler\test_sunucu.mjs`: sunucu tek başına.
- `py testler\test_bulut.py`: eski ve yeni istemciler (PC 0.7–0.8.9, Android `Cloud.kt`) yeni sunucuyla ve canlıdakinin kopyasıyla.
  Android bölümü için önce `cd android; .\gradlew assembleDebug` (`JAVA_HOME` = Android Studio `jbr`).

## Dikkat
- Canlıdaki sunucunun kaynağı commit `9413bff` içindeki `server/`.
