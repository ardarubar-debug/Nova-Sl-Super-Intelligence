"""Gömülü kontrol modeli (omurilik soğanı) <-> Motor köprüsü.

Akış:  istek -> model PLAN (JSON, şemaya kilitli) -> doğrula (+2 tekrar) -> makine koruma kapısı -> motor
       -> adım hata verirse modele hatayı gösterip 1 ONARIM turu -> sonuç.

Arka uçlar:
  GomuluModel  : llama.cpp ile süreç içinde çalışan GGUF model (internet / sunucu gerekmez)
  UzakModel    : OpenAI uyumlu yerel sunucu (vLLM, Ollama, llama-server) - büyük model için
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from typing import Any, Protocol

from .core import KAYIT, Baglam
from .workflow import AkisHatasi, Motor, _sirala

# ------------------------------------------------------------------ arka uçlar
class ModelArkaUcu(Protocol):
    def json_uret(self, sistem: str, kullanici: str, sema: dict) -> str: ...


class GomuluModel:
    """llama-cpp-python ile gömülü model. Çıktı JSON şemasına gramerle kilitlenir."""

    def __init__(self, gguf_yolu: str, baglam: int = 8192, is_parcacigi: int | None = None):
        from llama_cpp import Llama
        import threading
        self.kilit = threading.Lock()        # tek model, birden çok iş parçacığı: sırayla
        self.llm = Llama(model_path=gguf_yolu, n_ctx=baglam, n_threads=is_parcacigi or os.cpu_count(),
                         seed=42, verbose=False)
        from llama_cpp import LlamaRAMCache
        self.llm.set_cache(LlamaRAMCache(capacity_bytes=2 << 30))   # beyin + motor istemleri ayrı ayrı önbellekte

    def isit(self, sistem: str):
        """Sistem istemini bir kez işleyip önbelleğe alır; sonraki istekler bu öneki yeniden kullanır."""
        with self.kilit:
            self.llm.create_chat_completion(messages=[{"role": "system", "content": sistem},
                                                  {"role": "user", "content": "/no_think"}], max_tokens=1)

    def json_uret(self, sistem, kullanici, sema):
        with self.kilit:
            return self._json_uret(sistem, kullanici, sema)

    def _json_uret(self, sistem, kullanici, sema):
        r = self.llm.create_chat_completion(
            messages=[{"role": "system", "content": sistem}, {"role": "user", "content": kullanici}],
            response_format={"type": "json_object", "schema": sema},
            temperature=0.0, top_k=1, max_tokens=1500, seed=42)
        return r["choices"][0]["message"]["content"]


class UzakModel:
    """vLLM / Ollama / llama-server gibi OpenAI uyumlu yerel sunucu (ör. Qwen4-35B-A3B)."""

    def __init__(self, taban_url: str, model: str, anahtar: str = "yerel"):
        self.url, self.model, self.anahtar = taban_url.rstrip("/"), model, anahtar

    def json_uret(self, sistem, kullanici, sema):
        import urllib.request
        govde = {"model": self.model, "temperature": 0, "seed": 42, "max_tokens": 1500,
                 "messages": [{"role": "system", "content": sistem}, {"role": "user", "content": kullanici}],
                 "response_format": {"type": "json_schema", "json_schema": {"name": "plan", "schema": sema}}}
        req = urllib.request.Request(self.url + "/chat/completions", data=json.dumps(govde).encode(),
                                     headers={"Content-Type": "application/json",
                                              "Authorization": f"Bearer {self.anahtar}"})
        with urllib.request.urlopen(req, timeout=int(os.environ.get("SUPERZEKA_ZAMAN_ASIMI", "900"))) as r:
            return json.loads(r.read())["choices"][0]["message"]["content"]


# ------------------------------------------------------------------ şema + istem
MODELE_KAPALI = {"kontrol.alt_akis"}   # kapıyı dolanabilecek düğümler modele verilmez

_TIP = {"str": {"type": "string"}, "int": {"anyOf": [{"type": "integer"}, {"type": "string"}]},
        "bool": {"anyOf": [{"type": "boolean"}, {"type": "string"}]},
        "list": {"anyOf": [{"type": "array"}, {"type": "string"}]},
        "dict": {"anyOf": [{"type": "object"}, {"type": "string"}]}, "any": {}}


def acik_dugumler() -> list[dict]:
    return [d for d in KAYIT.liste() if d["ad"] not in MODELE_KAPALI]


def plan_semasi(dugumler: list[str] | None = None) -> dict:
    """Kapalı şema: model yalnızca kayıtlı düğümleri ve O DÜĞÜMÜN parametre adlarını yazabilir.
    Uydurma düğüm ya da uydurma parametre gramer seviyesinde imkânsızdır."""
    adim_turleri = []
    for d in acik_dugumler():
        if dugumler and d["ad"] not in dugumler:
            continue
        adim_turleri.append({
            "type": "object",
            "properties": {
                "id": {"type": "string", "pattern": "^[a-z][a-z0-9_]*$"},
                "dugum": {"const": d["ad"]},
                "params": {"type": "object",
                           "properties": {p["ad"]: _TIP.get(p["tip"], {}) for p in d["parametreler"]},
                           "required": [p["ad"] for p in d["parametreler"] if p["zorunlu"]],
                           "additionalProperties": False},
                "bagimli": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["id", "dugum", "params", "bagimli"],
            "additionalProperties": False,
        })
    return {
        "type": "object",
        "properties": {
            "adimlar": {"type": "array", "minItems": 0, "maxItems": 10, "items": {"anyOf": adim_turleri}},
            "red": {"type": "string"},
        },
        "required": ["adimlar"],
        "additionalProperties": False,
    }


def katalog() -> str:
    satirlar = []
    for d in acik_dugumler():
        ps = ", ".join(f"{p['ad']}{'' if p['zorunlu'] else '?'}:{p['tip']}" for p in d["parametreler"])
        satirlar.append(f"- {d['ad']}({ps}) — {d['aciklama']}")
    return "\n".join(satirlar)


SISTEM = """Sen SÜPERZEKA motorunun kontrol modelisin. Kullanıcının isteğini aşağıdaki DÜĞÜMLERLE bir iş akışı planına (JSON) çevirirsin.
KURALLAR:
1. Sadece listedeki düğümleri ve parantez içindeki parametre adlarını kullan ('?' = isteğe bağlı).
2. Her adımın benzersiz kısa id'si olsun: s1, s2, s3...
3. Bir adım önceki adımın çıktısını kullanıyorsa onu 'bagimli' listesine yaz, değeri {{ id.alan }} ile ver.
   Çıktı alanları: shell.run/python.run -> {{ sX.stdout }}, fs.oku -> {{ sX }}, web.oku -> {{ sX.metin }}, http.istek -> {{ sX.govde }}, sistem.bilgi -> {{ sX }}.
4. Dosya yolları göreli olsun ('rapor.txt'), asla '/' ile başlamasın.
5. Hesaplama için python.run kullan ve sonucu print et.
6. En az adımla bitir. İstek düğümlerle yapılamıyorsa adimlar boş, 'red' alanına nedenini yaz.

ÖRNEKLER:
İstek: rapor.txt dosyasına 'merhaba' yaz ve oku
{"adimlar":[{"id":"s1","dugum":"fs.yaz","params":{"yol":"rapor.txt","icerik":"merhaba"},"bagimli":[]},{"id":"s2","dugum":"fs.oku","params":{"yol":"rapor.txt"},"bagimli":["s1"]}]}
İstek: diskteki boş alanı göster ve disk.txt'ye kaydet
{"adimlar":[{"id":"s1","dugum":"shell.run","params":{"komut":"df -h"},"bagimli":[]},{"id":"s2","dugum":"fs.yaz","params":{"yol":"disk.txt","icerik":"{{ s1.stdout }}"},"bagimli":["s1"]}]}
İstek: 2 üzeri 20 kaç
{"adimlar":[{"id":"s1","dugum":"python.run","params":{"kod":"print(2**20)"},"bagimli":[]}]}

DÜĞÜMLER:
{katalog}"""


# ------------------------------------------------------------------ kontrolcü
class Kontrolcu:
    def __init__(self, model: ModelArkaUcu, motor: Motor | None = None, max_tekrar: int = 2,
                 onarim: bool = True, onbellek_dosyasi: str | None = None):
        self.model, self.motor = model, motor or Motor()
        self.max_tekrar, self.onarim = max_tekrar, onarim
        self.onbellek_dosyasi = onbellek_dosyasi
        self.onbellek: dict[str, dict] = {}
        if onbellek_dosyasi and os.path.exists(onbellek_dosyasi):
            try:
                with open(onbellek_dosyasi, encoding="utf-8") as f:
                    self.onbellek = json.load(f)
            except (OSError, ValueError):
                self.onbellek = {}          # bozuk önbellek açılışı engellemez
        self._sistem = SISTEM.replace("{katalog}", katalog())
        self._sema = plan_semasi()
        if hasattr(model, "isit"):
            model.isit(self._sistem)          # açılışta bir kez: ilk istek de hızlı olur
        self._katalog_ozeti = hashlib.sha256(self._sistem.encode()).hexdigest()[:12]

    # -- doğrulama: model çıktısını motor çalıştırmadan önce sıkı kontrol --
    @staticmethod
    def dogrula(plan: dict) -> list[str]:
        hatalar = []
        adimlar = plan.get("adimlar") or []
        if not adimlar:
            return [] if plan.get("red") else ["plan boş (red de yok)"]
        idler = [a.get("id") for a in adimlar]
        if len(set(idler)) != len(idler):
            hatalar.append("tekrarlayan id")
        for a in adimlar:
            try:
                d = KAYIT.al(a.get("dugum", ""))
                d.dogrula(a.get("params") or {})
                bilinmeyen = set(a.get("params") or {}) - {p.ad for p in d.parametreler}
                if bilinmeyen:
                    hatalar.append(f"{a['id']}: bilinmeyen parametre {sorted(bilinmeyen)}")
            except Exception as e:
                hatalar.append(f"{a.get('id')}: {e}")
            for k in ("yol", "kaynak", "hedef", "girdi", "cikti", "arsiv", "dizin"):
                v = (a.get("params") or {}).get(k)
                if isinstance(v, str) and (v.startswith(("/", "..", "~", "\\")) or re.match(r"^[A-Za-z]:", v)):
                    hatalar.append(f"{a.get('id')}: '{k}' göreli olmalı ('{v}' yerine çalışma alanına göre yaz)")
            for ref in re.findall(r"\{\{\s*([a-z][a-z0-9_]*)", json.dumps(a.get("params", {}), ensure_ascii=False)):
                if ref not in ("var", "oge") and ref not in a.get("bagimli", []):
                    hatalar.append(f"{a.get('id')}: '{ref}' çıktısını kullanıyor ama bagimli listesinde yok")
        try:
            _sirala(adimlar)
        except AkisHatasi as e:
            hatalar.append(str(e))
        return hatalar

    def planla(self, istek: str, ek_bilgi: str = "") -> dict:
        anahtar = hashlib.sha256(f"{self._katalog_ozeti}|{istek}|{ek_bilgi}".encode()).hexdigest()
        if anahtar in self.onbellek:                       # aynı istek = aynı plan
            return {**self.onbellek[anahtar], "onbellek": True, "anahtar": anahtar}

        kullanici = f"İSTEK: {istek}\n{ek_bilgi}\n/no_think"
        son_hatalar: list[str] = []
        for deneme in range(self.max_tekrar + 1):
            t0 = time.time()
            ham = self.model.json_uret(self._sistem, kullanici, self._sema)
            try:
                plan = json.loads(ham)
                son_hatalar = self.dogrula(plan)
            except json.JSONDecodeError as e:
                plan, son_hatalar = None, [f"geçersiz JSON: {e}"]
            if not son_hatalar:
                sonuc = {"plan": plan, "deneme": deneme + 1, "sure_sn": round(time.time() - t0, 1)}
                self.onbellek[anahtar] = sonuc
                self._kaydet()
                return {**sonuc, "anahtar": anahtar}
            kullanici = (f"İSTEK: {istek}\n{ek_bilgi}\nÖNCEKİ PLANIN HATALI:\n{ham}\nHATALAR:\n- "
                         + "\n- ".join(son_hatalar) + "\nHataları düzelterek planı yeniden yaz.\n/no_think")
        raise AkisHatasi(f"model {self.max_tekrar + 1} denemede geçerli plan üretemedi: {son_hatalar}")

    def _kaydet(self):
        if self.onbellek_dosyasi:
            if len(self.onbellek) > 2000:                    # sınırsız büyümesin
                for k in list(self.onbellek)[:-2000]:
                    del self.onbellek[k]
            gecici = self.onbellek_dosyasi + ".tmp"
            with open(gecici, "w", encoding="utf-8") as f:
                json.dump(self.onbellek, f, ensure_ascii=False)
            os.replace(gecici, self.onbellek_dosyasi)       # yarım yazılmış önbellek olmaz

    def unut(self, anahtar: str | None):
        """Çalışırken başarısız olan plan önbellekte kalmasın (aynı hata tekrarlanmasın)."""
        if anahtar and self.onbellek.pop(anahtar, None) is not None:
            self._kaydet()

    def yap(self, istek: str, b: Baglam) -> dict:
        """İsteği uçtan uca yerine getir: planla -> çalıştır -> gerekirse onar."""
        p = self.planla(istek)
        if p["plan"].get("red") or not p["plan"].get("adimlar"):
            return {"plan": p, "sonuc": {"durum": "reddedildi", "neden": p["plan"].get("red", ""), "adimlar": {}}}
        sonuc = self.motor.akis_calistir(p["plan"], b)
        tur = {"plan": p, "sonuc": sonuc}
        if sonuc["durum"] != "basarili":
            self.unut(p.get("anahtar"))
        if sonuc["durum"] == "basarisiz" and self.onarim:
            hatalar = {k: v["hata"] for k, v in sonuc["adimlar"].items() if not v["ok"]}
            p2 = self.planla(istek, ek_bilgi="ÖNCEKİ DENEMEDE ÇALIŞMA HATALARI OLDU, farklı bir yol dene:\n"
                                            + json.dumps(hatalar, ensure_ascii=False))
            if not p2["plan"].get("adimlar"):
                return {"plan": p2, "sonuc": sonuc, "onarildi": False}
            sonuc = self.motor.akis_calistir(p2["plan"], Baglam(b.calisma_dizini))
            if sonuc["durum"] != "basarili":
                self.unut(p2.get("anahtar"))
            tur = {"plan": p2, "sonuc": sonuc, "onarildi": True}
        return tur
