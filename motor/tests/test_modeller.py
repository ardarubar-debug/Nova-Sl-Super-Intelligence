import http.server, importlib, os, threading
import pytest


@pytest.fixture
def M(tmp_path, monkeypatch):
    monkeypatch.setenv("SUPERZEKA_EV", str(tmp_path))
    from motor import modeller
    return importlib.reload(modeller)


def _sunucu(veri):
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_GET(self):
            bas = 0
            r = self.headers.get("Range")
            if r: bas = int(r.split("=")[1].split("-")[0])
            self.send_response(206 if r else 200)
            self.send_header("Content-Length", str(len(veri) - bas)); self.end_headers()
            self.wfile.write(veri[bas:])
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


def test_katalog_ve_bos_durum(M):
    d = M.durum()
    assert {m["ad"] for m in d["modeller"]} == {"mini", "kucuk", "orta", "buyuk"}
    assert d["aktif"] is None and M.aktif_yol() is None
    with pytest.raises(ValueError):
        M.sec("orta")
    with pytest.raises(ValueError):
        M.indir("yok-boyle")


def test_indir_devam_et_ve_sec(M):
    veri = b"GGUF" + os.urandom(3_000_000)
    s = _sunucu(veri)
    a, dosya, _u, b, r = M.KATALOG["mini"]
    M.KATALOG["mini"] = (a, dosya, f"http://127.0.0.1:{s.server_port}/m.gguf", b, r)
    os.makedirs(M.DIZIN, exist_ok=True)
    with open(os.path.join(M.DIZIN, dosya) + ".part", "wb") as f:   # yarıda kalmış indirme
        f.write(veri[:1_000_000])
    goruldu = []
    yol = M.indir("mini", lambda i, t: goruldu.append((i, t)))
    assert open(yol, "rb").read() == veri
    assert goruldu[-1][0] == len(veri)
    assert M.secili() == "mini" and M.aktif_yol() == yol
    M.sil("mini")
    assert M.aktif_yol() is None
    s.shutdown()


def test_gguf_olmayan_reddedilir(M):
    s = _sunucu(b"<html>hata</html>")
    a, dosya, _u, b, r = M.KATALOG["kucuk"]
    M.KATALOG["kucuk"] = (a, dosya, f"http://127.0.0.1:{s.server_port}/x", b, r)
    with pytest.raises(ValueError):
        M.indir("kucuk")
    assert not os.path.exists(os.path.join(M.DIZIN, dosya))
    s.shutdown()


def test_menu(M):
    assert M.etkilesimli_sec(lambda _: "", lambda *_: None) == "orta"
    assert M.etkilesimli_sec(lambda _: "1", lambda *_: None) == "mini"
    assert M.etkilesimli_sec(lambda _: "0", lambda *_: None) is None
