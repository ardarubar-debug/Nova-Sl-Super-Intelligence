"""SÜPERZEKA paneli: teknik bilgi gerektirmeyen yerel arayüz.
OpenRouter'a tek tıkla bağlan, Şef ve 12 havariye tıklayarak model seç, isteğini yaz, canlı izle."""
from __future__ import annotations

import json
import mimetypes
import os
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from ..odacik.ayar import SLOTLAR, Kadro
from ..odacik.router import OpenRouter
from .telefon import Telefon, ev_agi_adresleri, qr_svg, qr_terminal
from .uzak import Uzak

# Testlerde ve kapalı ağlarda tüneli kapatmak için: SUPERZEKA_UZAK=0
UZAK_VARSAYILAN = os.environ.get("SUPERZEKA_UZAK", "1") != "0"

BURASI = os.path.dirname(os.path.abspath(__file__))
PANEL = os.path.join(BURASI, "panel.html")
MOBIL = os.path.join(BURASI, "mobil")
MOBIL_ACIK = {"/m/", "/m/index.html", "/manifest.webmanifest", "/sw.js", "/ikon-192.png", "/ikon-512.png", "/ikon.svg"}


def _yerel_secili():
    from .. import modeller
    return modeller.secili()


class Uygulama:
    def __init__(self, kontrolcu_yap, kadro: Kadro, router: OpenRouter, isler_dizini: str, hafiza=None, cark_sinifi=None,
                 telefon: Telefon | None = None):
        self.telefon = telefon or Telefon()
        self.uzak = Uzak(self.telefon)
        self.kontrolcu_yap = kontrolcu_yap          # tembel: ilk işte lokal modeli yükler
        self._kontrolcu = None
        self.kadro, self.router, self.hafiza = kadro, router, hafiza
        self.isler_dizini = isler_dizini
        self.isler: dict[str, dict] = {}
        self.kilit = threading.Lock()               # lokal model aynı anda tek iş
        if cark_sinifi is None:
            from ..cark import Cark
            cark_sinifi = Cark
        self.Cark = cark_sinifi

    def model_degisti(self):
        """Yeni lokal model seçildi/indi: boştaysa bir sonraki işte yeniden yüklenir."""
        if self.kilit.acquire(blocking=False):
            try:
                self._kontrolcu = None
            finally:
                self.kilit.release()

    def kontrolcu(self):
        if self._kontrolcu is None:
            self._kontrolcu = self.kontrolcu_yap()
        return self._kontrolcu

    def is_baslat(self, istek: str) -> str:
        if not istek.strip():
            raise ValueError("istek boş")
        kimlik = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
        is_ = {"id": kimlik, "istek": istek, "durum": "sirada", "olaylar": [], "sonuc": None, "onay": None,
               "baslangic": time.time(), "dizin": os.path.join(self.isler_dizini, kimlik),
               "_cevap": threading.Event(), "_karar": None, "_hepsi": False, "_iptal": threading.Event()}
        self.isler[kimlik] = is_
        for eski in sorted(self.isler.values(), key=lambda x: x["baslangic"])[:-50]:   # bellek sınırlı
            if eski["durum"] not in ("sirada", "calisiyor"):
                self.isler.pop(eski["id"], None)

        def calis():
            olay = lambda m: is_["olaylar"].append({"t": round(time.time() - is_["baslangic"], 1), "m": m})
            def onay_sor(bilgi):
                if is_["_hepsi"]:
                    return True
                if is_["_iptal"].is_set():
                    return False
                ozet = {"dugum": bilgi["dugum"], "risk": bilgi["risk"],
                        "ayrinti": json.dumps(bilgi["params"], ensure_ascii=False, default=str)[:600]}
                is_["_cevap"].clear(); is_["onay"] = ozet
                olay(f"onay bekleniyor: {bilgi['dugum']} ({bilgi['risk']})")
                is_["_cevap"].wait(900)            # 15 dk cevap yoksa reddedilir
                karar, is_["onay"] = is_["_karar"], None
                is_["_karar"] = None
                if karar == "hepsi":
                    is_["_hepsi"] = True
                olay("   onaylandı" if karar in ("evet", "hepsi") else "   reddedildi")
                return karar in ("evet", "hepsi")

            with self.kilit:
                if is_["_iptal"].is_set():
                    is_["durum"] = "iptal"; return
                is_["durum"] = "calisiyor"
                k = None
                try:
                    if self._kontrolcu is None:
                        olay("lokal AI (çark) yükleniyor")
                    k = self.kontrolcu()
                    k.motor.iptal = is_["_iptal"]
                    k.motor.kapi.onay_sor = onay_sor
                    from ..cark import odaciga_danis
                    danis = lambda kip, yuk, kd: odaciga_danis(kip, yuk, kd, router=self.router, iptal=is_["_iptal"])
                    is_["sonuc"] = self.Cark(k, self.kadro, self.hafiza, danis=danis, olay=olay,
                                             iptal=is_["_iptal"]).yap(istek, is_["dizin"])
                    is_["durum"] = is_["sonuc"]["durum"]
                except Exception as e:
                    olay(f"hata: {type(e).__name__}: {e}")
                    is_["durum"] = "hata"
                finally:
                    is_["onay"] = None
                    if k is not None:
                        k.motor.kapi.onay_sor = None
        threading.Thread(target=calis, daemon=True).start()
        return kimlik

    def onayla(self, kimlik: str, karar: str):
        i = self.isler[kimlik]
        if karar not in ("evet", "hayir", "hepsi"):
            raise ValueError("karar: evet | hayir | hepsi")
        i["_karar"] = karar
        i["_cevap"].set()

    # ------------------------------------------------------------ telefon
    def telefon_ac(self, port: int | None = None) -> dict:
        t = self.telefon
        if t.sunucu is None:
            if port is not None:
                t.port = port
            t.sunucu = ThreadingHTTPServer(("0.0.0.0", t.port), _isleyici(self, t.port, ag=True))
            t.port = t.sunucu.server_port
            threading.Thread(target=t.sunucu.serve_forever, daemon=True).start()
            t.ayar_yaz(acik=True, port=t.port)
        if t.ayar().get("uzak", UZAK_VARSAYILAN):
            self.uzak.baslat(t.port)
        return self.telefon_durum()

    def uzak_ayarla(self, acik: bool) -> dict:
        self.telefon.ayar_yaz(uzak=acik)
        if not acik:
            self.uzak.durdur()
        elif self.telefon.sunucu is not None:
            self.uzak.baslat(self.telefon.port)
        return self.telefon_durum()

    def telefon_kapat(self) -> dict:
        t = self.telefon
        if t.sunucu is not None:
            t.sunucu.shutdown(); t.sunucu.server_close(); t.sunucu = None
        self.uzak.durdur()
        t.ayar_yaz(acik=False)
        return self.telefon_durum()

    def telefon_durum(self) -> dict:
        t = self.telefon
        acik = t.sunucu is not None
        uzak = self.uzak.durum()
        return {"acik": acik, "port": t.port, "adresler": ev_agi_adresleri(),
                "uzak": {**uzak, "istenen": t.ayar().get("uzak", UZAK_VARSAYILAN)},
                "eslesme_adresi": t.eslesme_adresi(uzak=uzak["adres"] or None) if acik else "",
                "cihazlar": t.cihazlar()}

    def durdur(self, kimlik: str):
        i = self.isler[kimlik]
        i["_iptal"].set()
        i["_karar"] = "hayir"
        i["_cevap"].set()


def _isleyici(uyg: Uygulama, port: int, ag: bool = False):
    """ag=False: sadece bu bilgisayar (127.0.0.1). ag=True: ev ağı, her istek cihaz anahtarı ister."""
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _json(self, kod, veri):
            ham = json.dumps(veri, ensure_ascii=False, default=str).encode()
            self.send_response(kod)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(ham)))
            self.end_headers()
            self.wfile.write(ham)

        def _yonlendir(self, yer):
            self.send_response(302); self.send_header("Location", yer); self.end_headers()

        def _govde(self):
            return json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")

        def _guvenli(self):
            if ag:      # ev ağı: cihaz anahtarı başlıkta gelir, tarayıcı bunu başka siteye kendiliğinden eklemez
                return self._yetkili()
            # başka sitelerin tarayıcıdan bu panele istek atmasını engelle
            koken = self.headers.get("Origin")
            return koken is None or urlparse(koken).hostname in ("127.0.0.1", "localhost")

        def _yetkili(self, q=None):
            if not ag:
                return True
            bas = self.headers.get("Authorization", "")
            anahtar = bas[7:] if bas.startswith("Bearer ") else (q or {}).get("t")
            return uyg.telefon.dogrula(anahtar)

        def _dosya_gonder(self, yol, tur, onbellek="no-cache"):
            with open(yol, "rb") as f:
                ham = f.read()
            self.send_response(200); self.send_header("Content-Type", tur)
            self.send_header("Cache-Control", onbellek)
            self.send_header("Content-Length", str(len(ham))); self.end_headers(); self.wfile.write(ham)

        def _mobil(self, yol):
            ad = {"/m/": "index.html", "/m/index.html": "index.html"}.get(yol, yol.lstrip("/"))
            tur = {"html": "text/html; charset=utf-8", "webmanifest": "application/manifest+json",
                   "js": "text/javascript; charset=utf-8", "png": "image/png", "svg": "image/svg+xml"}[ad.rsplit(".", 1)[1]]
            return self._dosya_gonder(os.path.join(MOBIL, ad), tur)

        def do_GET(self):
            u = urlparse(self.path); q = {k: v[0] for k, v in parse_qs(u.query).items()}
            try:
                if u.path in MOBIL_ACIK:
                    return self._mobil(u.path)
                if ag and u.path in ("/", "/m"):
                    return self._yonlendir("/m/")
                if ag and not self._yetkili(q):
                    return self._json(401, {"hata": "eşleşme gerekli", "eslesme": True})
                if not ag and u.path.startswith("/api/telefon"):
                    if u.path == "/api/telefon/qr.svg":
                        ham = qr_svg(uyg.telefon.eslesme_adresi(q.get("ip"), uyg.uzak.adres)).encode()
                        self.send_response(200); self.send_header("Content-Type", "image/svg+xml")
                        self.send_header("Cache-Control", "no-store")
                        self.send_header("Content-Length", str(len(ham))); self.end_headers(); return self.wfile.write(ham)
                    return self._json(200, uyg.telefon_durum())
                if u.path == "/api/ben":
                    return self._json(200, {"bilgisayar": os.uname().nodename if hasattr(os, "uname") else "bilgisayar",
                                            "ag": ag})
                if u.path == "/api/openrouter/baslat":
                    return self._json(200, uyg.router.basliksiz_baglanti())
                if u.path == "/":
                    with open(PANEL, "rb") as f:
                        ham = f.read()
                    self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(ham))); self.end_headers(); return self.wfile.write(ham)
                if u.path == "/baglan" and not ag:
                    host = self.headers.get("Host", f"localhost:{port}")
                    return self._yonlendir(uyg.router.baglanti_adresi(f"http://{host}/geri"))
                if u.path == "/geri" and not ag:
                    if "code" not in q:
                        return self._yonlendir("/?hata=baglanti_iptal")
                    uyg.router.kodu_degistir(q["code"], q.get("state", ""))
                    return self._yonlendir("/?baglandi=1")
                if u.path == "/api/durum":
                    return self._json(200, {"bagli": uyg.router.bagli_mi(), "kadro": uyg.kadro.liste(),
                                            "lokal_hazir": uyg._kontrolcu is not None,
                                            "yerel_model": _yerel_secili()})
                if u.path == "/api/yerel":
                    from .. import modeller
                    return self._json(200, {**modeller.durum(), "yuklu": uyg._kontrolcu is not None})
                if u.path == "/api/modeller":
                    liste = uyg.router.modeller(q.get("ara", ""), q.get("ucretsiz") == "1")
                    return self._json(200, {"toplam": len(liste), "modeller": liste if q.get("hepsi") else liste[:80]})
                if u.path == "/api/isler":
                    return self._json(200, [{k: i[k] for k in ("id", "istek", "durum")} for i in
                                            sorted(uyg.isler.values(), key=lambda x: -x["baslangic"])][:20])
                if u.path.startswith("/api/is/"):
                    i = uyg.isler.get(u.path.split("/")[3])
                    if not i:
                        return self._json(404, {"hata": "iş yok"})
                    return self._json(200, {k: i[k] for k in ("id", "istek", "durum", "olaylar", "sonuc", "onay")})
                if u.path == "/api/dosya":
                    i = uyg.isler.get(q.get("is", ""))
                    if not i:
                        return self._json(404, {"hata": "iş yok"})
                    kok = os.path.realpath(i["dizin"]); yol = os.path.realpath(os.path.join(kok, q.get("yol", "")))
                    if not yol.startswith(kok + os.sep) or not os.path.isfile(yol):
                        return self._json(404, {"hata": "dosya yok"})
                    with open(yol, "rb") as f:
                        ham = f.read()
                    tur = mimetypes.guess_type(yol)[0] or "text/plain"
                    if tur.startswith("text/") or tur in ("application/json", "application/javascript"):
                        tur = "text/plain; charset=utf-8"
                    self.send_response(200); self.send_header("Content-Type", tur)
                    self.send_header("Content-Length", str(len(ham))); self.end_headers(); return self.wfile.write(ham)
                self._json(404, {"hata": "yok"})
            except Exception as e:
                if u.path == "/geri" and not ag:
                    return self._yonlendir("/?hata=" + type(e).__name__)
                self._json(400, {"hata": f"{type(e).__name__}: {e}"})

        def do_POST(self):
            u = urlparse(self.path)
            if ag and u.path == "/api/esle":
                try:
                    g = self._govde()
                    return self._json(200, uyg.telefon.esle(g.get("kod", ""), g.get("ad", "")))
                except PermissionError as e:
                    return self._json(403, {"hata": str(e)})
                except Exception as e:
                    return self._json(400, {"hata": f"{type(e).__name__}: {e}"})
            if not self._guvenli():
                return self._json(401 if ag else 403, {"hata": "eşleşme gerekli" if ag else "izin yok", "eslesme": ag})
            try:
                if not ag and u.path == "/api/telefon/ac":
                    return self._json(200, uyg.telefon_ac())
                if not ag and u.path == "/api/telefon/kapat":
                    return self._json(200, uyg.telefon_kapat())
                if not ag and u.path == "/api/telefon/uzak":
                    return self._json(200, uyg.uzak_ayarla(bool(self._govde().get("acik", True))))
                if not ag and u.path == "/api/telefon/yenile":
                    uyg.telefon.eslesme_kodu(yenile=True); return self._json(200, uyg.telefon_durum())
                if u.path == "/api/openrouter/kod":
                    g = self._govde()
                    uyg.router.kodu_degistir(g.get("kod", ""), g.get("durum", "")); return self._json(200, {"bagli": True})
                if u.path == "/api/is":
                    return self._json(200, {"id": uyg.is_baslat(self._govde().get("istek", ""))})
                if u.path.startswith("/api/is/") and u.path.endswith("/onay"):
                    uyg.onayla(u.path.split("/")[3], self._govde().get("karar", "")); return self._json(200, {"ok": True})
                if u.path.startswith("/api/is/") and u.path.endswith("/durdur"):
                    uyg.durdur(u.path.split("/")[3]); return self._json(200, {"ok": True})
                if u.path.startswith("/api/yerel/"):
                    from .. import modeller
                    eylem, ad = u.path.rsplit("/", 1)[1], self._govde().get("ad", "")
                    if eylem == "indir":
                        return self._json(200, modeller.arka_planda_indir(ad, bitince=lambda _a: uyg.model_degisti()))
                    if eylem == "sec":
                        d = modeller.sec(ad); uyg.model_degisti(); return self._json(200, d)
                    if eylem == "sil":
                        d = modeller.sil(ad); uyg.model_degisti(); return self._json(200, d)
                    return self._json(404, {"hata": "yok"})
                if u.path == "/api/baglanti/kes":
                    uyg.router.baglantiyi_kes(); return self._json(200, {"bagli": False})
                if u.path == "/api/anahtar":        # isteyen anahtarı elle de yapıştırabilir
                    uyg.router.anahtar_kaydet(self._govde()["anahtar"]); return self._json(200, {"bagli": True})
                self._json(404, {"hata": "yok"})
            except Exception as e:
                self._json(400, {"hata": f"{type(e).__name__}: {e}"})

        def do_PUT(self):     # /api/slot/<slot>  {"model_id": ...}   |   /api/slot/<slot>/rol {"rol": ...}
            if not self._guvenli():
                return self._json(403, {"hata": "izin yok"})
            p = urlparse(self.path).path.split("/")
            try:
                if len(p) >= 4 and p[1:3] == ["api", "slot"] and p[3] in SLOTLAR:
                    g = self._govde()
                    if len(p) == 5 and p[4] == "rol":
                        uyg.kadro.rol_degistir(p[3], g.get("rol", "")); return self._json(200, uyg.kadro.liste())
                    bilgi = uyg.router.model(g["model_id"])
                    if bilgi is None:
                        return self._json(400, {"hata": "OpenRouter'da böyle bir model yok"})
                    uyg.kadro.ata_router(p[3], g["model_id"], json_destegi=bilgi["json"])
                    return self._json(200, uyg.kadro.liste())
                self._json(404, {"hata": "yok"})
            except Exception as e:
                self._json(400, {"hata": f"{type(e).__name__}: {e}"})

        def do_DELETE(self):
            if not self._guvenli():
                return self._json(401 if ag else 403, {"hata": "izin yok"})
            p = urlparse(self.path).path.split("/")
            if not ag and len(p) == 4 and p[1:3] == ["api", "cihaz"]:
                uyg.telefon.cihaz_sil(p[3]); return self._json(200, uyg.telefon_durum())
            if len(p) == 4 and p[1:3] == ["api", "slot"] and p[3] in SLOTLAR:
                uyg.kadro.bosalt(p[3]); return self._json(200, uyg.kadro.liste())
            self._json(404, {"hata": "yok"})

    return H


def calistir(uyg: Uygulama, port: int = 8765, tarayici_ac: bool = True, adres: str = "127.0.0.1"):
    srv = ThreadingHTTPServer((adres, port), _isleyici(uyg, port, ag=False))
    url = f"http://localhost:{srv.server_port}/"
    print(f"Nova Sl paneli: {url}   (kapatmak için Ctrl+C)", flush=True)
    if uyg.telefon.ayar().get("acik"):          # telefon erişimi daha önce açıldıysa yine aç
        try:
            d = uyg.telefon_ac(uyg.telefon.ayar().get("port"))
            print(f"Telefon erişimi açık: http://{d['adresler'][0]}:{d['port']}/m/", flush=True)
        except OSError as e:
            print(f"Telefon erişimi açılamadı: {e}", flush=True)
    if tarayici_ac:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    return srv
