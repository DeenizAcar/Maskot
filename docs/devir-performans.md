# Devir notu: performans oturumu

Dal: `claude/rapor-performans-376aab` (main'den, 0.8.9). Görev: `docs/raporlar/performans.md` içindeki açık işler.

## Şu anki durum (23.12.2026)
- **Bitti:** `ScreenReader` artık iki tam ekran görüntüsü tutmuyor. Görüntü yalnızca bakarken var; önceki görüntü 256x32'lik
  kareler hâlinde sıkıştırılmış duruyor. Yazı bulma sonucu aynı (rastgele ekranlarla ham karşılaştırma testi eklendi).
- **Bitti:** açılışta geçici klasördeki bütün dosyalara bakılmıyor, yalnızca `maskot_` ile başlayanlara.
- **Bitti:** `testler/olcum.py --tur N --surum ad=yol --surum ad=yol` sürümleri dönüşümlü ölçüp ortancayı ve makine yükünü yazar.
- **Sırada:** Android ölçümü (dururken, ekran kapalı), son dönüşümlü ölçüm, rapor, iki subagent denetimi.

## Dikkat
- Kaynaktan çalıştırınca bellek ~17 MB fazla görünür: Python 250 KB'lık `maskot.py`'yi derlerken ayırdığını geri vermiyor. exe'de yok.
- Bilgisayar bugün %60–90 yüklü (beş oturum); işlemci yüzdeleri rapordaki sakin ölçümden yüksek çıkar, yalnızca yan yana karşılaştır.
- `main`e birleştirme, sürüm ve yayın yapılmadı.
