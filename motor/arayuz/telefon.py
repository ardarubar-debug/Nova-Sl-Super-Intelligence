"""Telefon bağlantısı: QR ile eşleşme, cihaz anahtarları, ev ağı adresi.

Akış: bilgisayardaki panel "Telefonu bağla" der → motor ev ağında ikinci bir kapı açar (varsayılan 8766)
→ panel QR gösterir (adres + tek kullanımlık eşleşme kodu) → telefon kamerayla okutur → uygulama açılır,
koddan kalıcı bir CİHAZ ANAHTARI alır. Ev ağındaki her istek bu anahtarı ister; anahtarsız kimse giremez.
Bilgisayarda cihaz listesinden her telefon tek tıkla çıkarılabilir."""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import socket
import threading
import time

VARSAYILAN_DOSYA = os.path.join(os.path.expanduser("~"), ".superzeka", "cihazlar.json")
ESLESME_SURESI = 600          # QR kodu 10 dakika geçerli


def _ozet(anahtar: str) -> str:
    return hashlib.sha256(anahtar.encode()).hexdigest()


def ev_agi_adresleri() -> list[str]:
    """Bilgisayarın ev ağındaki IPv4 adresleri (önce varsayılan çıkış)."""
    adresler = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))           # paket gönderilmez, sadece yol seçilir
        adresler.append(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = a[4][0]
            if ip not in adresler:
                adresler.append(ip)
    except OSError:
        pass
    return [a for a in adresler if not a.startswith("127.")] or ["127.0.0.1"]


class Telefon:
    def __init__(self, dosya: str = VARSAYILAN_DOSYA, port: int = 8766):
        self.dosya, self.port = dosya, port
        self.kilit = threading.Lock()
        self._eslesme: tuple[str, float] | None = None
        self._denemeler: list[float] = []
        self.sunucu = None                          # açıkken ThreadingHTTPServer

    # ---------------------------------------------------------------- kayıt
    def _oku(self) -> dict:
        try:
            with open(self.dosya, encoding="utf-8") as f:
                d = json.load(f)
                return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _yaz(self, d: dict):
        os.makedirs(os.path.dirname(self.dosya) or ".", exist_ok=True)
        gecici = self.dosya + ".tmp"
        fd = os.open(gecici, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(gecici, self.dosya)

    def ayar(self) -> dict:
        return self._oku().get("ayar", {})

    def ayar_yaz(self, **kw):
        with self.kilit:
            d = self._oku(); d.setdefault("ayar", {}).update(kw); self._yaz(d)

    # ---------------------------------------------------------------- eşleşme
    def eslesme_kodu(self, yenile: bool = False) -> str:
        with self.kilit:
            if yenile or not self._eslesme or time.time() - self._eslesme[1] > ESLESME_SURESI:
                self._eslesme = (secrets.token_urlsafe(18), time.time())
            return self._eslesme[0]

    def eslesme_adresi(self, ip: str | None = None, uzak: str | None = None) -> str:
        """QR içeriği. Uzak erişim açıksa tünel adresi + telefonun adres değişince kendini bulması için
        ağ kimliği (n) ve imza sırrı (k); değilse ev ağı adresi."""
        taban = uzak.rstrip("/") if uzak else f"http://{ip or ev_agi_adresleri()[0]}:{self.port}"
        adres = f"{taban}/m/#e={self.eslesme_kodu()}"
        a = self.ayar()
        if uzak and a.get("ag_kimlik") and a.get("ag_sir"):
            adres += f"&n={a['ag_kimlik']}&k={a['ag_sir']}"
            from .uzak import BULUSMA
            if BULUSMA != "https://ntfy.sh":
                adres += "&b=" + BULUSMA
        return adres

    def esle(self, kod: str, cihaz_adi: str = "") -> dict:
        """Tek kullanımlık kodu kalıcı cihaz anahtarına çevirir."""
        with self.kilit:
            simdi = time.time()
            self._denemeler = [t for t in self._denemeler if simdi - t < 60]
            if len(self._denemeler) >= 10:
                raise PermissionError("çok fazla deneme, bir dakika bekle")
            self._denemeler.append(simdi)
            gecerli = (self._eslesme and simdi - self._eslesme[1] <= ESLESME_SURESI
                       and secrets.compare_digest(str(kod), self._eslesme[0]))
            if not gecerli:
                raise PermissionError("eşleşme kodu geçersiz ya da süresi doldu: bilgisayardaki QR'ı yeniden okut")
            self._eslesme = None                    # tek kullanımlık
            anahtar = secrets.token_urlsafe(32)
            kimlik = secrets.token_hex(4)
            d = self._oku()
            d.setdefault("cihazlar", {})[_ozet(anahtar)] = {
                "id": kimlik, "ad": (cihaz_adi or "Telefon")[:40], "eklendi": time.strftime("%Y-%m-%d %H:%M"), "son": ""}
            self._yaz(d)
            return {"anahtar": anahtar, "id": kimlik}

    def dogrula(self, anahtar: str | None) -> bool:
        if not anahtar:
            return False
        ozet = _ozet(anahtar)
        with self.kilit:
            d = self._oku()
            c = d.get("cihazlar", {}).get(ozet)
            if not c:
                return False
            simdi = time.strftime("%Y-%m-%d %H:%M")
            if c.get("son") != simdi:               # dakikada en çok bir yazım
                c["son"] = simdi; self._yaz(d)
            return True

    def cihazlar(self) -> list[dict]:
        return list(self._oku().get("cihazlar", {}).values())

    def cihaz_sil(self, kimlik: str) -> bool:
        with self.kilit:
            d = self._oku()
            c = d.get("cihazlar", {})
            for oz, v in list(c.items()):
                if v.get("id") == kimlik:
                    del c[oz]; self._yaz(d); return True
            return False


def qr_svg(metin: str, olcek: int = 8) -> str:
    from .._ucuncu.qrcode.main import QRCode
    q = QRCode(border=2)
    q.add_data(metin)
    q.make(fit=True)
    m = q.get_matrix()
    n = len(m)
    yol = "".join(f"M{x},{y}h1v1h-1z" for y, satir in enumerate(m) for x, v in enumerate(satir) if v)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" width="{n * olcek}" height="{n * olcek}" '
            f'shape-rendering="crispEdges"><rect width="{n}" height="{n}" fill="#fff"/><path d="{yol}" fill="#000"/></svg>')


def qr_terminal(metin: str) -> str:
    from .._ucuncu.qrcode.main import QRCode
    q = QRCode(border=1)
    q.add_data(metin)
    q.make(fit=True)
    m = q.get_matrix()
    satirlar = []
    for y in range(0, len(m), 2):           # iki satırı tek karakterde: ▀ ▄ █
        ust, alt = m[y], m[y + 1] if y + 1 < len(m) else [False] * len(m[y])
        satirlar.append("".join("█" if not a and not b else "▀" if not a else "▄" if not b else " "
                                for a, b in zip(ust, alt)))
    return "\n".join(satirlar)
