"""10.11.2026 v2.573 (Faz 1 paketi F1-B, Stage 3) — ÖLÇÜM UYGUNLUK KATMANI: bir dönemdeki HER saatin doğrulamaya girip giremeyeceği ve nedeni.

Bugüne kadar karne yalnız `scada_hourly.flag='valid'` satırlarını INNER JOIN ile alıyor; eksik saat sessizce atlanıyor, arıza/bakım/kısıntı
olayı dışlanmıyor, kısmi saat geçerli sayılıyor, dışlanan saatlerin nedeni hiçbir yerde sayılmıyordu. Bu katman tek bir tablo döner:
her beklenen saat için `durum` (olculdu | dislandi) ve `neden`:
  eksik               satır yok (0 değil, bilinmiyor)
  bayrak:<flag>       yükleme doğrulaması geçerli saymadı (negative_power, over_capacity, frozen_value, night_production, duplicate_time,
                      dst_ambiguous, unparseable, gunluk_ozet, partial_hour, kisinti, anomali …)
  kismi_saat          kapsama_dk < KISMI_SAAT_DK (eski yüklemelerde kapsama NULL → kural uygulanmaz, «bilinmiyor» sayılır)
  olay:<tür>          olay kaydında üretimi etkileyen olay (planlı bakım, arıza, talimat, acil kesme, şebeke kesintisi, hasar); tahmin bu saatte
                      santralın yapabileceğini değil olayı görür — tahmin hatası sayılmaz, ayrı raporlanır
  sayac:<nitelik>     sayaç kaynağında saat ölçülmüş değil (tahmini / doldurulmuş / elle)
Öncelik: eksik > bayrak > kismi_saat > olay > olculdu. `kirpma` dışlamaz, bilgi sütunudur (karne sayar, ayrı raporlanır).
Ölçüm sınırı açıkça yazılır: SCADA = tesis brüt AC, sayaç = bağlantı noktası net / uzlaştırma. Hiçbir eksik saat 0 sayılmaz.
Saf çekirdek (`siniflandir`, `dokum`) DB'siz; `saat_durumlari` DB okur, hiçbir tabloya yazmaz. Çekirdek tahmin matematiğine dokunmaz.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pandas as pd

KISMI_SAAT_DK = 45
DURUM_OLCULDU = "olculdu"
DURUM_DISLANDI = "dislandi"
NEDEN_EKSIK = "eksik"
NEDEN_KISMI = "kismi_saat"
# Paket 6 (F-12/F-15): dönem takvimi ↔ tamamlanmış saat ayrımı. Saat damgası ARALIK BAŞIDIR (scada_hourly sözleşmesi: yükleme her kaynağı
# aralık başına çevirir, kaynağın konvansiyonu kaynak_damga_tipi sütununda durur); H saati H+1 saat geçince tamamlanır.
DURUM_BEKLENIYOR = "bekleniyor"                 # saat henüz tamamlanmadı ve ölçümü yok: EKSİK DEĞİL, henüz beklenmiyor
NEDEN_BEKLENIYOR = "bekleniyor"
NEDEN_GELECEK = "olcum_zamani_gelecekte"        # satır var ama saatin başı şimdiden ileride: ölçüm olamaz (tahmin/program karışmış olabilir)
SINIR = {"scada": ("plant_gross_ac", "tesis brüt AC (SCADA)"), "sayac": ("pcc_net", "bağlantı noktası net (sayaç)"),
         # Faz 1 G1 (22.11.2026, bulgu C-3/D-8): EPİAŞ Şeffaflık gerçek zamanlı üretimi scada_hourly'ye kaynak='epias' ile yazılır; müşteri SCADA'sı
         # değildir ve «tesis brüt AC (SCADA)» etiketi yanıltıyordu. Etiket veri satırlarının kaynağından türetilir (hesap değişmez).
         "epias": ("settlement_gross", "EPİAŞ Şeffaflık gerçekleşen üretim (kamuya açık; uzlaştırmaya esas, SCADA değil)")}


def veri_kaynagi(olcum: pd.DataFrame | None, kaynak: str = "scada") -> str:
    """SAF. Ölçüm satırlarının `kaynak` sütunu tamamen 'epias' ise 'epias', aksi hâlde seçilen kaynak (scada/sayac)."""
    if kaynak == "sayac" or olcum is None or olcum.empty or "kaynak" not in olcum:
        return kaynak
    k = olcum["kaynak"].dropna()
    return "epias" if len(k) and (k == "epias").all() else kaynak
SAYAC_OLCULMUS = "olculmus"
SURUM = "2026-11-10"

# YH-003 (27.12.2026; kapsamlı ürün denetimi G7-B03, G8-B02, X1-Y08, V2-Y02) — gerçekleşen üretim serisinin FİİLÎ kaynağı TEK sözlükten.
# kod → (kısa ad, beyan). Kısa ad ekranda serinin adıdır (sütun, kart başlığı, girdi satırı); beyan veri kaynağı satırıdır.
# Santral ayarı (params_json.uzlastirma_girdi; dengesizlik_service.AYAR_ADI) AYRI bir şeydir: ayar «scada» iken satırlar EPİAŞ Şeffaflık'tan
# gelebilir. «… SCADA değil» beyanı dürüstlük beyanıdır; metni değiştirilmez (tests/test_olcum_kaynagi.py).
OLCUM_KAYNAGI = {
    "epias": ("EPİAŞ Şeffaflık", "EPİAŞ Şeffaflık gerçekleşen üretim (kamuya açık; uzlaştırmaya esas; SCADA değil)"),
    "scada": ("SCADA", "SCADA (tesis ölçümü; uzlaştırmaya esas sayaç değil)"),
    "sayac": ("sayaç dosyası", "sayaç dosyası (yüklenen; uzlaştırmaya esas UEVM ile aynı olduğu doğrulanmaz)"),
    "yok": ("ölçüm yok", "ölçüm yok"),
}


def kaynak_kodu(veri: str | None, sayac_saat: int = 0, olcum_saat: int = 0, olcum_var: bool = False) -> str:
    """SAF. Fiilî kaynak kodu: karisik | sayac | epias | scada | yok. `veri`: ölçüm satırlarının kaynağı (`veri_kaynagi` / `fiili_kaynak`:
    epias | scada | yok | None); `sayac_saat`: hesaba sayaçtan giren saat; `olcum_saat`: ölçüm tablosundan giren saat; `olcum_var`: seride ölçüm var mı.
    Sıra Finansal etki'nin 02.12.2026 kuralıdır (F3): sayaç + ölçüm → karışık; yalnız sayaç → sayaç; satırlar epias → epias; ölçüm varsa scada."""
    if sayac_saat and olcum_saat:
        return "karisik"
    if sayac_saat:
        return "sayac"
    if veri == "epias":
        return "epias"
    return "scada" if (olcum_var and veri != "yok") else "yok"


def kaynak_bilgisi(veri: str | None, sayac_saat: int = 0, olcum_saat: int = 0, olcum_var: bool = False) -> dict:
    """SAF. Yanıtlara eklenen üçlü: kaynak_kod, kaynak_ad (kısa ad), kaynak_etiket (beyan). Karışıkta saat sayıları etikete yazılır."""
    kod = kaynak_kodu(veri, sayac_saat, olcum_saat, olcum_var)
    if kod == "karisik":
        olcum_ad = OLCUM_KAYNAGI["epias" if veri == "epias" else "scada"][0]
        sayac_ad = OLCUM_KAYNAGI["sayac"][0]
        return {"kaynak_kod": kod, "kaynak_ad": f"{sayac_ad} + {olcum_ad}",
                "kaynak_etiket": f"{sayac_ad} ({int(sayac_saat)} saat) + {olcum_ad} ({int(olcum_saat)} saat)"}
    ad, etiket = OLCUM_KAYNAGI[kod]
    return {"kaynak_kod": kod, "kaynak_ad": ad, "kaynak_etiket": etiket}


# YH-011 asgari (27.12.2026): kaynağın OLAĞAN geliş ritmi — yalnız bilinen kaynakta. Üst şerit, bugün ölçümü olmayan santralde «sağlıklı» demek
# yerine bu notu yazar. EPİAŞ: worker `gece_epias_uretim` işi günde bir kez, UTC 00:18'de (03:18 TSİ) çeker (testte takvimle sabit).
# «scada» (tesis ölçümü) canlı bağlantı da dosya da olabilir: ritim yazılmaz. Eşik DEĞİLDİR; alarm ve hizmet sağlığı bunu okumaz.
OLCUM_RITMI = {
    "epias": "EPİAŞ Şeffaflık verisi günde bir kez, gece alınır",
    "sayac": "sayaç dosyası yüklendikçe güncellenir",
}


def olcum_ritmi(kod: str | None) -> str | None:
    """SAF. Kaynak kodunun olağan ritim notu; bilinmiyorsa None (uydurulmaz)."""
    return OLCUM_RITMI.get(kod or "")


def ritimli_kaynak_bilgisi(veri: str | None, sayac_saat: int = 0, olcum_saat: int = 0, olcum_var: bool = False) -> dict:
    """SAF. `kaynak_bilgisi` üçlüsü + (biliniyorsa) `kaynak_ritim`. Yalnız özet ucunun `saglik.olcum_kaynagi` alanı için; öteki yanıtların üçlüsü değişmez."""
    b = kaynak_bilgisi(veri, sayac_saat, olcum_saat, olcum_var)
    r = olcum_ritmi(b["kaynak_kod"])
    return {**b, "kaynak_ritim": r} if r else b


def sayimdan_veri_kaynagi(n: int, n_kaynakli: int, n_epias: int) -> str:
    """SAF. Satır sayımından ölçüm satırlarının kaynağı — `veri_kaynagi` ile aynı kural: kaynağı yazılı satırların TAMAMI 'epias' ise 'epias';
    hiç satır yoksa 'yok'; aksi hâlde 'scada' (tesis ölçümü: dosya ya da canlı bağlantı)."""
    if not n:
        return "yok"
    return "epias" if (n_kaynakli and n_epias == n_kaynakli) else "scada"


def fiili_kaynak(tenant_id, plant_id, bas: datetime | None = None, bit: datetime | None = None) -> str:
    """DB (yalnız okur, tek sayım): [bas, bit) aralığındaki ölçüm satırlarının kaynağı — epias | scada | yok. Aralık verilmezse santralin bütün satırları.
    Hesap yolunda ÇAĞRILMAZ (portföy sorgu sayısı değişmez); yalnız ekran yanıtının sınırında kullanılır."""
    from sqlalchemy import text

    from pvquant.db import tenant_baglami
    sql = "SELECT count(*), count(kaynak), count(*) FILTER (WHERE kaynak = 'epias') FROM scada_hourly WHERE plant_id = CAST(:p AS uuid)"
    prm: dict = {"p": str(plant_id)}
    if bas is not None:
        sql += " AND ts_utc >= :a"; prm["a"] = bas
    if bit is not None:
        sql += " AND ts_utc < :b"; prm["b"] = bit
    with tenant_baglami(tenant_id) as s:
        n, nk, ne = s.execute(text(sql), prm).one()
    return sayimdan_veri_kaynagi(int(n or 0), int(nk or 0), int(ne or 0))


def fiili_kaynak_guvenli(tenant_id, plant_id, bas: datetime | None = None, bit: datetime | None = None) -> str | None:
    """`fiili_kaynak`; sorgu düşerse None (kaynak UYDURULMAZ: yanıtta alan yer almaz, ekran «ölçüm» yazar). Yanıtı asla düşürmez."""
    import logging
    try:
        return fiili_kaynak(tenant_id, plant_id, bas, bit)
    except Exception as e:   # noqa: BLE001 — gösterge; yanıt sözleşmesi korunur
        logging.getLogger("pvquant.api").warning("fiili kaynak okunamadı: %s", e)
        return None


def olay_turleri() -> list[str]:
    """Üretimi etkileyen olay türleri: EAK'yi düşüren ya da kullanılabilirlik istisnası olanlar (uzaktan açma hariç)."""
    from pvquant.services.olay_service import TUR_KURAL
    return [t for t, k in TUR_KURAL.items() if k.get("eak_dusur") or k.get("istisna")]


def saat_izgarasi(bas: datetime, bit: datetime) -> pd.DatetimeIndex:
    """[bas, bit) saat başı UTC ızgarası."""
    a = pd.Timestamp(bas); b = pd.Timestamp(bit)
    a = a.tz_localize("UTC") if a.tzinfo is None else a.tz_convert("UTC")
    b = b.tz_localize("UTC") if b.tzinfo is None else b.tz_convert("UTC")
    return pd.date_range(a.floor("h"), b, freq="h", inclusive="left", name="ts_utc")


def olay_saatleri(olaylar: list[dict], bas: datetime, bit: datetime) -> dict:
    """{ts_utc (saat başı UTC): tür} — aynı saatte birden çok olay varsa türler «+» ile birleşir (alfabetik)."""
    out: dict = {}
    b = pd.Timestamp(bit); b = b.tz_localize("UTC") if b.tzinfo is None else b.tz_convert("UTC")
    a = pd.Timestamp(bas); a = a.tz_localize("UTC") if a.tzinfo is None else a.tz_convert("UTC")
    for o in olaylar or []:
        t = pd.Timestamp(o["baslangic"]); t = (t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")).floor("h")
        son = o.get("bitis"); son = b if son is None else pd.Timestamp(son)
        son = son.tz_localize("UTC") if son.tzinfo is None else son.tz_convert("UTC")
        while t < son and t < b:
            if t >= a:
                turler = set(out.get(t, "").split("+")) - {""} | {str(o["tur"])}
                out[t] = "+".join(sorted(turler))
            t += pd.Timedelta(hours=1)
    return out


def tamamlanan_saatler(izgara: pd.DatetimeIndex, simdi) -> pd.Series:
    """SAF. Izgaradaki her saat (aralık başı, UTC) şimdi itibarıyla TAMAMLANDI mı: saatin sonu (başı + 1 saat) ≤ şimdi."""
    t = pd.Timestamp(simdi); t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
    return pd.Series((izgara + pd.Timedelta(hours=1)) <= t, index=izgara)


def siniflandir(izgara: pd.DatetimeIndex, olcum: pd.DataFrame | None, olaylar: dict | None = None, kaynak: str = "scada", simdi=None) -> pd.DataFrame:
    """SAF. izgara: dönemin saatleri (UTC). olcum: ts_utc indeksli; scada için power_kw/energy_kwh/flag/kirpma/kapsama_dk,
    sayaç için veris_kwh/nitelik. Döner: ts_utc, kwh, durum, neden, kirpma, kapsama_dk.
    Paket 6 (F-12/F-15): `simdi` verilirse henüz tamamlanmamış ve ölçümü olmayan saat «eksik» değil «bekleniyor» olur; başı şimdiden ileride
    olan saatteki satır ölçüm sayılmaz («olcum_zamani_gelecekte», dışlanır). `simdi=None` → ayrım yapılmaz (kapalı dönem hesabı, eski davranış)."""
    o = olcum if olcum is not None else pd.DataFrame()
    if not o.empty:
        o = o.copy()
        ix = pd.DatetimeIndex(o.index)
        o.index = ix.tz_localize("UTC") if ix.tz is None else ix.tz_convert("UTC")
        o = o[~o.index.duplicated(keep="first")]
    mevcut = pd.Series(izgara.isin(o.index), index=izgara) if not o.empty else pd.Series(False, index=izgara)   # satırı olan saatler
    o = o.reindex(izgara)
    df = pd.DataFrame(index=izgara)
    if kaynak == "sayac":
        df["kwh"] = pd.to_numeric(o.get("veris_kwh"), errors="coerce") if "veris_kwh" in o else float("nan")
        var = mevcut & df["kwh"].notna()
        nitelik = o["nitelik"].astype(object) if "nitelik" in o else pd.Series(None, index=izgara, dtype=object)
        df["kirpma"] = False
        df["kapsama_dk"] = pd.Series(float("nan"), index=izgara)
        neden = pd.Series(NEDEN_EKSIK, index=izgara, dtype=object)
        sayac_degil = var & nitelik.notna() & (nitelik != SAYAC_OLCULMUS)
        neden[var] = DURUM_OLCULDU
        neden[sayac_degil] = "sayac:" + nitelik[sayac_degil].astype(str)
    else:
        e = pd.to_numeric(o.get("energy_kwh"), errors="coerce") if "energy_kwh" in o else pd.Series(float("nan"), index=izgara)
        p = pd.to_numeric(o.get("power_kw"), errors="coerce") if "power_kw" in o else pd.Series(float("nan"), index=izgara)
        df["kwh"] = e.where(e.notna(), p)
        var = mevcut
        flag = o["flag"].astype(object) if "flag" in o else pd.Series("valid", index=izgara, dtype=object)
        df["kirpma"] = o["kirpma"].fillna(False).astype(bool) if "kirpma" in o else False
        df["kapsama_dk"] = pd.to_numeric(o.get("kapsama_dk"), errors="coerce") if "kapsama_dk" in o else pd.Series(float("nan"), index=izgara)
        neden = pd.Series(NEDEN_EKSIK, index=izgara, dtype=object)
        neden[var] = DURUM_OLCULDU
        bayrakli = var & flag.notna() & (flag != "valid")
        neden[bayrakli] = "bayrak:" + flag[bayrakli].astype(str)
        kismi = var & ~bayrakli & df["kapsama_dk"].notna() & (df["kapsama_dk"] < KISMI_SAAT_DK)
        neden[kismi] = NEDEN_KISMI
    if olaylar:
        for ts, tur in olaylar.items():
            t = pd.Timestamp(ts); t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
            if t in neden.index and neden[t] == DURUM_OLCULDU:
                neden[t] = f"olay:{tur}"
    bekleniyor = pd.Series(False, index=izgara)
    if simdi is not None:
        t = pd.Timestamp(simdi); t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
        ileride = pd.Series(izgara > t, index=izgara)
        neden[ileride & (neden != NEDEN_EKSIK)] = NEDEN_GELECEK                      # satır var, saat henüz başlamadı: ölçüm değil
        bekleniyor = (neden == NEDEN_EKSIK) & ~tamamlanan_saatler(izgara, t)          # satır yok, saat henüz bitmedi: eksik değil
        neden[bekleniyor] = NEDEN_BEKLENIYOR
    df["neden"] = neden
    df["durum"] = (neden == DURUM_OLCULDU).map({True: DURUM_OLCULDU, False: DURUM_DISLANDI})
    df.loc[bekleniyor, "durum"] = DURUM_BEKLENIYOR
    df.loc[df["durum"] != DURUM_OLCULDU, "kwh"] = df.loc[df["durum"] != DURUM_OLCULDU, "kwh"].where(~df.loc[df["durum"] != DURUM_OLCULDU, "neden"].isin([NEDEN_EKSIK, NEDEN_BEKLENIYOR, NEDEN_GELECEK]))
    return df.reset_index()[["ts_utc", "kwh", "durum", "neden", "kirpma", "kapsama_dk"]]


def dokum(df: pd.DataFrame, kaynak: str = "scada", veri_kaynagi_: str | None = None) -> dict:
    """Dışlama dökümü: beklenen saat, ölçülen saat, kapsama %, neden → saat sayısı, kırpma saati, ölçüm sınırı.
    G1: `veri_kaynagi_` (scada | sayac | epias) verilirse sınır etiketi ondan; yoksa seçilen kaynaktan."""
    donem_saat = int(len(df)); olc = int((df["durum"] == DURUM_OLCULDU).sum()) if donem_saat else 0
    dis = df.loc[df["durum"] == DURUM_DISLANDI, "neden"].value_counts().to_dict() if donem_saat else {}
    # Paket 6 (F-12): beklenen = dönemin TAMAMLANMIŞ saatleri. Henüz tamamlanmamış ölçümsüz saat ve ileri tarihli satırın saati beklenmez;
    # kapsama bunlara bölünmez (gelecek eksik sayılmaz). Kapalı dönemde ikisi de 0'dır: beklenen = dönem saati (eski değer).
    ileri = int(dis.get(NEDEN_GELECEK, 0))
    bekleniyor = (int((df["durum"] == DURUM_BEKLENIYOR).sum()) if donem_saat else 0) + ileri
    n = donem_saat - bekleniyor
    sinir_kod, sinir_etiket = SINIR.get(veri_kaynagi_ or kaynak, SINIR["scada"])
    return {"beklenen_saat": n, "olculdu_saat": olc, "kapsama_pct": (round(olc / n * 100, 1) if n else None),
            "donem_saat": donem_saat, "bekleniyor_saat": bekleniyor, "ileri_tarihli_saat": ileri,
            "dislanan": {str(k): int(v) for k, v in sorted(dis.items(), key=lambda kv: (-kv[1], kv[0]))},
            "kirpma_saat": int(df["kirpma"].fillna(False).astype(bool).sum()) if donem_saat else 0,
            "kapsama_bilinmeyen_saat": int((df["kapsama_dk"].isna() & (df["durum"] == DURUM_OLCULDU)).sum()) if donem_saat else 0,
            "kaynak": kaynak, "veri_kaynagi": (veri_kaynagi_ or kaynak), "sinir": sinir_kod, "sinir_etiketi": sinir_etiket, "surum": SURUM}


def saat_durumlari(tenant_id, plant: dict, bas: datetime, bit: datetime, kaynak: str = "scada", simdi: datetime | None = None,
                   ayir: bool = True) -> tuple[pd.DataFrame, dict]:
    """DB: [bas, bit) için saat tablosu ve döküm. Yalnız okur. Paket 6 (F-12): süren dönemde henüz tamamlanmamış saatler şimdiki ana göre ayrılır
    (`simdi` verilmezse şu an). `ayir=False` → ayrım yapılmaz (çağıran sabit bir «bugün» ile geçmiş tarihli hesap yapıyorsa)."""
    from sqlalchemy import text
    from pvquant.db import tenant_baglami
    from pvquant.services import olay_service
    izgara = saat_izgarasi(bas, bit)
    a, b = izgara[0].to_pydatetime() if len(izgara) else bas, (izgara[-1] + pd.Timedelta(hours=1)).to_pydatetime() if len(izgara) else bit
    if kaynak == "sayac":
        from pvquant.services import sayac_service
        olcum = sayac_service.sayac_oku(tenant_id, plant["id"], a, b)
    else:
        from pvquant.services import istek_onbellegi as _io
        sql = ("SELECT ts_utc, power_kw, energy_kwh, flag, kirpma, kapsama_dk, kaynak FROM scada_hourly "
               "WHERE plant_id = CAST(:p AS uuid) AND ts_utc >= :a AND ts_utc < :b ORDER BY ts_utc")
        prm = {"p": plant["id"], "a": a, "b": b}
        olcum = _io.toplu_cerceve("saat_durumlari.olcum", tenant_id, plant["id"], sql, prm, parse_dates=["ts_utc"], index_col="ts_utc")   # F2_01: portföy isteğinde tek ifade
        if olcum is None:
            with tenant_baglami(tenant_id) as s:
                olcum = pd.read_sql(text(sql), s.connection(), params=prm, parse_dates=["ts_utc"], index_col="ts_utc")
    olaylar = olay_service.aralik(tenant_id, plant["id"], a, b, olay_turleri())
    df = siniflandir(izgara, olcum, olay_saatleri(olaylar, a, b), kaynak, simdi=((simdi or datetime.now(timezone.utc)) if ayir else None))
    return df, dokum(df, kaynak, veri_kaynagi(olcum, kaynak))   # G1: sınır etiketi satırların gerçek kaynağından (epias ≠ SCADA)
