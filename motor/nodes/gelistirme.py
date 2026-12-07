"""Geliştirme ve medya düğümleri: git, derleme/test, görsel, AI nöron çağrısı."""
import os
import re
import shutil
import sys

from ..core import Dugum, Param, Risk, dugum
from ..sandbox import calistir


def _calis(argv, b, t=300):
    r = calistir(argv, b.calisma_dizini, t)
    if r.kod != 0:
        raise RuntimeError(f"{argv[0]} hata ({r.kod}): {r.stderr.strip()[-800:]}")
    return {"stdout": r.stdout, "stderr": r.stderr}


@dugum
class Git(Dugum):
    ad = "git"
    kategori = "gelistirme"
    aciklama = "Git işlemleri: islem = clone | status | add | commit | log | diff | pull | init"
    risk = Risk.AG
    parametreler = [Param("islem"), Param("arg", "list", False, []), Param("dizin", "str", False, ".")]
    IZINLI = {"clone", "status", "add", "commit", "log", "diff", "pull", "init", "checkout", "branch"}

    def risk_hesapla(self, p):
        return Risk.AG if p["islem"] in ("clone", "pull") else Risk.YAZMA

    def calistir(self, b, p):
        if p["islem"] not in self.IZINLI:
            raise ValueError(f"izinsiz git işlemi: {p['islem']}")
        for a in map(str, p["arg"]):   # git argümanıyla komut çalıştırmayı engelle
            if re.match(r"^(-c$|-c\S|--config|--upload-pack|--receive-pack|--exec|-u$|--template|ext::)", a) or "ext::" in a:
                raise PermissionError(f"izinsiz git argümanı: {a}")
        return _calis(["git", "-C", b.yol(p["dizin"]), p["islem"], *map(str, p["arg"])], b)


@dugum
class Derle(Dugum):
    ad = "kod.derle"
    kategori = "gelistirme"
    aciklama = "Projeyi dile göre derler/kontrol eder: dil = python | c | cpp | go | rust | node | make"
    risk = Risk.YAZMA
    parametreler = [Param("dil"), Param("kaynak", "str", False, "."), Param("cikti", "str", False, "a.out")]

    def calistir(self, b, p):
        k, c = b.yol(p["kaynak"]), b.yol(p["cikti"])
        komut = {
            "python": [sys.executable, "-m", "compileall", "-q", k],
            "c": ["gcc", "-O2", "-Wall", k, "-o", c],
            "cpp": ["g++", "-O2", "-Wall", k, "-o", c],
            "go": ["go", "build", "-o", c, k],
            "rust": ["rustc", "-O", k, "-o", c],
            "node": ["node", "--check", k],
            "make": ["make", "-C", k],
        }.get(p["dil"])
        if not komut:
            raise ValueError(f"desteklenmeyen dil: {p['dil']}")
        if komut[0] != sys.executable and not shutil.which(komut[0]):
            raise RuntimeError(f"{komut[0]} kurulu değil (paket.kur ile kurulabilir)")
        return {**_calis(komut, b, 600), "basarili": True}


@dugum
class Test(Dugum):
    ad = "kod.test"
    kategori = "gelistirme"
    aciklama = "Testleri çalıştırır: arac = pytest | unittest | npm | go | cargo"
    risk = Risk.YAZMA
    parametreler = [Param("arac", "str", False, "pytest"), Param("dizin", "str", False, ".")]

    def calistir(self, b, p):
        komutlar = {"pytest": [sys.executable, "-m", "pytest", "-q"], "unittest": [sys.executable, "-m", "unittest", "-q"],
                    "npm": ["npm", "test", "--silent"], "go": ["go", "test", "./..."], "cargo": ["cargo", "test"]}
        if p["arac"] not in komutlar:
            raise ValueError(f"arac şunlardan biri olmalı: {', '.join(komutlar)}")
        komut = komutlar[p["arac"]]
        r = calistir(komut, b.yol(p["dizin"]), 900)
        return {"gecti": r.kod == 0, "kod": r.kod, "cikti": (r.stdout + r.stderr)[-5000:]}


@dugum
class Gorsel(Dugum):
    ad = "gorsel.islem"
    kategori = "medya"
    aciklama = ("ImageMagick ile görsel işler: islem = boyut (arg '800x600') | donustur | kirp (arg 'WxH+X+Y') "
                "| dondur (arg derece) | yazi (arg metin) | bilgi")
    risk = Risk.YAZMA
    parametreler = [Param("girdi"), Param("islem"), Param("cikti", "str", False, None), Param("arg", "str", False, "")]

    def calistir(self, b, p):
        im = shutil.which("magick") or shutil.which("convert")
        if not im:
            raise RuntimeError("ImageMagick kurulu değil")
        if str(p["arg"]).lstrip().startswith("@"):
            raise PermissionError("'@' ile dosya okutma engellendi")
        g = b.yol(p["girdi"])
        if p["islem"] == "bilgi":
            out = _calis(([im, "identify"] if im.endswith("magick") else ["identify"]) + [g], b)["stdout"].split()
            return {"bicim": out[1], "boyut": out[2]}
        c = b.yol(p["cikti"] or p["girdi"])
        a = p["arg"]
        if p["islem"] in ("boyut", "kirp") and not re.fullmatch(r"[\dx+%!<>^]+", a):
            raise ValueError("geçersiz geometri")
        islem = p["islem"]
        if islem == "boyut":
            ek = ["-resize", a]
        elif islem == "donustur":
            ek = []
        elif islem == "kirp":
            ek = ["-crop", a, "+repage"]
        elif islem == "dondur":
            ek = ["-rotate", str(float(a or 0))]
        elif islem == "yazi":
            ek = ["-gravity", "south", "-pointsize", "36", "-fill", "white", "-annotate", "+0+20", a]
        else:
            raise ValueError(f"bilinmeyen işlem: {islem}")
        _calis([im, g, *ek, c], b)
        return {"cikti": os.path.relpath(c, b.calisma_dizini)}


@dugum
class Noron(Dugum):
    ad = "ai.noron"
    kategori = "ai"
    aciklama = ("OpenAI uyumlu herhangi bir AI API'sine (nöron) istek atar. "
                "anahtar ortam değişkeninden okunur (anahtar_env), akışa asla yazılmaz.")
    risk = Risk.AG
    parametreler = [Param("taban_url"), Param("model"), Param("mesaj"), Param("sistem", "str", False, None),
                    Param("anahtar_env", "str", False, "AI_API_KEY"), Param("sicaklik", "any", False, 0.2)]

    def calistir(self, b, p):
        from .web import _istek
        import json
        anahtar = os.environ.get(p["anahtar_env"])
        if not anahtar:
            raise RuntimeError(f"{p['anahtar_env']} ortam değişkeni yok")
        mesajlar = ([{"role": "system", "content": p["sistem"]}] if p["sistem"] else []) + \
                   [{"role": "user", "content": p["mesaj"]}]
        if not re.fullmatch(r"[A-Z0-9_]*(KEY|TOKEN)[A-Z0-9_]*", p["anahtar_env"]):
            raise PermissionError("anahtar_env adı ..._KEY ya da ..._TOKEN biçiminde olmalı")
        kod, _, ham = _istek(p["taban_url"].rstrip("/") + "/chat/completions", "POST",
                             {"Authorization": f"Bearer {anahtar}"},
                             {"model": p["model"], "messages": mesajlar, "temperature": float(p["sicaklik"])}, 180,
                             ic_ag_izin=True)     # yerel Ollama / llama.cpp sunucusu da kullanılabilsin
        if kod >= 400:
            raise RuntimeError(f"nöron HTTP {kod}: {ham[:300]!r}")
        v = json.loads(ham)
        return {"metin": v["choices"][0]["message"]["content"], "model": p["model"], "kullanim": v.get("usage")}
