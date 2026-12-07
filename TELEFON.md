# Nova Sl telefon uygulaması (Android)

## Bir kez kurulum (2 dakika)
1. Bilgisayarda Nova Sl'yı çalıştır: `./superzeka/superzeka` → panel açılır.
2. Sağ üstte **📱 Telefonu bağla** → **Telefon erişimini aç**. Ekranda QR kod çıkar.
3. Telefon ile bilgisayar **aynı Wi-Fi**'da olsun. Android kamerayla (ya da Google Lens) QR'ı okut, bağlantıyı **Chrome**'da aç.
4. Uygulama açılır ve bilgisayarla eşleşir. Chrome ⋮ menüsü → **Ana ekrana ekle**. Artık ana ekranda Nova Sl simgesi var.

İstersen terminalden de: `./superzeka/superzeka --telefon` (QR terminalde çıkar).

## Kullanım
- **Kadro**: OpenRouter → **Bağlan** → açılan sayfada giriş yap, **Authorize** → çıkan kodu kopyala, uygulamaya yapıştır, **Bağla**.
  Sonra Şef ve havari kartlarına dokun, modeli ara, seç. **⚡ Hızlı kurulum** hepsine önerilen modelleri atar.
- **Sohbet**: isteğini yaz, gönder. Şef'in ilerlemesi canlı görünür. İnternete bağlanma, program kurma, silme gibi işlerde
  **Onay gerekiyor** kartı çıkar: İzin ver / Hepsine izin / Reddet. **Durdur** ile işi kesebilirsin. Biten işin dosyalarına dokunup açabilirsin.
- **Ayarlar**: eşleşmeyi kaldır.

## Güvenlik
- Telefon erişimi kapalı başlar; sen açınca ev ağında 8766 numaralı kapı açılır.
- Sadece QR'ı okutan telefonlar girebilir. QR tek kullanımlık ve 10 dakika geçerli. Her telefon kendi anahtarını alır.
- Panelde **Bağlı telefonlar** listesinden her telefonu tek tıkla çıkarabilirsin. **Erişimi kapat** kapıyı kapatır.
- OpenRouter anahtarı telefona gitmez, bilgisayarda kalır.

## Bağlanamıyorsan
- Telefon ve bilgisayar aynı Wi-Fi'da mı? Misafir ağı ya da "istemci yalıtımı" açık modem cihazların birbirini görmesini engeller.
- Bilgisayarda güvenlik duvarı varsa 8766'ya izin ver: Ubuntu `sudo ufw allow 8766/tcp`, Fedora `sudo firewall-cmd --add-port=8766/tcp`.

## Evden dışarıda kullanmak (isteğe bağlı)
Bilgisayar ve telefona Tailscale kur, aynı hesapla giriş yap; QR yerine Tailscale adresini kullan. Bu adım henüz otomatik değil.
