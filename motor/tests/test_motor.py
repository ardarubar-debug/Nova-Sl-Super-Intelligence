"""Motor kararlılık testleri:  python -m pytest motor/tests -q"""
import os
import time

import pytest

from motor.__main__ import hazirla
from motor.core import KAYIT, Baglam
from motor.gate import Kapi, Politika
from motor.workflow import AkisHatasi, Motor

hazirla()


@pytest.fixture
def b(tmp_path):
    return Baglam(str(tmp_path))


def m(onay=()):
    return Motor(Kapi(Politika(onayli=set(onay))))


def test_dugum_sayisi():
    assert len(KAYIT) >= 30


def test_eklenti_yuklendi():
    assert KAYIT.al("ornek.kelime_say")


def test_yikici_komut_reddedilir(b):
    r = m().akis_calistir({"adimlar": [{"id": "x", "dugum": "shell.run", "params": {"komut": "rm -rf /"}}]}, b)
    assert r["durum"] == "basarisiz" and "makine koruması" in r["adimlar"]["x"]["hata"]


def test_silme_onay_ister_sonra_calisir(b):
    open(os.path.join(b.calisma_dizini, "a.txt"), "w").close()
    akis = {"adimlar": [{"id": "sil", "dugum": "fs.sil", "params": {"yol": "a.txt"}}]}
    assert m().akis_calistir(akis, b)["durum"] == "onay_bekliyor"
    assert m(["sil"]).akis_calistir(akis, b)["durum"] == "basarili"
    assert not os.path.exists(os.path.join(b.calisma_dizini, "a.txt"))


def test_calisma_alani_kacisi_engellenir(b):
    r = m().akis_calistir({"adimlar": [{"id": "x", "dugum": "fs.oku", "params": {"yol": "../../etc/passwd"}}]}, b)
    assert "PermissionError" in r["adimlar"]["x"]["hata"]


def test_dongu_yakalanir(b):
    with pytest.raises(AkisHatasi):
        m().akis_calistir({"adimlar": [
            {"id": "a", "dugum": "veri.ayarla", "bagimli": ["b"], "params": {"deger": 1}},
            {"id": "b", "dugum": "veri.ayarla", "bagimli": ["a"], "params": {"deger": 2}}]}, b)


def test_paralel_calisir(b):
    akis = {"adimlar": [{"id": f"s{i}", "dugum": "kontrol.bekle", "params": {"saniye": 1}} for i in range(4)]}
    t0 = time.time()
    assert m().akis_calistir(akis, b)["durum"] == "basarili"
    assert time.time() - t0 < 2.5          # 4 x 1 sn sırayla değil, paralel


def test_sablon_ve_her_biri(b):
    r = m().akis_calistir({"adimlar": [
        {"id": "liste", "dugum": "veri.ayarla", "params": {"deger": ["a", "bb", "ccc"]}},
        {"id": "uz", "dugum": "veri.metin", "bagimli": ["liste"], "her_biri": "{{ liste }}",
         "params": {"metin": "{{ oge }}", "islem": "uzunluk"}}]}, b)
    assert r["adimlar"]["uz"]["veri"] == [1, 2, 3]


def test_kosul_atlar(b):
    r = m().akis_calistir({"adimlar": [
        {"id": "e", "dugum": "veri.eger", "params": {"sol": 1, "islem": ">", "sag": 5}},
        {"id": "y", "dugum": "fs.yaz", "bagimli": ["e"], "kosul": "{{ e.dogru }}", "params": {"yol": "x", "icerik": "1"}}]}, b)
    assert r["adimlar"]["y"]["veri"] == {"atlandi": True}


def test_zaman_asimi(b):
    r = m().akis_calistir({"adimlar": [{"id": "z", "dugum": "shell.run", "params": {"komut": "sleep 10", "zaman_asimi": 1}}]}, b)
    assert r["durum"] == "basarisiz"


def test_hata_devam(b):
    r = m().akis_calistir({"adimlar": [
        {"id": "k", "dugum": "shell.run", "hata_devam": True, "params": {"komut": "false"}},
        {"id": "s", "dugum": "veri.ayarla", "params": {"deger": 1}}]}, b)
    assert r["durum"] == "basarili" and not r["adimlar"]["k"]["ok"]


def test_ic_ag_engellenir(b):
    r = m(["h"]).akis_calistir({"adimlar": [{"id": "h", "dugum": "http.istek", "params": {"url": "http://127.0.0.1:1"}}]}, b)
    assert "iç ağ" in r["adimlar"]["h"]["hata"]


def test_fs_yaz_sarili_duz_metni_acar(b, tmp_path):
    akis = {"adimlar": [{"id": "a", "dugum": "fs.yaz", "params": {"yol": "n.txt", "icerik": {"kelime": "merhaba"}}},
                        {"id": "j", "dugum": "fs.yaz", "params": {"yol": "n.json", "icerik": {"kelime": "merhaba"}}}]}
    assert m().akis_calistir(akis, b)["durum"] == "basarili"
    assert (tmp_path / "n.txt").read_text() == "merhaba"
    assert '"kelime"' in (tmp_path / "n.json").read_text()


def test_fs_yaz_sarili_metni_acar(tmp_path):
    from motor.core import Baglam
    from motor.nodes.dosya import Yaz as DosyaYaz
    b = Baglam(str(tmp_path))
    DosyaYaz().calistir(b, {"yol": "selam.txt", "icerik": {"metin": "selam", "duz": "duz"}, "ekle": False})
    assert (tmp_path / "selam.txt").read_text() == "selam"
    DosyaYaz().calistir(b, {"yol": "a.json", "icerik": {"metin": "x"}, "ekle": False})
    assert '"metin"' in (tmp_path / "a.json").read_text()
