# Nova Sl: Super Intelligence

🌐 **Web sitesi / Website:** https://nova-sl.pages.dev/ · 🤖 **APK:** https://nova-sl.pages.dev/NovaSl.apk


<p align="center"><img src="motor/arayuz/mobil/ikon-192.png" width="96" alt="Nova Sl"></p>

**Nova Sl**, bir isteği alıp onu yapay zekâ ekibine bölen, sonucu bilgisayarında gerçek araçlarla **kendisi inşa eden** açık kaynak bir orkestrasyon motorudur. Linux'ta çalışır; telefondan (Android) da kullanılabilir.

```
istek → ŞEF (araştırır, ≤12 göreve böler, sıralar)
      → 12 HAVARİ paralel çalışır (her slota istediğin model)
      → ÇARK (lokal AI) sırayla MOTOR'u sürer: dosya, komut, web, paketleme
      → ŞEF değerlendirir, eksik varsa tamamlatır (en çok 2 tur) → sana rapor
```

![Şema](docs/sema.png)

## Özellikler
- **1 Şef + 12 Havari**: her slota OpenRouter'daki 400+ modelden istediğini seç (Claude, GPT, Gemini, DeepSeek, Qwen…), istediğin an değiştir.
- **Tek tıkla OpenRouter bağlantısı**: API anahtarı kopyalamak yok.
- **Motor**: 33 düğüm (dosya, sistem, web, veri, geliştirme), n8n tarzı akışlar, eklenti desteği.
- **Makine koruması**: tehlikeli komutlar (ör. `rm -rf /`) engellenir; internete çıkmak, program kurmak, dosya silmek senin iznini ister.
- **İzole havariler**: modeller ayrı süreçte çalışır, motora dokunamaz; motoru yalnızca çark sürer.
- **Telefon uygulaması (Android)**: QR ile eşleş, **her yerden** motora talimat ver, kadroyu yönet, izin ver, dosyaları aç.
- **Gömülü lokal AI (llama.cpp)**: kurulumla gelir; kurulum sonunda model seçip indirirsin (Qwen3 0.6B / 1.7B / 4B / 8B). Sonradan panelde, telefonda ya da `superzeka model` ile değiştir.
- **Panel**: tarayıcıda sade, Türkçe arayüz.

## Kurulum (Linux)
Tek satır (git gerekmez):

```bash
curl -fsSL https://nova-sl.pages.dev/kur.sh | bash
```

Ya da elle (gerekenler: Python 3.10+, `python3-venv`, git):

```bash
git clone https://github.com/ardarubar-debug/Nova-Sl-Super-Intelligence.git
cd Nova-Sl-Super-Intelligence
./kur.sh            # motor + gömülü llama motoru, sonunda model seçme menüsü
# ./kur.sh --model orta   # menü sormadan önerilen modeli indir
superzeka           # paneli açar: http://localhost:8765
```

`superzeka` bulunamazsa: `export PATH="$HOME/.local/bin:$PATH"`

Lokal model sonradan: `superzeka model` (menü) · `superzeka model liste` · `superzeka model dene`

## Kullanım
1. Panelde **OpenRouter'a bağlan**.
2. **Hızlı kurulum** ile tüm slotlara önerilen modelleri ata (ya da tek tek seç).
3. İsteğini yaz: “Bana basit bir kişisel web sitesi yap”.
4. Çıkan dosyalar `~/SuperZeka/isler/<id>` altına düşer.

Komut satırı:
```bash
superzeka yap "2 üzeri 20'yi hesaplayan bir python betiği yaz ve çalıştır"
superzeka odacik liste
superzeka dugumler
```

## Telefon uygulaması (Android APK)
1. Telefondan **https://nova-sl.pages.dev/NovaSl.apk** adresini aç, APK iner. (Aynı dosya [Sürümler](https://github.com/ardarubar-debug/Nova-Sl-Super-Intelligence/releases) sayfasında da bulunur.)
2. Dosyaya dokun. Android “bilinmeyen kaynak” izni sorarsa Chrome'a (ya da Dosyalar'a) izin ver, **Yükle**'ye bas.
3. Bilgisayarda: `superzeka panel --telefon`, panelde **📱 Telefonu bağla**.
4. Telefonda Nova Sl'yi aç, **QR kodu okut**'a bas, ekrandaki QR'ı okut.

**Her yerden çalışır** (evde, 4G'de): bilgisayar sana özel, şifreli bir tünel açar; sadece eşleşmiş telefonun girebilir, tünel adresi değişse de uygulama imzalı yeni adresi kendisi bulur. Modem ayarı gerekmez. Ayrıntılar: [TELEFON.md](TELEFON.md)

APK kaynağı `android/` klasöründe; her sürümde GitHub Actions tarafından derlenir. Not: varsayılan imza anahtarı (`android/imza/topluluk.p12`) herkese açıktır; yalnız nova-sl.pages.dev ya da bu deponun Sürümler sayfasından indir. Kendi çatalında `NOVA_KEYSTORE` ile kendi anahtarını kullanabilirsin.

## Güvenlik
- OpenRouter anahtarı `~/.superzeka/anahtarlar.json` içinde (izin 0600), hiçbir yere gönderilmez.
- Telefon cihaz anahtarları özetlenmiş (sha256) saklanır; panelden iptal edilebilir.
- Denetim notları: [DENETIM_v0.7.md](DENETIM_v0.7.md)

## Bilinen sınırlar
- Şimdilik yalnız Linux (macOS, Windows sırada).
- Kabuk komutları dosya sisteminde tam hapsedilmedi (bubblewrap planlanıyor).
- Telefonda ev dışı erişim için Tailscale gibi bir VPN gerekir.
- Erken sürüm: hatalar olabilir, issue açmaktan çekinme.

## Testler
```bash
pip install pytest . && python -m pytest motor/tests -q
```

## English
Nova Sl is an open-source AI orchestration engine for Linux: a chief model splits your request into up to 12 tasks, 12 worker models (any OpenRouter model per slot) solve them in parallel, and a local model drives a tool "motor" to actually build the result on your machine, with a safety gate and approval prompts. Includes a web panel and an Android phone app (PWA). Install: `./kur.sh && superzeka`. UI is in Turkish.

## Lisans
MIT. `motor/_ucuncu/qrcode` BSD lisanslıdır.
