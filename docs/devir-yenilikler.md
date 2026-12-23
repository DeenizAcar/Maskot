# Devir notu: yenilikler oturumu

Dal: `claude/rapor-yenilikler-13ce37`. Görev: `docs/raporlar/yenilik-onerileri.md` içindeki sunucu gerektirmeyen öneriler.

## Düzen
- PC: hepsi `maskot.py` sonundaki **yenilikler** bölümünde (`Extras`, `ExtraPage`...). Geri kalan koda yalnızca `self.extras...`
  çağrıları eklendi. Ayarlar `EXTRA_DEFAULTS` içinde; Ayarlar penceresinde "Ekstra" sekmesi.
- Maskota eklenen çizimler tek kapıdan geçer: `Extras.look(m)` → pozun son alanı → `extra_art`.
- Testler: `py -m unittest testler.test_yenilik`.

## Durum
- Y-03, Y-05, Y-22 bitti (PC).
- Y-22 gerçek Claude Code 2.1.323 ile: aynı komut `SessionStart` olayında çalıştı; `Stop` olayı denenemedi
  (bilgisayardaki `claude` komutunun girişinin süresi dolmuş). `Stop` ve `Notification` yalnızca örnek veriyle sınandı.

## Sırada
- Grup 1'in Android'i ve subagent denetimi.
