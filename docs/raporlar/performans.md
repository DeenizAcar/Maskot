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
