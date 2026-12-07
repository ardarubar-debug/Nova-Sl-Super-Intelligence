"""Web düğümleri: HTTP istek, sayfa metni, bağlantılar, indirme, tarayıcı (Playwright varsa)."""
import ipaddress
import json
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
import os
from html.parser import HTMLParser

from ..core import Dugum, Param, Risk, dugum

UA = "SuperzekaMotor/0.6"
MAKS_YANIT = 50 * 2**20          # http.istek / web.oku: 50 MB
MAKS_INDIRME = 4 * 2**30         # web.indir: 4 GB


def _ic_ag_mi(host: str) -> bool:
    """Ad çözülür, TÜM adresler denetlenir (DNS ile iç ağa kaçış engellenir)."""
    if not host:
        return True
    try:
        adresler = {a[4][0] for a in socket.getaddrinfo(host, None)}
    except socket.gaierror:
        return False      # çözülemiyorsa istek zaten başarısız olur
    for a in adresler:
        ip = ipaddress.ip_address(a.split("%")[0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            return True
    return False


def _url_kontrol(url: str, ic_ag_izin: bool = False) -> str:
    u = urllib.parse.urlparse(url)
    if u.scheme not in ("http", "https"):
        raise ValueError("sadece http/https")
    if not ic_ag_izin and _ic_ag_mi(u.hostname or ""):
        raise PermissionError("iç ağ / yerel adreslere istek engellendi")
    return url


class _Yonlendirme(urllib.request.HTTPRedirectHandler):
    def __init__(self, ic_ag_izin):
        self.ic_ag_izin = ic_ag_izin

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _url_kontrol(newurl, self.ic_ag_izin)        # yönlendirme de denetlenir
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _ac(req, zaman_asimi, ic_ag_izin):
    return urllib.request.build_opener(_Yonlendirme(ic_ag_izin)).open(req, timeout=zaman_asimi)


def _oku(r, sinir):
    parcalar, toplam = [], 0
    while True:
        p = r.read(1 << 20)
        if not p:
            return b"".join(parcalar)
        toplam += len(p)
        if toplam > sinir:
            raise RuntimeError(f"yanıt çok büyük (>{sinir // 2**20} MB)")
        parcalar.append(p)


def _istek(url, yontem="GET", basliklar=None, govde=None, zaman_asimi=30, ic_ag_izin=False):
    veri = None
    h = {"User-Agent": UA, **(basliklar or {})}
    if govde is not None:
        if isinstance(govde, (dict, list)):
            veri = json.dumps(govde).encode()
            h.setdefault("Content-Type", "application/json")
        else:
            veri = str(govde).encode()
    req = urllib.request.Request(_url_kontrol(url, ic_ag_izin), data=veri, headers=h, method=yontem)
    try:
        with _ac(req, zaman_asimi, ic_ag_izin) as r:
            return r.status, dict(r.headers), _oku(r, MAKS_YANIT)
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers or {}), e.read(MAKS_YANIT)


class _Metin(HTMLParser):
    ATLA = {"script", "style", "noscript", "svg", "head"}

    def __init__(self):
        super().__init__()
        self.parcalar, self.linkler, self._atla, self.baslik, self._t = [], [], 0, "", False

    def handle_starttag(self, tag, attrs):
        if tag in self.ATLA:
            self._atla += 1
        if tag == "title":
            self._t = True
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.linkler.append(href)
        if tag in ("p", "br", "div", "li", "h1", "h2", "h3", "tr"):
            self.parcalar.append("\n")

    def handle_endtag(self, tag):
        if tag in self.ATLA and self._atla:
            self._atla -= 1
        if tag == "title":
            self._t = False

    def handle_data(self, d):
        if self._t:
            self.baslik += d
        elif not self._atla:
            self.parcalar.append(d)


@dugum
class HttpIstek(Dugum):
    ad = "http.istek"
    kategori = "web"
    aciklama = "Herhangi bir REST API'ye istek atar (GET/POST/PUT/DELETE). JSON otomatik çözülür."
    risk = Risk.AG
    parametreler = [Param("url"), Param("yontem", "str", False, "GET"), Param("basliklar", "dict", False, None),
                    Param("govde", "any", False, None), Param("zaman_asimi", "int", False, 30)]

    def calistir(self, b, p):
        kod, bas, ham = _istek(p["url"], p["yontem"].upper(), p["basliklar"], p["govde"], p["zaman_asimi"])
        metin = ham.decode("utf-8", "replace")
        try:
            govde = json.loads(metin)
        except ValueError:
            govde = metin
        if kod >= 400:
            raise RuntimeError(f"HTTP {kod}: {metin[:300]}")
        return {"durum": kod, "basliklar": bas, "govde": govde}


@dugum
class SayfaOku(Dugum):
    ad = "web.oku"
    kategori = "web"
    aciklama = "Web sayfasını indirir; başlık, düz metin ve bağlantıları çıkarır."
    risk = Risk.AG
    parametreler = [Param("url"), Param("maks_karakter", "int", False, 50000)]

    def calistir(self, b, p):
        kod, _, ham = _istek(p["url"])
        if kod >= 400:
            raise RuntimeError(f"HTTP {kod}")
        ayr = _Metin()
        ayr.feed(ham.decode("utf-8", "replace"))
        metin = re.sub(r"\n\s*\n+", "\n\n", re.sub(r"[ \t]+", " ", "".join(ayr.parcalar))).strip()
        linkler = sorted({urllib.parse.urljoin(p["url"], l) for l in ayr.linkler if not l.startswith(("#", "javascript:"))})
        return {"baslik": ayr.baslik.strip(), "metin": metin[: p["maks_karakter"]], "linkler": linkler}


@dugum
class Indir(Dugum):
    ad = "web.indir"
    kategori = "web"
    aciklama = "Bir dosyayı URL'den çalışma alanına indirir."
    risk = Risk.AG
    parametreler = [Param("url"), Param("yol")]

    def calistir(self, b, p):
        hedef = b.yol(p["yol"])
        os.makedirs(os.path.dirname(hedef) or ".", exist_ok=True)
        req = urllib.request.Request(_url_kontrol(p["url"]), headers={"User-Agent": UA})
        gecici, toplam = hedef + ".indiriliyor", 0
        try:
            with _ac(req, 120, False) as r, open(gecici, "wb") as f:
                while True:
                    parca = r.read(1 << 20)
                    if not parca:
                        break
                    toplam += len(parca)
                    if toplam > MAKS_INDIRME:
                        raise RuntimeError("dosya çok büyük (>4 GB)")
                    f.write(parca)
            os.replace(gecici, hedef)      # yarım dosya asla hedefte kalmaz
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"HTTP {e.code}")
        finally:
            if os.path.exists(gecici):
                os.remove(gecici)
        return {"yol": p["yol"], "bayt": toplam}


@dugum
class Tarayici(Dugum):
    ad = "web.tarayici"
    kategori = "web"
    aciklama = ("Gerçek tarayıcı (JS çalıştırır). eylemler: [{'tikla':css}, {'yaz':[css,metin]}, "
                "{'bekle':ms}, {'ekran':'dosya.png'}]. Playwright gerekir.")
    risk = Risk.AG
    parametreler = [Param("url"), Param("eylemler", "list", False, [])]

    def calistir(self, b, p):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise RuntimeError("Playwright kurulu değil: paket.kur ['playwright'] + 'playwright install chromium'")
        _url_kontrol(p["url"])
        with sync_playwright() as pw:
            br = pw.chromium.launch(headless=True)
            sayfa = br.new_page()
            sayfa.route("**/*", lambda route: route.abort() if _ic_ag_mi(urllib.parse.urlparse(route.request.url).hostname or "")
                        and not route.request.url.startswith("data:") else route.continue_())
            sayfa.goto(p["url"], timeout=60000)
            ekranlar = []
            for e in p["eylemler"]:
                if "tikla" in e:
                    sayfa.click(e["tikla"])
                elif "yaz" in e:
                    sayfa.fill(e["yaz"][0], e["yaz"][1])
                elif "bekle" in e:
                    sayfa.wait_for_timeout(int(e["bekle"]))
                elif "ekran" in e:
                    sayfa.screenshot(path=b.yol(e["ekran"]), full_page=True)
                    ekranlar.append(e["ekran"])
            sonuc = {"baslik": sayfa.title(), "url": sayfa.url,
                     "metin": sayfa.inner_text("body")[:50000], "ekranlar": ekranlar}
            return sonuc
        # with bloğu tarayıcıyı hata olsa da kapatır
