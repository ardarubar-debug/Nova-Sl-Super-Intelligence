"""Komut satırı ve HTTP sunucusu.

  python -m motor dugumler                         # tüm yetenekleri listele
  python -m motor calistir akis.json [--onay a,b]  # iş akışı çalıştır
  python -m motor sunucu --port 8765               # yerleşik modelin bağlanacağı API
  python -m motor sor "istek" --model q.gguf       # gömülü model planlar, motor yapar
  python -m motor sor "istek" --uzak http://127.0.0.1:8000/v1 --model-adi qwen4-35b-a3b
  python -m motor yap "istek" --model q.gguf       # ÇARK: odacığa danışır, sonra motoru yönetir
  python -m motor odacik liste                     # 1 Şef + 12 Havari kadrosu
  python -m motor odacik ata h2 --url https://api.openai.com/v1 --model-id gpt-x --anahtar-env OPENAI_API_KEY
  python -m motor odacik bosalt h2
"""
from __future__ import annotations

import argparse
import json
import os
import time
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .core import KAYIT, Baglam, eklentileri_yukle, yerlesik_dugumleri_yukle
from .gate import Kapi, Politika
from .workflow import Motor

KOK = os.path.dirname(os.path.abspath(__file__))


def hazirla(eklenti_klasoru: str | None = None) -> list[str]:
    if not len(KAYIT):
        yerlesik_dugumleri_yukle()
        return eklentileri_yukle(eklenti_klasoru or os.path.join(KOK, "plugins"))
    return []


def motor_olustur(onayli: set, gunluk: str) -> Motor:
    return Motor(Kapi(Politika(onayli=onayli), gunluk=gunluk))


def gomulu_model_yolu():
    """Paketle gelen gömülü model: SUPERZEKA_MODEL, yoksa paket kökündeki model/*.gguf."""
    import glob
    yol = os.environ.get("SUPERZEKA_MODEL")
    if yol and os.path.exists(yol):
        return yol
    from .modeller import aktif_yol
    secilen = aktif_yol()                 # kurulumdan sonra indirilip seçilen model
    if secilen:
        return secilen
    kok = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for aday in (os.path.join(kok, "model"), os.path.expanduser("~/.superzeka/modeller")):
        bul = sorted(glob.glob(os.path.join(aday, "*.gguf")))
        if bul:
            return bul[0]
    return None


def kontrolcu_olustur(a, motor: Motor):
    from .beyin import GomuluModel, Kontrolcu, UzakModel
    gomulu = getattr(a, "model", None) or (None if getattr(a, "uzak", None) else gomulu_model_yolu())
    if getattr(a, "uzak", None):
        model = UzakModel(a.uzak, a.model_adi)
    elif gomulu:
        model = GomuluModel(gomulu, baglam=a.baglam)
    else:
        return None
    return Kontrolcu(model, motor, onbellek_dosyasi=a.onbellek)


def sunucu(port: int, calisma: str, gunluk: str, kontrolcu=None, kadro=None, hafiza=None):
    from .odacik.ayar import Kadro
    kadro = kadro or Kadro()

    class H(BaseHTTPRequestHandler):
        def _cevap(self, kod, veri):
            ham = json.dumps(veri, ensure_ascii=False).encode()
            self.send_response(kod)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(ham)))
            self.end_headers()
            self.wfile.write(ham)

        def _govde(self):
            return json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")

        def do_PUT(self):      # PUT /odacik/h3  {"taban_url":..,"model":..,"anahtar_env":..,"rol":..}
            if not self.path.startswith("/odacik/"):
                return self._cevap(404, {"hata": "yok"})
            try:
                return self._cevap(200, kadro.ata(self.path.split("/")[2], **self._govde()))
            except Exception as e:
                return self._cevap(400, {"hata": f"{type(e).__name__}: {e}"})

        def do_DELETE(self):
            if not self.path.startswith("/odacik/"):
                return self._cevap(404, {"hata": "yok"})
            try:
                kadro.bosalt(self.path.split("/")[2]); return self._cevap(200, {"durum": "bosaltildi"})
            except Exception as e:
                return self._cevap(400, {"hata": f"{type(e).__name__}: {e}"})

        def do_GET(self):
            if self.path == "/odacik":
                return self._cevap(200, kadro.liste())
            if self.path == "/dugumler":
                return self._cevap(200, KAYIT.liste())
            if self.path == "/saglik":
                return self._cevap(200, {"durum": "ok", "dugum_sayisi": len(KAYIT)})
            self._cevap(404, {"hata": "yok"})

        def do_POST(self):
            if self.path == "/yap":
                if kontrolcu is None:
                    return self._cevap(503, {"hata": "model yüklenmedi (--model veya --uzak ver)"})
                try:
                    from .cark import Cark
                    with kilit:
                        r = Cark(kontrolcu, kadro, hafiza).yap(self._govde()["istek"], calisma)
                    return self._cevap(200, r)
                except Exception as e:
                    return self._cevap(400, {"hata": f"{type(e).__name__}: {e}"})
            if self.path == "/sor":
                if kontrolcu is None:
                    return self._cevap(503, {"hata": "model yüklenmedi (--model veya --uzak ver)"})
                try:
                    govde = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                    with kilit:   # gömülü model tek iş parçacığında çalışır
                        r = kontrolcu.yap(govde["istek"], Baglam(calisma_dizini=calisma))
                    return self._cevap(200, r)
                except Exception as e:
                    return self._cevap(400, {"hata": f"{type(e).__name__}: {e}"})
            if self.path != "/calistir":
                return self._cevap(404, {"hata": "yok"})
            try:
                govde = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                m = motor_olustur(set(govde.get("onay", [])), gunluk)
                b = Baglam(calisma_dizini=calisma)
                self._cevap(200, m.akis_calistir(govde["akis"], b))
            except Exception as e:
                self._cevap(400, {"hata": f"{type(e).__name__}: {e}"})

        def log_message(self, *a):
            pass

    import threading
    kilit = threading.Lock()
    print(f"Motor sunucusu: http://127.0.0.1:{port}  ({len(KAYIT)} düğüm)")
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()


def model_komutu(a) -> int:
    from . import modeller as M
    if not M.llama_var():
        print("! llama motoru (llama-cpp-python) kurulu değil. Kurulumu yeniden çalıştır: bash kur.sh")
    if a.eylem == "liste":
        d = M.durum()
        print(f"llama motoru: {'✓ kurulu' if d['llama'] else '✗ yok'}   klasör: {d['dizin']}")
        for m in d["modeller"]:
            isaret = "● seçili" if m["aktif"] else ("✓ indi" if m["indi"] else "")
            print(f"  {m['ad']:<6} {M.boyut_yaz(m['boyut']):>7}  {m['aciklama']:<42} {isaret}")
        return 0
    ad = a.ad
    if a.eylem == "kur":
        ad = M.etkilesimli_sec()
        if not ad:
            print("Sonra seçmek için: superzeka model"); return 0
    if a.eylem in ("kur", "indir"):
        if ad not in M.KATALOG:
            print("model adı: " + " | ".join(M.KATALOG)); return 2
        def ilerle(i, t):
            yuzde = i * 100 // max(t, 1)
            print(f"\r  {ad}: {M.boyut_yaz(i)} / {M.boyut_yaz(t)}  %{yuzde}   ", end="", flush=True)
        print(f"İndiriliyor: {M.KATALOG[ad][0]}")
        try:
            yol = M.indir(ad, ilerle)
        except KeyboardInterrupt:
            print("\nDurduruldu. Aynı komutla kaldığı yerden devam eder."); return 1
        M.sec(ad)
        print(f"\n✓ Hazır ve seçildi: {yol}")
        return 0
    if a.eylem == "sec":
        M.sec(ad); print(f"✓ Seçili model: {ad}"); return 0
    if a.eylem == "sil":
        M.sil(ad); print(f"{ad} silindi"); return 0
    if a.eylem == "dene":
        yol = M.aktif_yol()
        if not yol:
            print("Önce model indir: superzeka model"); return 2
        from .beyin import GomuluModel
        t = time.time()
        m = GomuluModel(yol, baglam=2048)
        print(f"Model yüklendi ({time.time() - t:.1f} sn). Soru: 2+2 kaç? Tek kelimeyle cevap ver.")
        cevap = m.llm.create_chat_completion(messages=[{"role": "user", "content": "2+2 kaç? Tek kelimeyle cevap ver. /no_think"}],
                                             max_tokens=24, temperature=0)
        print("Cevap:", cevap["choices"][0]["message"]["content"].strip())
        return 0
    return 2


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or (argv[0].startswith("-") and argv[0] not in ("-h", "--help")):
        argv = ["panel", *argv]          # çift tıkla / ./superzeka → panel açılır
    ap = argparse.ArgumentParser(prog="superzeka", description="SÜPERZEKA")
    alt = ap.add_subparsers(dest="komut", required=True)
    pn = alt.add_parser("panel", help="tarayıcıda kolay arayüz (OpenRouter bağla, model seç, iste)")
    pn.add_argument("--port", type=int, default=8765)
    pn.add_argument("--calisma", default=os.path.join(os.path.expanduser("~"), "SuperZeka"))
    pn.add_argument("--tarayici-acma", action="store_true")
    pn.add_argument("--telefon", action="store_true", help="telefon erişimini aç ve QR'ı terminalde göster")
    pn.add_argument("--telefon-port", type=int, default=8766)
    pn.add_argument("--sadece-ev", action="store_true", help="uzaktan erişimi (tünel) kapat, telefon sadece ev Wi-Fi'ından bağlansın")
    pn.add_argument("--her-yerden", action="store_true", help="uzaktan erişimi (tünel) yeniden aç")
    alt.add_parser("dugumler")
    md = alt.add_parser("model", help="lokal AI modeli: liste | indir AD | sec AD | sil AD | kur (menü)")
    md.add_argument("eylem", nargs="?", default="kur", choices=["liste", "indir", "sec", "sil", "kur", "dene"])
    md.add_argument("ad", nargs="?")
    c = alt.add_parser("calistir")
    c.add_argument("akis")
    c.add_argument("--calisma", default="./calisma")
    c.add_argument("--onay", default="", help="onaylanan adım id'leri, virgülle")
    s = alt.add_parser("sunucu")
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--calisma", default="./calisma")
    q = alt.add_parser("sor")
    q.add_argument("istek")
    q.add_argument("--calisma", default="./calisma")
    y = alt.add_parser("yap")
    y.add_argument("istek")
    y.add_argument("--calisma", default="./calisma")
    y.add_argument("--hafiza", default="./hafiza.db")
    o = alt.add_parser("odacik")
    o.add_argument("eylem", choices=["liste", "ata", "bosalt"])
    o.add_argument("slot", nargs="?")
    o.add_argument("--url"); o.add_argument("--model-id", dest="slot_model", metavar="MODEL")
    o.add_argument("--anahtar-env"); o.add_argument("--rol")
    o.add_argument("--paralel", type=int, help="bu sunucuya aynı anda en çok kaç istek (yerel model: 1)")
    o.add_argument("--zaman-asimi", type=int, help="istek başına saniye (yerel CPU: 600+)")
    for p in (c, s, q, y, o, pn):
        p.add_argument("--kadro", default=None, help="odacik.json yolu (varsayılan ~/.superzeka/odacik.json)")
    for p in (c, s, q, y, pn):
        p.add_argument("--gunluk", default="./denetim.jsonl")
        p.add_argument("--eklentiler", default=None)
    for p in (s, q, y, pn):
        p.add_argument("--model", default=None, help="gömülü GGUF model yolu")
        p.add_argument("--uzak", default=None, help="OpenAI uyumlu yerel sunucu, ör. http://127.0.0.1:8000/v1")
        p.add_argument("--model-adi", default="qwen4-35b-a3b")
        p.add_argument("--baglam", type=int, default=8192)
        p.add_argument("--onbellek", default="./plan_onbellek.json")
        p.add_argument("--onay", default="", help="onaylanan adım id'leri, virgülle")
    a = ap.parse_args(argv)

    if a.komut == "model":
        return model_komutu(a)
    hazirla(getattr(a, "eklentiler", None))
    if a.komut == "dugumler":
        for d in KAYIT.liste():
            print(f"{d['kategori']:<11} {d['ad']:<18} [{d['risk']:<6}] {d['aciklama']}")
        print(f"\nToplam {len(KAYIT)} düğüm")
        return 0

    from .odacik.ayar import VARSAYILAN_YOL, Kadro
    kadro = Kadro(a.kadro or VARSAYILAN_YOL)
    if a.komut == "odacik":
        if a.eylem == "liste":
            for d in kadro.liste():
                anahtar = "✓" if d["anahtar_var"] else ("✗ anahtar yok" if d["anahtar_env"] else "")
                print(f"{d['slot']:<4} {(d['model'] or '— boş —'):<28} {anahtar:<14} {d['rol']}")
            return 0
        if not a.slot:
            print("slot gerekli: sef, h1..h12"); return 2
        if a.eylem == "bosalt":
            kadro.bosalt(a.slot); print(f"{a.slot} boşaltıldı"); return 0
        d = kadro.ata(a.slot, taban_url=a.url, model=a.slot_model, anahtar_env=a.anahtar_env, rol=a.rol, paralel=a.paralel, zaman_asimi=a.zaman_asimi)
        print(f"{a.slot} ← {d['model']} ({d['taban_url']})"); return 0

    os.makedirs(a.calisma, exist_ok=True)
    if a.komut == "panel":
        from .arayuz.sunucu import Uygulama, calistir
        from .hafiza import Hafiza
        from .odacik.router import OpenRouter
        gunluk = a.gunluk if a.gunluk != "./denetim.jsonl" else os.path.join(a.calisma, "denetim.jsonl")
        a.onbellek = os.path.join(a.calisma, "plan_onbellek.json") if a.onbellek == "./plan_onbellek.json" else a.onbellek

        def kontrolcu_yap():
            k = kontrolcu_olustur(a, motor_olustur(set(), gunluk))
            if k is None:
                raise RuntimeError("lokal AI modeli yok: Ayarlar → Lokal model'den indir (ya da terminalde: superzeka model)")
            return k
        uyg = Uygulama(kontrolcu_yap, kadro, OpenRouter(), os.path.join(a.calisma, "isler"),
                       Hafiza(os.path.join(a.calisma, "hafiza.db")))
        uyg.telefon.port = uyg.telefon.ayar().get("port", a.telefon_port) if not a.telefon else a.telefon_port
        srv = calistir(uyg, a.port, not a.tarayici_acma)
        if a.telefon:
            from .arayuz.telefon import qr_terminal
            if a.sadece_ev or a.her_yerden:
                uyg.telefon.ayar_yaz(uzak=bool(a.her_yerden))
            d = uyg.telefon_ac(a.telefon_port)
            if d["uzak"]["istenen"]:
                print("Uzaktan erişim hazırlanıyor (ilk seferde ~40 MB cloudflared indirilir)…", flush=True)
                if uyg.uzak.bekle(60):
                    d = uyg.telefon_durum()
                    print("✓ Uzaktan erişim açık: telefon her yerden (4G, başka Wi-Fi) bağlanır.", flush=True)
                else:
                    print(f"! Uzaktan erişim kurulamadı ({uyg.uzak.hata or 'zaman aşımı'}); şimdilik sadece ev Wi-Fi'ı.", flush=True)
            yer = "her yerden" if d["uzak"]["adres"] else "aynı Wi-Fi"
            print(f"\nTelefonla bu QR kodu okut ({yer}):\n" + qr_terminal(d["eslesme_adresi"]) +
                  f"\n{d['eslesme_adresi'].split('#')[0]}\n", flush=True)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
        return 0

    if a.komut == "sunucu":
        from .hafiza import Hafiza
        k = kontrolcu_olustur(a, motor_olustur(set(), a.gunluk))
        sunucu(a.port, os.path.abspath(a.calisma), a.gunluk, k, kadro, Hafiza(os.path.join(a.calisma, "hafiza.db")))
        return 0

    if a.komut == "yap":
        from .cark import Cark
        from .hafiza import Hafiza
        onay = {x for x in a.onay.split(",") if x}
        k = kontrolcu_olustur(a, motor_olustur(onay, a.gunluk))
        if k is None:
            print("--model <gguf> ya da --uzak <url> gerekli"); return 2
        if sys.stdin.isatty():      # terminalde onay gereken adımı anında sor
            def sor(bilgi):
                print(f"\n⚠ ONAY: {bilgi['dugum']} ({bilgi['risk']}) {json.dumps(bilgi['params'], ensure_ascii=False, default=str)[:400]}")
                return input("  İzin verilsin mi? [e/H] ").strip().lower() in ("e", "evet", "y", "yes")
            k.motor.kapi.onay_sor = sor
        r = Cark(k, kadro, Hafiza(a.hafiza), olay=lambda m: print("·", m, flush=True)).yap(a.istek, os.path.abspath(a.calisma))
        with open(os.path.join(a.calisma, "son_rapor.json"), "w", encoding="utf-8") as f:
            json.dump(r, f, ensure_ascii=False, indent=2, default=str)
        print("\nŞEF:", r.get("kullaniciya") or r.get("uyari") or "-")
        print("DOSYALAR:", ", ".join(r["dosyalar"]) or "-")
        print(f"DURUM: {r['durum']} · {len(r['turlar'])} tur · {r['sure_sn']} sn · ayrıntı: son_rapor.json")
        return 0 if r["durum"] == "basarili" else 1

    if a.komut == "sor":
        onay = {x for x in a.onay.split(",") if x}
        k = kontrolcu_olustur(a, motor_olustur(onay, a.gunluk))
        if k is None:
            print("--model <gguf> ya da --uzak <url> gerekli"); return 2
        r = k.yap(a.istek, Baglam(os.path.abspath(a.calisma)))
        print("PLAN:", json.dumps(r["plan"]["plan"], ensure_ascii=False, indent=2))
        print("SONUÇ:", json.dumps(r["sonuc"], ensure_ascii=False, indent=2, default=str))
        return 0 if r["sonuc"]["durum"] == "basarili" else 1

    with open(a.akis, encoding="utf-8") as f:
        akis = json.load(f)
    onay = {x for x in a.onay.split(",") if x}
    sonuc = motor_olustur(onay, a.gunluk).akis_calistir(akis, Baglam(os.path.abspath(a.calisma)))
    print(json.dumps(sonuc, ensure_ascii=False, indent=2, default=str))
    return 0 if sonuc["durum"] == "basarili" else 1


if __name__ == "__main__":
    sys.exit(main())
