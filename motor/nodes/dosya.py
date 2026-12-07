"""Dosya sistemi ve arşiv düğümleri (hepsi çalışma alanına hapsedilir)."""
import glob
import hashlib
import json
import os
import shutil
import tarfile
import zipfile

from ..core import Dugum, Param, Risk, dugum

MAKS_ACILAN = 8 * 2**30


@dugum
class Oku(Dugum):
    ad = "fs.oku"
    kategori = "dosya"
    aciklama = "Metin dosyası okur. json=true ise ayrıştırır."
    parametreler = [Param("yol"), Param("json", "bool", False, False)]

    def calistir(self, b, p):
        with open(b.yol(p["yol"]), encoding="utf-8") as f:
            icerik = f.read()
        return json.loads(icerik) if p["json"] else icerik


@dugum
class Yaz(Dugum):
    ad = "fs.yaz"
    kategori = "dosya"
    aciklama = "Dosyaya yazar (klasörleri oluşturur). icerik dict/list ise JSON yazar."
    risk = Risk.YAZMA
    parametreler = [Param("yol"), Param("icerik", "any"), Param("ekle", "bool", False, False)]

    def calistir(self, b, p):
        yol = b.yol(p["yol"])
        os.makedirs(os.path.dirname(yol) or ".", exist_ok=True)
        icerik = p["icerik"]
        # küçük modeller düz metni {"metin": "..."} diye sarabiliyor: .json olmayan dosyada aç
        if isinstance(icerik, dict) and not str(p["yol"]).lower().endswith((".json", ".jsonl")):
            metin_anahtari = next((k for k in ("icerik", "metin", "content", "text", "body") if isinstance(icerik.get(k), str)), None)
            if metin_anahtari:
                icerik = icerik[metin_anahtari]
            elif len(icerik) == 1 and isinstance(next(iter(icerik.values())), str):
                icerik = next(iter(icerik.values()))
        if isinstance(icerik, (dict, list)):
            icerik = json.dumps(icerik, ensure_ascii=False, indent=2)
        if isinstance(icerik, bytes):
            with open(yol, "ab" if p["ekle"] else "wb") as f:
                f.write(icerik)
        else:
            with open(yol, "a" if p["ekle"] else "w", encoding="utf-8") as f:
                f.write("" if icerik is None else str(icerik))
        return {"yol": p["yol"], "bayt": os.path.getsize(yol)}


@dugum
class Listele(Dugum):
    ad = "fs.listele"
    kategori = "dosya"
    aciklama = "Glob kalıbıyla dosya listeler (ör. **/*.py)."
    parametreler = [Param("kalip", "str", False, "*")]

    def calistir(self, b, p):
        kok = b.yol(".")
        sonuc = []
        for y in sorted(glob.glob(os.path.join(kok, p["kalip"]), recursive=True)):
            sonuc.append({"yol": os.path.relpath(y, kok), "klasor": os.path.isdir(y),
                          "bayt": os.path.getsize(y) if os.path.isfile(y) else 0})
        return sonuc


@dugum
class Kopyala(Dugum):
    ad = "fs.kopyala"
    kategori = "dosya"
    aciklama = "Dosya ya da klasör kopyalar / taşır (tasi=true)."
    risk = Risk.YAZMA
    parametreler = [Param("kaynak"), Param("hedef"), Param("tasi", "bool", False, False)]

    def calistir(self, b, p):
        k, h = b.yol(p["kaynak"]), b.yol(p["hedef"])
        os.makedirs(os.path.dirname(h) or ".", exist_ok=True)
        if p["tasi"]:
            shutil.move(k, h)
        elif os.path.isdir(k):
            shutil.copytree(k, h, dirs_exist_ok=True)
        else:
            shutil.copy2(k, h)
        return {"hedef": p["hedef"]}


@dugum
class Sil(Dugum):
    ad = "fs.sil"
    kategori = "dosya"
    aciklama = "Dosya/klasör siler. Geri alınamaz, onay ister."
    risk = Risk.YIKICI
    parametreler = [Param("yol")]

    def calistir(self, b, p):
        y = b.yol(p["yol"])
        if y == os.path.realpath(b.calisma_dizini):
            raise PermissionError("çalışma alanının kökü silinemez")
        shutil.rmtree(y) if os.path.isdir(y) else os.remove(y)
        return {"silindi": p["yol"]}


@dugum
class Ozet(Dugum):
    ad = "fs.ozet"
    kategori = "dosya"
    aciklama = "Dosyanın SHA-256 özetini ve boyutunu döner (bütünlük kontrolü)."
    parametreler = [Param("yol")]

    def calistir(self, b, p):
        h = hashlib.sha256()
        with open(b.yol(p["yol"]), "rb") as f:
            for parca in iter(lambda: f.read(1 << 20), b""):
                h.update(parca)
        return {"sha256": h.hexdigest(), "bayt": os.path.getsize(b.yol(p["yol"]))}


@dugum
class Arsivle(Dugum):
    ad = "arsiv.olustur"
    kategori = "dosya"
    aciklama = "Klasör ya da dosyaları zip / tar.gz yapar."
    risk = Risk.YAZMA
    parametreler = [Param("kaynak"), Param("hedef"), Param("bicim", "str", False, "zip")]

    def calistir(self, b, p):
        k, h = b.yol(p["kaynak"]), b.yol(p["hedef"])
        if p["bicim"] == "zip":
            with zipfile.ZipFile(h, "w", zipfile.ZIP_DEFLATED) as z:
                if os.path.isdir(k):
                    for kok, _, dosyalar in os.walk(k):
                        for d in dosyalar:
                            tam = os.path.join(kok, d)
                            if os.path.realpath(tam) == h or os.path.islink(tam):
                                continue        # arşiv kendini ve bağlantıları içermesin
                            z.write(tam, os.path.relpath(tam, os.path.dirname(k)))
                else:
                    z.write(k, os.path.basename(k))
        else:
            with tarfile.open(h, "w:gz") as t:
                t.add(k, arcname=os.path.basename(k))
        return {"arsiv": p["hedef"], "bayt": os.path.getsize(h)}


@dugum
class Ac(Dugum):
    ad = "arsiv.ac"
    kategori = "dosya"
    aciklama = "zip / tar arşivini açar (yol kaçışlarına karşı korumalı)."
    risk = Risk.YAZMA
    parametreler = [Param("arsiv"), Param("hedef", "str", False, ".")]

    def calistir(self, b, p):
        a, h = b.yol(p["arsiv"]), b.yol(p["hedef"])
        os.makedirs(h, exist_ok=True)
        if zipfile.is_zipfile(a):
            with zipfile.ZipFile(a) as z:
                bilgiler = z.infolist()
                if sum(i.file_size for i in bilgiler) > MAKS_ACILAN:
                    raise RuntimeError("arşiv açılınca çok büyük (zip bombası koruması)")
                for ad in z.namelist():
                    b.yol(os.path.join(p["hedef"], ad))   # kaçış kontrolü
                z.extractall(h)
                return {"dosyalar": z.namelist()}
        with tarfile.open(a) as t:
            uyeler = t.getmembers()
            if sum(m.size for m in uyeler) > MAKS_ACILAN:
                raise RuntimeError("arşiv açılınca çok büyük")
            try:
                t.extractall(h, filter="data")
            except TypeError:                         # filter desteklemeyen eski Python
                for m in uyeler:
                    b.yol(os.path.join(p["hedef"], m.name))
                    if m.issym() or m.islnk() or m.isdev():
                        raise PermissionError(f"arşivde güvensiz öğe: {m.name}")
                t.extractall(h)
            return {"dosyalar": t.getnames()}
