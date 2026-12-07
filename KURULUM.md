# SÜPERZEKA kurulum

1. Zip'i aç, klasöre gir.
2. `./kur.sh yerel`  (gömülü lokal model desteğiyle; sadece API için `./kur.sh`)
3. `bash modeli_indir.sh`  → lokal model (GGUF)
4. Şef ve havarileri ata:
   `superzeka odacik ata sef --url https://api.ornek.com/v1 --model-id MODEL --anahtar-env ORNEK_API_KEY`
   `superzeka odacik ata h2 --url ... --model-id ... --anahtar-env ...`   (h1..h12)
5. Çalıştır:
   `superzeka yap "istediğin iş" --model ~/.superzeka/modeller/model.gguf --calisma ./proje`
6. Sunucu olarak: `superzeka sunucu --model ...`  → POST /yap, GET/PUT/DELETE /odacik

Anahtarlar dosyaya yazılmaz; sadece ortam değişkeninin adı saklanır.
