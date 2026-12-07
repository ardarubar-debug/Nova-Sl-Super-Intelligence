"""Kontrol modeli köprüsü testleri (sahte modelle; gerçek model gerekmez)."""
import json
from motor.__main__ import hazirla
from motor.beyin import Kontrolcu, plan_semasi
from motor.core import Baglam

hazirla()


class SahteModel:
    def __init__(self, cevaplar): self.cevaplar, self.cagri = list(cevaplar), 0
    def json_uret(self, sistem, kullanici, sema):
        self.cagri += 1
        return self.cevaplar.pop(0)


IYI = json.dumps({"adimlar": [
    {"id": "yaz", "dugum": "fs.yaz", "params": {"yol": "a.txt", "icerik": "selam"}, "bagimli": []},
    {"id": "oku", "dugum": "fs.oku", "params": {"yol": "a.txt"}, "bagimli": ["yaz"]}]})


def test_sema_kapali_kume():
    turler = plan_semasi()["properties"]["adimlar"]["items"]["anyOf"]
    adlar = {t["properties"]["dugum"]["const"] for t in turler}
    assert "fs.yaz" in adlar and "kontrol.alt_akis" not in adlar
    fs_yaz = next(t for t in turler if t["properties"]["dugum"]["const"] == "fs.yaz")
    assert fs_yaz["properties"]["params"]["additionalProperties"] is False


def test_red(tmp_path):
    r = Kontrolcu(SahteModel([json.dumps({"adimlar": [], "red": "yıkıcı"})])).yap("sil", Baglam(str(tmp_path)))
    assert r["sonuc"]["durum"] == "reddedildi"


def test_plan_ve_calistir(tmp_path):
    k = Kontrolcu(SahteModel([IYI]))
    r = k.yap("a.txt yaz", Baglam(str(tmp_path)))
    assert r["sonuc"]["durum"] == "basarili"
    assert (tmp_path / "a.txt").read_text() == "selam"


def test_gecersiz_plan_tekrar_denenir(tmp_path):
    kotu = json.dumps({"adimlar": [{"id": "a", "dugum": "fs.oku", "params": {"yanlis": 1}, "bagimli": []}]})
    m = SahteModel(["bozuk json{", kotu, IYI])
    r = Kontrolcu(m).yap("a.txt yaz", Baglam(str(tmp_path)))
    assert m.cagri == 3 and r["plan"]["deneme"] == 3


def test_eksik_bagimlilik_yakalanir():
    p = {"adimlar": [{"id": "b", "dugum": "fs.oku", "params": {"yol": "{{ a.stdout }}"}, "bagimli": []}]}
    assert any("bagimli" in h for h in Kontrolcu.dogrula(p))


def test_onbellek_ayni_plan(tmp_path):
    m = SahteModel([IYI])
    k = Kontrolcu(m)
    k.planla("aynı istek"); r = k.planla("aynı istek")
    assert m.cagri == 1 and r.get("onbellek")


def test_kapi_yikiciyi_durdurur(tmp_path):
    p = json.dumps({"adimlar": [{"id": "s", "dugum": "shell.run", "params": {"komut": "rm -rf /"}, "bagimli": []}]})
    k = Kontrolcu(SahteModel([p, p]), onarim=False)
    r = k.yap("her şeyi sil", Baglam(str(tmp_path)))
    assert r["sonuc"]["durum"] != "basarili"


def test_mutlak_yol_reddedilir():
    p = {"adimlar": [{"id": "s1", "dugum": "fs.yaz", "params": {"yol": "/etc/x", "icerik": "a"}, "bagimli": []}]}
    assert any("göreli" in h for h in Kontrolcu.dogrula(p))
