"""Uzaktan erişim: telefon her yerden (4G, başka Wi-Fi) kendi bilgisayarındaki motora ulaşır.

Nasıl:
- Bilgisayar Cloudflare'e DIŞARI doğru şifreli bir tünel açar (cloudflared). Modem ayarı, port açma,
  sabit IP gerekmez. Tünel yalnızca telefon kapısına (8766) bağlanır; panelin yerel kapısı (8765) dışarı açılmaz.
- Tünelden gelen her istek yine CİHAZ ANAHTARI ister; eşleşmemiş kimse giremez (telefon.py).
- Hızlı tünelin adresi motor her yeniden başladığında değişir. Motor yeni adresi kullanıcıya özel, gizli
  bir buluşma kanalına (varsayılan ntfy.sh, değiştirmek için SUPERZEKA_BULUSMA) İMZALI olarak bırakır.
  İmza anahtarı (ag_sir) sadece bilgisayarda ve eşleşmiş telefonda durur; telefon imzası tutmayan adrese
  asla gitmez, böylece kimse telefonu sahte bir adrese yönlendirip anahtarını çalamaz.
- Kendi alan adın varsa sabit adresli tünel: ayar tunel_token + tunel_adres (Cloudflare Zero Trust'tan).
"""
from __future__ import annotations

import atexit
import hashlib
import hmac
import json
import os
import platform
import re
import secrets
import shutil
import subprocess
import threading
import time
import urllib.request

BULUSMA = os.environ.get("SUPERZEKA_BULUSMA", "https://ntfy.sh").rstrip("/")
IKILI_DIZIN = os.path.join(os.path.expanduser("~"), ".superzeka", "bin")
INDIRME = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-{}"
ADRES_DESENI = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
YENIDEN_YAYIN = 6 * 3600          # buluşma kanalı mesajları ~12 saat saklar


def imza(sir: str, adres: str, zaman: int) -> str:
    return hmac.new(sir.encode(), f"{adres}|{zaman}".encode(), hashlib.sha256).hexdigest()


def imzali_mesaj(sir: str, adres: str, zaman: int | None = None) -> dict:
    zaman = int(zaman or time.time())
    return {"u": adres, "t": zaman, "s": imza(sir, adres, zaman)}


def mesaj_dogrula(sir: str, m: dict) -> bool:
    try:
        u, t, s = str(m["u"]), int(m["t"]), str(m["s"])
    except (KeyError, TypeError, ValueError):
        return False
    return u.startswith("https://") and hmac.compare_digest(s, imza(sir, u, t))


def _mimari() -> str:
    m = platform.machine().lower()
    return {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64",
            "armv7l": "arm", "armv6l": "arm", "i686": "386", "i386": "386"}.get(m, "amd64")


def ikili_bul(indir: bool = True) -> str:
    """cloudflared: sistemde varsa onu, yoksa ~/.superzeka/bin altına bir kez indirir."""
    yol = shutil.which("cloudflared")
    if yol:
        return yol
    yerel = os.path.join(IKILI_DIZIN, "cloudflared")
    if os.path.isfile(yerel) and os.access(yerel, os.X_OK):
        return yerel
    if not indir:
        raise FileNotFoundError("cloudflared yok")
    os.makedirs(IKILI_DIZIN, exist_ok=True)
    gecici = yerel + ".indiriliyor"
    with urllib.request.urlopen(INDIRME.format(_mimari()), timeout=120) as r, open(gecici, "wb") as f:
        shutil.copyfileobj(r, f)
    os.chmod(gecici, 0o755)
    os.replace(gecici, yerel)
    return yerel


class Uzak:
    """Tüneli açık tutar, adres değişince imzalı olarak yayınlar, düşerse yeniden kurar."""

    def __init__(self, telefon):
        self.telefon = telefon
        self.adres: str | None = None
        self.hata = ""
        self._surec: subprocess.Popen | None = None
        self._dur = threading.Event()
        self._is: threading.Thread | None = None
        self._hazir = threading.Event()
        self._son_yayin = 0.0

    # ------------------------------------------------------------ kimlik
    def kimlik(self) -> tuple[str, str]:
        """Kullanıcıya özel ağ kimliği (buluşma kanalı) ve imza sırrı; bir kez üretilir."""
        a = self.telefon.ayar()
        if not a.get("ag_kimlik") or not a.get("ag_sir"):
            self.telefon.ayar_yaz(ag_kimlik="nsl" + secrets.token_hex(16), ag_sir=secrets.token_urlsafe(32))
            a = self.telefon.ayar()
        return a["ag_kimlik"], a["ag_sir"]

    # ------------------------------------------------------------ yaşam döngüsü
    @property
    def acik(self) -> bool:
        return self._is is not None and self._is.is_alive()

    def baslat(self, port: int):
        if self.acik:
            return
        self.kimlik()
        self._dur.clear(); self._hazir.clear()
        self._is = threading.Thread(target=self._dongu, args=(port,), daemon=True)
        self._is.start()
        atexit.register(self.durdur)

    def bekle(self, sure: float = 25) -> str | None:
        self._hazir.wait(sure)
        return self.adres

    def durdur(self):
        self._dur.set()
        s = self._surec
        if s and s.poll() is None:
            s.terminate()
            try:
                s.wait(5)
            except subprocess.TimeoutExpired:
                s.kill()
        self.adres = None

    def durum(self) -> dict:
        return {"acik": self.acik, "adres": self.adres or "", "hata": self.hata,
                "sabit": bool(self.telefon.ayar().get("tunel_token"))}

    # ------------------------------------------------------------ iç
    def _dongu(self, port: int):
        bekleme = 3
        while not self._dur.is_set():
            try:
                ikili = ikili_bul()
                a = self.telefon.ayar()
                if a.get("tunel_token") and a.get("tunel_adres"):
                    komut = [ikili, "tunnel", "--no-autoupdate", "run", "--token", a["tunel_token"]]
                    sabit = a["tunel_adres"].rstrip("/")
                else:
                    komut = [ikili, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"]
                    sabit = None
                self._surec = subprocess.Popen(komut, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                               text=True, errors="replace")
                if sabit:
                    self._adres_degisti(sabit)
                for satir in self._surec.stderr:
                    if self._dur.is_set():
                        break
                    if not sabit:
                        m = ADRES_DESENI.search(satir)
                        if m and m.group(0) != self.adres:
                            self._adres_degisti(m.group(0))
                    if self.adres and time.time() - self._son_yayin > YENIDEN_YAYIN:
                        self._yayinla()
                self._surec.wait()
                self.hata = "" if self._dur.is_set() else "tünel koptu, yeniden kuruluyor"
                bekleme = 3
            except Exception as e:          # internet yok, indirme başarısız…
                self.hata = f"uzak erişim kurulamadı: {e}"
                self._hazir.set()
                bekleme = min(bekleme * 2, 300)
            self.adres = None
            self._dur.wait(bekleme)

    def _adres_degisti(self, adres: str):
        self.adres, self.hata = adres, ""
        self._yayinla()
        self._hazir.set()

    def _yayinla(self):
        kimlik, sir = self.kimlik()
        govde = json.dumps(imzali_mesaj(sir, self.adres)).encode()
        istek = urllib.request.Request(f"{BULUSMA}/{kimlik}", data=govde, method="POST",
                                       headers={"Content-Type": "application/json", "Cache": "yes"})
        for _ in range(3):
            try:
                urllib.request.urlopen(istek, timeout=15).read()
                self._son_yayin = time.time()
                return True
            except Exception as e:
                self.hata = f"adres yayınlanamadı: {e}"
                time.sleep(2)
        return False


def son_adres(kimlik: str, sir: str, zaman_asimi: float = 15) -> str | None:
    """Telefonun yaptığını yapar (test ve CLI için): kanaldaki en yeni GEÇERLİ imzalı adres."""
    with urllib.request.urlopen(f"{BULUSMA}/{kimlik}/json?poll=1&since=all", timeout=zaman_asimi) as r:
        en_iyi = None
        for satir in r.read().decode().splitlines():
            try:
                m = json.loads(json.loads(satir).get("message", ""))
            except (ValueError, AttributeError):
                continue
            if mesaj_dogrula(sir, m) and (en_iyi is None or int(m["t"]) > int(en_iyi["t"])):
                en_iyi = m
        return en_iyi["u"] if en_iyi else None
