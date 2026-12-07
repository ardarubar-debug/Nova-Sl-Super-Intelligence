"""Sistem düğümleri: kabuk, python, paket, süreç, sistem bilgisi."""
import os
import platform
import re
import shlex
import shutil
import sys

from ..core import Dugum, Param, Risk, dugum
from ..sandbox import calistir

YIKICI_ARACLAR = {"rm", "rmdir", "shred", "dd", "mkfs", "kill", "pkill", "killall", "truncate", "chmod", "chown",
                  "chgrp", "unlink", "wipefs"}
AG_ARACLARI = {"curl", "wget", "ssh", "scp", "rsync", "nc", "ncat", "ftp", "sftp", "git", "telnet"}
SISTEM_ARACLARI = {"sudo", "su", "doas", "apt", "apt-get", "dpkg", "dnf", "yum", "rpm", "pacman", "zypper", "snap",
                   "flatpak", "brew", "pip", "pip3", "pipx", "npm", "npx", "yarn", "pnpm", "gem", "cargo",
                   "systemctl", "service", "launchctl", "crontab", "docker", "podman", "mount", "umount",
                   "useradd", "userdel", "usermod", "passwd", "iptables", "ufw", "sysctl", "modprobe"}


DIS_YOL = r"""(?:/(?!tmp/|dev/null)|~|\$HOME|\$\{HOME\}|\.\./)"""


def komut_riski(komut: str) -> Risk:
    # çalışma alanı dışına yazma / taşıma / yerinde düzenleme → onay
    if re.search(r"(^|[^2&])>{1,2}\s*[\"']?" + DIS_YOL, komut) or \
       re.search(r"\btee\s+(-a\s+)?[\"']?" + DIS_YOL, komut) or \
       re.search(r"\b(mv|cp|ln|install|rsync)\b[^|;&\n]*\s[\"']?" + DIS_YOL, komut) or \
       re.search(r"\bsed\s+(-[^\s]*\s+)*-i[^|;&\n]*\s[\"']?" + DIS_YOL, komut):
        return Risk.YIKICI
    if re.search(r"\bfind\b[^|;&\n]*-(delete|exec\s+rm)\b|\bgit\s+(clean|reset\s+--hard)\b|\bxargs\s+rm\b", komut):
        return Risk.YIKICI
    araclar = set()
    for parca in re.split(r"[|;&]+|\$\(|`", komut):
        try:
            t = shlex.split(parca)
        except ValueError:
            t = parca.split()
        while t and (re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", t[0]) or t[0] in ("env", "nohup", "time", "nice", "exec", "command", "builtin")):
            t = t[1:]      # FOO=1 rm ..., env rm ..., nohup rm ... gizlemesin
        if t:
            araclar.add(os.path.basename(t[0]))
            if os.path.basename(t[0]) in ("bash", "sh", "zsh", "dash") and "-c" in t:
                return max(Risk.SISTEM, komut_riski(t[t.index("-c") + 1]) if len(t) > t.index("-c") + 1 else Risk.SISTEM)
    if araclar & YIKICI_ARACLAR:
        return Risk.YIKICI
    if araclar & SISTEM_ARACLARI:
        return Risk.SISTEM
    if araclar & AG_ARACLARI:
        return Risk.AG
    if araclar & {"cp", "mv", "mkdir", "touch", "tee", "ln", "install", "tar", "unzip", "zip", "patch"} or \
       re.search(r"(^|[^2])>{1,2}", komut) or re.search(r"\bsed\s+(-[^\s]*\s+)*-i", komut):
        return Risk.YAZMA
    return Risk.OKUMA


@dugum
class Kabuk(Dugum):
    ad = "shell.run"
    kategori = "sistem"
    aciklama = "Bash komutu çalıştırır (tüm Linux araçları). Risk komuttan otomatik hesaplanır."
    parametreler = [Param("komut"), Param("zaman_asimi", "int", False, 120),
                    Param("girdi", "str", False, None), Param("docker_imaj", "str", False, None)]

    def risk_hesapla(self, p):
        return komut_riski(p["komut"])

    def calistir(self, b, p):
        r = calistir(["bash", "-lc", p["komut"]], b.calisma_dizini, p["zaman_asimi"],
                     girdi=p["girdi"], docker_imaj=p["docker_imaj"])
        if r.kod != 0:
            raise RuntimeError(f"çıkış kodu {r.kod}: {r.stderr.strip()[-500:]}")
        return {"stdout": r.stdout, "stderr": r.stderr, "kod": r.kod,
                "satirlar": [s for s in r.stdout.splitlines() if s.strip()]}


@dugum
class PythonKod(Dugum):
    ad = "python.run"
    kategori = "kod"
    aciklama = "Python kodunu ayrı, sınırlı bir süreçte çalıştırır; stdout/stderr döner."
    risk = Risk.YAZMA
    parametreler = [Param("kod"), Param("zaman_asimi", "int", False, 120)]

    def calistir(self, b, p):
        r = calistir([sys.executable, "-c", p["kod"]], b.calisma_dizini, p["zaman_asimi"], girdi=None)
        if r.kod != 0:
            raise RuntimeError(r.stderr.strip()[-1000:])
        return {"stdout": r.stdout, "stderr": r.stderr}


@dugum
class AracVarMi(Dugum):
    ad = "sistem.arac"
    kategori = "sistem"
    aciklama = "Bir aracın kurulu olup olmadığını ve yolunu döner."
    parametreler = [Param("ad")]

    def calistir(self, b, p):
        yol = shutil.which(p["ad"])
        return {"var": bool(yol), "yol": yol}


@dugum
class AraclariKesfet(Dugum):
    ad = "sistem.kesfet"
    kategori = "sistem"
    aciklama = "PATH'teki tüm çalıştırılabilir araçları listeler (yerleşik modelin alet çantası)."
    parametreler = [Param("filtre", "str", False, "")]

    def calistir(self, b, p):
        bulunan = set()
        for k in os.environ.get("PATH", "").split(os.pathsep):
            if os.path.isdir(k):
                for ad in os.listdir(k):
                    if p["filtre"] in ad and os.access(os.path.join(k, ad), os.X_OK):
                        bulunan.add(ad)
        return {"sayi": len(bulunan), "araclar": sorted(bulunan)}


@dugum
class SistemBilgi(Dugum):
    ad = "sistem.bilgi"
    kategori = "sistem"
    aciklama = "İşletim sistemi, çekirdek, CPU, bellek ve disk bilgisi."

    def calistir(self, b, p):
        bilgi = {"os": platform.system(), "cekirdek": platform.release(),
                 "makine": platform.machine(), "python": platform.python_version(),
                 "cpu": os.cpu_count()}
        try:
            with open("/proc/meminfo") as f:
                m = dict(l.split(":", 1) for l in f.read().splitlines() if ":" in l)
            bilgi["bellek_mb"] = int(m["MemTotal"].split()[0]) // 1024
        except Exception:
            pass
        d = shutil.disk_usage(b.calisma_dizini)
        bilgi["disk_bos_gb"] = round(d.free / 2**30, 1)
        return bilgi


@dugum
class PaketKur(Dugum):
    ad = "paket.kur"
    kategori = "sistem"
    aciklama = "Paket kurar: yonetici = apt | pip | npm."
    risk = Risk.SISTEM
    parametreler = [Param("paketler", "list"), Param("yonetici", "str", False, "pip")]

    def calistir(self, b, p):
        paket = [x for x in p["paketler"] if re.fullmatch(r"[A-Za-z0-9._+\-=<>@/]+", x)]
        if len(paket) != len(p["paketler"]):
            raise ValueError("geçersiz paket adı")
        if p["yonetici"] not in ("pip", "apt", "npm") or any(x.startswith("-") for x in paket):
            raise ValueError("yonetici pip | apt | npm olmalı, paket adı '-' ile başlayamaz")
        argv = {"pip": [sys.executable, "-m", "pip", "install", "-q"],
                "apt": ["apt-get", "install", "-y", "-q"],
                "npm": ["npm", "install", "--silent"]}[p["yonetici"]] + paket
        r = calistir(argv, b.calisma_dizini, 600)
        if r.kod != 0:
            raise RuntimeError(r.stderr[-800:])
        return {"kuruldu": paket}
