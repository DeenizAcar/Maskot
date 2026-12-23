# Devir: "eksikler" oturumu

Dal: `claude/rapor-eksikler-39cfb9`. Konu: `docs/raporlar/eksikler.md` içinden E-13, E-17, E-20, E-06, E-07, E-08, E-09.
Birleştirme, sürüm yükseltme ve yayın bu dalda yapılmaz.

## Şu anki durum
- **E-13, E-17, E-20 bitti** (PC ve Android). Android tarafı emülatörde denendi.
- **E-06, E-07, E-08, E-09 denendi**; sonuçlar `docs/raporlar/eksikler.md` içinde.
- Testler: `testler/test_eksikler.py` (27), `testler/test_yeni_proje.py` (11), `testler/test_uyum.py`'ye `own_hat` testi.
- Sırada: iki bağımsız denetim (subagent), bulguların düzeltilmesi, bütün testler ve derleme.

## Bilinmesi gerekenler
- `own_hat` biçimi: `{"k": 1-4, "c": ["#rrggbb" | "body" | "eye"], "r": [16*k satır]}`. Android'deki okuma aynı kuralları kullanmalı.
- Sunucu `msg` içindeki ek alanları olduğu gibi geçiriyor (`MAX_MSG` 64 KB); sunucuda değişiklik gerekmedi.
- Odakla ilgili testler, aynı anda başka pencereli testler çalışırken odağı kaptırabilir; tuşlar bu yüzden yeniden denenir.
- E-06 denemesi: `Common.kt`'deki `CLOUD_URL` ve `Cloud.kt`'deki soket yalnızca geçici bir kopyada yerel sunucuya çevrildi
  (`http://10.0.2.2:8799`); repodaki kod canlı adresi ve TLS'yi kullanmaya devam ediyor.
- Emülatör çok yüklüyken klavye harf yutuyor; kod girişi denemesini telefonun ürettiği kodla yapmak daha güvenilir.
