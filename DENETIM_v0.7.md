# SÜPERZEKA Motoru — Denetim Raporu v0.7 (2026-12-07)

Kapsam: çekirdek, iş akışı, makine koruma kapısı, sandbox, 33 düğüm, beyin (lokal AI), çark, odacık işçisi, hafıza, panel.
Sonuç: 107 otomatik test geçiyor (önce 35). Gerçek lokal model regresyonu ayrıca çalıştırıldı.

## Bulunan ve düzeltilen eksikler

### Güvenlik (bilgisayarı koruma)
| # | Sorun | Düzeltme |
|---|---|---|
| 1 | Modelin çalıştırdığı komutlar tüm ortam değişkenlerini görüyordu (API anahtarları dahil) | Sandbox, KEY/TOKEN/SECRET/PASSWORD… içeren değişkenleri ve OpenRouter anahtarını komutlara geçirmez |
| 2 | `rm -rf ~`, `rm -fr /*`, `rm -r -f /`, `--no-preserve-root`, `chmod -R /`, `find / -delete`, `wipefs`… yakalanmıyordu | Koruma kalıpları genişletildi; onay verilse bile reddedilir |
| 3 | `echo x > /etc/...`, `tee`, `mv/cp` ile çalışma alanı dışına yazma "YAZMA" sayılıp sorgusuz geçiyordu | Alan dışına yazma/taşıma/`sed -i` = YIKICI → onay ister |
| 4 | `FOO=1 rm`, `env rm`, `bash -c "..."` ile risk gizlenebiliyordu | Önek ve iç komut çözülür |
| 5 | Web: DNS ya da yönlendirme ile iç ağa (127.x, 169.254.169.254, ::1) kaçış | Ad çözülüp tüm IP'ler denetlenir; yönlendirmeler de denetlenir; tarayıcı düğümünde de |
| 6 | `git -c core.sshCommand=…`, `--upload-pack`, `ext::` ile komut çalıştırma | Bu argümanlar engellendi |
| 7 | ImageMagick `@dosya` ile dosya okutma | Engellendi; `magick` (IM7) desteği |
| 8 | `ai.noron` herhangi bir ortam değişkenini dışarı gönderebiliyordu | Sadece `..._KEY` / `..._TOKEN` adları |
| 9 | Zip bombası, arşivin kendini içine alması | Açılmış boyut sınırı (8 GB), hedef arşiv atlanır, bağlantılar atlanır |
| 10 | `~` ve Windows yolları (`C:/`, `\\sunucu`) plan doğrulamasından geçiyordu | Reddedilir |
| 11 | Alt akış kendi varsayılan kapısıyla çalışıyordu | Üst akışın kapısından ve durdurma düğmesinden geçer, en çok 5 derinlik |

### Kararlılık
| # | Sorun | Düzeltme |
|---|---|---|
| 12 | Odacık zaman aşımında çark çöküyordu | Yakalanır, rapora yazılır |
| 13 | Odacıktan bozuk veri (liste yerine metin, eksik alan) gelince çöküş | Her alan temizlenir |
| 14 | Başarısız plan önbellekte kalıp aynı hatayı tekrarlıyordu | Başarısız plan önbellekten silinir; önbellek atomik yazılır, 2000 kayıtla sınırlı, bozuksa açılışı engellemez |
| 15 | Kapı günlüğü paralel adımlarda karışabilirdi | Kilitli yazım |
| 16 | Hafıza (SQLite) panel iş parçacığında kilitsiz | Kilit + WAL; FTS5 yoksa düz arama; hafıza hatası işi bozmaz |
| 17 | UTF-8 olmayan program çıktısı adımı çökertiyordu | Güvenli çözme |
| 18 | Olmayan program → çirkin hata | Kod 127, "bulunamadı" |
| 19 | Tek parça pakette `kod.test` / `kod.derle` sistemdeki `python3`'ü arıyordu | Paketin kendi Python'u kullanılır |
| 20 | Son denemeden sonra gereksiz bekleme; sınırsız `tekrar` | En çok 10 deneme, son denemeden sonra beklemez |
| 21 | Geçersiz akış JSON'u anlaşılmaz hata | "her adımda id ve dugum olmalı" gibi açık mesaj |
| 22 | `web.indir` dosyayı belleğe alıyor, yarım dosya bırakabiliyordu | Akışla diske, 4 GB sınırı, yarım dosya kalmaz |
| 23 | Windows'ta sandbox açılmıyordu (`resource` yok) | Windows'ta zaman aşımı ile çalışır |

### Kullanıcı deneyimi (panel)
| # | Eksik | Tamamlanan |
|---|---|---|
| 24 | Onay gereken adımda (internet, program kurma, silme) panel takılıyordu | Panelde **Onay gerekiyor** kutusu: İzin ver / Bu iş için hepsine / Reddet (15 dk cevap yoksa ret) |
| 25 | Uzun işi durdurmanın yolu yoktu | **Durdur** düğmesi: odacık sürecini de öldürür, yeni adım başlamaz |
| 26 | OpenRouter hataları belirsizdi, boşuna 3 kez deniyordu | 401/402/403/404 anında ve Türkçe: "kredi yetersiz", "anahtar geçersiz", "model bulunamadı" |
| 27 | Odacık neden başarısız oldu görünmüyordu | Neden kullanıcıya ve canlı kayda yazılır |
| 28 | Terminalde `yap` onay gereken adımda duruyordu | Terminalde anında sorar (e/H) |

## Bilinen sınırlar (dürüst liste)
- Kabuk komutları dosya sistemi seviyesinde tam hapsedilmiyor: koruma, risk analizi + onay + kalıplarla. Tam hapis için Docker modu var (`docker_imaj`); Linux'ta bubblewrap ile otomatik hapis sonraki adım.
- macOS, Windows, Android, iOS adaptörleri henüz yok (Linux önce).
- x86_64 tek parça paket bu ortamda çalıştırılamadı (sunucu ARM).
- Gerçek OpenRouter hesabıyla giriş henüz senin hesabınla denenmedi.
- 4B lokal model basit motor işlerinde iyi; karmaşık planlarda zayıf. Şef/havariler için güçlü API modelleri gerekli.
