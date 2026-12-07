"""ÇARK: kullanıcı odacığı (1 Şef + 12 Havari) ile motor arasındaki yerel model.

  KULLANICI ─► ŞEF: araştır, ≤12 göreve böl, sırala ─► 12 HAVARİ: çözüm üret
           ─► ÇARK KUYRUĞU (sıralı) ─► LOKAL AI motorla tek tek yapar ─► RAPOR ─► ŞEF değerlendirir
           ─► eksik varsa tamamlama işleri tekrar çarka (en çok N tur) ─► ŞEF kullanıcıya geri bildirir

Odacık ayrı, izole bir süreçtir; motora erişemez. Motoru SADECE çark çalıştırır."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time

from .core import Baglam
from .odacik.ayar import Kadro

ISCI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "odacik", "calisan.py")
ORTAM_IZINLI = {"PATH", "LANG", "SSL_CERT_FILE", "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY",
                "https_proxy", "http_proxy", "no_proxy"}


def odaciga_danis(kip: str, yuk: dict, kadro: Kadro, zaman_asimi: int = 3600, router=None, iptal=None) -> dict:
    """Odacığı ayrı, izole bir süreçte çalıştırır. Sadece JSON gider, sadece JSON gelir."""
    ortam = {k: os.environ[k] for k in kadro.anahtar_degiskenleri() | ORTAM_IZINLI if k in os.environ}
    from .odacik.router import ORTAM_ADI, OpenRouter
    if ORTAM_ADI in kadro.anahtar_degiskenleri() and ORTAM_ADI not in ortam:
        anahtar = (router or OpenRouter()).anahtar()
        if anahtar:
            ortam[ORTAM_ADI] = anahtar
    girdi = json.dumps({"kip": kip, **yuk, **kadro.paket(), "zaman_asimi": 180}, ensure_ascii=False)
    try:
        with tempfile.TemporaryDirectory(prefix="odacik_") as bos:
            p = subprocess.Popen([sys.executable, "-I", "-S", ISCI], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                                 cwd=bos, env=ortam)
            t0, ilk = time.time(), girdi
            while True:          # durdur düğmesi ve zaman aşımı için kısa aralıklarla bekle
                try:
                    out, err = p.communicate(input=ilk, timeout=1)
                    break
                except subprocess.TimeoutExpired:
                    ilk = None
                    if (iptal is not None and iptal.is_set()) or time.time() - t0 > zaman_asimi:
                        p.kill()
                        p.communicate()
                        return {"ok": False, "hata": "durduruldu" if iptal is not None and iptal.is_set()
                                else f"odacık {zaman_asimi} sn içinde cevap vermedi"}
    except OSError as e:
        return {"ok": False, "hata": f"odacık başlatılamadı: {e}"}
    try:
        d = json.loads(out)
        return d if isinstance(d, dict) else {"ok": False, "hata": "odacık geçersiz cevap verdi"}
    except json.JSONDecodeError:
        return {"ok": False, "hata": (err or out or "odacık boş cevap verdi")[-500:]}


def _dosyalari_temizle(dosyalar) -> list[dict]:
    temiz = []
    for f in dosyalar if isinstance(dosyalar, list) else []:
        if isinstance(f, dict) and isinstance(f.get("yol"), str) and f["yol"].strip():
            ic = f.get("icerik", "")
            temiz.append({"yol": f["yol"].strip(), "icerik": ic if isinstance(ic, str) else json.dumps(ic, ensure_ascii=False, indent=2)})
    return temiz[:50]


class Cark:
    def __init__(self, kontrolcu, kadro: Kadro | None = None, hafiza=None, danis=odaciga_danis,
                 max_tamamlama: int = 2, olay=None, iptal=None):
        import threading
        self.kontrolcu = kontrolcu          # yerel model + motor (beyin.Kontrolcu)
        self.motor = kontrolcu.motor
        self.kadro = kadro or Kadro()
        self.hafiza, self.danis, self.max_tamamlama = hafiza, danis, max_tamamlama
        self.olay = olay or (lambda m: None)   # canlı ilerleme bildirimi (CLI yazar, sunucu kaydeder)
        self.iptal = iptal or getattr(self.motor, "iptal", None) or threading.Event()

    # ------------------------------------------------------------ kuyruktaki tek iş
    def _is_yap(self, is_: dict, b: Baglam) -> dict:
        sonuc = {"sira": is_.get("sira"), "baslik": is_.get("baslik", ""), "havari": is_.get("havari", "")}
        if is_.get("ok") is False:
            return {**sonuc, "durum": "atlandi", "neden": is_.get("hata", "havari çözüm üretemedi")}
        adimlar = {}
        dosyalar = _dosyalari_temizle(is_.get("dosyalar"))
        if dosyalar:   # içerik değişken olarak verilir: dosyadaki {{ }} şablon diye çözülmez
            akis = {"degiskenler": {f"icerik_{i + 1}": f["icerik"] for i, f in enumerate(dosyalar[:50])},
                    "adimlar": [{"id": f"d{i + 1}", "dugum": "fs.yaz",
                                 "params": {"yol": f["yol"], "icerik": f"{{{{ var.icerik_{i + 1} }}}}"}}
                                for i, f in enumerate(dosyalar[:50])]}
            r = self.motor.akis_calistir(akis, b)
            adimlar["dosyalar"] = {"durum": r["durum"], "yazilan": [f["yol"] for f in dosyalar
                                                                   if r["adimlar"].get(f"d{dosyalar.index(f) + 1}", {}).get("ok")],
                                   "hatalar": {k: v["hata"] for k, v in r["adimlar"].items() if not v["ok"]}}
        mi = str(is_.get("motor_istegi") or "").strip()
        if mi:
            if dosyalar:
                mi += "\n(Bu dosyalar zaten yazıldı: " + ", ".join(f["yol"] for f in dosyalar) + ")"
            try:
                r = self.kontrolcu.yap(mi, Baglam(b.calisma_dizini))
            except Exception as e:   # model zaman aşımı vb. döngüyü öldürmez, rapora yazılır
                r = {"plan": {"plan": {"adimlar": []}}, "sonuc": {"durum": "basarisiz", "adimlar": {
                    "kontrolcu": {"ok": False, "hata": f"{type(e).__name__}: {e}"}}}}
            s = r["sonuc"]
            adimlar["motor"] = {"durum": s["durum"], "plan": r["plan"]["plan"].get("adimlar", []),
                                "ciktilar": {k: str(v.get("veri"))[:800] for k, v in s.get("adimlar", {}).items()},
                                "hatalar": {k: v.get("hata") for k, v in s.get("adimlar", {}).items() if not v.get("ok")}}
        durumlar = [a["durum"] for a in adimlar.values()]
        durum = ("basarili" if all(d == "basarili" for d in durumlar) else
                 "onay_bekliyor" if "onay_bekliyor" in durumlar else "iptal" if "iptal" in durumlar else "basarisiz")
        return {**sonuc, "durum": durum if adimlar else "bos", **adimlar}

    def _kuyrugu_isle(self, kuyruk: list[dict], b: Baglam, tur: int) -> list[dict]:
        rapor = []
        for i, is_ in enumerate(kuyruk, 1):   # TEK TEK, sırayla
            if self.iptal.is_set():
                rapor.append({"sira": is_.get("sira"), "baslik": is_.get("baslik", ""), "durum": "iptal"})
                continue
            self.olay(f"tur {tur} · iş {i}/{len(kuyruk)} · {is_.get('havari', '')} · {is_.get('baslik', '')}")
            r = self._is_yap(is_, b)
            self.olay(f"   → {r['durum']}")
            rapor.append(r)
        return rapor

    # ------------------------------------------------------------ ana döngü
    def yap(self, istek: str, calisma_dizini: str) -> dict:
        t0 = time.time()
        os.makedirs(calisma_dizini, exist_ok=True)
        b = Baglam(os.path.abspath(calisma_dizini))
        sonuc: dict = {"istek": istek, "turlar": [], "calisma_dizini": b.calisma_dizini}

        if not self.kadro.hazir_mi():
            self.olay("odacıkta şef yok: lokal AI tek başına çalışıyor")
            r = self._is_yap({"sira": 1, "baslik": istek[:60], "havari": "yerel", "motor_istegi": istek}, b)
            sonuc.update(durum="basarili" if r["durum"] == "basarili" else ("iptal" if r["durum"] == "iptal" else "kismi"),
                         turlar=[{"tur": 1, "rapor": [r]}],
                         kullaniciya="", uyari="odacıkta şef atanmamış, lokal AI tek başına çalıştı")
            return self._bitir(sonuc, t0)

        # 1) Şef böler + havariler çözer (odacık, izole)
        self.olay("şef isteği inceliyor, görevlere bölüyor; havariler çözüyor")
        plan = self.danis("planla", {"gorev": istek}, self.kadro)
        if not isinstance(plan, dict):
            plan = {"ok": False, "hata": "odacık geçersiz cevap"}
        sonuc["odacik_plan"] = {k: plan.get(k) for k in ("ok", "analiz", "gorevler", "hata", "sure")}
        if not plan.get("ok") or not isinstance(plan.get("kuyruk"), list) or not plan["kuyruk"]:
            neden = str(plan.get("hata") or "plan boş")[:300]
            self.olay(f"odacık plan veremedi ({neden}): lokal AI tek başına devam ediyor")
            plan = {"kuyruk": [{"sira": 1, "baslik": istek[:60], "havari": "yerel", "motor_istegi": istek}]}
            sonuc["uyari"] = f"odacık başarısız ({neden}), lokal AI tek başına devam etti"
        for h in plan["kuyruk"]:
            if isinstance(h, dict) and h.get("ok") is False:
                self.olay(f"   {h.get('havari', '?')} çözüm üretemedi: {str(h.get('hata', ''))[:200]}")
        plan["kuyruk"] = [h for h in plan["kuyruk"] if isinstance(h, dict)]

        kuyruk, tum_rapor, son_deger = plan["kuyruk"], [], {}
        for tur in range(1, self.max_tamamlama + 2):
            # 2) Çark kuyruğu sırayla motorla yapar
            rapor = self._kuyrugu_isle(kuyruk, b, tur)
            tum_rapor += rapor
            sonuc["turlar"].append({"tur": tur, "rapor": rapor})
            if not self.kadro.hazir_mi() or sonuc.get("uyari") or self.iptal.is_set():
                break
            # 3) Rapor Şefe; Şef değerlendirir
            self.olay(f"tur {tur} raporu şefe gitti, değerlendiriyor")
            son_deger = self.danis("degerlendir", {"gorev": istek, "rapor": tum_rapor,
                                                   "dosyalar": sorted(self._dosya_listesi(b))}, self.kadro)
            sonuc["turlar"][-1]["sef"] = son_deger
            if not isinstance(son_deger, dict):
                son_deger = {"ok": False}
            if not son_deger.get("ok"):
                self.olay(f"şef değerlendiremedi: {str(son_deger.get('hata', ''))[:200]}")
            if not son_deger.get("ok") or son_deger.get("tamam") or not son_deger.get("eksikler"):
                break
            if tur > self.max_tamamlama:
                break
            # 4) Eksik varsa çark tamamlar
            self.olay(f"şef {len(son_deger['eksikler'])} eksik buldu, çark tamamlıyor")
            kuyruk = [{"sira": i + 1, "havari": "sef", **e} for i, e in enumerate(son_deger["eksikler"]) if isinstance(e, dict)]

        hepsi_ok = all(r["durum"] in ("basarili", "bos") for r in sonuc["turlar"][-1]["rapor"])
        sonuc["durum"] = ("iptal" if self.iptal.is_set() else
                          "basarili" if (son_deger.get("tamam") or (not son_deger and hepsi_ok)) and hepsi_ok else "kismi")
        sonuc["kullaniciya"] = son_deger.get("kullaniciya", "")
        sonuc["degerlendirme"] = son_deger.get("degerlendirme", "")
        return self._bitir(sonuc, t0)

    @staticmethod
    def _dosya_listesi(b: Baglam) -> list[str]:
        out = []
        for kok, _, ds in os.walk(b.calisma_dizini):
            out += [os.path.relpath(os.path.join(kok, d), b.calisma_dizini) for d in ds]
        return out[:300]

    def _bitir(self, sonuc: dict, t0: float) -> dict:
        sonuc["dosyalar"] = sorted(self._dosya_listesi(Baglam(sonuc["calisma_dizini"])))
        sonuc["sure_sn"] = round(time.time() - t0, 1)
        if self.hafiza:
            gorevler = [{"yetenek": g.get("havari", ""), "istem": g.get("baslik", "")}
                        for g in (sonuc.get("odacik_plan", {}).get("gorevler") or [])]
            try:
                self.hafiza.kaydet(sonuc["istek"], {"gorevler": gorevler}, {"durum": sonuc["durum"]}, sonuc["durum"])
            except Exception as e:      # hafıza hatası işi bozmaz
                self.olay(f"hafıza yazılamadı: {e}")
        self.olay(f"bitti: {sonuc['durum']} · {sonuc['sure_sn']} sn")
        return sonuc
