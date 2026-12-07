"""Telefon uygulaması: QR eşleşme, cihaz anahtarı, ev ağı kapısı güvenliği."""
import json
import os
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import parse_qs, urlparse

import pytest

from motor.__main__ import hazirla
from motor.arayuz.sunucu import Uygulama, calistir
from motor.arayuz.telefon import Telefon, qr_svg, qr_terminal
from motor.odacik.ayar import Kadro
from motor.odacik.router import OpenRouter
from motor.workflow import Motor

hazirla()


@pytest.fixture
def ortam(tmp_path, monkeypatch):
    for v in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv("NO_PROXY", "*")

    class K:
        def __init__(self): self.motor = Motor()
        def yap(self, istek, b):
            akis = {"adimlar": [{"id": "s1", "dugum": "fs.yaz", "params": {"yol": "cikti.txt", "icerik": "telefondan"}}]}
            return {"plan": {"plan": akis}, "sonuc": self.motor.akis_calistir(akis, b)}
    k = K()
    router = OpenRouter(str(tmp_path / "a.json"), istek=lambda y, u, g: {"key": "sk-or-tel"} if "auth/keys" in u else {"data": []})
    uyg = Uygulama(lambda: k, Kadro(str(tmp_path / "o.json")), router, str(tmp_path / "isler"),
                   telefon=Telefon(str(tmp_path / "cihazlar.json"), port=0))
    yerel = calistir(uyg, 0, tarayici_ac=False)
    threading.Thread(target=yerel.serve_forever, daemon=True).start()
    d = uyg.telefon_ac(0)
    yield uyg, f"http://127.0.0.1:{yerel.server_port}", f"http://127.0.0.1:{d['port']}"
    uyg.telefon_kapat(); yerel.shutdown()


def iste(adres, yontem="GET", govde=None, anahtar=None):
    bas = {"Content-Type": "application/json"}
    if anahtar:
        bas["Authorization"] = "Bearer " + anahtar
    req = urllib.request.Request(adres, data=json.dumps(govde).encode() if govde is not None else None, headers=bas, method=yontem)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            ham = r.read()
            return r.status, (json.loads(ham) if r.headers.get("Content-Type", "").startswith("application/json") else ham)
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def esles(uyg, ag):
    kod = parse_qs(urlparse(uyg.telefon.eslesme_adresi()).fragment)["e"][0]
    k, d = iste(ag + "/api/esle", "POST", {"kod": kod, "ad": "Android telefon"})
    assert k == 200
    return d["anahtar"], kod


def test_uygulama_dosyalari_acik_api_kapali(ortam):
    uyg, yerel, ag = ortam
    for yol in ("/m/", "/manifest.webmanifest", "/sw.js", "/ikon-192.png", "/ikon-512.png"):
        assert iste(ag + yol)[0] == 200, yol
    man = json.loads(iste(ag + "/manifest.webmanifest")[1])
    assert man["display"] == "standalone" and {i["sizes"] for i in man["icons"]} >= {"192x192", "512x512"}
    for yol in ("/api/durum", "/api/modeller", "/api/isler", "/api/telefon", "/api/openrouter/baslat"):
        k, d = iste(ag + yol)
        assert k == 401 and d.get("eslesme"), yol
    assert iste(ag + "/api/is", "POST", {"istek": "x"})[0] == 401
    assert iste(ag + "/api/slot/sef", "DELETE")[0] == 401
    assert iste(ag + "/baglan")[0] == 401


def test_eslesme_tek_kullanimlik_ve_anahtar_calisir(ortam):
    uyg, yerel, ag = ortam
    anahtar, kod = esles(uyg, ag)
    assert iste(ag + "/api/esle", "POST", {"kod": kod})[0] == 403          # ikinci kez olmaz
    assert iste(ag + "/api/durum", anahtar="yanlis")[0] == 401
    k, d = iste(ag + "/api/durum", anahtar=anahtar)
    assert k == 200 and len(d["kadro"]) == 13
    assert iste(ag + "/api/ben", anahtar=anahtar)[1]["ag"] is True
    assert uyg.telefon.cihazlar()[0]["ad"] == "Android telefon"
    assert "sk-" not in open(uyg.telefon.dosya).read() and anahtar not in open(uyg.telefon.dosya).read()  # sadece özet saklanır


def test_telefon_yonetimi_sadece_bilgisayardan(ortam):
    uyg, yerel, ag = ortam
    anahtar, _ = esles(uyg, ag)
    assert iste(ag + "/api/telefon", anahtar=anahtar)[0] == 404              # telefondan cihaz yönetilemez
    assert iste(ag + "/api/telefon/ac", "POST", {}, anahtar=anahtar)[0] == 404
    assert iste(ag + "/api/telefon/qr.svg", anahtar=anahtar)[0] == 404
    k, d = iste(yerel + "/api/telefon")
    assert k == 200 and d["acik"] and len(d["cihazlar"]) == 1 and "#e=" in d["eslesme_adresi"]
    k, svg = iste(yerel + "/api/telefon/qr.svg")
    assert k == 200 and svg.startswith(b"<svg")
    k, d = iste(yerel + "/api/cihaz/" + d["cihazlar"][0]["id"], "DELETE")
    assert k == 200 and not d["cihazlar"]
    assert iste(ag + "/api/durum", anahtar=anahtar)[0] == 401                # çıkarılan telefon giremez


def test_telefondan_is_onay_dosya(ortam):
    uyg, yerel, ag = ortam
    anahtar, _ = esles(uyg, ag)
    k, d = iste(ag + "/api/is", "POST", {"istek": "dosya yaz"}, anahtar=anahtar)
    assert k == 200
    for _ in range(100):
        k, i = iste(ag + f"/api/is/{d['id']}", anahtar=anahtar)
        if i["durum"] not in ("sirada", "calisiyor"):
            break
        time.sleep(0.05)
    assert "cikti.txt" in i["sonuc"]["dosyalar"]
    yol = f"/api/dosya?is={d['id']}&yol=cikti.txt"
    assert iste(ag + yol)[0] == 401
    k, ham = iste(ag + yol + "&t=" + anahtar)
    assert k == 200 and ham == b"telefondan"
    assert iste(ag + f"/api/dosya?is={d['id']}&yol=../../cihazlar.json&t={anahtar}")[0] == 404   # yol hapsi


def test_telefondan_openrouter_baglanir(ortam):
    uyg, yerel, ag = ortam
    anahtar, _ = esles(uyg, ag)
    k, d = iste(ag + "/api/openrouter/baslat", anahtar=anahtar)
    assert k == 200 and "callback_url" not in d["adres"] and "code_challenge=" in d["adres"]
    assert iste(ag + "/api/openrouter/kod", "POST", {"kod": "abc", "durum": "uydurma"}, anahtar=anahtar)[0] == 400
    k, _ = iste(ag + "/api/openrouter/kod", "POST", {"kod": " abc ", "durum": d["durum"]}, anahtar=anahtar)
    assert k == 200 and uyg.router.anahtar() == "sk-or-tel"
    assert iste(ag + "/api/durum", anahtar=anahtar)[1]["bagli"] is True


def test_kaba_kuvvet_sinirli(tmp_path):
    t = Telefon(str(tmp_path / "c.json"))
    t.eslesme_kodu()
    for _ in range(10):
        with pytest.raises(PermissionError):
            t.esle("yanlis")
    kod = t.eslesme_kodu()
    with pytest.raises(PermissionError, match="çok fazla"):
        t.esle(kod)                                                           # doğru kod bile bir dakika bekler


def test_eslesme_kodu_suresi_dolar(tmp_path, monkeypatch):
    import motor.arayuz.telefon as tm
    t = Telefon(str(tmp_path / "c.json"))
    kod = t.eslesme_kodu()
    monkeypatch.setattr(tm, "ESLESME_SURESI", -1)
    with pytest.raises(PermissionError, match="süresi"):
        t.esle(kod)


def test_telefon_erisimi_hatirlanir(tmp_path, monkeypatch):
    for v in ("HTTP_PROXY", "http_proxy"):
        monkeypatch.delenv(v, raising=False)
    t = Telefon(str(tmp_path / "c.json"), port=0)
    uyg = Uygulama(lambda: None, Kadro(str(tmp_path / "o.json")), OpenRouter(str(tmp_path / "a.json")), str(tmp_path / "i"), telefon=t)
    uyg.telefon_ac(0); uyg.telefon.sunucu.shutdown(); uyg.telefon.sunucu.server_close(); uyg.telefon.sunucu = None
    t2 = Telefon(str(tmp_path / "c.json"), port=0)
    t2.ayar_yaz(port=0)
    uyg2 = Uygulama(lambda: None, Kadro(str(tmp_path / "o.json")), OpenRouter(str(tmp_path / "a.json")), str(tmp_path / "i"), telefon=t2)
    srv = calistir(uyg2, 0, tarayici_ac=False)
    try:
        assert uyg2.telefon.sunucu is not None
    finally:
        uyg2.telefon_kapat(); srv.server_close()
    assert Telefon(str(tmp_path / "c.json")).ayar()["acik"] is False


def test_qr_uretimi():
    svg = qr_svg("http://192.168.1.20:8766/m/#e=" + "x" * 24)
    assert svg.startswith("<svg") and "<path" in svg
    assert len(qr_terminal("http://a").splitlines()) > 5
