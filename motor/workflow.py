"""İş akışı motoru (n8n'in kalbi gibi).

Akış JSON örneği:
{
  "ad": "ornek",
  "degiskenler": {"url": "https://example.com"},
  "adimlar": [
    {"id": "indir", "dugum": "http.istek", "params": {"url": "{{ var.url }}"}},
    {"id": "kaydet", "dugum": "fs.yaz", "bagimli": ["indir"],
     "params": {"yol": "sayfa.html", "icerik": "{{ indir.govde }}"}}
  ]
}
- Bağımlılığı olmayan adımlar PARALEL çalışır.
- {{ adim_id.alan.alt }} ile önceki çıktılar, {{ var.x }} ile değişkenler, {{ oge }} ile döngü öğesi kullanılır.
- "kosul": boş/false/0 çıkarsa adım atlanır.  "her_biri": listedeki her öğe için adımı çalıştırır.
- "tekrar": hata halinde tekrar sayısı.  "hata_devam": true ise akış durmaz.
"""
from __future__ import annotations

import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from .core import KAYIT, Baglam, Sonuc
from .gate import Kapi

SABLON = re.compile(r"\{\{\s*([^}]+?)\s*\}\}")


class AkisHatasi(Exception):
    pass


def _yol_coz(kok: Any, yol: str) -> Any:
    cur = kok
    for parca in yol.split("."):
        if isinstance(cur, dict):
            cur = cur.get(parca)
        elif isinstance(cur, list) and parca.lstrip("-").isdigit():
            i = int(parca)
            cur = cur[i] if -len(cur) <= i < len(cur) else None
        else:
            cur = getattr(cur, parca, None)
        if cur is None:
            return None
    return cur


def coz(deger: Any, b: Baglam, oge: Any = None) -> Any:
    """Şablonları gerçek değerlerle değiştir. Tek şablonsa tipi korunur."""
    if isinstance(deger, dict):
        return {k: coz(v, b, oge) for k, v in deger.items()}
    if isinstance(deger, list):
        return [coz(v, b, oge) for v in deger]
    if not isinstance(deger, str):
        return deger

    def bul(ifade: str):
        if ifade == "oge":
            return oge
        if ifade.startswith("oge."):
            return _yol_coz(oge, ifade[4:])
        if ifade.startswith("var."):
            return _yol_coz(b.degiskenler, ifade[4:])
        bas, _, kalan = ifade.partition(".")
        if bas not in b.ciktilar:
            raise AkisHatasi(f"şablon çözülemedi: {ifade}")
        return _yol_coz(b.ciktilar[bas], kalan) if kalan else b.ciktilar[bas]

    tam = SABLON.fullmatch(deger.strip())
    if tam:
        return bul(tam.group(1))

    def yerine(m):
        v = bul(m.group(1))
        return v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
    return SABLON.sub(yerine, deger)


def _dogru_mu(v: Any) -> bool:
    if isinstance(v, str):
        return v.strip().lower() not in ("", "false", "0", "none", "null", "hayir")
    return bool(v)


def _sirala(adimlar: list[dict]) -> list[list[dict]]:
    """Topolojik sıralama -> paralel çalışabilecek katmanlar."""
    ids = {a["id"] for a in adimlar}
    if len(ids) != len(adimlar):
        raise AkisHatasi("tekrarlayan adım id'si")
    kalan = {a["id"]: set(a.get("bagimli", [])) for a in adimlar}
    for aid, deps in kalan.items():
        eksik = deps - ids
        if eksik:
            raise AkisHatasi(f"{aid}: bilinmeyen bağımlılık {eksik}")
    harita = {a["id"]: a for a in adimlar}
    katmanlar, bitti = [], set()
    while kalan:
        hazir = [i for i, d in kalan.items() if d <= bitti]
        if not hazir:
            raise AkisHatasi(f"döngüsel bağımlılık: {list(kalan)}")
        katmanlar.append([harita[i] for i in hazir])
        bitti |= set(hazir)
        for i in hazir:
            del kalan[i]
    return katmanlar


class Motor:
    def __init__(self, kapi: Kapi | None = None, paralel: int = 8, iptal: threading.Event | None = None):
        self.kapi = kapi or Kapi()
        self.paralel = paralel
        self.iptal = iptal or threading.Event()     # set() edilince yeni adım başlamaz

    # ---- tek adım ----
    def adim_calistir(self, adim: dict, b: Baglam) -> Sonuc:
        aid, dad = adim["id"], adim["dugum"]
        t0 = time.time()
        try:
            dugum = KAYIT.al(dad)
            if "kosul" in adim and not _dogru_mu(coz(adim["kosul"], b)):
                b.log(f"{aid}: koşul sağlanmadı, atlandı")
                return Sonuc(True, {"atlandi": True}, dugum=dad, adim=aid)

            ogeler = coz(adim["her_biri"], b) if "her_biri" in adim else [None]
            if not isinstance(ogeler, list):
                raise AkisHatasi(f"{aid}: her_biri bir liste olmalı")

            veriler = []
            for oge in ogeler:
                if self.iptal.is_set():
                    return Sonuc(False, {"iptal": True}, "kullanıcı durdurdu", time.time() - t0, dad, aid)
                params = dugum.dogrula(coz(adim.get("params", {}), b, oge))
                karar, sebep = self.kapi.kontrol(aid, dad, dugum.risk_hesapla(params), params)
                if karar != "izin":
                    return Sonuc(False, {"kapi": karar}, f"kapı: {sebep}", time.time() - t0, dad, aid)
                son_hata = ""
                deneme_sayisi = max(1, min(int(adim.get("tekrar", 0)) + 1, 10))
                for deneme in range(deneme_sayisi):
                    try:
                        veriler.append(dugum.calistir(b, params))
                        son_hata = ""
                        break
                    except Exception as e:
                        son_hata = f"{type(e).__name__}: {e}"
                        b.log(f"{aid}: deneme {deneme + 1} hata: {son_hata}")
                        if deneme + 1 < deneme_sayisi:
                            time.sleep(min(2 ** deneme * 0.2, 3))
                if son_hata:
                    return Sonuc(False, None, son_hata, time.time() - t0, dad, aid)

            veri = veriler if "her_biri" in adim else veriler[0]
            return Sonuc(True, veri, sure_sn=round(time.time() - t0, 3), dugum=dad, adim=aid)
        except Exception as e:
            return Sonuc(False, None, f"{type(e).__name__}: {e}", round(time.time() - t0, 3), dad, aid)

    # ---- tüm akış ----
    def akis_calistir(self, akis: dict, b: Baglam) -> dict:
        if not isinstance(akis, dict) or not isinstance(akis.get("adimlar"), list):
            raise AkisHatasi("akış {'adimlar': [...]} biçiminde olmalı")
        for a in akis["adimlar"]:
            if not isinstance(a, dict) or not a.get("id") or not a.get("dugum"):
                raise AkisHatasi(f"her adımda id ve dugum olmalı: {str(a)[:80]}")
        b.degiskenler.update(akis.get("degiskenler") or {})
        if getattr(b, "_motor", None) is None:
            b._motor = self
        katmanlar = _sirala(akis["adimlar"])
        sonuclar: dict[str, Sonuc] = {}
        durum = "basarili"
        with ThreadPoolExecutor(max_workers=self.paralel) as havuz:
            for katman in katmanlar:
                if self.iptal.is_set():
                    durum = "iptal"
                    break
                # bağımlılığı başarısız olan adımı çalıştırma
                calisacak = []
                for a in katman:
                    kotu = [d for d in a.get("bagimli", []) if not sonuclar[d].ok]
                    if kotu:
                        sonuclar[a["id"]] = Sonuc(False, None, f"bağımlılık başarısız: {kotu}", adim=a["id"], dugum=a["dugum"])
                    else:
                        calisacak.append(a)
                for a, s in zip(calisacak, havuz.map(lambda x: self.adim_calistir(x, b), calisacak)):
                    sonuclar[a["id"]] = s
                    if s.ok:
                        b.ciktilar[a["id"]] = s.veri
                        b.log(f"{a['id']}: tamam ({s.sure_sn}s)")
                    else:
                        b.log(f"{a['id']}: HATA {s.hata}")
                        if s.veri and isinstance(s.veri, dict) and s.veri.get("kapi") == "onay_gerek":
                            durum = "onay_bekliyor"
                        elif s.veri and isinstance(s.veri, dict) and s.veri.get("iptal"):
                            durum = "iptal"
                        elif not a.get("hata_devam"):
                            durum = "basarisiz"
                if durum != "basarili":
                    break
        return {"calisma_id": b.calisma_id, "durum": durum,
                "adimlar": {k: v.json() for k, v in sonuclar.items()}, "kayit": b.kayit}
