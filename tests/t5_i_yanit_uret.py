"""T5-I — ekran testlerinin kullandığı örnek yanıtları GERÇEK yerel servisten üretir (test değildir; pytest toplamaz).

Kullanım (geçici TimescaleDB açıkken, uygulama rolüyle):
    PVQ_DB_URL=... PVQ_BAKIM_DB_URL=... PYTHONPATH=src:. python tests/t5_i_yanit_uret.py web/test/panel/veri/t5-i

Üç SENTETİK kuruluş kurar, uçları uygulamanın kendi test istemcisiyle çağırır, yanıtları yazar ve kuruluşları siler:
  tam.json        30 gün A/B/C + ölçüm, etkin model, açık onay, etkin kalibrasyon; genel anahtar YALNIZ bu süreçte «açık» sayılır
  eksik29.json    29 gün (bir günün ölçümü yok), model / onay / kalibrasyon yok; genel anahtar kapalı (varsayılan)
  bos.json        hiç tahmin ve ölçüm yok
  tam.on-kontrol.json, tam.donus-provasi.json   iki salt okunur ucun yanıtı
Kimlikler sabit yer tutucularla değiştirilir (dosya yeniden üretildiğinde yalnız tarihler değişir). Müşteri verisi yoktur."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_db_t5_i_mod_c_yonetim as t  # noqa: E402
from t5_db_yardimci import kurulus_olustur, kurulus_sil  # noqa: E402

from pvquant.services import mod_c_bekcisi as mb  # noqa: E402
from pvquant.services import piyasa_service  # noqa: E402


def main(hedef: str) -> None:
    dizin = Path(hedef)
    dizin.mkdir(parents=True, exist_ok=True)
    piyasa_service.fiyatlar = t._fiyat
    k = {"K1": kurulus_olustur("K1", params={"segment": "lisansli_serbest"}), "K2": kurulus_olustur("K2", params={"segment": "lisansli_serbest"})}
    k3 = kurulus_olustur("K3", params={"segment": "lisansli_serbest"})
    asil = mb.get_settings
    try:
        t1, p1, t2, p2, _ = t._kur(k)
        yer = {t1: "00000000-0000-4000-8000-0000000000a1", p1["id"]: "11111111-1111-4111-8111-111111111111", t2: "00000000-0000-4000-8000-0000000000a2",
               p2["id"]: "22222222-2222-4222-8222-222222222222", k3[0]: "00000000-0000-4000-8000-0000000000a3", k3[1]["id"]: "33333333-3333-4333-8333-333333333333"}

        def yaz(ad: str, yanit) -> None:
            assert yanit.status_code == 200, (ad, yanit.status_code, yanit.text[:200])
            metin = json.dumps(yanit.json(), ensure_ascii=False, indent=1, sort_keys=True)
            for eski, yeni in yer.items():
                metin = metin.replace(eski, yeni)
            (dizin / ad).write_text(metin + "\n", encoding="utf-8")

        mb.get_settings = lambda: t._Ayar(musteri="acik", golge="acik")
        yon1 = t._Oturum(t1, "admin")
        yaz("tam.json", yon1.get(p1["id"]))
        yaz("tam.on-kontrol.json", yon1.get(p1["id"], "on-kontrol"))
        yaz("tam.donus-provasi.json", yon1.get(p1["id"], "donus-provasi"))
        mb.get_settings = asil
        yaz("eksik29.json", t._Oturum(t2, "admin").get(p2["id"]))
        yaz("bos.json", t._Oturum(k3[0], "admin").get(k3[1]["id"]))
    finally:
        mb.get_settings = asil
        for tid in (k["K1"][0], k["K2"][0], k3[0]):
            kurulus_sil(tid)
    print("yazıldı:", sorted(p.name for p in dizin.glob("*.json")))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "web/test/panel/veri/t5-i")
