"""Veri ve akış kontrol düğümleri (n8n'deki Set, IF, Merge, Code, Wait gibi)."""
import csv
import io
import json
import re
import time

from ..core import Dugum, Param, Risk, dugum


@dugum
class Ayarla(Dugum):
    ad = "veri.ayarla"
    kategori = "veri"
    aciklama = "Değer üretir / değişkene yazar (n8n Set). degisken verilirse var.<ad> olur."
    parametreler = [Param("deger", "any"), Param("degisken", "str", False, None)]

    def calistir(self, b, p):
        if p["degisken"]:
            b.degiskenler[p["degisken"]] = p["deger"]
        return p["deger"]


@dugum
class Karsilastir(Dugum):
    ad = "veri.eger"
    kategori = "kontrol"
    aciklama = "Koşul değerlendirir (n8n IF). islem: == != > < >= <= icerir bos regex. Sonuç {'dogru':bool}."
    parametreler = [Param("sol", "any"), Param("islem", "str", False, "=="), Param("sag", "any", False, None)]

    def calistir(self, b, p):
        s, o, r = p["sol"], p["islem"], p["sag"]

        def sayi(x):
            try:
                return float(x)
            except (TypeError, ValueError):
                return x
        islemler = {
            "==": lambda: s == r, "!=": lambda: s != r,
            ">": lambda: sayi(s) > sayi(r), "<": lambda: sayi(s) < sayi(r),
            ">=": lambda: sayi(s) >= sayi(r), "<=": lambda: sayi(s) <= sayi(r),
            "icerir": lambda: r in s if s is not None else False,
            "bos": lambda: not s,
            "regex": lambda: bool(re.search(str(r), str(s))),
        }
        if o not in islemler:
            raise ValueError(f"bilinmeyen işlem: {o}")
        return {"dogru": bool(islemler[o]())}


@dugum
class Birlestir(Dugum):
    ad = "veri.birlestir"
    kategori = "kontrol"
    aciklama = "Birden çok girdiyi tek yapıda toplar (n8n Merge / havuz). mod: sozluk | liste | duz"
    parametreler = [Param("girdiler", "dict"), Param("mod", "str", False, "sozluk")]

    def calistir(self, b, p):
        g = p["girdiler"]
        if p["mod"] == "liste":
            return list(g.values())
        if p["mod"] == "duz":
            out = []
            for v in g.values():
                out.extend(v if isinstance(v, list) else [v])
            return out
        return g


@dugum
class Filtrele(Dugum):
    ad = "veri.filtrele"
    kategori = "veri"
    aciklama = "Listedeki öğeleri alan + regex ile süzer, isteğe göre alana göre sıralar ve sınırlar."
    parametreler = [Param("liste", "list"), Param("alan", "str", False, None), Param("regex", "str", False, ""),
                    Param("sirala", "str", False, None), Param("ters", "bool", False, False),
                    Param("limit", "int", False, None)]

    def calistir(self, b, p):
        def al(x, alan):
            return x.get(alan) if isinstance(x, dict) and alan else x
        out = [x for x in p["liste"] if re.search(p["regex"], str(al(x, p["alan"])))]
        if p["sirala"]:
            out.sort(key=lambda x: al(x, p["sirala"]), reverse=p["ters"])
        return out[: p["limit"]] if p["limit"] else out


@dugum
class JsonDonustur(Dugum):
    ad = "veri.json"
    kategori = "veri"
    aciklama = "Metni JSON'a çevirir (coz) ya da JSON'u metne (yaz)."
    parametreler = [Param("girdi", "any"), Param("yon", "str", False, "coz")]

    def calistir(self, b, p):
        if p["yon"] == "coz":
            return json.loads(p["girdi"]) if isinstance(p["girdi"], str) else p["girdi"]
        return json.dumps(p["girdi"], ensure_ascii=False, indent=2)


@dugum
class Csv(Dugum):
    ad = "veri.csv"
    kategori = "veri"
    aciklama = "CSV metnini satır listesine çevirir (coz) ya da listeyi CSV'ye (yaz)."
    parametreler = [Param("girdi", "any"), Param("yon", "str", False, "coz")]

    def calistir(self, b, p):
        if p["yon"] == "coz":
            return list(csv.DictReader(io.StringIO(p["girdi"])))
        rows = p["girdi"]
        if not rows:
            return ""
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
        return buf.getvalue()


@dugum
class Metin(Dugum):
    ad = "veri.metin"
    kategori = "veri"
    aciklama = "Metin işlemleri: islem = bol | birles | degistir | bul | buyuk | kucuk | kirp | uzunluk"
    parametreler = [Param("metin", "any"), Param("islem"), Param("arg", "any", False, None),
                    Param("arg2", "any", False, None)]

    def calistir(self, b, p):
        m, i, a, a2 = p["metin"], p["islem"], p["arg"], p["arg2"]
        return {
            "bol": lambda: str(m).split(a) if a else str(m).split(),
            "birles": lambda: (a or "").join(map(str, m)),
            "degistir": lambda: re.sub(a, a2 or "", str(m)),
            "bul": lambda: re.findall(a, str(m)),
            "buyuk": lambda: str(m).upper(), "kucuk": lambda: str(m).lower(),
            "kirp": lambda: str(m).strip(), "uzunluk": lambda: len(m),
        }[i]()


@dugum
class Bekle(Dugum):
    ad = "kontrol.bekle"
    kategori = "kontrol"
    aciklama = "Belirtilen saniye kadar bekler (n8n Wait). En fazla 3600 sn."
    parametreler = [Param("saniye", "int")]

    def calistir(self, b, p):
        s = max(0, min(int(p["saniye"]), 3600))
        time.sleep(s)
        return {"beklendi": s}


@dugum
class AltAkis(Dugum):
    ad = "kontrol.alt_akis"
    kategori = "kontrol"
    aciklama = "Başka bir iş akışını (JSON) aynı bağlamda çalıştırır (n8n Execute Workflow)."
    risk = Risk.YAZMA
    parametreler = [Param("akis", "dict")]

    def calistir(self, b, p):
        from ..workflow import Motor
        derinlik = b.degiskenler.get("_alt_akis_derinlik", 0)
        if derinlik >= 5:
            raise RuntimeError("alt akış en çok 5 derinlik")
        b.degiskenler["_alt_akis_derinlik"] = derinlik + 1
        try:
            ust = getattr(b, "_motor", None)
            sonuc = Motor(ust.kapi if ust else None, iptal=ust.iptal if ust else None).akis_calistir(p["akis"], b)   # aynı kapıdan geçer
        finally:
            b.degiskenler["_alt_akis_derinlik"] = derinlik
        if sonuc["durum"] != "basarili":
            raise RuntimeError(f"alt akış: {sonuc['durum']}")
        return {k: v["veri"] for k, v in sonuc["adimlar"].items()}
