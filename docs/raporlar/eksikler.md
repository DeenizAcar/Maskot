# Eksikler ve bilinen sınırlar (0.8.9)

23.12.2026. Hata değil; henüz yapılmamış ya da denenmemiş şeyler. Üsttekiler daha önemli.

## Senin kararını bekleyenler
| No | Ne | Neden önemli |
|---|---|---|
| E-01 | **Sunucu yayını** (`wrangler deploy`) | 28 sunucu düzeltmesi hazır ama canlıda değil. En önemlisi: eşleşme kodları şu an sınırsız denenebiliyor, yabancı biri arkadaş listesine girebilir. Yayınlanınca eski sürümler de çalışmaya devam eder; bağlantılar bir kez kopup 1 dakika içinde geri gelir |
| E-02 | **0.8.9'u yayınlamak** (GitHub Release) | exe ve APK `dist/0.8.9/` içinde hazır |
| E-03 | Otomatik güncelleme çalışmıyor | Repo gizli olduğu için program yeni sürümü göremiyor. Çözüm: yenilik önerileri Y-01 |
| E-04 | İmza anahtarının yedeği | `android/maskot-release.jks` kaybolursa telefondaki uygulama bir daha güncellenemez. Yedeğin var mı bilmiyorum |

## Denenemeyenler
| No | Ne | Durum |
|---|---|---|
| E-05 | Gerçek telefon | Android yalnızca emülatörde denendi: kişi ekleme, dosya alma, çift geliş, mesaj, eve dönüş. Pil ölçülmedi |
| E-06 | Telefonda internet üzerinden gidiş | Canlı sunucuya deneme yollamamak için yapılmadı; telefonun internet kodu derleniyor ama bu sürümde çalışırken görülmedi |
| E-07 | İki ayrı bilgisayar, gerçek ağ | Hepsi aynı bilgisayarda iki kopyayla denendi |
| E-08 | "Yeni proje" sahnesi | GitHub'da gerçekten repo açtığı için baştan sona çalıştırılmadı |
| E-09 | Eski sürümlerle uyum | 0.8.9, 0.4 / 0.7 / 0.8.8 ile denendi, sorunsuz. 0.2 ve 0.3 yalnızca 0.8.8 ile denenmişti |

## Programda eksik olanlar
| No | Ne | Emek |
|---|---|---|
| E-10 | Çevrimdışı arkadaşa mesaj bekletilmiyor, geri sekiyor | orta |
| E-11 | İnternetten dosya sınırı 95 MB; kopan aktarım kaldığı yerden sürmüyor | orta |
| E-12 | Yolda giden gönderim iptal edilemiyor | orta |
| E-13 | Aynı anda en fazla iki yön var (sağ, sol); üçüncü kişiye dosya atmak için ayar değiştirmek gerekiyor | küçük |
| E-14 | Dosyalar yolda şifreli ama sunucuda bekleyen dosyayı sunucunun sahibi okuyabilir | büyük |
| E-15 | Aynı ağda doğrudan giden dosya **şifresiz**; okul gibi ortak ağda dinlenebilir. Gelen de yalnızca IP adresine göre tanınıyor | büyük |
| E-16 | exe imzasız: Windows ilk açılışta "tanınmayan uygulama" uyarısı verebilir | sertifika ücretli |
| E-17 | Kendi PNG aksesuarların arkadaşında görünmüyor, telefonda yok | orta |
| E-18 | "Claude" taraması açıkken bellek 85 MB | orta |
| E-19 | Yalnızca Türkçe | orta |
| E-20 | Ekran okuyucu (görme engelliler için) desteği denenmedi | orta |
| E-21 | Sunucunun günlük sınırı herkes için ortak; kötü niyetli biri bir günlüğüne doldurabilir | orta, ya da ücretli plan |
