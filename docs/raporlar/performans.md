# Performans raporu: 0.8.8 → 0.8.9

23.12.2026, sakin bilgisayarda (ölçüm öncesi işlemci yükü %3), eski ve yeni sırayla ölçüldü. Yüzdeler **tek çekirdeğe** göre.

## Dürüst özet
"100 kat" olmadı. Boştaki işlemci kullanımı **3,4 kat**, "Claude" taramasıyla **5,4 kat**, maskot gezmedeyken **15 kat** azaldı.
Zaten küçük olan bir yükü daha da küçültmek 100 kat gibi sayılar vermiyor; kalan payın çoğu Windows'un ve Python'un kendi işi.
Bir şey de kötüleşti: tarama açıkken **bellek 54 → 85 MB** oldu (karşılaştırma için iki ekran görüntüsü tutuluyor).

## PC, kaynak koddan

| Durum | 0.8.8 | 0.8.9 | Kazanç |
|---|---|---|---|
| Boşta, işlemci | %4,1 | %1,2 | 3,4 kat |
| Boşta, "Claude" taraması açık | %12,5 | %2,3 | 5,4 kat |
| Yürürken | %5,3 | %2,2 | 2,4 kat |
| Maskot arkadaştayken | %2,0 | %0,14 | 15 kat |
| Saniyede uyanma (pil) | 1.705 | 135 | 13 kat |
| Açılışta harcanan işlemci | 1,20 sn | 0,69 sn | 1,7 kat |
| Bellek, tarama kapalı | 48,5 MB | 48,3 MB | aynı |
| Bellek, tarama açık | 54 MB | 85 MB | **daha kötü** |

## Derlenmiş exe

| | 0.8.8 | 0.8.9 |
|---|---|---|
| Dosya boyutu | 35,4 MB | **15,7 MB** |
| Açılışta harcanan işlemci | 2,5 sn | 1,2 sn |
| Boşta, işlemci | %4,0 | %1,9 |
| Tarama açık, işlemci | %10,9 | %2,7 |
| Bellek, tarama kapalı / açık | 43 / 47 MB | 34 / 70 MB |

Exe ölçümünde iki sürüm aynı anda çalıştı; yukarıdaki tablo daha güvenilir.

## Ne değişti
- **Çizim:** maskot her karede 19 ayrı parçayla çiziliyordu. Şimdi her pozun resmi bir kez hazırlanıp tek çağrıyla gösteriliyor.
- **Döngü:** hareket yokken saniyede 60 yerine yaklaşık 9 kez uyanıyor; tutunca hemen hızlanıyor.
- **Hız gerçek zamana bağlı:** yük altında fırlatma 14 kareden 60 kareye çıktı (daha önceki ölçüm). Yan etkisi: maskot
  tasarlandığı hızda, yani **alıştığından biraz hızlı** hareket ediyor.
- **"Claude" taraması:** bütün ekranı okumak yerine yalnızca değişen yeri okuyor.
- **Exe:** programın kullanmadığı paketler (numpy gibi) dışarıda kaldı. Sürükle-bırak, yazı tanıma, https, ses, Windows arayüz
  denetimi, renk seçici, zip ve internet bağlantısı küçük exe'de tek tek denendi, sekizi de çalışıyor.

## Android
- Maskot dururken saniyede 60 yerine 10 kez çalışıyor; ekran kapalıyken döngü ve arkadaş yoklaması duruyor.
- Görünüm değişmediyse yeniden çizilmiyor. Emülatörde dururken işlemci **%3,6**.
- Eski sürümle yan yana ölçüm ve gerçek telefonda pil ölçümü **yapılmadı**.

## Yeniden ölçmek için
```powershell
py testler\olcum.py --sure 12
```
Eski bir sürüm için `--kaynak yol\maskot.py`, derlenmiş program için `--exe yol\Maskot.exe`.

---

# Ek: 0.8.9 sonrası (23.12.2026, dal `claude/rapor-performans-376aab`)

Bu ölçümler **meşgul bilgisayarda** yapıldı (beş oturum, emülatör, Blender; makine yükü %46–100). İşlemci yüzdeleri yukarıdaki
sakin ölçümden yüksektir; yukarıdakiyle değil, yalnızca kendi satırındaki sürümlerle karşılaştır. Ekran 4480x1445 (iki monitör).

## "Claude" taraması açıkken
Tarama yükü o an ekranda ne değiştiğine bağlı. Bu yüzden 0.8.9 ile yeni hâl **aynı anda, aynı ekrana** baktı: 4 tur, 16'şar sn, ortanca.

| | 0.8.9 | yeni |
|---|---|---|
| exe, bellek | 68,7 MB | **44,1 MB** |
| exe, işlemci | %13,8 | %12,0 |
| exe, tarama anındaki en yüksek bellek (paylaşılan dahil) | 173 MB | 143 MB |
| Kaynaktan, bellek | 83,7 MB | **60,9 MB** |
| Kaynaktan, işlemci | %6,1 | %6,2 |
| Kaynaktan, en yüksek bellek (paylaşılan dahil) | 179 MB | 157 MB |

- **exe'de hedef tuttu:** 0.8.8 aynı gün 46,5 MB ölçüldü (dönüşümlü, 4 tur).
- **Kaynaktan çalıştırınca hedef (54 MB) tutmadı: 61 MB.** 0.8.8 aynı gün 52,6 MB. Önceden derlenmiş `.pyc` ile tek ölçümde yeni hâl
  42,4 MB çıktı; farkın çoğu Python'un `maskot.py`'yi derlerken ayırıp geri vermediği bellek. Kullanıcının çalıştırdığı exe'de bu yok.
- **İşlemci kazancı korundu, artmadı.** Fark ölçüm oynaması kadar. Yalnızca karşılaştırma adımı, ekran hiç değişmezken eskisinden
  pahalı (yüklü makinede bakış başına 5 → 12 ms); 4 sn'de bir çalıştığı için toplamda görünmüyor.

## Maskot kendi hâlindeyken (dönüşümlü, 4 tur, ortanca)
| | 0.8.8 | 0.8.9 | yeni |
|---|---|---|---|
| exe, işlemci | %12,2 | %2,9 | %2,4 |
| exe, bellek | 43,2 MB | 33,6 MB | 33,3 MB |
| exe, açılışta işlemci | 2,80 sn | 1,38 sn | 1,35 sn |
| Kaynaktan, işlemci | %9,0 | %1,4 | %1,5 |
| Kaynaktan, açılışta işlemci | 1,56 sn | 1,39 sn | 1,34 sn |

0.8.9 ile yeni arasındaki farklar ölçüm oynaması içinde: **boşta yük değişmedi.**

## Ne değişti
- **Tarama:** iki tam ekran görüntüsü (26 MB) artık tutulmuyor. Görüntü yalnızca bakarken var; öncekisi 256x32'lik kareler hâlinde
  sıkıştırılmış duruyor (genelde 1–3 MB, bütün ekran videoyken en çok ~13 MB). Bağımsız denetçi eski ve yeni kodu 19.588 taramada
  karşılaştırdı, sonuç hep aynıydı. Bu denetim, videodaki kareleri ham tutan son düzenlemeden önceydi.
- **Açılış:** geçici klasördeki bütün dosyalara değil, yalnızca `maskot_` ile başlayanlara bakılıyor. Bu bilgisayarda (~4.000 dosya)
  o adım 84 ms sürüyordu; toplam açılış süresinde belirgin bir fark ölçülmedi.
- **Dokunulmayanlar:** maskot tam dururken yük zaten %0,3, yürürken %2,3 (tek ölçüm). Kalanı pencereyi göstermek ve Tk'nın kendi işi;
  kayda değer bir kazanç bulunmadı.

## Android (emülatör, imzasız sürüm derlemesi, ağ kapalı, 4 tur, ortanca)
| | 0.8.8 | 0.8.9 | yeni |
|---|---|---|---|
| Dururken, işlemci | %18,6 | %5,0 | %3,7 |
| Dururken, saniyede çizim | 12,3 | 8,3 | 6,8 |
| Serbest gezerken, işlemci | %44,7 | %11,6 | %9,9 |
| Ekran kapalı, işlemci | %4,9 | %0,1 | %0,1 |

- 0.8.8'in ilk turunda maskot hiç çizilmedi; dururken ve gezerken o tur sayılmadı (3 tur).
- Makine yükü %100'dü, turlar arasında oynama büyük. 0.8.8'e göre kazanç açık; 0.8.9 → yeni farkında güvenilir olan çizim sayısı.
- Yeni: nefes alırken yarım piksel yerine bir piksel oynayınca yeniden çiziliyor. Ekran kapalıyken gereksiz iş kalmamış.
- **Gerçek telefonda pil ölçümü yapılmadı** (telefon yok).

## Sürümleri yan yana ölçmek için
```powershell
py testler\olcum.py --tur 4 --sure 14 --surum eski=yol\eski.py --surum yeni=maskot.py
```
