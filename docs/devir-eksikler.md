# Devir: "eksikler" oturumu

Dal: `claude/rapor-eksikler-39cfb9`. Konu: `docs/raporlar/eksikler.md` içinden E-13, E-17, E-20, E-06, E-07, E-08, E-09.
Birleştirme, sürüm yükseltme ve yayın bu dalda yapılmaz.

## Şu anki durum
- **E-13 (PC) bitti:** ağzında dosya olan maskota sağ tık → "kime?" menüsü; Ayarlar > Genel'de "Dosya ver…" ve "Gönder…".
- **E-17 (PC) bitti:** `own_hat` alanı (`pack_hat` / `unpack_hat`), ayar `own_hat_send` (varsayılan kapalı).
- **E-20 (PC) bitti:** `Access` sınıfı (ekran okuyucu bilgileri) ve klavyeyle gezinme.
- Testler: `testler/test_eksikler.py`.
- Sırada: Android'de E-13, E-17, E-20; sonra E-07, E-08, E-09, E-06; rapor ve BENIOKU; subagent denetimi.

## Bilinmesi gerekenler
- `own_hat` biçimi: `{"k": 1-4, "c": ["#rrggbb" | "body" | "eye"], "r": [16*k satır]}`. Android'deki okuma aynı kuralları kullanmalı.
- Sunucu `msg` içindeki ek alanları olduğu gibi geçiriyor (`MAX_MSG` 64 KB); sunucuda değişiklik gerekmedi.
- Odakla ilgili testler, aynı anda başka pencereli testler çalışırken odağı kaptırabilir; tuşlar bu yüzden yeniden denenir.
