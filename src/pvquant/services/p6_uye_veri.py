"""P6 V2 — portföy üyelerinin veri kaynağı çözümleyicisi (6.1, 6.2, 6.3 ortak).

Her üye için saatlik (y, p50, p10, p90) geçmişi tek yerden gelir:
  • `yerel`        — üyenin santral kaydı kendi kuruluşunuzda ve verisi orada (mevcut `portfoy_tahmin_service.artik_gecmisi` yolu; değişmedi);
  • `erisim_izni`  — santral başka kuruluşundur ve BUGÜN etkin, onaylı bir erişim izni hem ölçümü hem tahmini kapsar: veri `p6_erisim_service.oku` ile,
                     her okumada kapıdan geçerek alınır (salt üyelik hak yaratmaz);
  • `yok`          — ne yerel veri ne geçerli izin: üye «eksik» sayılır, nedeni yazılır; değeri 0 KABUL EDİLMEZ.
Tek santral akışı bu modülü çağırmaz."""
from __future__ import annotations

from datetime import date, datetime

import pandas as pd

from pvquant.ext.tahmin import portfoy_belirsizlik as pb
from pvquant.services import p6_ayar
from pvquant.zaman import PIYASA_TZ  # tek tanım: pvquant.zaman (saat dilimi bekçisi, v2.599)

TAM_GUN_SAAT = pb.TAM_GUN_SAAT


def _utc(gun: date, tz: str) -> datetime:
    return pd.Timestamp(gun, tz=tz).tz_convert("UTC").to_pydatetime()


def izin_haritasi(tenant_id, portfoy_id, gun: date) -> dict[str, dict]:
    """hedef santral kaydı → bugün etkin onaylı izin. Ayar kapalıysa boş (kuruluşlar arası okuma denenmez)."""
    if not p6_ayar.kuruluslar_arasi_acik():
        return {}
    from sqlalchemy.exc import DBAPIError

    from pvquant.services import p6_erisim_service as es
    try:
        return es.onayli_izinler(tenant_id, portfoy_id, gun)
    except DBAPIError:      # aday şema kurulu değil: erişim izni yokmuş gibi davran (eski kurulumlar ilk günkü haklarını korur)
        return {}


def saatlik_gecmis(tenant_id, aktor: dict | None, portfoy_id: str, plants: list[dict], bas_gun: date, bit_gun: date, gun: date, kural: str = "gun_oncesi",
                   eylem: str = "okuma") -> dict:
    """[bas_gun, bit_gun) için her üyenin saatlik çerçevesi. Döner {"cerceve": {ad: DataFrame[y, p50, p10, p90]}, "artik": DataFrame (ts × ad; gündüz),
    "kaynak": {ad: {tur, izin_id, neden}}, "eksik": [{ad, neden}]}."""
    from pvquant.services import portfoy_tahmin_service as pt
    izinler = izin_haritasi(tenant_id, portfoy_id, gun)
    tz = pt._portfoy_tz(plants) if plants else PIYASA_TZ
    b, e = _utc(bas_gun, tz), _utc(bit_gun, tz)
    yerel = [p for p in plants if str(p["id"]) not in izinler or not {"olcum", "tahmin"} <= set(izinler[str(p["id"])]["alanlar"])]
    cerceve: dict[str, pd.DataFrame] = {}; artik: dict[str, pd.Series] = {}; kaynak: dict[str, dict] = {}; eksik: list[dict] = []
    if yerel:
        A, g = pt.artik_gecmisi(tenant_id, yerel, b, e, kural)
        for p in yerel:
            ad = p["name"]; d = g.get(ad)
            if d is None or d.empty:
                iz = izinler.get(str(p["id"]))
                neden = ("erişim izni yalnız " + ", ".join(iz["alanlar"]) + " alanını kapsıyor; ölçüm ve tahmin birlikte gerekir" if iz
                         else "santral kaydında ölçüm ya da tahmin yok; başka kuruluşun santraliyse onaylı erişim izni gerekir")
                kaynak[ad] = {"tur": "yok", "izin_id": None, "neden": neden}; eksik.append({"ad": ad, "plant_id": str(p["id"]), "neden": neden})
                continue
            cerceve[ad] = d; kaynak[ad] = {"tur": "yerel", "izin_id": None, "neden": None}
            if ad in A.columns:
                artik[ad] = A[ad]
    if len(yerel) < len(plants):
        from pvquant.services import p6_erisim_service as es
        for p in plants:
            iz = izinler.get(str(p["id"]))
            if p in yerel or iz is None:
                continue
            ad = p["name"]
            try:
                o = es.oku(tenant_id, aktor or {}, iz["id"], "olcum", bas_gun, bit_gun, eylem=eylem, gun=gun)
                t = es.oku(tenant_id, aktor or {}, iz["id"], "tahmin", bas_gun, bit_gun, eylem=eylem, gun=gun)
            except es.ErisimReddi as hata:
                kaynak[ad] = {"tur": "yok", "izin_id": iz["id"], "neden": str(hata)}; eksik.append({"ad": ad, "plant_id": str(p["id"]), "neden": str(hata)})
                continue
            y = pd.Series({pd.Timestamp(r["ts_utc"]): r["enerji_kwh"] for r in o["satirlar"] if r["enerji_kwh"] is not None and (r["nitelik"] or "valid") == "valid"}, dtype=float)
            f = pd.DataFrame([{"ts": pd.Timestamp(r["ts_utc"]), "p50": r["p50_kw"], "p10": r["p10_kw"], "p90": r["p90_kw"]} for r in t["satirlar"]])
            if y.empty or f.empty:
                neden = "erişim izniyle okunan dönemde ölçüm ya da tahmin yok"
                kaynak[ad] = {"tur": "yok", "izin_id": iz["id"], "neden": neden}; eksik.append({"ad": ad, "plant_id": str(p["id"]), "neden": neden})
                continue
            d = f.set_index("ts").astype(float).join(y.rename("y"), how="inner")[["y", "p50", "p10", "p90"]]
            kap = float(p.get("capacity_kwp") or 0.0)
            gunduz = (d["y"] > pb.GUNDUZ_ORAN * kap) | (d["p50"] > pb.GUNDUZ_ORAN * kap)
            cerceve[ad] = d; artik[ad] = (d["p50"] - d["y"]).where(gunduz)
            kaynak[ad] = {"tur": "erisim_izni", "izin_id": iz["id"], "izin_surumu": iz["surum"], "neden": None, "veri_bas": o["veri_bas"]}
    return {"cerceve": cerceve, "artik": pd.DataFrame(artik) if artik else pd.DataFrame(), "kaynak": kaynak, "eksik": eksik, "tz": tz}


def gunluk_cerceve(saatlik: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Saatlik geçmiş → (portföy günlük çerçevesi [y_mwh, p50_mwh], üye × gün artık tablosu kWh).
    Üye günü yalnız o günün ≥ TAM_GUN_SAAT saati doluysa sayılır; portföy günü yalnız HESABA GİREN BÜTÜN üyelerde sayılıyorsa yer alır (kısmi gün toplanmaz)."""
    tz = saatlik["tz"]; uye_gun: dict[str, pd.DataFrame] = {}
    for ad, d in saatlik["cerceve"].items():
        if d.empty:
            continue
        idx = pd.DatetimeIndex(d.index); idx = idx.tz_localize("UTC") if idx.tz is None else idx
        gr = d.assign(_g=idx.tz_convert(tz).date).groupby("_g")
        g = pd.DataFrame({"y_mwh": gr["y"].sum() / 1000.0, "p50_mwh": gr["p50"].sum() / 1000.0, "saat": gr.size()})
        uye_gun[ad] = g[g["saat"] >= TAM_GUN_SAAT]
    if not uye_gun:
        return pd.DataFrame(columns=["y_mwh", "p50_mwh"]), pd.DataFrame()
    ortak = None
    for g in uye_gun.values():
        ortak = set(g.index) if ortak is None else ortak & set(g.index)
    gunler = sorted(ortak or [])
    portfoy = pd.DataFrame({"y_mwh": sum(g.loc[gunler, "y_mwh"] for g in uye_gun.values()), "p50_mwh": sum(g.loc[gunler, "p50_mwh"] for g in uye_gun.values())}, index=gunler)
    artik = pd.DataFrame({ad: (g["p50_mwh"] - g["y_mwh"]) * 1000.0 for ad, g in uye_gun.items()})
    return portfoy, artik


# ------------------------------------------------------------------------------------------------ 6.10: toplu okuma ve ucuz veri sürümü (yalnız kuruluşun KENDİ santralleri)
def olcum_toplu(tenant_id, plant_ids: list[str], bas: datetime, bit: datetime) -> dict[str, pd.Series]:
    """Kuruluşun kendi santrallerinin geçerli nitelikli saatlik enerjisi, TEK sorguda: {plant_id: Series(kWh; indeks UTC)}. Eksik saat satır değildir; 0 yazılmaz.
    Kuruluşlar arası üyeler bu yoldan OKUNMAZ (onlar her okumada erişim kapısından geçer)."""
    from sqlalchemy import text

    from pvquant.db import tenant_baglami
    if not plant_ids:
        return {}
    with tenant_baglami(tenant_id) as s:
        df = pd.read_sql(text("SELECT plant_id::text AS plant_id, ts_utc, energy_kwh FROM scada_hourly WHERE plant_id = ANY(CAST(:p AS uuid[])) AND ts_utc >= :b AND ts_utc < :e "
                              "AND COALESCE(flag, 'valid') = 'valid' AND energy_kwh IS NOT NULL ORDER BY plant_id, ts_utc"),
                         s.connection(), params={"p": [str(x) for x in plant_ids], "b": bas, "e": bit}, parse_dates=["ts_utc"])
    if df.empty:
        return {}
    df["ts_utc"] = pd.to_datetime(df["ts_utc"], utc=True)
    return {pid: g.set_index("ts_utc")["energy_kwh"].astype(float) for pid, g in df.groupby("plant_id", sort=False)}


def son_yayin_toplu(tenant_id, plant_ids: list[str], bas: datetime, bit: datetime) -> dict[str, tuple[pd.DataFrame, str]]:
    """[bas, bit) için saat başına son yayın, birden çok santral TEK sorguda: {plant_id: (DataFrame[p50, p10, p90], en yeni yayın zamanı)}.
    Seçim kuralı `p6_erisim_service.son_yayin_tahmini` ile AYNIDIR (geriye bakışlı koşu ve elle etiket dışarıda; saat başına en yeni yayın) ve aynı işlevlerle uygulanır;
    eşdeğerliği testle sabittir. Tahmini olmayan santral sözlükte yer almaz."""
    from sqlalchemy import text

    from pvquant.db import tenant_baglami
    from pvquant.services import karne_kurali as kk
    if not plant_ids:
        return {}
    with tenant_baglami(tenant_id) as s:
        df = pd.read_sql(text(
            "SELECT f.plant_id::text AS plant_id, f.ts_utc, r.run_at, f.p50_kw, f.p10_kw, f.p90_kw, r.model, r.meteo_source, COALESCE(r.etiket, r.meteo_ozet_json->>'etiket') AS etiket "
            "FROM forecast_values f JOIN forecast_runs r ON r.id = f.run_id WHERE f.plant_id = ANY(CAST(:p AS uuid[])) AND f.ts_utc >= :a AND f.ts_utc < :b"),
            s.connection(), params={"p": [str(x) for x in plant_ids], "a": bas, "b": bit}, parse_dates=["ts_utc", "run_at"])
    if df.empty:
        return {}
    df["ts_utc"] = pd.to_datetime(df["ts_utc"], utc=True); df["run_at"] = pd.to_datetime(df["run_at"], utc=True)
    d = df[~kk.geriye_bakisli(df)]
    d = d[d["etiket"].fillna("") != kk.ETIKET_ELLE]
    out: dict[str, tuple[pd.DataFrame, str]] = {}
    for pid, g in d.groupby("plant_id", sort=False):
        g = g.sort_values(["ts_utc", "run_at"]).drop_duplicates("ts_utc", keep="last").set_index("ts_utc").sort_index()
        out[pid] = (pd.DataFrame({"p50": pd.to_numeric(g["p50_kw"], errors="coerce"), "p10": pd.to_numeric(g["p10_kw"], errors="coerce"), "p90": pd.to_numeric(g["p90_kw"], errors="coerce")}),
                    g["run_at"].max().isoformat(timespec="minutes"))
    return out


def hizli_veri_surumu(tenant_id, plant_ids: list[str], bas: datetime, bit: datetime, tahmin_bit: datetime | None = None) -> str | None:
    """Kuruluşun kendi santrallerinin [bas, bit) ölçüm ve tahmin verisi için UCUZ parmak izi (iki toplu sorgu; satırlar okunmaz). Ölçüm eklenince, düzeltilince ya da
    niteliği değişince; yeni yayın gelince ya da bir yayının etiketi değişince parmak izi değişir. Önbellek anahtarının veri sürümü parçasıdır; yetki denetimi DEĞİLDİR.
    Bağımsız denetim (P22): tahmin tarafı ölçüm penceresinin bitişinde KESİLMEZ. `tahmin_bit` verilirse tahmin saatleri [bas, tahmin_bit) aralığında sayılır (hedef dönemin
    ileri tahmini dâhil) ve yayın zamanına üst sınır konmaz: bugün yayımlanan yeni koşu da parmak izini değiştirir (aksi hâlde önbellek bayat merkez beklentisi döndürür)."""
    import hashlib

    from sqlalchemy import text

    from pvquant.db import tenant_baglami
    if not plant_ids:
        return None
    prm = {"p": [str(x) for x in plant_ids], "b": bas, "e": bit, "te": max(bit, tahmin_bit) if tahmin_bit is not None else bit}
    with tenant_baglami(tenant_id) as s:
        # Ondalıklı toplam KULLANILMAZ: paralel taramada toplama sırası değişince son basamaklar oynar ve parmak izi kararsızlaşır. Satır özetlerinin tam sayı toplamı
        # sıradan bağımsız ve kesindir.
        o = s.execute(text("SELECT count(*), count(*) FILTER (WHERE COALESCE(flag, 'valid') = 'valid'), max(ts_utc), "
                           "COALESCE(sum(hashtext(plant_id::text || ts_utc::text || COALESCE(energy_kwh::text, '') || COALESCE(flag, ''))::bigint), 0) "
                           "FROM scada_hourly WHERE plant_id = ANY(CAST(:p AS uuid[])) AND ts_utc >= :b AND ts_utc < :e"), prm).first()
        t = s.execute(text("SELECT count(*), max(r.run_at), COALESCE(sum(hashtext(r.id::text || COALESCE(r.etiket, r.meteo_ozet_json->>'etiket', '') || COALESCE(r.model, '') "
                           "|| COALESCE(r.meteo_source, ''))::bigint), 0), (SELECT count(*) FROM forecast_values f WHERE f.plant_id = ANY(CAST(:p AS uuid[])) AND f.ts_utc >= :b AND f.ts_utc < :te) "
                           "FROM forecast_runs r WHERE r.plant_id = ANY(CAST(:p AS uuid[])) AND r.run_at >= :b - INTERVAL '20 days'"), prm).first()
    ham = "|".join(str(x) for x in (*o, *t, len(plant_ids)))
    return hashlib.sha256(ham.encode()).hexdigest()[:24]
