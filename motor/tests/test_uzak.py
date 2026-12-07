"""Uzaktan erişim: imzalı adres yayını, sahte adres reddi, tünel yeniden kurma (sahte cloudflared ile)."""
import json
import os
import stat
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from motor.arayuz import uzak as U
from motor.arayuz.telefon import Telefon


def test_imza_gidis_donus():
    m = U.imzali_mesaj("sir", "https://a-b.trycloudflare.com", 100)
    assert U.mesaj_dogrula("sir", m)
    assert not U.mesaj_dogrula("baska-sir", m)                     # sırrı bilmeyen sahte mesaj yazamaz
    m2 = dict(m, u="https://saldirgan.example")
    assert not U.mesaj_dogrula("sir", m2)                          # adres değiştirilirse imza tutmaz
    assert not U.mesaj_dogrula("sir", U.imzali_mesaj("sir", "http://duz.example", 1))   # https şart
    assert not U.mesaj_dogrula("sir", {"u": "https://x"})


def test_eslesme_adresi_uzak(tmp_path):
    t = Telefon(str(tmp_path / "c.json"))
    uz = U.Uzak(t)
    kimlik, sir = uz.kimlik()
    assert kimlik.startswith("nsl") and len(sir) > 30
    assert uz.kimlik() == (kimlik, sir)                            # bir kez üretilir, kalıcı
    a = t.eslesme_adresi(uzak="https://abc.trycloudflare.com")
    assert a.startswith("https://abc.trycloudflare.com/m/#e=") and f"&n={kimlik}&k={sir}" in a
    ev = t.eslesme_adresi(ip="192.168.1.5")
    assert ev.startswith("http://192.168.1.5:8766/m/#e=") and "&k=" not in ev   # ev ağı QR'ında sır yok


class _Kanal(BaseHTTPRequestHandler):
    mesajlar: list = []

    def log_message(self, *a):
        pass

    def do_POST(self):
        govde = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
        _Kanal.mesajlar.append((self.path, govde))
        self.send_response(200); self.end_headers(); self.wfile.write(b"{}")

    def do_GET(self):
        satirlar = "\n".join(json.dumps({"event": "message", "message": g}) for p, g in _Kanal.mesajlar
                             if self.path.startswith(p))
        satirlar += "\n" + json.dumps({"event": "message", "message": json.dumps(
            U.imzali_mesaj("yanlis-sir", "https://saldirgan.trycloudflare.com", 10**10))})
        ham = satirlar.encode()
        self.send_response(200); self.send_header("Content-Length", str(len(ham))); self.end_headers(); self.wfile.write(ham)


def test_tunel_yayin_ve_kesif(tmp_path, monkeypatch):
    # sahte cloudflared: gerçek gibi adresi stderr'e yazar ve açık kalır
    sahte = tmp_path / "bin" / "cloudflared"
    sahte.parent.mkdir()
    sahte.write_text("#!/bin/sh\necho 'INF |  https://deneme-tunel-abc.trycloudflare.com  |' >&2\nexec sleep 30\n")
    sahte.chmod(sahte.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{sahte.parent}{os.pathsep}{os.environ['PATH']}")

    _Kanal.mesajlar = []
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Kanal)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(U, "BULUSMA", f"http://127.0.0.1:{srv.server_port}")

    t = Telefon(str(tmp_path / "c.json"))
    uz = U.Uzak(t)
    uz.baslat(8766)
    try:
        assert uz.bekle(10) == "https://deneme-tunel-abc.trycloudflare.com"
        assert uz.durum()["acik"] and uz.durum()["adres"]
        kimlik, sir = uz.kimlik()
        yol, govde = _Kanal.mesajlar[0]
        assert yol == f"/{kimlik}" and U.mesaj_dogrula(sir, json.loads(govde))
        # telefonun yaptığı keşif: sahte (yanlış imzalı, daha yeni) adres atlanır, gerçeği bulunur
        assert U.son_adres(kimlik, sir) == "https://deneme-tunel-abc.trycloudflare.com"
    finally:
        uz.durdur(); srv.shutdown()
    assert not uz.durum()["adres"]
