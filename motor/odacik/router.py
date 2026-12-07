"""OpenRouter bağlantısı: tek tıkla hesap bağlama (OAuth PKCE), model listesi, anahtar saklama.
Kullanıcı API anahtarı kopyalamaz; panelde "OpenRouter'a bağlan" der, giriş yapar, anahtar kendiliğinden gelir."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import time
import urllib.parse
import urllib.request

TABAN = "https://openrouter.ai/api/v1"
ORTAM_ADI = "SUPERZEKA_OPENROUTER"            # işçiye anahtar bu adla geçer
VARSAYILAN_ANAHTAR_DOSYASI = os.path.join(os.path.expanduser("~"), ".superzeka", "anahtarlar.json")


class OpenRouter:
    def __init__(self, anahtar_dosyasi: str = VARSAYILAN_ANAHTAR_DOSYASI, istek=None):
        self.dosya = anahtar_dosyasi
        self._bekleyen: dict[str, tuple[str, float]] = {}   # state -> (code_verifier, zaman)
        self._modeller: tuple[float, list] | None = None
        self._istek = istek or self._http

    # -------------------------------------------------- anahtar
    def _oku(self) -> dict:
        try:
            with open(self.dosya, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, json.JSONDecodeError):
            return {}

    def _yaz(self, d: dict):
        os.makedirs(os.path.dirname(self.dosya) or ".", exist_ok=True)
        fd = os.open(self.dosya, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)   # sadece kullanıcı okur
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(d, f)
        os.chmod(self.dosya, 0o600)

    def anahtar(self) -> str | None:
        return os.environ.get("OPENROUTER_API_KEY") or self._oku().get("openrouter")

    def bagli_mi(self) -> bool:
        return bool(self.anahtar())

    def anahtar_kaydet(self, anahtar: str):
        d = self._oku(); d["openrouter"] = anahtar.strip(); self._yaz(d)

    def baglantiyi_kes(self):
        d = self._oku(); d.pop("openrouter", None); self._yaz(d)

    # -------------------------------------------------- OAuth PKCE
    def baglanti_adresi(self, geri_donus: str) -> str:
        dogrulayici = secrets.token_urlsafe(48)
        meydan = base64.urlsafe_b64encode(hashlib.sha256(dogrulayici.encode()).digest()).rstrip(b"=").decode()
        durum = secrets.token_urlsafe(16)
        self._bekleyen = {k: v for k, v in self._bekleyen.items() if time.time() - v[1] < 900}
        self._bekleyen[durum] = (dogrulayici, time.time())
        q = {"callback_url": geri_donus, "code_challenge": meydan, "code_challenge_method": "S256",
             "state": durum, "key_label": "SÜPERZEKA"}
        return "https://openrouter.ai/auth?" + urllib.parse.urlencode(q)

    def basliksiz_baglanti(self) -> dict:
        """Telefon için: geri dönüş adresi olmadan. OpenRouter kodu ekranda gösterir, kullanıcı yapıştırır."""
        dogrulayici = secrets.token_urlsafe(48)
        meydan = base64.urlsafe_b64encode(hashlib.sha256(dogrulayici.encode()).digest()).rstrip(b"=").decode()
        durum = secrets.token_urlsafe(16)
        self._bekleyen = {k: v for k, v in self._bekleyen.items() if time.time() - v[1] < 900}
        self._bekleyen[durum] = (dogrulayici, time.time())
        q = {"code_challenge": meydan, "code_challenge_method": "S256", "key_label": "SÜPERZEKA"}
        return {"adres": "https://openrouter.ai/auth?" + urllib.parse.urlencode(q), "durum": durum}

    def kodu_degistir(self, kod: str, durum: str) -> None:
        if durum not in self._bekleyen:
            raise PermissionError("bağlantı isteği bulunamadı ya da süresi doldu, tekrar bağlan")
        dogrulayici, _ = self._bekleyen.pop(durum)
        try:
            cevap = self._istek("POST", TABAN + "/auth/keys",
                                {"code": kod.strip(), "code_verifier": dogrulayici, "code_challenge_method": "S256"})
        except Exception as e:
            kod_no = getattr(e, "code", None)
            if kod_no == 403:
                raise PermissionError("kod geçersiz ya da süresi doldu (10 dk): tekrar bağlan") from None
            raise
        if not cevap.get("key"):
            raise RuntimeError("OpenRouter anahtar vermedi")
        self.anahtar_kaydet(cevap["key"])

    # -------------------------------------------------- modeller
    def modeller(self, ara: str = "", ucretsiz: bool = False) -> list[dict]:
        if not self._modeller or time.time() - self._modeller[0] > 3600:
            ham = self._istek("GET", TABAN + "/models", None).get("data", [])
            liste = []
            for m in ham:
                p = m.get("pricing") or {}
                def milyon(x):
                    try:
                        return round(float(x) * 1_000_000, 2)
                    except (TypeError, ValueError):
                        return None
                parametreler = m.get("supported_parameters") or []
                liste.append({"id": m["id"], "ad": m.get("name", m["id"]),
                              "saglayici": m["id"].split("/")[0], "baglam": m.get("context_length"),
                              "giris_1m": milyon(p.get("prompt")), "cikis_1m": milyon(p.get("completion")),
                              "json": "response_format" in parametreler or "structured_outputs" in parametreler,
                              "aciklama": (m.get("description") or "")[:240]})
            self._modeller = (time.time(), liste)
        liste = self._modeller[1]
        if ara:
            kelimeler = ara.lower().split()
            liste = [m for m in liste if all(k in (m["id"] + " " + m["ad"]).lower() for k in kelimeler)]
        if ucretsiz:
            liste = [m for m in liste if m["giris_1m"] == 0 and m["cikis_1m"] == 0]
        return liste

    def model(self, model_id: str) -> dict | None:
        return next((m for m in self.modeller() if m["id"] == model_id), None)

    def _http(self, yontem, url, govde):
        veri = json.dumps(govde).encode() if govde is not None else None
        bas = {"Content-Type": "application/json"}
        req = urllib.request.Request(url, data=veri, headers=bas, method=yontem)
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())
