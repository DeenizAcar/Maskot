# Eksikler ve bilinen sınırlar (0.8.9)

23.12.2026. Hata değil; henüz yapılmamış ya da denenmemiş şeyler. Üsttekiler daha önemli.

## Senin kararını bekleyenler
| No | Ne | Neden önemli |
|---|---|---|
| E-01 | ~~Sunucu yayını~~ | 23.12.2026'da yayınlandı |
| E-02 | ~~0.8.9'u yayınlamak~~ | 23.12.2026'da yayınlandı |
| E-03 | ~~Otomatik güncelleme çalışmıyor~~ | Repo 23.12.2026'da herkese açıldı; 0.8.8'in 0.8.9'u bulup indirdiği denendi |
| E-04 | İmza anahtarının yedeği | **Senin yapman gereken:** `android/maskot-release.jks` ve `android/keystore.properties` dosyalarını bir USB belleğe ya da parola yöneticisine kopyala. Kaybolursa telefondaki uygulama bir daha güncellenemez (kaldırıp yeniden kurmak gerekir, ayarlar silinir). Bu dosyalar repoya konmaz |

## Denenmemiş olanlar: son durum
| No | Ne | Durum |
|---|---|---|
| E-05 | Gerçek telefon | **Senin yapman gereken:** yeni APK'yı telefona kur; bir gün açık bırakıp Ayarlar > Pil'den kullanımına bak, bir dosya gönderip al, TalkBack'i açıp maskota çift dokun. Şimdiye kadar yalnızca emülatörde denendi |
| E-06 | Telefonda internet üzerinden gidiş | **Denendi, çalışıyor** (emülatör + yerel sunucu, canlı sunucuya istek yok): kodla eşleşme, yanlış kodda uyarı, PC → telefon ve telefon → PC dosya (içerik aynı), mesaj, eve dönüş, bağlantı kopukken yola çıkan maskotun bağlanınca gelmesi. Denemede adres yerel sunucuya çevrildiği için şifreli (TLS) bağlantı kısmı çalışmadı; o kod değişmedi |
| E-07 | İki ayrı bilgisayar, gerçek ağ | **Kısmen:** üç kopya, bilgisayarın gerçek ağ adresiyle denendi (30 MB dosya, menüden üçüncü kişiye gönderme, mesaj, kapanan kopyanın çevrimdışı görünmesi); sorunsuz. İkinci bir bilgisayar olmadığı için Wi-Fi ve Windows güvenlik duvarı denenemedi |
| E-08 | "Yeni proje" sahnesi | **Baştan sona denendi**, sahte Chrome / GitHub / GitHub Desktop / Claude ile (`testler/test_yeni_proje.py`, 11 senaryo: ad doluysa, özel repo seçiliyse, yazı başka yere giderse, giriş yoksa, klon inmezse, yarıda durdurulursa…). Gerçek repo açılmadı; o programların düğme adları değişirse bunu test göremez |
| E-09 | Eski sürümlerle uyum | **Denendi:** 0.2 ve 0.3 exe'lerinin kendi koduyla iki yönde dosya, eve dönüş, çevrimiçi görünme ve mesaj; sorunsuz. Yeni `own_hat` alanını eski sürüm yok sayıyor. 0.4 / 0.7 / 0.8.8 önceden denenmişti |

## Programda eksik olanlar
| No | Ne | Emek |
|---|---|---|
| E-10 | Çevrimdışı arkadaşa mesaj bekletilmiyor, geri sekiyor | orta |
| E-11 | İnternetten dosya sınırı 95 MB; kopan aktarım kaldığı yerden sürmüyor | orta |
| E-12 | Yolda giden gönderim iptal edilemiyor | orta |
| E-13 | ~~Üçüncü kişiye dosya atmak için ayar değiştirmek gerekiyor~~ | **Yapıldı.** PC: ağzında dosya olan maskota sağ tık → kişi seç; ayarlarda "Dosya ver…" ve "Gönder…". Telefon: maskota basılı tut ya da ayarlarda "Gönder…". Sağ ve sol kenar aynen duruyor |
| E-14 | Dosyalar yolda şifreli ama sunucuda bekleyen dosyayı sunucunun sahibi okuyabilir | büyük |
| E-15 | Aynı ağda doğrudan giden dosya **şifresiz**; okul gibi ortak ağda dinlenebilir. Gelen de yalnızca IP adresine göre tanınıyor | büyük |
| E-16 | exe imzasız: Windows ilk açılışta "tanınmayan uygulama" uyarısı verebilir | sertifika ücretli |
| E-17 | ~~Kendi PNG aksesuarların arkadaşında görünmüyor~~ | **Yapıldı.** Ayarlar > Görünüm'den açılır, varsayılan kapalı. Arkadaşının PC'sinde ve telefonunda görünür. Telefonda kendi PNG'ni seçmek hâlâ yok |
| E-18 | "Claude" taraması açıkken bellek 85 MB | orta |
| E-19 | Yalnızca Türkçe | orta |
| E-20 | ~~Ekran okuyucu desteği denenmedi~~ | **Yapıldı, bir kısmı denenmedi.** PC'de bütün denetimlerin adı, türü ve değeri Windows'a bildiriliyor; her şey klavyeyle yapılıyor. Telefonda düğmelerin ve maskotun adı var. Bilgiler UI Automation ve uiautomator ile okundu; Ekran Okuyucusu, NVDA ve TalkBack sesli olarak dinlenmedi |
| E-21 | Sunucunun günlük sınırı herkes için ortak; kötü niyetli biri bir günlüğüne doldurabilir | orta, ya da ücretli plan |
