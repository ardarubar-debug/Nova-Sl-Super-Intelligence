import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from motor.arayuz.sunucu import Uygulama, calistir
from motor.odacik.ayar import Kadro
from motor.odacik.router import ORTAM_ADI, TABAN, OpenRouter
from motor.tests.test_odacik_cark import SahteKontrolcu, motor_olustur

MODELLER = {"data": [
    {"id": "anthropic/claude-x", "name": "Claude X", "context_length": 200000,
     "pricing": {"prompt": "0.000003", "completion": "0.000015"}, "supported_parameters": ["response_format"]},
    {"id": "meta/llama-free", "name": "Llama Free", "context_length": 8000,
     "pricing": {"prompt": "0", "completion": "0"}, "supported_parameters": []}]}


def sahte_istek(cagrilar):
    def f(yontem, url, govde):
        cagrilar.append((yontem, url, govde))
        if url.endswith("/models"):
            return MODELLER
        if url.endswith("/auth/keys"):
            return {"key": "sk-or-test"}
        raise AssertionError(url)
    return f


class Yonlendirmesiz(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def kur(tmp_path):
    cag = []
    router = OpenRouter(str(tmp_path / "anahtar.json"), istek=sahte_istek(cag))
    kadro = Kadro(str(tmp_path / "o.json"))
    kon = SahteKontrolcu(motor_olustur(set(), str(tmp_path / "d.jsonl")))
    uyg = Uygulama(lambda: kon, kadro, router, str(tmp_path / "isler"))
    srv = calistir(uyg, 0, tarayici_ac=False)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{srv.server_port}", uyg, cag, kon, srv


def iste(url, yontem="GET", govde=None, acici=None):
    req = urllib.request.Request(url, data=json.dumps(govde).encode() if govde is not None else None,
                                 headers={"Content-Type": "application/json"}, method=yontem)
    with (acici or urllib.request.build_opener()).open(req, timeout=10) as r:
        return r.status, r.headers, r.read()


def test_panel_baglan_sec_calistir(tmp_path, monkeypatch):
    for v in ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    adres, uyg, cag, kon, srv = kur(tmp_path)
    try:
        assert "Nova Sl" in iste(adres + "/")[2].decode()
        assert json.loads(iste(adres + "/api/durum")[2])["bagli"] is False

        # 1) tek tık bağlantı: OpenRouter'a PKCE yönlendirmesi
        acici = urllib.request.build_opener(Yonlendirmesiz)
        try:
            iste(adres + "/baglan", acici=acici); assert False
        except urllib.error.HTTPError as e:
            yer = e.headers["Location"]
        q = urllib.parse.parse_qs(urllib.parse.urlparse(yer).query)
        assert yer.startswith("https://openrouter.ai/auth?") and q["code_challenge_method"] == ["S256"]
        assert q["callback_url"][0].endswith("/geri")
        # 2) OpenRouter geri döner → anahtar alınır ve 0600 saklanır
        try:
            iste(adres + "/geri?code=KOD&state=" + q["state"][0], acici=acici)
        except urllib.error.HTTPError as e:
            assert e.headers["Location"] == "/?baglandi=1"
        assert cag[-1][2]["code"] == "KOD" and cag[-1][2]["code_verifier"]
        assert uyg.router.anahtar() == "sk-or-test"
        assert oct(os.stat(tmp_path / "anahtar.json").st_mode & 0o777) == "0o600"
        # sahte state reddedilir
        try:
            iste(adres + "/geri?code=X&state=sahte", acici=acici)
        except urllib.error.HTTPError as e:
            assert "hata=" in e.headers["Location"]

        # 3) model ara ve tıkla-seç
        d = json.loads(iste(adres + "/api/modeller?ara=claude")[2])
        assert [m["id"] for m in d["modeller"]] == ["anthropic/claude-x"] and d["modeller"][0]["giris_1m"] == 3.0
        assert [m["id"] for m in json.loads(iste(adres + "/api/modeller?ucretsiz=1")[2])["modeller"]] == ["meta/llama-free"]
        iste(adres + "/api/slot/sef", "PUT", {"model_id": "anthropic/claude-x"})
        iste(adres + "/api/slot/h3", "PUT", {"model_id": "meta/llama-free"})
        iste(adres + "/api/slot/h3/rol", "PUT", {"rol": "Hemşirelik uzmanı"})
        sef = uyg.kadro.slotlar["sef"]
        assert sef["taban_url"] == TABAN and sef["anahtar_env"] == ORTAM_ADI and sef["json_destegi"] is True
        assert uyg.kadro.slotlar["h3"]["json_destegi"] is False and uyg.kadro.slotlar["h3"]["rol"] == "Hemşirelik uzmanı"
        assert "sk-or" not in (tmp_path / "o.json").read_text()        # anahtar kadro dosyasına yazılmaz
        try:
            iste(adres + "/api/slot/h1", "PUT", {"model_id": "yok/model"}); assert False
        except urllib.error.HTTPError as e:
            assert e.code == 400

        # 4) iş başlat, canlı izle, dosya indir (odacık sahte)
        uyg.Cark = lambda k, kd, h, danis, olay, iptal=None: __import__("motor.cark", fromlist=["Cark"]).Cark(
            k, kd, h, olay=olay, danis=lambda kip, y, kk: (
                {"ok": True, "kuyruk": [{"sira": 1, "havari": "h3", "baslik": "rapor",
                                         "dosyalar": [{"yol": "rapor.md", "icerik": "# tamam"}], "motor_istegi": ""}]}
                if kip == "planla" else {"ok": True, "tamam": True, "kullaniciya": "Rapor hazır.", "eksikler": []}))
        is_id = json.loads(iste(adres + "/api/is", "POST", {"istek": "rapor yaz"})[2])["id"]
        for _ in range(50):
            d = json.loads(iste(adres + f"/api/is/{is_id}")[2])
            if d["durum"] not in ("sirada", "calisiyor"):
                break
            time.sleep(0.1)
        assert d["durum"] == "basarili" and d["sonuc"]["kullaniciya"] == "Rapor hazır."
        assert any("şefe gitti" in o["m"] for o in d["olaylar"])
        assert iste(adres + f"/api/dosya?is={is_id}&yol=rapor.md")[2] == b"# tamam"
        try:
            iste(adres + f"/api/dosya?is={is_id}&yol=../../anahtar.json"); assert False
        except urllib.error.HTTPError as e:
            assert e.code == 404

        # 5) başka siteden gelen istek reddedilir
        req = urllib.request.Request(adres + "/api/baglanti/kes", data=b"{}", method="POST",
                                     headers={"Origin": "https://kotu.example", "Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=5); assert False
        except urllib.error.HTTPError as e:
            assert e.code == 403
        assert uyg.router.bagli_mi()
    finally:
        srv.shutdown()


def test_router_anahtari_isciye_gecer(tmp_path, monkeypatch):
    from motor.cark import odaciga_danis
    r = OpenRouter(str(tmp_path / "a.json"), istek=sahte_istek([])); r.anahtar_kaydet("sk-or-gizli")
    k = Kadro(str(tmp_path / "o.json")); k.ata_router("sef", "anthropic/claude-x")
    goren = {}
    import subprocess
    gercek = subprocess.Popen
    def yakala(argv, **kw):
        goren.update(kw["env"])
        return gercek([os.sys.executable, "-c", "print('{\"ok\": true}')"], **{k: v for k, v in kw.items() if k != "env"})
    monkeypatch.setattr(subprocess, "Popen", yakala)
    assert odaciga_danis("planla", {"gorev": "x"}, k, router=r) == {"ok": True}
    assert goren[ORTAM_ADI] == "sk-or-gizli"
