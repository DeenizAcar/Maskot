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

### Nerede kalındı (limit yüzünden bilerek duruldu, yarım kod yok)
Kod `99e3093` ile kayıtlı ve push'lu. Çalışan alt ajan yok; 3. adımın iki alt ajanı da raporunu verdi.

**Son koddan sonra sınananlar:** `test_sunucu.mjs` 58/58, `BUYUK=1 … Büyük` 2/2 (aynı kutuya 2 × 600 MB), `test_arayuz.py PostaKutusu` 4/4, `assembleDebug`.

**Son koddan sonra SINANMAYANLAR** (bozma ajanının bulguları düzeltilmeden hemen önce geçiyorlardı):
- `test_bulut.py`, `test_uyum.py`, `test_ag.py` ve `test_arayuz.py`'nin tamamı (o hâlde 74/74).
- `test_cekirdek.py` bu oturumda koşulmadı (alt ajan `b5868f2`de 13/13 aldı).
- E-11 ve `99e3093` farkı alt ajanlarca incelenmedi. Android arayüzü ve gerçek Cloudflare davranışı denenmedi.

**Sıradaki adımlar**
1. Yukarıdaki sınanmayan testleri çalıştır.
2. E-11 ve `99e3093` için iki alt ajan: biri farkı incelesin, biri bozmayı denesin. Gerçek bulguları düzelt.
3. SU-44: önce `docs/sifreleme-tasarimi.md` (henüz yazılmadı), alt ajan incelemesi, sonra kod, sonra yalnızca güvenliğe bakan bir alt ajan daha.
4. SU-40 seçenekleri, Y-01 önerisi, `ham-sunucu.md` sonuna yayın kontrol listesi, son testler.

**Şifreleme için düşünülenler (karar değil, tasarımda tartışılacak)**
- Bilinen yapı ve kitaplık: HPKE (RFC 9180) ya da X25519/P-256 + HKDF-SHA256 + AES-256-GCM; RFC'nin sınama değerleriyle denenmeli.
- PC'de `cryptography` kurulu değil (tekerleği ~4 MB, exe büyür; `araclar/Maskot.spec` ve BENIOKU'daki `pip install` satırı değişir). Android'de JCE ya da BouncyCastle.
- Dosya 64 KB'lık kayıtlarla şifrelenirse sunucunun kaldığı yer (1920 KB'ın katı) hep kayıt sınırına düşer. Yeniden şifrelemede aynı nonce iki kez kullanılmamalı.
- Anahtar eşleşirken alınıp sabitlenir, karşılaştırılabilen güvenlik kodu olur; eski sürüme şifresiz gidiş kullanıcıya görünür. Aynı ağdaki doğrudan yol da kapsanır.

**Kontrol listesine girecekler**
- Eski sunucu koduna geri dönülürse bekleyen (E-10) mesajlar teslim edilmez, ~1 saat sonra habersiz silinir.
- Yükleme sürmezken yayınla; yayından sonra bir ham hata kaydında başlık/IP olmadığına bak.

**Bilinen küçük kalanlar**
- Misafire dosya verilip sahibi çevrimdışı kalırsa öbür bekleyen mesajlar da gösterilmiyor (en çok 24 saat; bozma raporu 9. madde). Düzeltilmedi.
- PC `safe_name` sınırı harf sayıyor (150 emojili ad hata verir), Android `safeName` U+202E'yi atmıyor. `Cloud` dışında, düzeltilmedi.
- `1747f15` tek başına derlenmez (iki işin farkı ayrılırken karıştı); `99e3093` tamdır. `git bisect` yaparken atla.
- hata-listesi oturumunun `Cloud`/`Cloud.kt` bulguları (AG-10, AG-19, AG-28, AG-29) `9413bff`e göreydi; bu dalda `1821292`, `2ee5d3c`, `073ff1f` ile zaten düzeltilmiş.

## Sınamak
- `node testler\test_sunucu.mjs`: sunucu tek başına.
- `py testler\test_bulut.py`: eski ve yeni istemciler (PC 0.7–0.8.9, Android `Cloud.kt`) yeni sunucuyla ve canlıdakinin kopyasıyla.
  Android bölümü için önce `cd android; .\gradlew assembleDebug` (`JAVA_HOME` = Android Studio `jbr`).

## Dikkat
- Canlıdaki sunucunun kaynağı commit `9413bff` içindeki `server/`.
