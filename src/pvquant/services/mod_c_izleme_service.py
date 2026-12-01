"""Mod C C4 (01.12.2026) — Mod C / gölge işletme izlemesi (SAF hesap + DB toplayıcı). Günlük worker işi `mod_c_izleme` (tenant'sız, _logla_tek).

Sinyaller (santral başına): servis edilen mod dağılımı (7 g yayın koşuları) ve geri düşüş nedenleri; aktif artefakt yaşı (> ARTEFAKT_YAS_UYARI_GUN)
ve onay durumu; doğruluk bozulması (son 7 g WMAPE − önceki 30 g WMAPE, aynı servis modu, > BOZULMA_PT); kapsama (skill_daily picp80/picp50
→ bagimsiz_dogrulama.kapsama_hukmu hedefleri); yürütme hataları (24 sa: golge_tahmin, aylik_kalibrasyon, kalibrasyon_yeniden_deneme,
mod_c_izleme); devre kesici (gölge art arda hata ≥ sınır). Uyarılar yapılı (`imza` = mod_c_izleme|santral8|kod) → `hizmet_uyari_service`
mevcut kanaldan, aynı tekilleme sözlüğüyle gönderir (yeni kanal yok, çift uyarı yok). Eşikler İZLEME eşiğidir: tahmin/kapı/model değişmez.
Müşteri yüzeyine çıkmaz; yalnız işletme (Sistem sağlığı + jobs_log)."""
from __future__ import annotations

import datetime as dt
from collections import Counter

ARTEFAKT_YAS_UYARI_GUN = 90      # calib sistem_service.KALIBRASYON_YAS_UYARI_GUN ile aynı (B3)
BOZULMA_PT = 5.0                 # GOLGE_ESIKLER.sapma_tavan ile aynı büyüklük: 7 g WMAPE − 30 g WMAPE
PENCERE_KISA_GUN, PENCERE_UZUN_GUN = 7, 30
HATA_ISLERI = ("golge_tahmin", "aylik_kalibrasyon", "kalibrasyon_yeniden_deneme", "mod_c_izleme", "haftalik_golge_raporu")


def _ort(xs):
    xs = [float(x) for x in xs if x is not None and x == x]
    return (sum(xs) / len(xs)) if xs else None


def hesapla(simdi: dt.datetime, santraller: list[dict], kosular: list[dict], artefaktlar: dict, onaylar: dict, skill: list[dict],
            hatalar: list[dict], ardisik: dict, hata_sinir: int = 3) -> dict:
    """SAF. Girdiler DB'den ya da testten gelir (bkz. calistir). Döner {durum, santraller[], uyarilar[]}; uydurma yok (veri yoksa None)."""
    from pvquant.services.bagimsiz_dogrulama_service import kapsama_hukmu
    out, uyarilar = [], []
    kisa_bas = simdi - dt.timedelta(days=PENCERE_KISA_GUN)
    uzun_bas = simdi - dt.timedelta(days=PENCERE_KISA_GUN + PENCERE_UZUN_GUN)
    for p in santraller:
        pid, ad = str(p["id"]), p.get("name") or str(p["id"])[:8]
        p8 = pid[:8]
        ks = [k for k in kosular if str(k["plant_id"]) == pid]
        modlar = Counter(str(k.get("mode") or "?") for k in ks)
        geri = Counter(str(k.get("geri_dusus")) for k in ks if k.get("geri_dusus"))
        art = artefaktlar.get(pid)
        yas = None
        if art and art.get("created_at") is not None:
            ca = art["created_at"]
            ca = ca if getattr(ca, "tzinfo", None) else ca.replace(tzinfo=dt.timezone.utc)
            yas = max(0, int((simdi - ca).total_seconds() // 86400))
        onay = onaylar.get(pid)
        # doğruluk bozulması: servis edilen baskın mod için 7 g vs önceki 30 g skill_daily mape (0-24 kovası satırları çağıran süzer)
        sk = [r for r in skill if str(r["plant_id"]) == pid]
        baskin = modlar.most_common(1)[0][0] if modlar else None
        kisa = [r["mape"] for r in sk if r.get("mode") == baskin and r["date"] >= kisa_bas.date()]
        uzun = [r["mape"] for r in sk if r.get("mode") == baskin and uzun_bas.date() <= r["date"] < kisa_bas.date()]
        w7, w30 = _ort(kisa), _ort(uzun)
        bozulma = (w7 - w30) if (w7 is not None and w30 is not None) else None
        picp80 = _ort([r.get("picp80") for r in sk if r["date"] >= kisa_bas.date()])
        picp50 = _ort([r.get("picp50") for r in sk if r["date"] >= kisa_bas.date()])
        kaps = kapsama_hukmu(None if picp80 is None else picp80 * 100.0, None if picp50 is None else picp50 * 100.0)
        hat = {h["job"]: int(h["n"]) for h in hatalar if str(h.get("plant_id")) == pid}
        ard = int(ardisik.get(pid, 0) or 0)
        s = {"id": pid, "ad": ad, "kalibrasyon_mod": p.get("kalib_mode"), "servis_modlari_7g": dict(modlar), "geri_dusus_7g": dict(geri),
             "artefakt": ({"onay_durumu": art.get("onay_durumu"), "sha16": art.get("sha16"), "yas_gun": yas} if art else None),
             "santral_onay": onay, "wmape_7g": w7, "wmape_30g": w30, "bozulma_pt": bozulma, "picp80_7g": picp80, "picp50_7g": picp50,
             "kapsama": kaps, "hata_24s": hat, "golge_ardisik_hata": ard}
        out.append(s)

        def _u(kod, seviye, metin, _p8=p8, _ad=ad):
            uyarilar.append({"imza": f"mod_c_izleme|{_p8}|{kod}", "job": "mod_c_izleme", "plant": _p8, "zaman": simdi.isoformat(), "seviye": seviye,
                             "metin": f"{_ad}: {metin}"[:160]})
        if yas is not None and yas > ARTEFAKT_YAS_UYARI_GUN:
            _u("artefakt_yasi", "dikkat", f"aktif hibrit artefakt {yas} g (> {ARTEFAKT_YAS_UYARI_GUN})")
        if bozulma is not None and bozulma > BOZULMA_PT:
            _u("bozulma", "dikkat", f"Mod {baskin} 7 g WMAPE %{w7:.1f} − 30 g %{w30:.1f} = +{bozulma:.1f} pt (> {BOZULMA_PT:g})")
        if kaps["picp80_durum"] in ("dar", "genis"):
            _u("kapsama", "dikkat", f"PICP80 7 g %{picp80 * 100:.0f} {kaps['picp80_durum']} (hedef 75–85)")
        if p.get("kalib_mode") == "C" and modlar and modlar.get("C", 0) == 0:
            _u("c_servis_edilmiyor", "bilgi", f"kalibrasyon C, servis {dict(modlar)}; nedenler {dict(geri) or '—'}")
        if "C" in modlar and (not onay or onay.get("durum") != "acik"):
            _u("c_onaysiz_servis", "kritik", "Mod C servis edilmiş ama santral onay kaydı açık değil — bekçi atlanmış olabilir")
        for j, n in hat.items():
            _u(f"hata_{j}", "dikkat", f"{j} son 24 sa {n} hata")
        if ard >= hata_sinir:
            _u("devre_kesici", "dikkat", f"gölge devre kesici: art arda {ard} hata (sınır {hata_sinir})")
    return {"durum": ("uyari" if uyarilar else "ok"), "santral_sayisi": len(out), "uyari_sayisi": len(uyarilar), "santraller": out, "uyarilar": uyarilar,
            "hesap_zamani": simdi.isoformat()}


def calistir(simdi: dt.datetime | None = None) -> dict:
    """DB toplayıcı (sistem bağlamı, salt okunur) → hesapla. İş gövdesi; sonuç jobs_log.sonuc_json'a (uyarilar → hizmet_uyari okur)."""
    from sqlalchemy import text

    from pvquant.db import sistem_baglami
    from pvquant.services.golge_service import golge_ayarlari
    simdi = simdi or dt.datetime.now(dt.timezone.utc)
    with sistem_baglami() as s:
        santraller = [dict(r) for r in s.execute(text(
            "SELECT p.id, p.name, c.mode AS kalib_mode FROM plants p LEFT JOIN calibrations c ON c.plant_id = p.id AND c.active WHERE NOT p.archived ORDER BY p.name"
        )).mappings().all()]
        kosular = [dict(r) for r in s.execute(text(
            "SELECT plant_id, mode, veri_kalitesi_json->>'geri_dusus' AS geri_dusus, run_at FROM forecast_runs "
            "WHERE run_at >= :a AND COALESCE(etiket,'yayin') IN ('yayin','gun_ici') AND COALESCE(model,'') <> 'backtest'"),
            {"a": simdi - dt.timedelta(days=PENCERE_KISA_GUN)}).mappings().all()]
        artefaktlar = {str(r["plant_id"]): {"created_at": r["created_at"], "onay_durumu": r["onay_durumu"], "sha16": r["artefakt_sha16"]}
                       for r in s.execute(text("SELECT plant_id, created_at, onay_durumu, artefakt_sha16 FROM ml_models WHERE active")).mappings().all()}
        onaylar = {str(r["plant_id"]): {"durum": r["durum"], "artefakt_sha16": r["artefakt_sha16"]} for r in s.execute(text(
            "SELECT DISTINCT ON (plant_id) plant_id, durum, artefakt_sha16 FROM mod_c_aktivasyon ORDER BY plant_id, created_at DESC, id DESC")).mappings().all()}
        skill = [dict(r) for r in s.execute(text(
            "SELECT plant_id, date, mode, mape, picp80, picp50 FROM skill_daily WHERE horizon_bucket = '0-24' AND date >= :a"),
            {"a": (simdi - dt.timedelta(days=PENCERE_KISA_GUN + PENCERE_UZUN_GUN)).date()}).mappings().all()]
        hatalar = [dict(r) for r in s.execute(text(
            "SELECT job, plant_id, count(*) AS n FROM jobs_log WHERE status = 'error' AND started >= :a AND job = ANY(:j) GROUP BY job, plant_id"),
            {"a": simdi - dt.timedelta(hours=24), "j": list(HATA_ISLERI)}).mappings().all()]
        ardisik = {}
        for r in s.execute(text("SELECT plant_id, status FROM jobs_log WHERE job = 'golge_tahmin' AND plant_id IS NOT NULL ORDER BY started DESC LIMIT 200")).mappings().all():
            pid = str(r["plant_id"])
            if pid in ardisik and ardisik[pid] is None:
                continue
            if r["status"] == "error":
                ardisik[pid] = (ardisik.get(pid) or 0) + 1
            else:
                ardisik[pid] = ardisik.get(pid) or 0
                ardisik[pid] = None if ardisik[pid] == 0 else ardisik[pid]   # ilk başarı sayımı kapatır
        ardisik = {k: (v or 0) for k, v in ardisik.items()}
    return hesapla(simdi, santraller, kosular, artefaktlar, onaylar, skill, hatalar, ardisik, hata_sinir=golge_ayarlari()["hata_sinir"])
