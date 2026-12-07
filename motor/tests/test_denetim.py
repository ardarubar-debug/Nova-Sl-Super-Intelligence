"""Denetim testleri (v0.7): kenar durumlar, güvenlik açıkları, kararlılık."""
import io
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from motor.__main__ import hazirla
from motor.beyin import Kontrolcu
from motor.cark import Cark, odaciga_danis
from motor.core import Baglam, KAYIT, Risk
from motor.gate import Kapi, Politika
from motor.odacik.ayar import Kadro
from motor.sandbox import calistir
from motor.workflow import AkisHatasi, Motor

hazirla()


@pytest.fixture
def b(tmp_path):
    return Baglam(str(tmp_path))


def tek(dugum, params, b, onay=(), kapi=None):
    m = Motor(kapi or Kapi(Politika(onayli=set(onay))))
    return m.akis_calistir({"adimlar": [{"id": "x", "dugum": dugum, "params": params}]}, b)


# ------------------------------------------------------------------ makine koruma kapısı
@pytest.mark.parametrize("komut", [
    "rm -rf /", "rm -rf /*", "rm -fr ~", "rm -r -f /", "rm -rf $HOME", "rm -rf ~/", "rm -Rf /etc",
    "sudo rm -rf --no-preserve-root /", "chmod -R 777 /", "chown -R x:x /usr", "mkfs.ext4 /dev/sda1",
    "dd if=/dev/zero of=/dev/sda", "shutdown -h now", "systemctl reboot", ":(){ :|:& };:", "find / -delete",
    "cat x > /dev/nvme0n1", "wipefs -a /dev/sdb"])
def test_sistemi_bozan_komutlar_reddedilir(b, komut):
    r = tek("shell.run", {"komut": komut}, b, onay=["x"])          # onaylı olsa bile
    assert r["durum"] == "basarisiz" and "makine koruması" in r["adimlar"]["x"]["hata"]


@pytest.mark.parametrize("komut,risk", [
    ("ls", Risk.OKUMA), ("echo a > a.txt", Risk.YAZMA), ("cp -r a b", Risk.YAZMA),
    ("echo x >> ~/.bashrc", Risk.YIKICI), ("cat a | tee /etc/hosts", Risk.YIKICI), ("mv a /usr/bin/", Risk.YIKICI),
    ("FOO=1 rm a", Risk.YIKICI), ("env rm a", Risk.YIKICI), ("bash -c 'ls'", Risk.SISTEM),
    ("pip install x", Risk.SISTEM), ("curl https://x", Risk.AG), ("git reset --hard", Risk.YIKICI),
    ("ls 2>/dev/null", Risk.OKUMA), ("echo a > ../disari.txt", Risk.YIKICI)])
def test_komut_riski(komut, risk):
    from motor.nodes.sistem import komut_riski
    assert komut_riski(komut) == risk


def test_proje_icinde_silme_reddedilmez_onay_ister(b):
    r = tek("shell.run", {"komut": "rm -rf build"}, b)
    assert r["durum"] == "onay_bekliyor"


def test_onay_sor_evet_ve_hayir(b):
    open(os.path.join(b.calisma_dizini, "a.txt"), "w").close()
    sorulan = []
    hayir = Kapi(onay_sor=lambda bilgi: sorulan.append(bilgi) or False)
    assert tek("fs.sil", {"yol": "a.txt"}, b, kapi=hayir)["durum"] == "basarisiz"
    assert os.path.exists(os.path.join(b.calisma_dizini, "a.txt")) and sorulan[0]["risk"] == "YIKICI"
    evet = Kapi(onay_sor=lambda bilgi: True)
    assert tek("fs.sil", {"yol": "a.txt"}, b, kapi=evet)["durum"] == "basarili"
    patlayan = Kapi(onay_sor=lambda bilgi: 1 / 0)                    # hata = ret, çökme yok
    assert tek("shell.run", {"komut": "curl x"}, b, kapi=patlayan)["durum"] == "basarisiz"


def test_kapi_gunlugu_paralelde_bozulmaz(b, tmp_path):
    g = str(tmp_path / "g.jsonl")
    m = Motor(Kapi(gunluk=g), paralel=16)
    m.akis_calistir({"adimlar": [{"id": f"s{i}", "dugum": "veri.ayarla", "params": {"deger": i}}
                                 for i in range(60)]}, b)
    satirlar = open(g).read().splitlines()
    assert len(satirlar) == 60 and all(json.loads(s)["karar"] == "izin" for s in satirlar)


# ------------------------------------------------------------------ sandbox
def test_gizli_anahtarlar_komuta_gecmez(b, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "QWX1zz"); monkeypatch.setenv("GH_TOKEN", "QWX2zz")
    monkeypatch.setenv("SUPERZEKA_OPENROUTER", "QWX3zz"); monkeypatch.setenv("NORMAL_DEGISKEN", "gorunur")
    r = tek("shell.run", {"komut": "env"}, b)
    cikti = r["adimlar"]["x"]["veri"]["stdout"]
    assert "QWX" not in cikti and "gorunur" in cikti


def test_utf8_olmayan_cikti_ve_eksik_program(tmp_path):
    r = calistir([sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'\\xff\\xfe ok')"], str(tmp_path))
    assert r.kod == 0 and "ok" in r.stdout
    assert calistir(["olmayan-program-xyz"], str(tmp_path)).kod == 127


def test_zaman_asimi_cocuklari_da_oldurur(tmp_path):
    t = time.time()
    r = calistir(["bash", "-c", "sleep 30 & sleep 30; wait"], str(tmp_path), zaman_asimi=1)
    assert r.zaman_asimi and time.time() - t < 15


# ------------------------------------------------------------------ web
@pytest.mark.parametrize("url", ["http://localhost/", "http://127.0.0.1:8080/", "http://10.0.0.1/",
                                 "http://192.168.1.1/", "http://169.254.169.254/latest/meta-data/",
                                 "http://[::1]/", "http://0.0.0.0/", "file:///etc/passwd", "ftp://x/"])
def test_ic_ag_ve_dosya_semasi_engellenir(b, url):
    r = tek("http.istek", {"url": url}, b, onay=["x"])
    assert r["durum"] == "basarisiz"
    assert any(k in r["adimlar"]["x"]["hata"] for k in ("iç ağ", "http/https"))


def test_yonlendirme_ile_ic_aga_kacis_engellenir():
    from motor.nodes.web import _Yonlendirme
    req = urllib.request.Request("https://example.com/")
    with pytest.raises(PermissionError):
        _Yonlendirme(False).redirect_request(req, None, 302, "Found", {}, "http://127.0.0.1/admin")


def test_git_komut_calistirma_argumani_engellenir(b):
    for arg in (["-c", "core.sshCommand=touch x"], ["--upload-pack=touch x"], ["ext::sh -c touch% x"]):
        r = tek("git", {"islem": "clone", "arg": arg}, b, onay=["x"])
        assert r["durum"] == "basarisiz" and "izinsiz git" in r["adimlar"]["x"]["hata"]


def test_noron_rastgele_ortam_degiskenini_gonderemez(b, monkeypatch):
    monkeypatch.setenv("HOME_PASSWORD", "x")
    r = tek("ai.noron", {"taban_url": "https://api.example.com/v1", "model": "m", "mesaj": "a",
                         "anahtar_env": "HOME_PASSWORD"}, b, onay=["x"])
    assert r["durum"] == "basarisiz" and "anahtar_env" in r["adimlar"]["x"]["hata"]


# ------------------------------------------------------------------ dosya / arşiv
def test_zip_kendini_icermez(b):
    os.makedirs(os.path.join(b.calisma_dizini, "p"))
    open(os.path.join(b.calisma_dizini, "p", "a.txt"), "w").write("a")
    r = tek("arsiv.olustur", {"kaynak": "p", "hedef": "p/p.zip"}, b)
    assert r["durum"] == "basarili"
    assert zipfile.ZipFile(os.path.join(b.calisma_dizini, "p", "p.zip")).namelist() == ["p/a.txt"]


def test_zip_bombasi_ve_kacis(b, monkeypatch):
    import motor.nodes.dosya as d
    with zipfile.ZipFile(os.path.join(b.calisma_dizini, "kotu.zip"), "w") as z:
        z.writestr("../../kacis.txt", "x")
    assert tek("arsiv.ac", {"arsiv": "kotu.zip"}, b)["durum"] == "basarisiz"
    with zipfile.ZipFile(os.path.join(b.calisma_dizini, "buyuk.zip"), "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("a.txt", "0" * 100_000)
    monkeypatch.setattr(d, "MAKS_ACILAN", 1000)
    r = tek("arsiv.ac", {"arsiv": "buyuk.zip", "hedef": "c"}, b)
    assert r["durum"] == "basarisiz" and "büyük" in r["adimlar"]["x"]["hata"]


@pytest.mark.parametrize("yol", ["/etc/passwd", "../x", "~/x", "a/../../x", "a\x00b"])
def test_yol_hapsi(b, yol):
    assert tek("fs.yaz", {"yol": yol, "icerik": "x"}, b)["durum"] == "basarisiz"


# ------------------------------------------------------------------ iş akışı
def test_gecersiz_akis_anlasilir_hata(b):
    for akis in ({}, {"adimlar": "x"}, {"adimlar": [{"id": "a"}]}, {"adimlar": [5]}):
        with pytest.raises(AkisHatasi):
            Motor().akis_calistir(akis, b)


def test_durdur_yeni_adimi_baslatmaz(b):
    m = Motor()
    akis = {"adimlar": [{"id": "a", "dugum": "kontrol.bekle", "params": {"saniye": 1}},
                        {"id": "b", "dugum": "fs.yaz", "params": {"yol": "b.txt", "icerik": "x"}, "bagimli": ["a"]}]}
    threading.Timer(0.2, m.iptal.set).start()
    r = m.akis_calistir(akis, b)
    assert r["durum"] == "iptal" and not os.path.exists(os.path.join(b.calisma_dizini, "b.txt"))


def test_tekrar_sinirli_ve_son_denemeden_sonra_beklemez(b):
    t = time.time()
    r = Motor().akis_calistir({"adimlar": [{"id": "a", "dugum": "fs.oku", "params": {"yol": "yok.txt"},
                                            "tekrar": 2}]}, b)
    assert r["durum"] == "basarisiz" and time.time() - t < 1.5


def test_alt_akis_ust_kapidan_gecer_ve_derinlik_sinirli(b):
    sil = {"adimlar": [{"id": "s", "dugum": "fs.sil", "params": {"yol": "a.txt"}}]}
    open(os.path.join(b.calisma_dizini, "a.txt"), "w").close()
    r = tek("kontrol.alt_akis", {"akis": sil}, b, kapi=Kapi(onay_sor=lambda bilgi: False))
    assert r["durum"] == "basarisiz" and os.path.exists(os.path.join(b.calisma_dizini, "a.txt"))
    ic = {"adimlar": [{"id": "z", "dugum": "veri.ayarla", "params": {"deger": 1}}]}
    for _ in range(7):
        ic = {"adimlar": [{"id": "z", "dugum": "kontrol.alt_akis", "params": {"akis": ic}}]}
    r = tek("kontrol.alt_akis", {"akis": ic}, b)
    assert r["durum"] == "basarisiz" and "derinlik" in json.dumps(r, ensure_ascii=False)


# ------------------------------------------------------------------ beyin
class Model:
    def __init__(self, cevaplar): self.cevaplar = list(cevaplar)
    def json_uret(self, s, k, sema): return self.cevaplar.pop(0)


def test_basarisiz_plan_onbellekte_kalmaz(tmp_path):
    kotu = json.dumps({"adimlar": [{"id": "s1", "dugum": "fs.oku", "params": {"yol": "yok.txt"}, "bagimli": []}]})
    on = str(tmp_path / "on.json")
    k = Kontrolcu(Model([kotu, json.dumps({"adimlar": [], "red": "yapamam"})]), Motor(), onbellek_dosyasi=on)
    k.yap("yok.txt oku", Baglam(str(tmp_path)))
    assert json.load(open(on)) == {} or all("yok.txt" not in json.dumps(v) for v in json.load(open(on)).values())


def test_bozuk_onbellek_acilisi_engellemez(tmp_path):
    on = tmp_path / "on.json"; on.write_text("{bozuk")
    assert Kontrolcu(Model([]), Motor(), onbellek_dosyasi=str(on)).onbellek == {}


def test_windows_ve_ev_yolu_reddedilir():
    for yol in ("~/a", "C:/a", "\\\\sunucu\\a"):
        plan = {"adimlar": [{"id": "s1", "dugum": "fs.yaz", "params": {"yol": yol, "icerik": "x"}, "bagimli": []}]}
        assert Kontrolcu.dogrula(plan)


# ------------------------------------------------------------------ çark
class SahteK:
    def __init__(self): self.motor = Motor()
    def yap(self, istek, b): return {"plan": {"plan": {"adimlar": []}}, "sonuc": {"durum": "basarili", "adimlar": {}}}


def _kadro(tmp_path):
    k = Kadro(str(tmp_path / "o.json")); k.ata("sef", taban_url="http://x/v1", model="m"); return k


def test_cark_bozuk_odacik_cevaplarinda_cokmez(tmp_path):
    def danis(kip, yuk, kd):
        if kip == "planla":
            return {"ok": True, "kuyruk": ["metin", {"sira": 1, "dosyalar": "yanlis", "motor_istegi": None},
                                           {"sira": 2, "dosyalar": [{"yol": "a.txt"}, 5, {"icerik": "x"}]}]}
        return {"ok": True, "tamam": False, "eksikler": ["metin", {"baslik": "b", "dosyalar": [{"yol": "b.txt", "icerik": {"x": 1}}]}]}
    r = Cark(SahteK(), _kadro(tmp_path), danis=danis, max_tamamlama=1).yap("x", str(tmp_path / "c"))
    assert r["durum"] in ("basarili", "kismi") and "a.txt" in r["dosyalar"] and "b.txt" in r["dosyalar"]


def test_cark_odacik_hatasini_kullaniciya_aciklar(tmp_path):
    r = Cark(SahteK(), _kadro(tmp_path), danis=lambda *a: {"ok": False, "hata": "hesapta kredi yetersiz"}).yap("x", str(tmp_path / "c"))
    assert "kredi yetersiz" in r["uyari"]


def test_odacik_durdurulabilir(tmp_path, monkeypatch):
    import motor.cark as c
    monkeypatch.setattr(c, "ISCI", str(tmp_path / "yavas.py"))
    (tmp_path / "yavas.py").write_text("import time; time.sleep(60)")
    iptal = threading.Event(); threading.Timer(0.5, iptal.set).start()
    t = time.time()
    assert odaciga_danis("planla", {"gorev": "x"}, _kadro(tmp_path), iptal=iptal)["hata"] == "durduruldu"
    assert time.time() - t < 5
    assert "cevap vermedi" in odaciga_danis("planla", {"gorev": "x"}, _kadro(tmp_path), zaman_asimi=1)["hata"]


# ------------------------------------------------------------------ odacık işçisi: anlaşılır API hataları
@pytest.fixture
def hata_api():
    durum = {"kod": 402, "sayac": 0}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_POST(self):
            durum["sayac"] += 1
            self.rfile.read(int(self.headers["Content-Length"]))
            ham = b'{"error":{"message":"x"}}'
            self.send_response(durum["kod"]); self.send_header("Content-Length", str(len(ham))); self.end_headers()
            self.wfile.write(ham)
    s = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}/v1", durum
    s.shutdown()


@pytest.mark.parametrize("kod,metin", [(401, "anahtarı geçersiz"), (402, "kredi yetersiz"), (404, "model bulunamadı")])
def test_api_hatasi_anlasilir_ve_tekrar_denemez(hata_api, monkeypatch, kod, metin):
    for v in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
        monkeypatch.delenv(v, raising=False)
    import importlib.util
    from motor.cark import ISCI
    spec = importlib.util.spec_from_file_location("isci", ISCI); isci = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(isci)
    url, durum = hata_api
    durum["kod"] = kod
    with pytest.raises(RuntimeError, match=metin):
        isci.model_cagir({"slot": "sef", "model": "m", "taban_url": url}, "s", "k", 5)
    assert durum["sayac"] == 1


# ------------------------------------------------------------------ panel: onay ve durdur
def test_panel_onay_ve_durdur(tmp_path, monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    for v in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
        monkeypatch.delenv(v, raising=False)
    from motor.arayuz.sunucu import Uygulama, calistir as panel
    from motor.odacik.router import OpenRouter

    class K:
        def __init__(self): self.motor = Motor()
        def yap(self, istek, bb):
            akis = {"adimlar": [{"id": "s1", "dugum": "shell.run", "params": {"komut": "curl --version >/dev/null; echo ok > ag.txt"}},
                                {"id": "s2", "dugum": "kontrol.bekle", "params": {"saniye": 3}, "bagimli": ["s1"]},
                                {"id": "s3", "dugum": "fs.yaz", "params": {"yol": "son.txt", "icerik": "x"}, "bagimli": ["s2"]}]}
            return {"plan": {"plan": akis}, "sonuc": self.motor.akis_calistir(akis, bb)}
    k = K()
    uyg = Uygulama(lambda: k, Kadro(str(tmp_path / "o.json")), OpenRouter(str(tmp_path / "a.json")), str(tmp_path / "isler"))
    srv = panel(uyg, 0, tarayici_ac=False); threading.Thread(target=srv.serve_forever, daemon=True).start()
    adres = f"http://127.0.0.1:{srv.server_port}"

    def iste(yol, govde=None):
        req = urllib.request.Request(adres + yol, data=json.dumps(govde).encode() if govde is not None else None,
                                     headers={"Content-Type": "application/json"}, method="POST" if govde is not None else "GET")
        return json.loads(urllib.request.urlopen(req, timeout=10).read())
    try:
        kimlik = iste("/api/is", {"istek": "ağ işi"})["id"]
        for _ in range(100):
            d = iste(f"/api/is/{kimlik}")
            if d["onay"]:
                break
            time.sleep(0.05)
        assert d["onay"]["risk"] == "AG" and "curl" in d["onay"]["ayrinti"]
        iste(f"/api/is/{kimlik}/onay", {"karar": "evet"})
        for _ in range(100):
            if os.path.exists(os.path.join(uyg.isler[kimlik]["dizin"], "ag.txt")):
                break
            time.sleep(0.05)
        iste(f"/api/is/{kimlik}/durdur", {})
        for _ in range(200):
            d = iste(f"/api/is/{kimlik}")
            if d["durum"] not in ("sirada", "calisiyor"):
                break
            time.sleep(0.05)
        assert d["durum"] == "iptal"
        assert not os.path.exists(os.path.join(uyg.isler[kimlik]["dizin"], "son.txt"))
    finally:
        srv.shutdown()


def test_hafiza_paralel_yazim(tmp_path):
    from motor.hafiza import Hafiza
    h = Hafiza(str(tmp_path / "alt" / "h.db"))
    ts = [threading.Thread(target=lambda i=i: h.kaydet(f"istek {i} kod", {"gorevler": [{"yetenek": "h1"}]}, {}, "basarili"))
          for i in range(30)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert h.db.execute("SELECT COUNT(*) FROM is_kaydi").fetchone()[0] == 30 and h.benzer("kod istek")
