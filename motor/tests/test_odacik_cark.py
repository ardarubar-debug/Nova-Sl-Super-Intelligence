import ast, json, os, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from motor.__main__ import hazirla, motor_olustur
from motor.cark import ISCI, Cark, odaciga_danis
from motor.odacik.ayar import SLOTLAR, Kadro

hazirla()
STDLIB = set(sys.stdlib_module_names)


def test_isci_sadece_standart_kutuphane():
    agac = ast.parse(open(ISCI, encoding="utf-8").read())
    modul = set()
    for n in ast.walk(agac):
        if isinstance(n, ast.Import):
            modul |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            assert n.level == 0, "göreli import yasak"
            modul.add(n.module.split(".")[0])
    assert modul <= STDLIB, modul - STDLIB


def test_kadro_13_slot_ve_atama(tmp_path):
    k = Kadro(str(tmp_path / "o.json"))
    assert SLOTLAR[0] == "sef" and len(SLOTLAR) == 13
    k.ata("h5", taban_url="http://x/v1", model="m", anahtar_env="X_KEY")
    assert Kadro(str(tmp_path / "o.json")).slotlar["h5"]["model"] == "m"
    with pytest.raises(KeyError):
        k.ata("h13", taban_url="u", model="m")
    k.bosalt("h5")
    assert not Kadro(str(tmp_path / "o.json")).slotlar["h5"].get("model")


@pytest.fixture
def sahte_api():
    gorulen = []

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            g = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            sistem = g["messages"][0]["content"]
            gorulen.append({"model": g["model"], "auth": self.headers.get("Authorization")})
            if "YAPILMA SIRASINA" in sistem:
                c = {"analiz": "kod + belge", "gorevler": [
                    {"sira": 2, "havari": "h5", "baslik": "belge", "tarif": "README yaz"},
                    {"sira": 1, "havari": "h2", "baslik": "kod", "tarif": "fib.py yaz"}]}
            elif "havarisin" in sistem:
                if "fib.py" in g["messages"][1]["content"].split("SENİN GÖREVİN")[1]:
                    c = {"cozum": "fonksiyon", "dosyalar": [{"yol": "fib.py", "icerik": "def fib(n): ..."}], "motor_istegi": "fib.py çalıştır"}
                else:
                    c = {"cozum": "belge", "dosyalar": [{"yol": "README.md", "icerik": "# Fib"}], "motor_istegi": ""}
            elif "ÇARK RAPORU" in g["messages"][1]["content"]:
                c = {"tamam": True, "degerlendirme": "iyi", "kullaniciya": "Hazır.", "eksikler": []}
            else:
                c = {}
            ham = json.dumps({"choices": [{"message": {"content": json.dumps(c)}}]}).encode()
            self.send_response(200); self.send_header("Content-Length", str(len(ham))); self.end_headers()
            self.wfile.write(ham)

        def log_message(self, *a): pass

    s = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}/v1", gorulen
    s.shutdown()


def _proxy_temizle(mp):
    for v in ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy", "ALL_PROXY", "all_proxy"):
        mp.delenv(v, raising=False)


def test_odacik_izole_surecte_planlar_ve_degerlendirir(tmp_path, sahte_api, monkeypatch):
    url, gorulen = sahte_api
    _proxy_temizle(monkeypatch)
    monkeypatch.setenv("SEF_KEY", "s1")
    k = Kadro(str(tmp_path / "o.json"))
    k.ata("sef", taban_url=url, model="sef-model", anahtar_env="SEF_KEY")
    k.ata("h2", taban_url=url, model="kod-model")
    k.ata("h5", taban_url=url, model="yazi-model")
    r = odaciga_danis("planla", {"gorev": "fibonacci"}, k)
    assert r["ok"], r
    assert [x["havari"] for x in r["kuyruk"]] == ["h2", "h5"]          # şefin sırası korunur
    assert r["kuyruk"][0]["dosyalar"][0]["yol"] == "fib.py"
    d = odaciga_danis("degerlendir", {"gorev": "fibonacci", "rapor": []}, k)
    assert d["ok"] and d["tamam"] and d["kullaniciya"] == "Hazır."
    assert "Bearer s1" in {g["auth"] for g in gorulen}


def test_uctan_uca_dongu_gercek_odacik(tmp_path, sahte_api, monkeypatch):
    url, _ = sahte_api
    _proxy_temizle(monkeypatch)
    k = Kadro(str(tmp_path / "o.json"))
    for s_ in ("sef", "h2", "h5"):
        k.ata(s_, taban_url=url, model="m")
    kon = SahteKontrolcu(motor_olustur(set(), str(tmp_path / "d.jsonl")))
    olaylar = []
    r = Cark(kon, k, olay=olaylar.append).yap("fibonacci", str(tmp_path / "w"))
    assert r["durum"] == "basarili", r
    assert (tmp_path / "w/fib.py").exists() and (tmp_path / "w/README.md").exists()
    assert kon.gelen[0].startswith("fib.py çalıştır")
    assert r["kullaniciya"] == "Hazır." and any("şefe gitti" in o for o in olaylar)


def test_isci_ortami_temiz(tmp_path):
    """İşçi motor paketini göremez ve başka sırları almaz."""
    import subprocess
    kod = "import sys,os,json;\ntry:\n import motor; m=True\nexcept ImportError: m=False\nprint(json.dumps({'motor':m,'gizli':'GIZLI_BASKA' in os.environ}))"
    p = subprocess.run([sys.executable, "-I", "-S", "-c", kod], capture_output=True, text=True, cwd=str(tmp_path),
                       env={"PATH": os.environ["PATH"]})
    assert json.loads(p.stdout) == {"motor": False, "gizli": False}


class SahteKontrolcu:
    def __init__(self, motor): self.motor, self.gelen = motor, []
    def yap(self, istek, b):
        self.gelen.append(istek)
        return {"plan": {"plan": {"adimlar": []}}, "sonuc": {"durum": "basarili", "adimlar": {}}}


def _kadro(tmp_path):
    k = Kadro(str(tmp_path / "o.json")); k.ata("sef", taban_url="http://x/v1", model="m"); return k


def test_sef_eksik_bulursa_cark_tamamlar(tmp_path):
    cagri = []
    def sahte(kip, yuk, kd):
        cagri.append(kip)
        if kip == "planla":
            return {"ok": True, "gorevler": [], "kuyruk": [
                {"sira": 1, "havari": "h1", "baslik": "a", "dosyalar": [{"yol": "a.txt", "icerik": "merhaba {{ ad }}"}], "motor_istegi": ""}]}
        if cagri.count("degerlendir") == 1:
            return {"ok": True, "tamam": False, "kullaniciya": "", "eksikler": [
                {"baslik": "b eksik", "dosyalar": [{"yol": "b.txt", "icerik": "b"}], "motor_istegi": "b.txt'yi zip'le"}]}
        return {"ok": True, "tamam": True, "kullaniciya": "Tamamlandı.", "eksikler": []}
    kon = SahteKontrolcu(motor_olustur(set(), str(tmp_path / "d.jsonl")))
    r = Cark(kon, _kadro(tmp_path), danis=sahte).yap("x", str(tmp_path / "w"))
    assert cagri == ["planla", "degerlendir", "degerlendir"]
    assert r["durum"] == "basarili" and r["kullaniciya"] == "Tamamlandı." and len(r["turlar"]) == 2
    assert (tmp_path / "w/a.txt").read_text() == "merhaba {{ ad }}" and (tmp_path / "w/b.txt").exists()
    assert kon.gelen[0].startswith("b.txt'yi zip'le")


def test_tamamlama_turu_sinirli(tmp_path):
    def sahte(kip, yuk, kd):
        if kip == "planla":
            return {"ok": True, "kuyruk": [{"sira": 1, "baslik": "a", "dosyalar": [], "motor_istegi": "x"}]}
        return {"ok": True, "tamam": False, "eksikler": [{"baslik": "yine", "dosyalar": [], "motor_istegi": "y"}]}
    r = Cark(SahteKontrolcu(motor_olustur(set(), str(tmp_path / "d.jsonl"))), _kadro(tmp_path),
             danis=sahte, max_tamamlama=2).yap("x", str(tmp_path / "w"))
    assert len(r["turlar"]) == 3 and r["durum"] == "kismi"


def test_cark_kacis_yolunu_engeller(tmp_path):
    sahte = lambda kip, y, kd: ({"ok": True, "kuyruk": [{"sira": 1, "dosyalar": [{"yol": "../../disari.txt", "icerik": "x"}], "motor_istegi": ""}]}
                                if kip == "planla" else {"ok": True, "tamam": True, "eksikler": []})
    r = Cark(SahteKontrolcu(motor_olustur(set(), str(tmp_path / "d.jsonl"))), _kadro(tmp_path), danis=sahte).yap("x", str(tmp_path / "w"))
    assert r["durum"] == "kismi" and not (tmp_path / "disari.txt").exists()


def test_odacik_basarisizsa_yerel_model_devam(tmp_path):
    kon = SahteKontrolcu(motor_olustur(set(), str(tmp_path / "d.jsonl")))
    r = Cark(kon, _kadro(tmp_path), danis=lambda *a: {"ok": False, "hata": "x"}).yap("bilgi.json yaz", str(tmp_path / "w"))
    assert kon.gelen == ["bilgi.json yaz"] and "uyari" in r


def test_sef_yoksa_yerel_model_tek_basina(tmp_path):
    kon = SahteKontrolcu(motor_olustur(set(), str(tmp_path / "d.jsonl")))
    r = Cark(kon, Kadro(str(tmp_path / "o.json"))).yap("bilgi.json yaz", str(tmp_path / "w"))
    assert kon.gelen == ["bilgi.json yaz"] and "uyari" in r


def test_motor_hatasi_donguyu_oldurmez(tmp_path):
    class Patlayan(SahteKontrolcu):
        def yap(self, istek, b): raise TimeoutError("timed out")
    sahte = lambda kip, y, kd: ({"ok": True, "kuyruk": [{"sira": 1, "dosyalar": [], "motor_istegi": "çalıştır"},
                                                        {"sira": 2, "dosyalar": [{"yol": "b.txt", "icerik": "b"}], "motor_istegi": ""}]}
                                if kip == "planla" else {"ok": True, "tamam": False, "kullaniciya": "1. iş olmadı", "eksikler": []})
    r = Cark(Patlayan(motor_olustur(set(), str(tmp_path / "d.jsonl"))), _kadro(tmp_path), danis=sahte).yap("x", str(tmp_path / "w"))
    assert [x["durum"] for x in r["turlar"][0]["rapor"]] == ["basarisiz", "basarili"]
    assert (tmp_path / "w/b.txt").exists() and r["kullaniciya"] == "1. iş olmadı"
