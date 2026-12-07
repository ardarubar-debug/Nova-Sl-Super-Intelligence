# Nova Sl telefon uygulaması (Android)

Telefon, bilgisayarındaki Nova Sl motoruna **her yerden** bağlanır: evde, işte, 4G'de. Modem ayarı, port açma,
sabit IP gerekmez. Motor her zaman bilgisayarda çalışır; telefon ona uzaktan talimat verir.

## Bir kez kurulum (2 dakika)
1. Telefona APK'yı kur: https://nova-sl.pages.dev/NovaSl.apk (Android "bilinmeyen kaynak" izni sorarsa izin ver).
2. Bilgisayarda: `superzeka panel --telefon` (ya da panelde **📱 Telefonu bağla** → **Telefon erişimini aç**).
   İlk seferde uzaktan erişim aracı (cloudflared, ~40 MB) kendiliğinden iner. Ekranda QR çıkar.
3. Telefonda Nova Sl'yi aç → **QR kodu okut** → bilgisayardaki QR'ı okut. Bitti.

## Uzaktan erişim nasıl çalışır (sana özel ağ)
- Bilgisayar Cloudflare'e **dışarı doğru şifreli bir tünel** açar (HTTPS). Dışarıdan bilgisayarına kapı açılmaz;
  tünel sadece telefon kapısına bağlıdır, panelin yerel kapısı dışarı açılmaz.
- Tünelden gelen her istek **cihaz anahtarı** ister. Sadece QR'ı okutmuş telefonun anahtarı vardır.
- Tünel adresi motor her yeniden başladığında değişir. Motor yeni adresi **sana özel gizli bir kanala imzalı** bırakır;
  telefon bağlantı koparsa bu kanala bakar, **imzayı doğrular** ve kendiliğinden yeni adrese geçer. İmzası tutmayan
  adrese asla gitmez (kimse telefonunu sahte bir adrese yönlendiremez). İmza sırrı yalnız bilgisayarda ve telefonunda durur.
- Buluşma kanalı varsayılan olarak ntfy.sh'tir; kendi sunucunu kullanmak için `SUPERZEKA_BULUSMA=https://...`.
- Kendi alan adın varsa sabit adresli tünel de olur: Cloudflare Zero Trust'ta tünel oluştur, `~/.superzeka/cihazlar.json`
  içindeki `ayar` bölümüne `tunel_token` ve `tunel_adres` yaz.
- Sadece ev Wi-Fi'ı istiyorsan: `superzeka panel --telefon --sadece-ev` (geri açmak için `--her-yerden`), ya da paneldeki düğme.

## Kullanım
- **Kadro**: OpenRouter → **Bağlan** → açılan sayfada giriş yap, **Authorize** → çıkan kodu kopyala, uygulamaya yapıştır, **Bağla**.
  Sonra Şef ve havari kartlarına dokun, modeli ara, seç. **⚡ Hızlı kurulum** hepsine önerilen modelleri atar.
- **Sohbet**: isteğini yaz, gönder. Şef'in ilerlemesi canlı görünür. İnternete bağlanma, program kurma, silme gibi işlerde
  **Onay gerekiyor** kartı çıkar: İzin ver / Hepsine izin / Reddet. **Durdur** ile işi kesebilirsin.
- **Ayarlar**: eşleşmeyi kaldır.

## Güvenlik
- Telefon erişimi kapalı başlar; sen açınca açılır. **Erişimi kapat** tüneli de kapatır.
- QR tek kullanımlık ve 10 dakika geçerli. Her telefon kendi anahtarını alır; anahtar bilgisayarda sadece özet (sha256) olarak durur.
- Panelde **Bağlı telefonlar** listesinden her telefonu tek tıkla çıkarabilirsin.
- OpenRouter anahtarı telefona gitmez, bilgisayarda kalır.
- Tehlikeli işler (silme, program kurma, internete çıkma) her zaman senin onayını ister.

## Bağlanamıyorsan
- Bilgisayar açık ve `superzeka` çalışıyor mu? Bilgisayar uykuya geçerse telefon ulaşamaz.
- Paneldeki telefon penceresinde "Uzaktan erişim açık" yazıyor mu? Hata yazıyorsa bilgisayarın internetini kontrol et.
- Eski bir QR ile eşleştiysen (uzaktan erişimden önce), QR'ı bir kez yeniden okut.
