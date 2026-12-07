"""ÖRNEK EKLENTİ (OpenClaw tarzı): bu klasöre atılan her .py dosyası motor açılırken yüklenir.
Yeni yetenek eklemek = 15 satırlık bir sınıf yazmak."""
from motor.core import Dugum, Param, Risk, dugum


@dugum
class KelimeSay(Dugum):
    ad = "ornek.kelime_say"
    kategori = "eklenti"
    aciklama = "Metindeki kelime ve satır sayısını döner (eklenti örneği)."
    risk = Risk.OKUMA
    parametreler = [Param("metin")]

    def calistir(self, b, p):
        m = str(p["metin"])
        return {"kelime": len(m.split()), "satir": len(m.splitlines())}
