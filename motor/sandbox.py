"""Süreç çalıştırıcı: zaman aşımı, bellek/CPU sınırı, çıktı kırpma, gizli anahtar temizliği.
docker varsa ve istenirse komut izole konteynerde çalışır. Linux/macOS'ta kaynak sınırı, Windows'ta sadece zaman aşımı."""
from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import sys
from dataclasses import dataclass

MAKS_CIKTI = 200_000
WINDOWS = os.name == "nt"
# modelin çalıştırdığı komutlar API anahtarlarını göremesin
GIZLI = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|AUTH|COOKIE|SESSION)", re.I)
GIZLI_IZINLI = {"SSH_AUTH_SOCK"}


@dataclass
class SurecSonucu:
    kod: int
    stdout: str
    stderr: str
    zaman_asimi: bool = False


def temiz_ortam(ek: dict | None = None) -> dict:
    env = {k: v for k, v in os.environ.items() if k in GIZLI_IZINLI or not GIZLI.search(k)}
    env.pop("SUPERZEKA_OPENROUTER", None)
    env.update(ek or {})
    return env


def _sinirla(bellek_mb: int, cpu_sn: int):
    def f():
        import resource
        os.setsid()  # kendi süreç grubu: zaman aşımında tüm çocuklar ölür
        for ad, deger in (("RLIMIT_AS", bellek_mb * 2**20), ("RLIMIT_CPU", cpu_sn), ("RLIMIT_NPROC", 512)):
            sinir = getattr(resource, ad, None)
            if sinir is None:
                continue
            try:
                _, sert = resource.getrlimit(sinir)
                sonsuz = sert == resource.RLIM_INFINITY
                hedef = deger if sonsuz else min(deger, sert)
                ust = (hedef + 5 if sonsuz else min(hedef + 5, sert)) if ad == "RLIMIT_CPU" else hedef
                resource.setrlimit(sinir, (hedef, ust))
            except (ValueError, OSError):
                pass   # macOS RLIMIT_AS'i desteklemeyebilir: zaman aşımı yine geçerli
    return f


def calistir(argv: list[str], cwd: str, zaman_asimi: int = 120, bellek_mb: int = 2048,
             env: dict | None = None, girdi: str | None = None, docker_imaj: str | None = None) -> SurecSonucu:
    zaman_asimi = max(1, min(int(zaman_asimi or 120), 6 * 3600))
    if docker_imaj and shutil.which("docker"):
        argv = ["docker", "run", "--rm", "-i", "--network", "none",
                "--memory", f"{bellek_mb}m", "--cpus", "1", "--pids-limit", "256",
                "-v", f"{cwd}:/work", "-w", "/work", docker_imaj] + argv
    ek = {}
    if not WINDOWS:
        ek["preexec_fn"] = _sinirla(bellek_mb, zaman_asimi)
    else:
        ek["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    try:
        p = subprocess.Popen(argv, cwd=cwd, env=temiz_ortam(env), text=True, encoding="utf-8", errors="replace",
                             stdin=subprocess.PIPE if girdi is not None else subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, **ek)
    except FileNotFoundError as e:
        return SurecSonucu(127, "", f"bulunamadı: {e.filename or argv[0]}")
    try:
        out, err = p.communicate(input=girdi, timeout=zaman_asimi)
        return SurecSonucu(p.returncode, out[-MAKS_CIKTI:], err[-MAKS_CIKTI:])
    except subprocess.TimeoutExpired:
        try:
            if WINDOWS:
                p.kill()
            else:
                os.killpg(p.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        try:
            out, err = p.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            out, err = "", ""
        return SurecSonucu(-9, (out or "")[-MAKS_CIKTI:], (err or "")[-MAKS_CIKTI:] + "\nZAMAN AŞIMI", True)
