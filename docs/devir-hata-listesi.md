# Devir notu: hata-listesi oturumu

Dal: `claude/rapor-hata-listesi-9bf74d` (taban `main` = 9413bff). Görev: `docs/raporlar/hata-listesi.md`
maddelerinin gerçekten düzeldiğini kanıtlamak, zayıf testleri güçlendirmek, aynı türden kalan hataları bulup düzeltmek.

## Şu anki durum (23.12.2026)
**Limit yüzünden yarıda durduruldu.** Kod, testler ve rapor commit'li.
- PC: her düzeltme tek tek geri alınıp testin kaldığı görüldü. Aynı türden kalanlar düzeltildi: AG-30…39, UI-29…43.
- Android: AN-01…19 düzeltildi, `assembleDebug` geçiyor, emülatör senaryoları geçti (liste raporda).
- `Cloud` sınıfı ve `Cloud.kt` sunucu oturumunun: bulgular ona bildirildi, burada dokunulmadı.
- Denetim 1 (farkı okuma): bitti. Protokol ve ayar uyumu bozulmamış; altı bulgusu ve güncelleme sorusunun birikmesi düzeltildi.
- Denetim 2 (bozmaya çalışma): **yarıda kesildi**, son raporunu yazamadı. Bütün testler 64e83b9'da geçmişti. Betiklerinin
  çıktısından iki açık bulgu var:
  1. `takilan` (b8.py): misafir, `deliver_pending` iken yeniden sahneye giren maskotu bekleyip takılıyor. 64 denemenin 39'unda oluyor.
     Ajanın denediği tek satır 64'ünü de geçiriyor: `tick` içinde `if m.deliver_pending and not m.busy and not m.away and …`.
     Ajanın öbür denemesi (`duzelt.py`): `start_delivery`deki ev sahibi koşuluna `or host.deliver_pending` ve uçan belge
     penceresine `WM_DELETE_WINDOW` yok sayma (Alt+F4 ile kapanınca hata). Bunlar bu dalda YOK, incelenmedi.
  2. `misafire_giderken` (b8.py): misafir kenardan çıkarken ağzına uçan dosya onunla gidiyor. `duz2.py` bunu çözmüyor.
- Denetim 1'den sonraki düzeltmelerin kendi testleri geçti (yüksek çözünürlük, ad arama, tam ekran, çıkış; Android kuralları 52/52).
  **`test_arayuz.py` bu düzeltmelerden sonra baştan sona koşulmadı** (yarıda kesildi).

## Sıradaki
1. Bütün test dosyalarını koş: `py hizli.py` (ortak not klasöründe `hata-listesi-araclar/`; yolları eski geçici klasörü gösterebilir).
2. Yukarıdaki iki bulguya önce kalan test yaz, sonra düzelt; Android'de aynısı var mı bak (`MascotService.kt`).
3. Bozma denetimini yeniden yaptır (ajan), bulguları kapat.
4. Raporu tamamla ("Açık kalanlar" bölümünü kapat), commit, push.

## Dikkat
- `main`e birleştirme, PR, sürüm ve `wrangler deploy` yapılmadı; kullanıcının açık onayını ister.
- Sürüm numarasına ve `docs/devir.md`'ye dokunulmadı.
- Android uygulamasında sunucu adresi koda gömülü: emülatör denemesi **canlı sunucuya bağlanır**. İlk iki koşuda bu oldu, uydurma
  `bbbb…` (32 tane b) kimliği sunucuda kayıtlı kaldı; eşleşme ya da mesaj yok. Emülatörde yalnızca `CLOUD_URL`'i
  `https://127.0.0.1:9` yapılmış ayrı bir kopyadan derlenen APK'yı kullan.
