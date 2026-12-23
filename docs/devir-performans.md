# Devir notu: performans oturumu

Dal: `claude/rapor-performans-376aab` (main'den, 0.8.9). Görev: `docs/raporlar/performans.md` içindeki açık işler.

## Şu anki durum (23.12.2026)
- **Bitti:** `ScreenReader` artık iki tam ekran görüntüsü tutmuyor. Görüntü yalnızca bakarken var; önceki görüntü 256x32'lik
  kareler hâlinde sıkıştırılmış duruyor. Yazı bulma sonucu aynı (rastgele ekranlarla ham karşılaştırma testi eklendi).
- **Bitti:** açılışta geçici klasördeki bütün dosyalara bakılmıyor, yalnızca `maskot_` ile başlayanlara.
- **Bitti:** `testler/olcum.py --tur N --surum ad=yol --surum ad=yol` sürümleri dönüşümlü ölçüp ortancayı ve makine yükünü yazar.
- **Bitti:** Android nefeste daha az çiziyor; 0.8.8 / 0.8.9 / yeni emülatörde ölçüldü. Bütün sayılar `docs/raporlar/performans.md` sonundaki ekte.
- **Bitti:** birinci denetçi (fark incelemesi). Gerçek hata yok; gösterdiği test boşlukları ve küçük sorunlar kapatıldı.
- **DURDU (kullanım sınırı):** yeni mesaj gelene kadar devam edilmeyecek.

## Sıradaki adım
1. İkinci denetçi: ölçümleri kendisi tekrarlasın, bütün testleri çalıştırsın. Birinci denetçiden SONRA yazılan kısma da baksın:
   `_changed` içindeki `raw` kuralı (videodaki kare ham kalır) ve `_look` içinde durulan karenin sıkıştırılması.
2. Bütün test dosyalarını son hâlde çalıştır. Son düzenlemeden sonra yalnızca `EkranOkuma` ve `YarimKalanlar` (9 test) çalıştı, geçti.
   Arayüz 70, uyum 18 ve çekirdeğin tamamı (o sırada 15) daha önceki bir hâlde geçti. Sunucu testleri hiç çalıştırılmadı.

## Açık
- `test_ag.py` bir kez çalıştı, 2 test kaldı: `test_yarim_inen_dosya_kabul_edilmez`, `test_bozuk_port_hayalet_birakmaz`. O sırada 5642
  başka bir süreçte açıktı, port çakışması olabilir; **doğrulanmadı**, tek başına yeniden çalıştırılmalı.
- Kaynaktan çalışınca tarama belleği 61 MB, hedef 54'tü (exe'de 44, hedef tuttu). Nedeni raporda.
- Android `Mascot.kt`: ölçülen kopya aynı kuralı taşıyordu; repodaki hâl `assembleDebug` ile derlenmedi (sonradan yalnızca yorum değişti).
- `eksikler.md` E-18 satırı güncellenmedi (o dosya eksikler oturumunun).

## Dikkat
- Kaynaktan çalıştırınca bellek ~17 MB fazla görünür: Python 250 KB'lık `maskot.py`'yi derlerken ayırdığını geri vermiyor. exe'de yok.
- Bilgisayar bugün %60–90 yüklü (beş oturum); işlemci yüzdeleri rapordaki sakin ölçümden yüksek çıkar, yalnızca yan yana karşılaştır.
- `main`e birleştirme, sürüm ve yayın yapılmadı.
