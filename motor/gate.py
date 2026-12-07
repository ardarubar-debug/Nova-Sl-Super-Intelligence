"""Makine koruma kapısı: her düğüm çalışmadan önce buradan geçer.
Görevi bilgisayarı korumaktır (sistemi silme, diski biçimlendirme, kapatma vb.); içerik/ahlak süzgeci DEĞİLDİR.
Karar: izin | onay_gerek | ret. Onay gereken adımda `onay_sor` verilmişse kullanıcıya anında sorulur."""
from __future__ import annotations

import json
import os
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

from .core import Risk

_KOK = r"(/|/\*|~|~/|~/\*|\$HOME|\$\{HOME\}|/(bin|boot|dev|etc|lib|lib64|opt|proc|root|sbin|srv|sys|usr|var|home|Users|System|Applications)(/\*?)?)"


@dataclass
class Politika:
    otomatik_izin_ust_sinir: Risk = Risk.YAZMA     # bu seviyeye kadar sormadan çalışır
    onayli: set = field(default_factory=set)        # önceden onaylanmış adım id'leri
    yasak_kaliplar: list = field(default_factory=lambda: [
        # kök / ev / sistem klasörlerini topluca silmek
        r"\brm\s+(-[^\s]*\s+)*(-[a-zA-Z]*[rR][a-zA-Z]*|--recursive)\s+(-[^\s]*\s+)*[\"']?" + _KOK + r"[\"']?(\s|$|;|&|\|)",
        r"--no-preserve-root",
        r"\b(chmod|chown|chgrp)\s+(-[^\s]*\s+)*-[a-zA-Z]*R[a-zA-Z]*\s+\S+\s+[\"']?" + _KOK + r"[\"']?(\s|$)",
        r"\bfind\s+[\"']?" + _KOK + r"[\"']?\s.*-delete\b",
        r":\(\)\s*\{\s*:\|:&\s*\};:",                 # fork bombası
        r"\bmkfs(\.\w+)?\b|\bwipefs\b|\bfdisk\b|\bparted\b|\bsgdisk\b",
        r"\bdd\b[^\n]*\bof=/dev/(sd|nvme|hd|vd|mmcblk|disk)",
        r">\s*/dev/(sd|nvme|hd|vd|mmcblk|disk)",
        r"\b(shutdown|reboot|halt|poweroff)\b|\binit\s+[06]\b|\bsystemctl\s+(poweroff|reboot|halt)\b",
        r"\bshred\b[^\n]*\s/dev/",
    ])


def _metinler(x):
    """Parametrelerdeki tüm metin değerlerini tek tek çıkar."""
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from _metinler(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from _metinler(v)


class Kapi:
    def __init__(self, politika: Politika | None = None, gunluk: str | None = None,
                 onay_sor: Callable[[dict], bool] | None = None):
        self.p = politika or Politika()
        self.gunluk = gunluk
        self.onay_sor = onay_sor        # (bilgi) -> True/False; yoksa onay_gerek döner
        self._kilit = threading.Lock()
        self._kaliplar = [re.compile(k) for k in self.p.yasak_kaliplar]

    def _yaz(self, kayit: dict) -> None:
        if self.gunluk:
            with self._kilit:
                os.makedirs(os.path.dirname(self.gunluk) or ".", exist_ok=True)
                with open(self.gunluk, "a", encoding="utf-8") as f:
                    f.write(json.dumps(kayit, ensure_ascii=False) + "\n")

    def kontrol(self, adim_id: str, dugum_adi: str, risk: Risk, params: dict) -> tuple[str, str]:
        """Dönüş: ('izin'|'onay_gerek'|'ret', sebep)"""
        metinler = list(_metinler(params))
        karar, sebep = "izin", f"risk={risk.name}"
        for k in self._kaliplar:
            if any(k.search(m) for m in metinler):
                karar, sebep = "ret", f"makine koruması: {k.pattern[:60]}"
                break
        else:
            if risk > self.p.otomatik_izin_ust_sinir and adim_id not in self.p.onayli:
                karar, sebep = "onay_gerek", f"risk={risk.name} onay ister"
                if self.onay_sor is not None:
                    try:
                        evet = bool(self.onay_sor({"adim": adim_id, "dugum": dugum_adi, "risk": risk.name,
                                                   "params": params}))
                    except Exception:
                        evet = False
                    karar, sebep = ("izin", "kullanıcı onayladı") if evet else ("ret", "kullanıcı reddetti")
        self._yaz({"zaman": time.strftime("%Y-%m-%dT%H:%M:%S"), "adim": adim_id,
                   "dugum": dugum_adi, "risk": risk.name, "karar": karar, "sebep": sebep})
        return karar, sebep
