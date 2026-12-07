"""Odacık kadrosu: kullanıcı her slota (sef, h1..h12) istediği modeli API ile atar.
Anahtarın kendisi dosyaya yazılmaz, sadece hangi ortam değişkeninde olduğu yazılır."""
import json
import os

SLOTLAR = ["sef"] + [f"h{i}" for i in range(1, 13)]
VARSAYILAN_ROLLER = {
    "sef": "Şef: araştırır, ≤12 göreve böler, sıralar, değerlendirir",
    "h1": "Mimar: yapıyı ve planı kurar", "h2": "Kodcu: kodu yazar",
    "h3": "Test ve hata avcısı: kodu sınar, hataları bulur", "h4": "Araştırmacı: bilgi toplar",
    "h5": "Yazar: metin, belge, açıklama", "h6": "Çevirmen", "h7": "Veri analisti",
    "h8": "Tasarımcı: arayüz ve görsel tarif", "h9": "Güvenlik denetçisi: kod güvenliği incelemesi",
    "h10": "DevOps: kurulum, paketleme, dağıtım", "h11": "Matematik ve mantık",
    "h12": "Eleştirmen: sonucu sorgular, eksikleri söyler",
}
ALANLAR = {"taban_url", "model", "anahtar_env", "rol", "sicaklik", "json_destegi", "ad", "paralel", "zaman_asimi", "kaynak"}
VARSAYILAN_YOL = os.path.join(os.path.expanduser("~"), ".superzeka", "odacik.json")


class Kadro:
    def __init__(self, yol: str = VARSAYILAN_YOL):
        self.yol = yol
        self.slotlar = {s: {"slot": s, "rol": VARSAYILAN_ROLLER[s]} for s in SLOTLAR}
        if os.path.exists(yol):
            with open(yol, encoding="utf-8") as f:
                for s, v in json.load(f).items():
                    if s in self.slotlar:
                        self.slotlar[s].update({k: v[k] for k in v if k in ALANLAR})

    def kaydet(self):
        os.makedirs(os.path.dirname(self.yol) or ".", exist_ok=True)
        with open(self.yol, "w", encoding="utf-8") as f:
            json.dump({s: {k: v for k, v in d.items() if k != "slot"} for s, d in self.slotlar.items()},
                      f, ensure_ascii=False, indent=2)

    def rol_degistir(self, slot: str, rol: str):
        self.slotlar[slot]["rol"] = rol.strip() or VARSAYILAN_ROLLER[slot]
        self.kaydet()

    def ata(self, slot: str, **alanlar) -> dict:
        if slot not in self.slotlar:
            raise KeyError(f"slot yok: {slot} (geçerli: {', '.join(SLOTLAR)})")
        bilinmeyen = set(alanlar) - ALANLAR
        if bilinmeyen:
            raise ValueError(f"bilinmeyen alan: {bilinmeyen}")
        self.slotlar[slot].update({k: v for k, v in alanlar.items() if v is not None})
        if not self.slotlar[slot].get("taban_url") or not self.slotlar[slot].get("model"):
            raise ValueError("taban_url ve model gerekli")
        self.kaydet()
        return self.slotlar[slot]

    def ata_router(self, slot: str, model_id: str, json_destegi: bool = True) -> dict:
        """OpenRouter modeli: sadece model seçilir, adres ve anahtar otomatik."""
        from .router import ORTAM_ADI, TABAN
        if slot not in self.slotlar:
            raise KeyError(f"slot yok: {slot}")
        d = self.slotlar[slot]
        for k in ("taban_url", "anahtar_env", "paralel", "zaman_asimi"):
            d.pop(k, None)
        d.update(kaynak="openrouter", model=model_id, taban_url=TABAN, anahtar_env=ORTAM_ADI,
                 json_destegi=bool(json_destegi))
        self.kaydet()
        return d

    def bosalt(self, slot: str):
        self.slotlar[slot] = {"slot": slot, "rol": self.slotlar[slot].get("rol", VARSAYILAN_ROLLER[slot])}
        self.kaydet()

    def hazir_mi(self) -> bool:
        return bool(self.slotlar["sef"].get("model"))

    def liste(self) -> list[dict]:
        from .router import ORTAM_ADI, OpenRouter
        router_bagli = OpenRouter().bagli_mi()
        return [{"slot": s, "rol": d.get("rol"), "model": d.get("model"), "taban_url": d.get("taban_url"),
                 "kaynak": d.get("kaynak", "ozel" if d.get("model") else None),
                 "anahtar_env": d.get("anahtar_env"),
                 "anahtar_var": router_bagli if d.get("anahtar_env") == ORTAM_ADI
                 else bool(os.environ.get(d.get("anahtar_env") or "", ""))} for s, d in self.slotlar.items()]

    def paket(self) -> dict:
        return {"sef": self.slotlar["sef"],
                "havariler": [self.slotlar[s] for s in SLOTLAR[1:] if self.slotlar[s].get("model")]}

    def anahtar_degiskenleri(self) -> set[str]:
        return {d["anahtar_env"] for d in self.slotlar.values() if d.get("anahtar_env")}
