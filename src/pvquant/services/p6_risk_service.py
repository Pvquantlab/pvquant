"""P6 V2 — 6.1 çoklu santral dönem riski (servis). Mevcut P50 toplamı, saatlik/günlük bant, korelasyon ve FD-13 kapısı DEĞİŞMEZ; bu servis onların yanına
hafta ve gerçek takvim ayı düzeyini ekler. Sonuç her hesapta `portfoy_sonuc` tablosuna YALNIZ EKLEME olarak yazılır (tür «risk», dönem kodu «p6-…»);
API, ekran ve dışa aktarım aynı anlık kayıttan beslenir. Yöntem bir ürün yöntemidir; mevzuat kuralı değildir.
TL senaryosu bu serviste ÜRETİLMEZ: FD-13 koşulu (aynı kural ve ufuk, saatlik ve günlük sınavın her biri ≥ 30 gün ve %70–90) mevcut kapıdan okunur ve
yalnız durumu gösterilir. Geçmiş gerçekleşen enerji bu koşula bağlı değildir, her zaman görünür."""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timedelta, timezone

import pandas as pd

from pvquant.ext.platform import p6_donem_riski as dr
from pvquant.ext.platform import p6_k1
from pvquant.services import p6_onbellek, p6_uye_veri
from pvquant.zaman import PIYASA_TZ  # tek tanım: pvquant.zaman (saat dilimi bekçisi, v2.599)

GECMIS_GUN = 150
SURUM = "p6-risk-1"


def _bugun(g: date | None) -> date:
    return g or pd.Timestamp.now(tz=PIYASA_TZ).date()


def hedef_donem(tur: str, bugun: date, hedef: date | None = None) -> tuple[date, date, str]:
    """Hedef dönem: `hedef` verilirse onu içeren dönem; verilmezse bugünden SONRA başlayan ilk tam dönem (gelecek hafta / gelecek ay)."""
    if hedef is not None:
        return dr.donem_araligi(tur, hedef)
    _, bit, _ = dr.donem_araligi(tur, bugun)
    return dr.donem_araligi(tur, bit)


def _kural_dilimleri(bas: date, bit: date) -> list[dict]:
    """Dönem içindeki kural kimlikleri, TESLİM GÜNÜNE göre (yerel gün). Kural değişiyorsa her dilim ayrı satır (KT-101)."""
    out: list[dict] = []; g = bas
    while g < bit:
        k = p6_k1.kural_kimligi(g)
        if out and out[-1]["surum_tam"] == k["surum_tam"] and out[-1]["belirsiz_2027"] == k["belirsiz_2027"]:
            out[-1]["bit"] = (g + timedelta(days=1)).isoformat()
        else:
            out.append({"bas": g.isoformat(), "bit": (g + timedelta(days=1)).isoformat(), "surum": k["surum"], "surum_tam": k["surum_tam"], "sicil_sha16": k["sicil_sha16"],
                        "belirsiz_2027": k["belirsiz_2027"], "dsg_esik_etiketi": k["dsg_esik_etiketi"]})
        g += timedelta(days=1)
    return out


def _fd13(tenant_id, portfoy_id, ufuk_gun: int) -> dict:
    """Mevcut FD-13 kapısı (değişmedi): ileri TL senaryosu ancak üç koşul birlikte sağlanınca. Dönem ufku sınav ufkundan uzunsa kapı kapalıdır."""
    from pvquant.services import portfoy_program_service as pp
    from pvquant.services import portfoy_tahmin_service as pt
    ks = pt.son_kapsama(tenant_id, portfoy_id, kural="gun_oncesi")
    sinav = (ks or {}).get("metrik"); meta = (ks or {}).get("meta") or {}
    k = pp.kapi("gun_oncesi", ufuk_gun, sinav, meta.get("secim_kurali") or ("gun_oncesi" if ks else None), meta.get("ufuk_gun"), meta.get("gunluk_sinav"))
    return {**k, "not": "İleri senaryo tutarı (TL) bu ekranda üretilmez; koşul sağlanırsa Risk ve program alanındaki senaryolarda gösterilir. "
                        "Geçmiş gerçekleşen tutarlar bu koşula bağlı değildir."}


def _merkez(saatlik_ileri: dict, bas: date, bit: date, uye_sayisi: int) -> dict:
    """Hedef dönemin merkez beklentisi (Σ P50, MWh): YALNIZ dönemin her günü için hesaba giren bütün üyelerin tahmini varsa. Aksi hâlde None + neden."""
    portfoy, _ = p6_uye_veri.gunluk_cerceve(saatlik_ileri) if saatlik_ileri["cerceve"] else (pd.DataFrame(), None)
    gunler = [bas + timedelta(days=i) for i in range((bit - bas).days)]
    var = [g for g in gunler if len(portfoy) and g in portfoy.index]
    if len(saatlik_ileri["cerceve"]) < uye_sayisi or len(var) < len(gunler):
        return {"p50_mwh": None, "tahminli_gun": len(var), "gun": len(gunler),
                "neden": f"Dönemin {len(gunler)} gününden {len(var)} günü için bütün üyelerin tahmini var; merkez beklenti eksik günle toplanmaz."}
    return {"p50_mwh": round(float(portfoy.loc[gunler, "p50_mwh"].sum()), 3), "tahminli_gun": len(var), "gun": len(gunler), "neden": None}


def _ileri_cerceve(tenant_id, plants: list[dict], izinli: dict, aktor, portfoy_id, bas: date, bit: date, gun: date) -> dict:
    """Hedef dönemin tahmini (ölçüm yok): günlük p50 toplamı için saatlik p50 çerçevesi; üye başına kaynak yerel ya da erişim izni."""
    from pvquant.services import portfoy_tahmin_service as pt
    tz = pt._portfoy_tz(plants) if plants else PIYASA_TZ
    b = pd.Timestamp(bas, tz=tz).tz_convert("UTC").to_pydatetime(); e = pd.Timestamp(bit, tz=tz).tz_convert("UTC").to_pydatetime()
    cerceve = {}
    for p in plants:
        iz = izinli.get(str(p["id"]))
        if iz is not None and {"olcum", "tahmin"} <= set(iz["alanlar"]):
            from pvquant.services import p6_erisim_service as es
            try:
                t = es.oku(tenant_id, aktor or {}, iz["id"], "tahmin", bas, bit, gun=gun)
            except es.ErisimReddi:
                continue
            f = pd.DataFrame([{"ts": pd.Timestamp(r["ts_utc"]), "p50": r["p50_kw"]} for r in t["satirlar"]])
            if f.empty:
                continue
            d = f.set_index("ts").astype(float)
        else:
            from pvquant.services import p6_erisim_service as es
            t, _ = es.son_yayin_tahmini(tenant_id, str(p["id"]), b, e)
            if t is None or t.empty:
                continue
            d = t[["p50"]].astype(float)
        d["y"] = d["p50"]       # yalnız günlük p50 toplamı için: gunluk_cerceve iki kolonu da ister; y kullanılmaz
        d["p10"] = d["p50"]; d["p90"] = d["p50"]
        cerceve[p["name"]] = d[["y", "p50", "p10", "p90"]]
    return {"cerceve": cerceve, "tz": tz}


def _veri_surumu(portfoy: pd.DataFrame, artik: pd.DataFrame, kaynak: dict) -> str:
    h = hashlib.sha256()
    h.update(portfoy.round(6).to_csv().encode()); h.update(artik.round(3).to_csv().encode())
    h.update(json.dumps(kaynak, sort_keys=True, default=str).encode())
    return h.hexdigest()[:24]


def donem_riski(tenant_id, aktor: dict | None, portfoy_id: str, tur: str = "hafta", hedef: date | None = None, bugun: date | None = None,
                gecmis_gun: int = GECMIS_GUN, tohum: int = 0, reps: int = dr.REPS, kaydet: bool = True, onbellek: bool = True) -> dict:
    """Hedef dönem (gelecek hafta / gelecek takvim ayı ya da `hedef`i içeren dönem) için üç bağımlılık sonucu + geçmişten ileri dönem sınavı."""
    if tur not in dr.DONEMLER:
        raise ValueError("tur: hafta | ay")
    from pvquant.services import portfoy_tahmin_service as pt
    from pvquant.services import portfoy_varlik_service as pv
    g = _bugun(bugun)
    bas, bit, kod = hedef_donem(tur, g, hedef)
    plants = pt.santraller(tenant_id, portfoy_id, g)
    ust = {"portfoy_id": str(portfoy_id), "tur": tur, "donem": {"kod": kod, "bas": bas.isoformat(), "bit": bit.isoformat(), "gun": (bit - bas).days, "saat_dilimi": PIYASA_TZ},
           "bugun": g.isoformat(), "yontem_etiketi": dr.YONTEM_ETIKETI, "birim": "MWh", "surum": SURUM}
    if not plants:
        return {**ust, "durum": "uye_yok", "santral": 0, "not": "Bu tarihte portföyün geçerli üyesi yok; risk hesabı yapılmadı."}
    rol = str((aktor or {}).get("role") or "")
    # 6.10: önbellek, 60+ günlük geçmiş okunmadan ÖNCE sorgulanabilsin diye veri sürümü ucuz parmak izinden gelir — yalnız BÜTÜN üyeler kuruluşun kendi santraliyse.
    # Kuruluşlar arası üye varsa eski yol aynen sürer: geçmiş her çağrıda okunur, izin her okumada kapıdan geçer (önbellek yetki denetiminin yerine geçmez).
    yuk: dict = {}

    def _yukle() -> tuple:
        if not yuk:
            gm = p6_uye_veri.saatlik_gecmis(tenant_id, aktor, portfoy_id, plants, g - timedelta(days=gecmis_gun), g, g)      # erişim izinleri burada kapıdan geçer
            pg, ua = p6_uye_veri.gunluk_cerceve(gm)
            yuk.update({"gecmis": gm, "portfoy_gun": pg, "uye_artik": ua, "veri_surumu": _veri_surumu(pg, ua, gm["kaynak"])})
        return yuk["gecmis"], yuk["portfoy_gun"], yuk["uye_artik"], yuk["veri_surumu"]
    hizli = None
    if onbellek and not p6_uye_veri.izin_haritasi(tenant_id, portfoy_id, g):
        tz0 = pt._portfoy_tz(plants)
        # Bağımsız denetim (P22): merkez beklenti hedef dönemin [bas, bit) tahmininden gelir; parmak izi o saatleri ve bugün yayımlanan koşuları da kapsar.
        hizli = p6_uye_veri.hizli_veri_surumu(tenant_id, [str(p["id"]) for p in plants], p6_uye_veri._utc(g - timedelta(days=gecmis_gun), tz0), p6_uye_veri._utc(g, tz0),
                                              tahmin_bit=p6_uye_veri._utc(max(bit, g), tz0))
    anahtar_surumu = f"h:{hizli}" if hizli else _yukle()[3]
    k_bas = p6_k1.kural_kimligi(bas)
    try:
        from pvquant.services import p6_erisim_service as es
        yetki = es.yetki_ozeti(tenant_id, portfoy_id, rol, g)
    except Exception:   # noqa: BLE001 — aday şema yoksa yalnız rol
        yetki = f"rol={rol}"
    parca = {"kurulus": str(tenant_id), "yetki": yetki, "uyelik": hashlib.sha256(json.dumps(sorted(str(p["id"]) for p in plants)).encode()).hexdigest()[:16],
             "zaman": f"{tur}:{kod}:{g.isoformat()}", "surum_tam": k_bas["surum_tam"], "sicil_sha16": k_bas["sicil_sha16"], "k1": p6_k1.k1_durumu_ozet(bas, bit),
             "veri_surumu": f"{anahtar_surumu}:{tohum}:{reps}:{gecmis_gun}"}

    def uret() -> dict:
        gecmis, portfoy_gun, uye_artik, veri_surumu = _yukle()
        izinli = p6_uye_veri.izin_haritasi(tenant_id, portfoy_id, g)
        ileri = _ileri_cerceve(tenant_id, [p for p in plants if p["name"] in gecmis["cerceve"]], izinli, aktor, portfoy_id, bas, bit, g)
        merkez = _merkez(ileri, bas, bit, len(gecmis["cerceve"]))
        n_gun = (bit - bas).days
        eksik_adlar = [x["ad"] for x in gecmis["eksik"]]
        uc = dr.uc_sonuc(uye_artik, n_gun, reps=reps, tohum=tohum, eksik_uyeler=eksik_adlar)
        toplam = uye_artik.dropna().sum(axis=1) if uye_artik.shape[1] else pd.Series(dtype=float)
        blok = dr.blok_uzunlugu(toplam)
        sonuclar = {}
        for ad, s in uc["sonuclar"].items():
            b = dr.bant(merkez["p50_mwh"], s)
            sonuclar[ad] = {"ad": s["ad"], "durum": s["durum"], "neden": s.get("neden"), "artik_q10_mwh": (round(s["q10_kwh"] / 1000.0, 3) if s.get("q10_kwh") is not None else None),
                            "artik_q90_mwh": (round(s["q90_kwh"] / 1000.0, 3) if s.get("q90_kwh") is not None else None), **b}
        kor = dr.korelasyon_ozeti(uye_artik)
        if kor["durum"] == "yetersiz_veri" and sonuclar["tahmini"]["durum"] == "ok":
            sonuclar["tahmini"].update({"durum": "yetersiz_veri", "neden": kor["neden"], "artik_q10_mwh": None, "artik_q90_mwh": None, "p10_mwh": None, "p90_mwh": None, "bant_mwh": None})
        sinav = dr.donem_sinavi(portfoy_gun, tur, reps=min(reps, 1000), tohum=tohum)
        mc = dr.monte_carlo_duyarliligi(toplam, n_gun, uc["blok"] or 1, reps=min(reps, 1000)) if len(toplam) else {"durum": "yetersiz_veri", "satirlar": []}
        son_tam = portfoy_gun.tail(n_gun)
        gerceklesen = ({"gun": int(len(son_tam)), "bas": son_tam.index[0].isoformat(), "bit": son_tam.index[-1].isoformat(), "y_mwh": round(float(son_tam["y_mwh"].sum()), 3),
                        "p50_mwh": round(float(son_tam["p50_mwh"].sum()), 3), "sapma_mwh": round(float((son_tam["y_mwh"] - son_tam["p50_mwh"]).sum()), 3),
                        "not": "Son günlerin gerçekleşen üretimi ve o günlerin gün öncesi tahmini; ileri senaryo koşullarına bağlı değildir."} if len(son_tam) else None)
        kapsam = {"uye": len(plants), "hesaba_giren": len(gecmis["cerceve"]), "eksik": len(gecmis["eksik"]), "eksik_uyeler": gecmis["eksik"], "tam": not gecmis["eksik"],
                  "ortak_gun": int(len(portfoy_gun)), "gecmis_gun": gecmis_gun,
                  "not": ("Bütün üyeler hesaba girdi." if not gecmis["eksik"] else
                          f"{len(plants)} üyeden {len(gecmis['cerceve'])} tanesi hesaba girdi; eksik üyenin değeri 0 sayılmadı ve sonuçlar tam portföyü göstermez.")}
        durum = "ok" if not gecmis["eksik"] and sonuclar["tahmini"]["durum"] == "ok" else ("kismi" if gecmis["cerceve"] else "yetersiz_veri")
        return {**ust, "durum": durum, "santral": len(plants), "kapsam": kapsam, "merkez": merkez, "sonuclar": sonuclar, "korelasyon": kor,
                "blok": {**blok, "kullanilan": uc["blok"]}, "sinav": sinav, "monte_carlo": mc, "gerceklesen": gerceklesen,
                "tl_senaryo": _fd13(tenant_id, portfoy_id, max(1, (bas - g).days + 1)),
                "k1": p6_k1.donem_durumu(bas, bit), "kural_dilimleri": _kural_dilimleri(bas, bit),
                "uye_kaynaklari": [{"ad": ad, **k} for ad, k in sorted(gecmis["kaynak"].items())],
                "meta": {"surum": SURUM, "yontem_surumu": dr.YONTEM_SURUMU, "tohum": tohum, "reps": reps, "veri_surumu": veri_surumu, "surum_tam": k_bas["surum_tam"],
                         "sicil_sha16": k_bas["sicil_sha16"], "uretildi": datetime.now(timezone.utc).isoformat(timespec="seconds"), "kayit_id": None},
                "not": "Bant, dönemin merkez beklentisi (Σ P50) etrafında günlük sapmaların ardışık gün bloklarıyla yeniden örneklenmesinden gelir. "
                       "Saatlik, günlük ve dönem sınavları ayrı sonuçlardır."}

    if onbellek:
        sonuc, kaynak = p6_onbellek.getir("donem-riski", parca, uret)
    else:
        sonuc, kaynak = uret(), "kapali"
    sonuc = dict(sonuc); sonuc["onbellek"] = kaynak
    if kaydet and kaynak != "isabet" and sonuc.get("durum") in ("ok", "kismi"):
        meta = {**sonuc["meta"], "uyelik_anlik": pv.uyelik_anlik(tenant_id, portfoy_id, g), "uye_kaynaklari": sonuc["uye_kaynaklari"]}
        kid = pv.sonuc_kaydet(tenant_id, portfoy_id, "risk", {"kod": f"p6-{tur}:{kod}", "bas": bas, "bit": bit}, {k: v for k, v in sonuc.items() if k not in ("onbellek",)}, meta)
        sonuc["meta"] = {**sonuc["meta"], "kayit_id": kid}
    return sonuc


def csv_yaz(sonuc: dict) -> str:
    """Aynı sonucun dışa aktarımı (CSV): üç sonuç + dönem sınavı satırları. Eksik değer boş hücredir; 0 yazılmaz."""
    def h(v):
        return "" if v is None else v
    d = sonuc.get("donem") or {}
    satir = [f"# PVQuant dönem riski — {sonuc.get('yontem_etiketi')} — dönem {d.get('kod')} ({d.get('bas')} – {d.get('bit')}, bitiş hariç) — birim MWh — {sonuc.get('surum')}",
             f"# durum {sonuc.get('durum')} — kapsam {((sonuc.get('kapsam') or {}).get('hesaba_giren'))}/{((sonuc.get('kapsam') or {}).get('uye'))} üye",
             "bolum,ad,durum,p50_mwh,p10_mwh,p90_mwh,bant_mwh,artik_q10_mwh,artik_q90_mwh"]
    for kodu, s in (sonuc.get("sonuclar") or {}).items():
        satir.append(f"sonuc,{kodu},{s['durum']},{h(s['p50_mwh'])},{h(s['p10_mwh'])},{h(s['p90_mwh'])},{h(s['bant_mwh'])},{h(s['artik_q10_mwh'])},{h(s['artik_q90_mwh'])}")
    satir.append("bolum,donem,gun,y_mwh,p50_mwh,yeni_p10_mwh,yeni_p90_mwh,yeni_icinde,eski_p10_mwh,eski_p90_mwh,eski_icinde")
    for r in ((sonuc.get("sinav") or {}).get("satirlar") or []):
        satir.append(f"sinav,{r['donem']},{r['gun']},{r['y_mwh']},{r['p50_mwh']},{r['yeni_p10_mwh']},{r['yeni_p90_mwh']},{int(r['yeni_icinde'])},{r['eski_p10_mwh']},{r['eski_p90_mwh']},{int(r['eski_icinde'])}")
    return "\n".join(satir) + "\n"


def kayitlar(tenant_id, portfoy_id: str, n: int = 20) -> list[dict]:
    """Bu portföyün dönem riski kayıtları (yalnız ekleme; en yeni önce)."""
    from sqlalchemy import text

    from pvquant.db import tenant_baglami
    with tenant_baglami(tenant_id) as s:
        rows = s.execute(text("SELECT id, donem_kodu, donem_bas, donem_bit, hesap_zamani, sonuc_json->>'durum' AS durum FROM portfoy_sonuc WHERE portfoy_id = CAST(:p AS uuid) "
                              "AND tur = 'risk' AND donem_kodu LIKE 'p6-%' ORDER BY hesap_zamani DESC LIMIT :n"), {"p": str(portfoy_id), "n": max(1, min(int(n), 100))}).fetchall()
    return [{"id": str(r.id), "donem_kodu": r.donem_kodu, "bas": r.donem_bas.isoformat(), "bit": r.donem_bit.isoformat(), "hesap_zamani": r.hesap_zamani.isoformat(timespec="seconds"),
             "durum": r.durum} for r in rows]
