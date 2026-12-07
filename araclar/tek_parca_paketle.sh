#!/usr/bin/env bash
# Tek parça SÜPERZEKA: taşınabilir Python + llama.cpp + motor + gömülü model, kurulum gerektirmez.
# Kullanım: araclar/tek_parca_paketle.sh x86_64|aarch64 MODEL.gguf CIKTI_DIZINI
set -euo pipefail
ARCH="$1"; MODEL="$2"; OUT="$3"; KOK="$(cd "$(dirname "$0")/.." && pwd)"
PBS="https://github.com/astral-sh/python-build-standalone/releases/download/20241016/cpython-3.12.7+20241016-${ARCH}-unknown-linux-gnu-install_only.tar.gz"
D="$OUT/superzeka"; rm -rf "$D"; mkdir -p "$D/model"
curl -sL "$PBS" | tar xz -C "$D"                                     # → $D/python
SP="$D/python/lib/python3.12/site-packages"
python3 -m pip install -q --target "$SP" --platform "manylinux2014_${ARCH}" --python-version 3.12 \
  --only-binary=:all: --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu \
  "llama-cpp-python==0.3.38" numpy typing_extensions diskcache jinja2
cp -r "$KOK/motor" "$D/motor"; find "$D/motor" -name __pycache__ -prune -exec rm -rf {} +
rm -rf "$D/motor/tests"          # güncelleme = sadece motor/ klasörünü değiştirmek
ln "$MODEL" "$D/model/$(basename "$MODEL")" 2>/dev/null || cp "$MODEL" "$D/model/"
cp "$KOK/superzeka_semasi.png" "$D/"
cat > "$D/superzeka" <<'SH'
#!/usr/bin/env bash
# SÜPERZEKA tek parça başlatıcı: kurulum yok, internet yok (Şef/havari API'leri hariç).
D="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
export SUPERZEKA_MODEL="${SUPERZEKA_MODEL:-$(ls "$D"/model/*.gguf 2>/dev/null | head -1)}"
export PYTHONPATH="$D"
exec "$D/python/bin/python3" -m motor "$@"
SH
chmod +x "$D/superzeka"
cat > "$D/BENIOKU.txt" <<'TXT'
SÜPERZEKA — tek parça (Linux)
Aç ve çalıştır, kurulum yok:
  ./superzeka            → tarayıcıda panel açılır:
                           1) "OpenRouter'a bağlan" → giriş yap, anahtar kendiliğinden gelir
                           2) Şef ve havari kartlarına dokun, modeli ara, seç
                           3) İsteğini yaz, "Şefe gönder", canlı izle, dosyaları aç
Terminal komutları (isteğe bağlı):
  ./superzeka dugumler
  ./superzeka odacik ata sef --url https://API/v1 --model-id MODEL --anahtar-env API_ANAHTARI
  ./superzeka yap "istediğin iş" --calisma ./proje
  ./superzeka sunucu
Lokal model (çark) model/ klasöründen otomatik yüklenir. Her yerden çağırmak için:
  ln -s "$PWD/superzeka" ~/.local/bin/superzeka
TXT
echo "hazır: $D ($(du -sh "$D" | cut -f1))"
