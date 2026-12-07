"""Odacık işçisi. Ayrı süreçte (python -I) çalışır. Girdi: stdin JSON, çıktı: stdout JSON.
SADECE standart kütüphane. Motor koduna bağımlılığı yoktur (test bunu denetler).

Kipler:
  planla      : Şef isteği araştırır, en çok 12 sıralı göreve böler, havarilere dağıtır;
                havariler çözümü üretir ve çark kuyruğuna girecek işleri döner.
  degerlendir : Şef çarkın raporunu değerlendirir; eksik varsa tamamlama işleri,
                yoksa kullanıcıya geri bildirim döner.
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import threading
from concurrent.futures import ThreadPoolExecutor

_KILITLER, _KK = {}, threading.Lock()


def _sinir(slot):
    """Aynı sunucuya aynı anda en çok slot['paralel'] istek (yerel tek model için 1)."""
    with _KK:
        k = slot["taban_url"].rstrip("/")
        if k not in _KILITLER:
            _KILITLER[k] = threading.BoundedSemaphore(max(1, int(slot.get("paralel") or 8)))
        return _KILITLER[k]


def model_cagir(slot, sistem, kullanici, zaman_asimi=180, json_mod=False):
    zaman_asimi = int(slot.get("zaman_asimi") or zaman_asimi)
    anahtar = os.environ.get(slot.get("anahtar_env") or "", "")
    govde = {"model": slot["model"], "temperature": slot.get("sicaklik", 0.3),
             "messages": [{"role": "system", "content": sistem}, {"role": "user", "content": kullanici}]}
    if json_mod and slot.get("json_destegi", True):
        govde["response_format"] = {"type": "json_object"}
    son_hata = None
    for deneme in range(3):
        try:
            req = urllib.request.Request(slot["taban_url"].rstrip("/") + "/chat/completions",
                                         data=json.dumps(govde).encode(),
                                         headers={"Content-Type": "application/json",
                                                  "Authorization": "Bearer " + anahtar,
                                                  "X-Title": "SUPERZEKA"})
            with _sinir(slot), urllib.request.urlopen(req, timeout=zaman_asimi) as r:
                cevap = json.loads(r.read())
            if not cevap.get("choices"):
                hata = cevap.get("error") or {}
                raise RuntimeError(f"API hatası: {hata.get('message', hata) if isinstance(hata, dict) else hata}"[:300])
            metin = cevap["choices"][0].get("message", {}).get("content") or ""
            return re.sub(r"<think>.*?</think>", "", metin, flags=re.S).strip()
        except urllib.error.HTTPError as e:
            govde_metin = ""
            try:
                govde_metin = e.read().decode("utf-8", "replace")[:300]
            except Exception:
                pass
            anlam = {401: "API anahtarı geçersiz ya da iptal edilmiş (OpenRouter'a yeniden bağlan)",
                     402: "hesapta kredi yetersiz (OpenRouter'dan kredi yükle ya da ücretsiz model seç)",
                     403: "bu modele erişim izni yok", 404: "model bulunamadı (başka model seç)"}.get(e.code)
            if anlam:      # tekrar denemek düzeltmez: hemen, anlaşılır mesajla dön
                raise RuntimeError(f"{slot.get('slot', '?')} ({slot.get('model')}): {anlam}")
            if e.code == 400 and "response_format" in govde:
                govde.pop("response_format")
                son_hata = e
                continue
            son_hata = RuntimeError(f"HTTP {e.code}: {govde_metin}")
            time.sleep((4 if e.code == 429 else 1.5) * (deneme + 1))
            continue
        except Exception as e:  # ağ, zaman aşımı: bekle ve tekrar dene
            son_hata = e
            if "response_format" in govde and deneme == 0:
                govde.pop("response_format")   # json modunu desteklemeyen API'ler için
            time.sleep(1.5 * (deneme + 1))
    raise RuntimeError(f"{slot.get('slot', '?')}: {type(son_hata).__name__}: {son_hata}")


def json_ayikla(metin):
    metin = re.sub(r"^```(?:json)?|```$", "", metin.strip(), flags=re.M).strip()
    try:
        return json.loads(metin)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", metin, re.S)
        if not m:
            raise
        return json.loads(m.group(0))


def json_iste(slot, sistem, kullanici, zaman, gerekli):
    """JSON ister; boş/eksik gelirse JSON modu kapalı ve açık uyarıyla bir kez daha dener."""
    for json_mod in (True, False):
        try:
            d = json_ayikla(model_cagir(slot, sistem, kullanici, zaman, json_mod))
            if isinstance(d, dict) and any(k in d and d[k] not in (None, "", []) for k in gerekli):
                return d
        except ValueError:
            pass
        kullanici += "\nBoş JSON verme. Şu alanları doldur: " + ", ".join(gerekli)
    return {}


def is_temizle(i):
    """Çark kuyruğuna girecek tek işi düzgün biçime sokar."""
    dosyalar = []
    for f in i.get("dosyalar") or []:
        if isinstance(f, dict) and f.get("yol"):
            ic = f.get("icerik", "")
            dosyalar.append({"yol": str(f["yol"]), "icerik": ic if isinstance(ic, str) else json.dumps(ic, ensure_ascii=False, indent=2)})
    return {"dosyalar": dosyalar, "motor_istegi": str(i.get("motor_istegi") or "").strip()}


# --------------------------------------------------------------------------- istemler
SEF_PLANLA = """Sen ODACIK'ın Şefisin. Kullanıcının isteğini uzman gözüyle incele, ne gerektiğini araştır,
en çok 12 göreve böl ve YAPILMA SIRASINA diz. Her görevi en uygun havariye ver.
HAVARİLER:
{kadro}
Her görev tek başına anlaşılır olsun; önceki görevlerin çıktısına ihtiyaç varsa bunu tarifte söyle.
Sadece JSON: {{"analiz":"isteğin kısa uzman analizi","gorevler":[{{"sira":1,"havari":"h1","baslik":"...","tarif":"..."}}]}}"""

HAVARI = """Sen ODACIK'ta bir havarisin. Rolün: {rol}.
Sana verilen görevi nasıl yapacağını araştır ve ÇÖZÜMÜ üret. Çözümün bilgisayarda yerel model tarafından
motorla uygulanacak. Sadece JSON:
{{"cozum":"yaklaşımın ve sonucun kısa özeti",
 "dosyalar":[{{"yol":"göreli/yol.uzanti","icerik":"dosyanın TAM içeriği, düz metin"}}],
 "motor_istegi":"dosya yazmak DIŞINDA bilgisayarda yapılacak iş (çalıştır, kur, zip'le...). Yoksa boş."}}
Dosya yolları göreli olsun, içerik eksiksiz olsun."""

SEF_DEGERLENDIR = """Sen ODACIK'ın Şefisin. Görevler havarilerce çözüldü ve yerel model (çark) bunları motorla uyguladı.
Çarkın raporunu kullanıcının isteğiyle karşılaştır. Eksik ya da hatalı iş varsa tamamlama işleri yaz.
Sadece JSON:
{"tamam": true/false,
 "degerlendirme":"neler yapıldı, kalite, sorunlar",
 "kullaniciya":"kullanıcıya verilecek geri bildirim",
 "eksikler":[{"baslik":"...","dosyalar":[{"yol":"...","icerik":"..."}],"motor_istegi":"..."}]}"""


# --------------------------------------------------------------------------- kipler
def planla(girdi):
    t0 = time.time()
    istek, sef, zaman = girdi["gorev"], girdi["sef"], girdi.get("zaman_asimi", 180)
    havariler = {h["slot"]: h for h in girdi.get("havariler", []) if h.get("model")}
    kadro = "\n".join(f"- {s}: {h.get('rol', 'genel')}" for s, h in havariler.items())

    if not havariler:   # havari yoksa Şef tek başına çözer
        d = json_iste(sef, HAVARI.format(rol="Şef, tüm işi tek başına çözer"), "GÖREV: " + istek, zaman,
                      ["cozum", "dosyalar", "motor_istegi"])
        if not d:
            return {"ok": False, "hata": "şef boş sonuç döndü"}
        return {"ok": True, "analiz": "", "gorevler": [], "kuyruk": [{"sira": 1, "havari": "sef", "baslik": istek[:60],
                "cozum": str(d.get("cozum", "")), **is_temizle(d)}], "sure": round(time.time() - t0, 1)}

    p = json_iste(sef, SEF_PLANLA.format(kadro=kadro), "İSTEK: " + istek, zaman, ["gorevler"])
    gorevler = []
    for g in (p.get("gorevler") or [])[:12]:
        if isinstance(g, dict) and g.get("tarif"):
            hv = g.get("havari") if g.get("havari") in havariler else next(iter(havariler))
            try:
                sira = int(g.get("sira") or len(gorevler) + 1)
            except (TypeError, ValueError):
                sira = len(gorevler) + 1
            gorevler.append({"sira": sira, "havari": hv,
                             "baslik": str(g.get("baslik", ""))[:120], "tarif": str(g["tarif"])})
    if not gorevler:
        return {"ok": False, "hata": "şef görev planı üretemedi"}
    gorevler.sort(key=lambda g: g["sira"])
    plan_ozet = "\n".join(f"{g['sira']}. [{g['havari']}] {g['baslik']}" for g in gorevler)

    def havari_isi(g):
        h, t = havariler[g["havari"]], time.time()
        try:
            d = json_iste(h, HAVARI.format(rol=h.get("rol", "genel")),
                          f"ANA İSTEK: {istek}\nTÜM PLAN:\n{plan_ozet}\n\nSENİN GÖREVİN ({g['sira']}): {g['baslik']}\n{g['tarif']}",
                          zaman, ["cozum", "dosyalar", "motor_istegi"])
            if not d:
                raise RuntimeError("boş çözüm")
            return {**g, "ok": True, "cozum": str(d.get("cozum", "")), **is_temizle(d), "sure": round(time.time() - t, 1)}
        except Exception as e:
            return {**g, "ok": False, "hata": str(e)[:300], "dosyalar": [], "motor_istegi": "", "sure": round(time.time() - t, 1)}

    with ThreadPoolExecutor(12) as havuz:          # havariler aynı anda araştırır
        kuyruk = list(havuz.map(havari_isi, gorevler))
    return {"ok": True, "analiz": str(p.get("analiz", "")), "gorevler": gorevler,
            "kuyruk": kuyruk, "sure": round(time.time() - t0, 1)}   # kuyruk SIRALI


def degerlendir(girdi):
    t0 = time.time()
    d = json_iste(girdi["sef"], SEF_DEGERLENDIR,
                  f"İSTEK: {girdi['gorev']}\n\nÇARK RAPORU:\n{json.dumps(girdi['rapor'], ensure_ascii=False)[:12000]}",
                  girdi.get("zaman_asimi", 180), ["tamam", "kullaniciya", "degerlendirme"])
    if not d:
        return {"ok": False, "hata": "şef değerlendirme yapamadı"}
    eksikler = [{"baslik": str(e.get("baslik", "tamamlama")), **is_temizle(e)}
                for e in (d.get("eksikler") or []) if isinstance(e, dict)]
    eksikler = [e for e in eksikler if e["dosyalar"] or e["motor_istegi"]][:12]
    tamam = d.get("tamam") in (True, "true", "True", "evet") and not eksikler
    return {"ok": True, "tamam": tamam, "degerlendirme": str(d.get("degerlendirme", "")),
            "kullaniciya": str(d.get("kullaniciya", "")), "eksikler": eksikler, "sure": round(time.time() - t0, 1)}


if __name__ == "__main__":
    try:
        g = json.loads(sys.stdin.read())
        cikti = {"planla": planla, "degerlendir": degerlendir}[g.get("kip", "planla")](g)
    except Exception as e:
        cikti = {"ok": False, "hata": f"{type(e).__name__}: {e}"}
    sys.stdout.write(json.dumps(cikti, ensure_ascii=False))
