"""SÜPERZEKA Motoru - çekirdek.

n8n gibi: her yetenek bir DÜĞÜM (Node). Düğümler kayıt defterine kendini yazar.
OpenClaw gibi: plugins/ klasörüne atılan her .py dosyası otomatik yüklenir.
"""
from __future__ import annotations

import importlib.util
import json
import os
import pkgutil
import time
import traceback
import uuid
from dataclasses import dataclass, field, asdict
from enum import IntEnum
from typing import Any, Callable


class Risk(IntEnum):
    """Makine koruma kapısının girdisi. Sayı büyüdükçe kontrol sıkılaşır."""
    OKUMA = 0      # sadece okur
    YAZMA = 1      # dosya/çalışma alanına yazar
    AG = 2         # dış dünyaya bağlanır
    SISTEM = 3     # paket kurar, süreç başlatır
    YIKICI = 4     # siler, üzerine yazar, geri alınamaz


@dataclass
class Param:
    ad: str
    tip: str = "str"            # str | int | bool | dict | list | any
    zorunlu: bool = True
    varsayilan: Any = None
    aciklama: str = ""


@dataclass
class Sonuc:
    ok: bool
    veri: Any = None
    hata: str = ""
    sure_sn: float = 0.0
    dugum: str = ""
    adim: str = ""

    def json(self) -> dict:
        return asdict(self)


@dataclass
class Baglam:
    """Bir iş akışı boyunca taşınan ortak durum (n8n'deki execution context)."""
    calisma_dizini: str
    degiskenler: dict = field(default_factory=dict)
    ciktilar: dict = field(default_factory=dict)        # adim_id -> veri
    kayit: list = field(default_factory=list)
    calisma_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])

    def log(self, mesaj: str) -> None:
        self.kayit.append(f"[{time.strftime('%H:%M:%S')}] {mesaj}")

    def yol(self, goreli: str) -> str:
        """Tüm dosya işlemleri çalışma dizinine hapsedilir (kaçış engellenir)."""
        if not isinstance(goreli, str) or "\x00" in goreli:
            raise ValueError("geçersiz yol")
        tam = os.path.realpath(os.path.join(self.calisma_dizini, os.path.expanduser(goreli) if goreli.startswith("~") else goreli))
        kok = os.path.realpath(self.calisma_dizini)
        if tam != kok and not tam.startswith(kok + os.sep):
            raise PermissionError(f"çalışma alanı dışına erişim engellendi: {goreli}")
        return tam


class Dugum:
    """Her yeteneğin temel sınıfı. Alt sınıflar `calistir` yazar."""
    ad: str = "temel"
    kategori: str = "genel"
    aciklama: str = ""
    risk: Risk = Risk.OKUMA
    parametreler: list[Param] = []

    def risk_hesapla(self, p: dict) -> Risk:
        """Parametreye göre risk değişebilir (ör. shell'de 'rm')."""
        return self.risk

    def dogrula(self, p: dict) -> dict:
        temiz = {}
        for par in self.parametreler:
            if par.ad in p:
                temiz[par.ad] = p[par.ad]
            elif par.zorunlu:
                raise ValueError(f"{self.ad}: '{par.ad}' parametresi zorunlu")
            else:
                temiz[par.ad] = par.varsayilan
        return temiz

    def calistir(self, b: Baglam, p: dict) -> Any:  # pragma: no cover
        raise NotImplementedError

    def sema(self) -> dict:
        return {
            "ad": self.ad, "kategori": self.kategori, "aciklama": self.aciklama,
            "risk": self.risk.name,
            "parametreler": [asdict(x) for x in self.parametreler],
        }


class Kayit:
    """Düğüm kayıt defteri. Yerleşik model bu listeye bakıp ne yapabileceğini bilir."""
    def __init__(self):
        self._d: dict[str, Dugum] = {}

    def ekle(self, sinif: type[Dugum]) -> type[Dugum]:
        nesne = sinif()
        if nesne.ad in self._d:
            raise ValueError(f"aynı isimde düğüm var: {nesne.ad}")
        self._d[nesne.ad] = nesne
        return sinif

    def al(self, ad: str) -> Dugum:
        if ad not in self._d:
            raise KeyError(f"bilinmeyen düğüm: {ad}")
        return self._d[ad]

    def liste(self) -> list[dict]:
        return [d.sema() for d in sorted(self._d.values(), key=lambda x: (x.kategori, x.ad))]

    def __len__(self):
        return len(self._d)


KAYIT = Kayit()
dugum = KAYIT.ekle          # dekoratör: @dugum


def yerlesik_dugumleri_yukle() -> None:
    from . import nodes
    for m in pkgutil.iter_modules(nodes.__path__):
        importlib.import_module(f"{nodes.__name__}.{m.name}")


def eklentileri_yukle(klasor: str) -> list[str]:
    """OpenClaw tarzı: klasöre atılan .py dosyalarını yükle."""
    yuklenen = []
    if not os.path.isdir(klasor):
        return yuklenen
    for ad in sorted(os.listdir(klasor)):
        if not ad.endswith(".py") or ad.startswith("_"):
            continue
        spec = importlib.util.spec_from_file_location(f"motor_eklenti_{ad[:-3]}", os.path.join(klasor, ad))
        mod = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(mod)
            yuklenen.append(ad)
        except Exception:
            traceback.print_exc()
    return yuklenen
