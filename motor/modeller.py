"""Gömülü lokal AI (çark) için model yöneticisi.

llama.cpp motoru kurulumla gelir (llama-cpp-python). Model dosyası büyük olduğu için
kurulumdan sonra seçilip indirilir: terminalde `superzeka model`, panelde ve telefonda "Lokal model".
Dosyalar ~/.superzeka/modeller/ altında durur; seçili model ~/.superzeka/model.json'da yazar.
İndirme yarıda kalırsa .part dosyasından devam eder.
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.request

KOK = os.path.expanduser(os.environ.get("SUPERZEKA_EV", "~/.superzeka"))
DIZIN = os.path.join(KOK, "modeller")
SECIM = os.path.join(KOK, "model.json")

# ad: (açıklama, dosya adı, url, yaklaşık bayt, önerilen RAM GB)
KATALOG = {
    "mini":  ("Qwen3 0.6B · en hızlı, deneme için", "Qwen3-0.6B-Q8_0.gguf",
              "https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/resolve/main/Qwen3-0.6B-Q8_0.gguf", 639_000_000, 2),
    "kucuk": ("Qwen3 1.7B · hızlı, zayıf bilgisayar", "Qwen3-1.7B-Q8_0.gguf",
              "https://huggingface.co/Qwen/Qwen3-1.7B-GGUF/resolve/main/Qwen3-1.7B-Q8_0.gguf", 1_830_000_000, 4),
    "orta":  ("Qwen3 4B · önerilen, en dengeli", "Qwen3-4B-Q4_K_M.gguf",
              "https://huggingface.co/Qwen/Qwen3-4B-GGUF/resolve/main/Qwen3-4B-Q4_K_M.gguf", 2_500_000_000, 6),
    "buyuk": ("Qwen3 8B · daha akıllı, güçlü bilgisayar", "Qwen3-8B-Q4_K_M.gguf",
              "https://huggingface.co/Qwen/Qwen3-8B-GGUF/resolve/main/Qwen3-8B-Q4_K_M.gguf", 5_030_000_000, 10),
}
ONERILEN = "orta"

_indirmeler: dict[str, dict] = {}     # ad -> {"inen", "toplam", "durum", "hata"}
_kilit = threading.Lock()


def llama_var() -> bool:
    try:
        import llama_cpp  # noqa: F401
        return True
    except Exception:
        return False


def _yol(ad: str) -> str:
    return os.path.join(DIZIN, KATALOG[ad][1])


def secili() -> str | None:
    try:
        with open(SECIM) as f:
            ad = json.load(f).get("aktif")
    except Exception:
        ad = None
    if ad in KATALOG and os.path.exists(_yol(ad)):
        return ad
    for a in KATALOG:                    # seçim yoksa inmiş ilk model
        if os.path.exists(_yol(a)):
            return a
    return None


def aktif_yol() -> str | None:
    ad = secili()
    return _yol(ad) if ad else None


def sec(ad: str) -> dict:
    if ad not in KATALOG:
        raise ValueError(f"bilinmeyen model: {ad}")
    if not os.path.exists(_yol(ad)):
        raise ValueError(f"{ad} henüz indirilmedi")
    os.makedirs(KOK, exist_ok=True)
    with open(SECIM, "w") as f:
        json.dump({"aktif": ad}, f)
    return durum()


def sil(ad: str) -> dict:
    if ad not in KATALOG:
        raise ValueError(f"bilinmeyen model: {ad}")
    for y in (_yol(ad), _yol(ad) + ".part"):
        if os.path.exists(y):
            os.remove(y)
    return durum()


def durum() -> dict:
    aktif = secili()
    liste = []
    for ad, (aciklama, dosya, _url, boyut, ram) in KATALOG.items():
        y = _yol(ad)
        ind = _indirmeler.get(ad, {})
        liste.append({"ad": ad, "aciklama": aciklama, "dosya": dosya, "boyut": boyut, "ram_gb": ram,
                      "indi": os.path.exists(y), "aktif": ad == aktif, "onerilen": ad == ONERILEN,
                      "indiriliyor": ind.get("durum") == "iniyor",
                      "inen": ind.get("inen", 0), "toplam": ind.get("toplam", boyut), "hata": ind.get("hata", "")})
    return {"llama": llama_var(), "aktif": aktif, "dizin": DIZIN, "modeller": liste}


def indir(ad: str, ilerleme=None, iptal: threading.Event | None = None) -> str:
    """Modeli indirir (devam ettirilebilir). ilerleme(inen, toplam) çağrılır. Dosya yolunu döndürür."""
    if ad not in KATALOG:
        raise ValueError(f"bilinmeyen model: {ad}")
    hedef = _yol(ad)
    if os.path.exists(hedef):
        return hedef
    os.makedirs(DIZIN, exist_ok=True)
    gecici = hedef + ".part"
    url = KATALOG[ad][2]
    basla = os.path.getsize(gecici) if os.path.exists(gecici) else 0
    istek = urllib.request.Request(url, headers={"User-Agent": "NovaSl"})
    if basla:
        istek.add_header("Range", f"bytes={basla}-")
    with urllib.request.urlopen(istek, timeout=60) as c:
        if basla and c.status != 206:          # sunucu devamı desteklemedi: baştan
            basla = 0
        toplam = basla + int(c.headers.get("Content-Length") or 0) or KATALOG[ad][3]
        inen, son = basla, 0.0
        with open(gecici, "ab" if basla else "wb") as f:
            while True:
                if iptal is not None and iptal.is_set():
                    raise InterruptedError("indirme durduruldu")
                parca = c.read(1 << 20)
                if not parca:
                    break
                f.write(parca)
                inen += len(parca)
                if ilerleme and time.time() - son > 0.5:
                    ilerleme(inen, toplam); son = time.time()
    if ilerleme:
        ilerleme(inen, toplam)
    with open(gecici, "rb") as f:
        if f.read(4) != b"GGUF":
            os.remove(gecici)
            raise ValueError("indirilen dosya GGUF değil")
    os.replace(gecici, hedef)
    if not os.path.exists(SECIM) or secili() == ad:
        sec(ad)
    return hedef


def arka_planda_indir(ad: str, bitince=None) -> dict:
    """Panel/telefon için: indirmeyi arka planda başlatır, ilerleme durum() içinde görünür."""
    if ad not in KATALOG:
        raise ValueError(f"bilinmeyen model: {ad}")
    with _kilit:
        if _indirmeler.get(ad, {}).get("durum") == "iniyor":
            return durum()
        kayit = {"durum": "iniyor", "inen": 0, "toplam": KATALOG[ad][3], "hata": ""}
        _indirmeler[ad] = kayit

    def is_():
        def ilerle(i, t):
            kayit["inen"], kayit["toplam"] = i, t
        try:
            indir(ad, ilerle)
            kayit["durum"] = "bitti"
            if bitince:
                bitince(ad)
        except Exception as e:
            kayit["durum"], kayit["hata"] = "hata", f"{type(e).__name__}: {e}"
    threading.Thread(target=is_, daemon=True).start()
    return durum()


def boyut_yaz(b: int) -> str:
    return f"{b / 1e9:.1f} GB" if b >= 1e9 else f"{b / 1e6:.0f} MB"


def etkilesimli_sec(girdi=input, yaz=print) -> str | None:
    """Kurulum sonunda terminalde sorulan menü."""
    yaz("\nLokal AI modeli (çark) seç — bilgisayarında internetsiz çalışır:")
    adlar = list(KATALOG)
    for i, ad in enumerate(adlar, 1):
        a, _d, _u, b, ram = KATALOG[ad]
        yaz(f"  {i}) {a}  ({boyut_yaz(b)}, {ram} GB RAM){'  ← önerilen' if ad == ONERILEN else ''}")
    yaz("  0) Şimdi değil (sonra: superzeka model)")
    cevap = (girdi(f"Seçim [{adlar.index(ONERILEN) + 1}]: ").strip() or str(adlar.index(ONERILEN) + 1))
    if cevap == "0" or not cevap.isdigit() or not 1 <= int(cevap) <= len(adlar):
        return None
    return adlar[int(cevap) - 1]
