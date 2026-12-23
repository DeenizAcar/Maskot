# Maskot 0.8.9: genel özet

23.12.2026. İstek: "zorla test et, optimize et, eksikleri bul, yenilik düşün."

## Sonuç
- **Onlarca hata bulundu ve düzeltildi:** ağda 28, arayüzde 28, sunucuda 28, ayrıca Android'de 14 başlık. Dosya kaybettiren ya da
  maskotu öldüren hataların hepsi bunların içinde.
- **Hafifledi:** boşta işlemci 3,4 kat, "Claude" taramasıyla 5,4 kat azaldı. exe 35 MB'tan 16 MB'a indi. **100 kat olmadı**, tarama
  açıkken bellek arttı; sayılar [performans.md](performans.md) içinde.
- **Artık test var:** PC, uyum ve sunucu için 193 test.
- **Sunucu düzeltmeleri canlıda değil**, onayını bekliyor.

## Test durumu
| Ne | Sonuç | Komut |
|---|---|---|
| Çizim, döngü, fizik | 13/13 | `py testler\test_cekirdek.py` |
| Ağ ve güvenlik | 50/50 | `py testler\test_ag.py` |
| Arayüz ve sahne | 70/70 (0.8.8'de alt denemelerle birlikte 66 hata) | `py -m unittest testler.test_arayuz` |
| PC ↔ Android uyumu | 18/18 | `py testler\test_uyum.py` |
| Sunucu | 42/42 (0.8.8'de 12) | `node testler\test_sunucu.mjs` |
| Eski sürümlerle konuşma (0.4, 0.7, 0.8.8) | sorunsuz | elle |
| Android emülatör | kişi, dosya, çift geliş, mesaj, eve dönüş çalıştı; çökme yok | elle |

`test_cekirdek.py` zamana bağlı: bilgisayar çok meşgulken yanlışlıkla kalabilir, o zaman tek başına yeniden çalıştır.

## Raporlar
1. [hata-listesi.md](hata-listesi.md): bulunan her hata ve durumu
2. [performans.md](performans.md): önce/sonra ölçümleri
3. [eksikler.md](eksikler.md): denenemeyenler, sınırlar, kararını bekleyenler
4. [yenilik-onerileri.md](yenilik-onerileri.md): 26 fikir, seçmen için
5. [ham-sunucu.md](ham-sunucu.md): sunucunun ayrıntılı teknik raporu
