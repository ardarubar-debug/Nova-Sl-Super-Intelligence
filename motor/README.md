# SÜPERZEKA Motoru v0.2 (Linux)

Yerleşik modelin "eli ayağı". n8n gibi düğüm tabanlı, OpenClaw gibi eklentiyle büyüyen tek iskelet.

## Kurulum
Python 3.10+ ve Linux. Ek bağımlılık yok. İsteğe bağlı: ImageMagick (görsel), Docker (izole kabuk), Playwright (gerçek tarayıcı), pytest (testler).

## Kullanım
    python -m motor dugumler                                   # 33 yeteneği listele
    python -m motor calistir motor/examples/uygulama_paketle.json --calisma ./is
    python -m motor calistir akis.json --onay sil,kur          # onay isteyen adımları onayla
    python -m motor sunucu --port 8765                         # yerleşik model bu API'ye bağlanır
        GET  /dugumler   -> yetenek şemaları (router'ın alet çantası)
        POST /calistir   -> {"akis": {...}, "onay": ["adim_id"]}
    python -m pytest motor/tests -q                            # 12 kararlılık testi

## İskelet
    core.py       Dugum, Param, Risk, Baglam, Kayit (+ eklenti yükleyici)
    workflow.py   DAG iş akışı: paralel katmanlar, {{ şablon }}, kosul, her_biri, tekrar, hata_devam
    gate.py       Etik kapısı: yasak kalıplar, risk eşiği, onay, denetim günlüğü (JSONL)
    sandbox.py    Süreç sınırları: zaman aşımı, bellek, CPU, süreç grubu öldürme, isteğe bağlı Docker
    nodes/        sistem, dosya, web, veri/kontrol, geliştirme/medya/ai
    plugins/      buraya atılan .py dosyası otomatik yeni yetenek olur

## Risk seviyeleri
OKUMA < YAZMA (otomatik izinli) < AG < SISTEM < YIKICI (onay ister). Yasak kalıplar (rm -rf /, fork bombası, mkfs, diske ham yazma, kapatma) her durumda reddedilir.

## Yeni yetenek eklemek
    from motor.core import Dugum, Param, Risk, dugum
    @dugum
    class Benim(Dugum):
        ad = "benim.isim"; kategori = "eklenti"; risk = Risk.OKUMA
        parametreler = [Param("girdi")]
        def calistir(self, b, p): return {"sonuc": p["girdi"]}

## Gömülü kontrol modeli (v0.3)

    ./modeli_indir.sh orta                       # Qwen3-4B Q4 (~2.5 GB) - CPU'da çalışır
    pip install llama-cpp-python
    python -m motor sor "notlar klasörüne merhaba.txt yaz ve zip yap" --model modeller/kontrol.gguf
    python -m motor sunucu --model modeller/kontrol.gguf      # POST /sor {"istek": "..."}
    # Büyük model (GPU / 32 GB Mac): Qwen4-35B-A3B'yi vLLM ya da llama-server ile açıp --uzak ile bağlayın.

Kararlılık kafesi: sıcaklık 0 + sabit tohum, düğüm başına KAPALI JSON şeması (uydurma düğüm/parametre
gramerle imkânsız), motor çalışmadan önce doğrulama + 2 tekrar, mutlak yol engeli, etik kapısı,
çalışma hatasında 1 onarım turu, plan önbelleği, model zararlı isteği 'red' ile geri çevirebilir.

---

## v0.4 · Tek yapı: Odacık (1 Şef + 12 Havari) + Çark (lokal AI) + Motor

```
CİHAZ ─► MOTOR ─► ÇARK (lokal AI) ◄──JSON──► ODACIK [izole alt süreç: ŞEF + H1..H12]
                     │
                     └─► plan ─► MOTOR çekirdeği (düğümler, kapı, sandbox)
```

- **Odacık** (`motor/odacik/`): motor paketinin içinde ama izole. `calisan.py` ayrı bir
  `python -I` sürecinde, boş geçici klasörde, sadece standart kütüphaneyle çalışır.
  Motor kodunu import edemez, motor nesnelerine erişemez, ortamına yalnızca atanmış
  API anahtarlarının değişkenleri geçer. Girdi/çıktı sadece JSON.
- **Şef** görevi böler, havarilere dağıtır (paralel), çıktıları birleştirir ve
  `{cevap, dosyalar, motor_istegi}` döner.
- **Çark** (`motor/cark.py`): motoru yöneten tek parça. Dosyaları `fs.yaz` ile yazdırır,
  `motor_istegi`ni lokal modelle düğüm planına çevirip motora yaptırır. Şef atanmamışsa
  lokal model tek başına çalışır.
- **Hafıza** (`motor/hafiza.py`): her işi SQLite'a yazar.

### Kadroya model atama (13 slot: sef, h1..h12)
Her OpenAI uyumlu API çalışır (OpenAI, OpenRouter, xAI, Gemini OpenAI ucu, vLLM, Ollama...).
Anahtarın kendisi kaydedilmez, sadece ortam değişkeninin adı (`~/.superzeka/odacik.json`).

```bash
export OPENROUTER_API_KEY=...
python -m motor odacik ata sef --url https://openrouter.ai/api/v1 --model-id <model> --anahtar-env OPENROUTER_API_KEY
python -m motor odacik ata h2  --url https://api.openai.com/v1   --model-id <model> --anahtar-env OPENAI_API_KEY --rol "Kodcu"
python -m motor odacik liste
python -m motor odacik bosalt h2
python -m motor yap "istek" --model modeller/kontrol.gguf
```

HTTP (`python -m motor sunucu --model ...`):
`GET /odacik` · `PUT /odacik/h3 {"taban_url","model","anahtar_env","rol"}` · `DELETE /odacik/h3` · `POST /yap {"istek"}`

Varsayılan roller: Şef, H1 Mimar, H2 Kodcu, H3 Test, H4 Araştırmacı, H5 Yazar, H6 Çevirmen,
H7 Veri analisti, H8 Tasarımcı, H9 Kod güvenliği incelemesi, H10 DevOps, H11 Matematik, H12 Eleştirmen.
Roller `--rol` ile değiştirilebilir. Şema: `python araclar/sema_ciz.py`.

## v0.5 — Şef / Havari / Çark döngüsü

```
KULLANICI ─prompt─► ŞEF  (araştırır, ≤12 göreve böler, sıralar, havarilere dağıtır)
                    12 HAVARİ (aynı anda: her biri görevini araştırır → çözüm + dosyalar + motor işi)
                ─► ÇARK KUYRUĞU (Şefin sırasıyla)
                    LOKAL AI kuyruğu motorla TEK TEK yapar
                ─► RAPOR ─► ŞEF değerlendirir
                    eksik varsa → tamamlama işleri tekrar çarka (varsayılan en çok 2 tur)
                ─► ŞEF kullanıcıya geri bildirim
```

Yerel tek modeli birden çok slota atarken aynı anda yığılmasın:
`python -m motor odacik ata h2 --url http://127.0.0.1:8000/v1 --model-id qwen --paralel 1 --zaman-asimi 900`

Her çalışma `calisma/son_rapor.json` yazar (plan, turlar, şef değerlendirmesi).

## v0.6 — Panel + OpenRouter (teknik bilgi gerekmez)

`./superzeka` (ya da `superzeka panel`) tarayıcıda paneli açar:
1. **OpenRouter'a bağlan**: OpenRouter'ın resmi OAuth PKCE akışı. Kullanıcı giriş yapar, onaylar; anahtar
   `~/.superzeka/anahtarlar.json` dosyasına (sadece kullanıcı okuyabilir, 0600) kendiliğinden kaydedilir.
2. **Kadro**: Şef + 12 havari kartı. Karta dokun → OpenRouter'daki tüm modeller içinde ara, ücretsizleri süz,
   fiyatı gör, tıkla seç. Rolü de buradan değiştir. "Hızlı kurulum" tüm slotlara önerilen modelleri koyar.
3. **İstek**: yaz → Şefe gönder → canlı ilerleme → Şefin geri bildirimi → üretilen dosyaları aç.

Güvenlik: panel sadece 127.0.0.1'de dinler; başka sitelerden gelen istekler (Origin) reddedilir;
dosya indirme iş klasörüne hapsedilir; anahtar kadro dosyasına yazılmaz, işçiye sadece ortam değişkeniyle geçer.

## v0.7 — Denetim
Ayrıntı: ../DENETIM_v0.7.md. Panelde onay kutusu ve Durdur düğmesi; sandbox anahtarları gizler; web iç ağa kaçamaz;
genişletilmiş makine koruma kalıpları; çark/odacık bozuk veride çökmez. 107 test.
