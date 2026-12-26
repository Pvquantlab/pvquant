"""v2.281 — Tablo 3.5 satır 4: şablon raporlar — kapasite testi, tahmini fatura ve dengesizlik özeti (simülasyon; EPİAŞ uzlaştırması değildir), kullanılabilirlik (HTML).

pvquant.ext.platform.rapor_sablon üzerinden; 16 sayfalık ana rapora ek, kısa ve tek amaçlı belgeler. Kapasite testi
ölçülen düzlem ışınımı (POA) ister — yoksa dürüstçe 409 (uydurma ışınımla test yapılmaz). Fatura: aylık SCADA üretimi ×
tarife (params_json.tarife; PTF tipi için EPİAŞ/senaryo fiyatı) − uzlaştırma kalemleri (simülatör, yürürlükteki kural); mutabakat DEĞİLDİR. Künye satırı kaynak_service'ten.
"""
from __future__ import annotations

from pvquant.zaman import PIYASA_TZ

from datetime import date

import numpy as np
import pandas as pd

from pvquant.ext.platform import rapor_sablon as rs
from pvquant.services import kalite_sozlugu as _ks   # v2.598 (F4-C): flag süzgeci tek sözlükten

SABLONLAR = ("kapasite-testi", "fatura", "kullanilabilirlik", "beklenen-gerceklesen", "bagimsiz-dogrulama", "finansal-etki")   # v2.576 (Faz 1 F1-E); v2.585 (Faz 2 F2-G)


def _kunye() -> str:
    try:
        from pvquant.services.kaynak_service import rapor_kunye_satiri
        return rapor_kunye_satiri()
    except Exception:   # noqa: BLE001
        return "Veriler PVQuant tarafından işlenmiştir."


def kapasite_testi(tenant_id, plant: dict, gun: int = 30) -> rs.Rapor:
    from sqlalchemy import text
    from pvquant.db import tenant_baglami
    from pvquant.services.calib_service import _plant_spec
    with tenant_baglami(tenant_id) as s:
        df = pd.read_sql(text(
            f"SELECT ts_utc, power_kw, poa_wm2, t_air, wind_ms FROM scada_hourly WHERE plant_id=:p AND {_ks.sql_kosulu('rapor')} "
            f"AND ts_utc >= (SELECT max(ts_utc) FROM scada_hourly WHERE plant_id=:p AND {_ks.sql_kosulu('rapor')}) - (:g * INTERVAL '1 day') ORDER BY ts_utc"),
            s.connection(), params={"p": plant["id"], "g": gun}, parse_dates=["ts_utc"], index_col="ts_utc")
    if df.empty or df["poa_wm2"].notna().sum() < 50:
        raise ValueError("kapasite testi için ölçülen düzlem ışınımı (POA) gerekir — bu santralda yok/yetersiz")
    if df["t_air"].isna().all() or df["wind_ms"].isna().all():
        raise ValueError("kapasite testi için sıcaklık ve rüzgar ölçümü gerekir")
    spec = _plant_spec(plant)
    kap = float(plant.get("ac_limit_kw") or plant["capacity_kwp"])
    def beklenen(rc):
        # aynı raporlama koşulunda beklenen güç: kalibre sistem katsayısı ve sıcaklık katsayısıyla (anma gücü değil)
        eta = float(getattr(spec, "eta_bos", 0.9) or 0.9); gamma = float(getattr(spec, "effective_gamma", None) or -0.0035)
        tc = rc["T"] + rc["E"] / (25.0 + 6.84 * rc["v"])
        return min(kap, float(plant["capacity_kwp"]) * rc["E"] / 1000.0 * eta * (1 + gamma * (tc - 25.0)))
    rapor, _ = rs.kapasite_testi(df["power_kw"], df["poa_wm2"], df["t_air"].ffill().bfill(), df["wind_ms"].ffill().bfill(),
                                 santral=plant["name"], donem=f"son {gun} gün", beklenen_fn=beklenen)
    rapor.kunye = _kunye()
    return rapor


def fatura(tenant_id, plant: dict, ay: str | None = None) -> rs.Rapor:
    """ay: 'YYYY-MM' (İstanbul); verilmezse son tam ay."""
    from sqlalchemy import text
    from pvquant.db import tenant_baglami
    from pvquant.services import tarife_service, piyasa_service, dengesizlik_service
    tz = plant.get("tz") or PIYASA_TZ
    if ay is None:
        bugun = pd.Timestamp.now(tz=tz); ilk = (bugun.replace(day=1) - pd.Timedelta(days=1)).replace(day=1); ay = ilk.strftime("%Y-%m")
    a0 = pd.Timestamp(ay + "-01", tz=tz); a1 = a0 + pd.offsets.MonthBegin(1)
    with tenant_baglami(tenant_id) as s:
        df = pd.read_sql(text(f"SELECT ts_utc, power_kw FROM scada_hourly WHERE plant_id=:p AND {_ks.sql_kosulu('rapor')} AND ts_utc >= :a AND ts_utc < :b ORDER BY ts_utc"),
                         s.connection(), params={"p": plant["id"], "a": a0, "b": a1}, parse_dates=["ts_utc"], index_col="ts_utc")
    if df.empty:
        raise ValueError(f"{ay} için ölçüm yok")
    t = tarife_service.tarife_getir(plant)
    if not t:
        raise ValueError("tarife tanımlı değil — Santralim › künye › Tarife")
    idx = pd.DatetimeIndex(df.index); idx = idx.tz_localize("UTC") if idx.tz is None else idx
    ptf = piyasa_service.fiyatlar(idx)["ptf"] if t["tip"] == "ptf" else None
    g = tarife_service.gelir_df(pd.Series(df["power_kw"].values, index=idx), t, ptf=ptf, plant=plant)   # v2.520: YEKDEM gün bazlı fiyat
    deng = None
    try:
        sim = dengesizlik_service.simulasyon(tenant_id, plant, gun=45)
        satir = next((x for x in sim.get("aylar", []) if x["ay"] == ay), None)
        on_hesap_ay = bool(satir and satir.get("on_hesap"))   # K-1 (M4b): teyitsiz 2027 dengesizlik tutarı FATURAYA katılmaz
        if satir and not on_hesap_ay:
            deng = pd.Series([float(satir["pvquant_tl"])])
    except Exception:   # noqa: BLE001
        deng = None; on_hesap_ay = False; satir = None
    rapor, _ = rs.fatura(g["uretim_mwh"], g["gelir_tl"].fillna(0.0), deng, santral=plant["name"], donem=ay,
                         ek_kalemler=None)
    if on_hesap_ay:
        from pvquant.ext.turkiye import on_hesap as _oh
        # Bağımsız denetim (23.12.2026): tutar boş olabilir (yön ya da fiyat eksik ay → None / NaN) — rapor yine üretilir; tutar uydurulmaz, 0 yazılmaz
        _tutar = pd.to_numeric(satir.get("pvquant_tl"), errors="coerce")
        _tutar_metni = _tl(float(_tutar)) if pd.notna(_tutar) else "tutar hesaplanamadı"
        rapor.bolumler.append((_oh.ETIKET, f"Bu ayın dengesizlik kalemi ({_tutar_metni}) "
                               f"<b>{_oh.ETIKET}</b> niteliğindedir; yukarıdaki kalemlere, ara toplama, KDV'ye ve genel toplama KATILMADI. {_oh.NOT_KULLANIM}"))
    rapor.bolumler.append(("Tarife", f"{t['tip']} · ortalama {g['fiyat_tl_mwh'].mean():,.0f} TL/MWh" + (" (PTF: senaryo/EPİAŞ karışık olabilir)" if t["tip"] == "ptf" else "")))
    rapor.kunye = _kunye()
    return rapor


def kullanilabilirlik(tenant_id, plant: dict, gun: int = 30) -> rs.Rapor:
    from pvquant.services import kullanilabilirlik_service
    k = kullanilabilirlik_service.hesapla(tenant_id, plant, gun)
    if k.get("durum") != "ok":
        raise ValueError(f"kullanılabilirlik hesaplanamadı: {k.get('durum')}")
    zaman = {"A_t": k["A_t"], "saat_ariza": k["ariza_saat"], "saat_haric": k["haric_saat"]}
    enerji = {"A_e": k["A_e"], "E_kayip_ariza_kwh": k["kayip_kwh"]}
    rapor = rs.kullanilabilirlik_raporu(zaman, enerji, None, None, santral=plant["name"], donem=f"son {gun} gün")
    rapor.bolumler.append(("Not", k["not"] + f"; veri erişilebilirliği %{k['veri_orani']*100:.0f}"))
    rapor.kunye = _kunye()
    return rapor


def beklenen_gerceklesen(tenant_id, plant: dict, gun: int = 180, bugun: date | None = None) -> rs.Rapor:
    """v2.288 — aylık beklenen (gün başında verilmiş koşuların günlük P50 arşivi) vs gerçekleşen (SCADA).
    v2.571 (Faz 0 VZ-06): gün = santral yerel günü (`plants.tz`); eskiden sabit İstanbul'du ve yabancı santralde beklenen (yerel gün) ile gerçekleşen (İstanbul günü) ayrı gün tanımındaydı.
    T4.5-D (D08-02): iki taraf TEK yerel tarih aralığını kullanır — santralın yerel gününe göre tamamlanmış son `gun` gün, [bugün − gun, bugün).
    Eskiden beklenen `current_date − gun` (veritabanı günü, bugün dâhil), gerçekleşen `now() − gun gün` (kayan an) ile süzülüyordu: ilk gün ve
    içinde bulunulan gün bir tarafta tam, öbür tarafta kısmi kalıyor, fark yapay olarak büyüyordu. Bugün (henüz bitmemiş gün) karşılaştırmaya girmez.
    `bugun`: santral yerel günü (sınama ve geçmiş tarihli üretim için); verilmezse şimdiki an santral saat dilimine çevrilir."""
    from datetime import datetime, time, timedelta
    from zoneinfo import ZoneInfo

    from sqlalchemy import text

    from pvquant.db import tenant_baglami
    tz = plant.get("tz") or PIYASA_TZ
    dilim = ZoneInfo(tz)
    bit = bugun or datetime.now(dilim).date(); bas = bit - timedelta(days=int(gun))          # [bas, bit): tamamlanmış yerel günler
    a_utc = datetime.combine(bas, time.min, tzinfo=dilim); b_utc = datetime.combine(bit, time.min, tzinfo=dilim)   # aynı aralığın UTC anları (yaz saati dâhil)
    with tenant_baglami(tenant_id) as s:
        b = pd.read_sql(text("SELECT gun, p50_kwh FROM forecast_daily WHERE plant_id=:p AND gun >= :bas AND gun < :bit ORDER BY gun"),
                        s.connection(), params={"p": plant["id"], "bas": bas, "bit": bit}, parse_dates=["gun"])
        # T4.5-Ek (21.12.2026): enerji kaynağı dönem raporuyla AYNI — energy_kwh varsa o, yoksa power_kw (×1 sa); eskiden yalnız power_kw
        # toplanıyordu ve enerji kolonu güçten farklı santralde iki rapor farklı toplam veriyordu.
        g = pd.read_sql(text(
            "SELECT date_trunc('day', ts_utc AT TIME ZONE :tz) AS gun, sum(COALESCE(energy_kwh, power_kw)) AS kwh FROM scada_hourly "
            f"WHERE plant_id=:p AND {_ks.sql_kosulu('rapor')} AND ts_utc >= :a AND ts_utc < :b GROUP BY 1 ORDER BY 1"),
            s.connection(), params={"p": plant["id"], "a": a_utc, "b": b_utc, "tz": tz}, parse_dates=["gun"])
        ts_rows = s.execute(text(f"SELECT ts_utc FROM scada_hourly WHERE plant_id=:p AND {_ks.sql_kosulu('rapor')} AND ts_utc >= :a AND ts_utc < :b"),
                            {"p": plant["id"], "a": a_utc, "b": b_utc}).scalars().all()
    if b.empty or g.empty:
        raise ValueError("beklenen–gerçekleşen için günlük beklenti arşivi ve ölçüm gerekir (her gece birikir)")
    bek = pd.Series(b["p50_kwh"].values, index=pd.DatetimeIndex(b["gun"]).tz_localize(tz))
    ger = pd.Series(g["kwh"].values, index=pd.DatetimeIndex(g["gun"]).tz_localize(tz))
    # T4.5-Ek: kısmi gün (gündüz ölçümü eksik) tam gün gibi değerlendirilmez — karşılaştırma dışı bırakılır ve sayılır (aylik_rapor_service.gun_kapsami)
    from pvquant.services.aylik_rapor_service import gun_kapsami
    kapsam = gun_kapsami(ts_rows, bas, bit, tz, plant.get("lat", plant.get("latitude")), plant.get("lon", plant.get("longitude")))
    kismi_gunler = {pd.Timestamp(r["gun"]) for _, r in kapsam.iterrows() if r["saat"] > 0 and not r["tam"]}
    ger_tam = ger[[pd.Timestamp(t.date()) not in kismi_gunler for t in ger.index]]
    son = bit - timedelta(days=1)
    rapor, _ = rs.beklenen_gerceklesen(bek, ger_tam, santral=plant["name"], donem=f"son {gun} gün ({bas:%d.%m.%Y} – {son:%d.%m.%Y}, santral yerel günü)", tz=tz,
                                       kismi_gun=len(kismi_gunler))
    rapor.bolumler.append(("Not", "Beklenen = gün başlamadan verilmiş koşunun günlük P50 toplamı (arşiv; geriye dönük değişmez). "
                                  "Gerçekleşen = geçerli ölçümlerin enerjisi (enerji kaydı yoksa güç × 1 saat; dönem raporuyla aynı kaynak). "
                                  "İçinde bulunulan gün tamamlanmadığı için karşılaştırmaya girmez; gündüz ölçümü eksik günler kısmi sayılır ve karşılaştırılmaz."))
    rapor.kunye = _kunye()
    return rapor


# ---------------------------------------------------------------- v2.576 (Faz 1 F1-E, Stage 8): bağımsız doğrulama raporu
NEDEN_AD = {"eksik": "ölçüm yok", "kismi_saat": "kısmi saat (45 dakikadan az ölçüm)", "tahmin_yok": "o saat için tahmin yok"}
BAYRAK_AD = {"negative_power": "negatif güç", "night_production": "gece üretimi", "over_capacity": "kurulu güç üstü", "frozen_value": "donmuş değer",
             "duplicate_time": "yinelenen zaman", "dst_ambiguous": "yaz saati belirsizliği", "unparseable": "okunamayan değer", "gunluk_ozet": "günlük özet satırı",
             "partial_hour": "kısmi saat", "kisinti": "kısıntı", "anomali": "aykırı değer"}
OLAY_AD = {"ariza": "arıza", "planli_bakim": "planlı bakım", "talimat_yat": "yük atma talimatı", "talimat_yal": "yük alma talimatı", "acil_kesme": "acil durum kesmesi",
           "sebeke_kesintisi": "şebeke kesintisi", "hasar": "hasar"}
# K3 (18.12.2026, §70 F3b/F3c): anahtarlar bagimsiz_dogrulama_service.referanslar() ile birebir; web lib/referansKiyas.ts ile aynı adlar.
REF_AD = {"fizik": "Fiziksel model (öğrenilmiş düzeltme olmadan)", "ham_fizik": "Kalibrasyonsuz fiziksel model (Mod A eşdeğeri)",
          "persistans": "Son ölçümlere göre tahmin (gök açıklığıyla ölçekli)", "cliper": "Sektör referansı (iklim ortalaması ve son ölçümler)"}


def referans_adi(anahtar: str) -> str:
    """Bilinmeyen anahtar yanıltıcı bir ada düşmez; teknik anahtar izlenebilirlik için parantezde kalır."""
    return REF_AD.get(anahtar) or f"Tanımsız referans ({anahtar})"


def referans_kiyasi(ref_wmape, model_wmape, goreli_api=None) -> dict:
    """SAF. İki ayrı ölçü: yüzde puanı farkı = ref − model; göreli oran (%) = 100·(ref − model)/ref (API beceri_pct varsa o).
    Eski metin göreli oranı «puan» diye yazıyordu. Yuvarlama yalnız gösterimde; NaN/sonsuz/eksik → hesaplanamadı; ref 0 → göreli yok."""
    def _f(v):
        try:
            x = float(v)
        except (TypeError, ValueError):
            return None
        return None if (x != x or x in (float("inf"), float("-inf"))) else x
    r, m = _f(ref_wmape), _f(model_wmape)
    yok = {"hukum": "hesaplanamadi", "puan": None, "goreli_pct": None, "puan_metin": "—", "goreli_metin": "hesaplanamadı", "hukum_metin": "hesaplanamadı"}
    if r is None or m is None or r < 0 or m < 0:
        return yok
    puan = r - m
    g = _f(goreli_api) if goreli_api is not None else None
    goreli = (g if g is not None else puan / r * 100.0) if r > 0 else None
    if abs(puan) < 0.05:
        return {"hukum": "degisim_yok", "puan": puan, "goreli_pct": 0.0 if goreli is not None else None, "puan_metin": "0,0 yüzde puanı", "goreli_metin": "değişim yok", "hukum_metin": "değişim yok"}
    iyi = puan > 0
    goreli_metin = "göreli oran hesaplanamadı (referans hatası sıfır)" if goreli is None else f"göreli {'iyileşme' if iyi else 'kötüleşme'} %{_y(abs(goreli))}"
    return {"hukum": "goreli_iyilesme" if iyi else "goreli_kotulesme", "puan": puan, "goreli_pct": goreli,
            "puan_metin": f"{'+' if iyi else '−'}{_y(abs(puan))} yüzde puanı", "goreli_metin": goreli_metin, "hukum_metin": "PVQuant daha iyi" if iyi else "referans daha iyi"}
KURAL_AD = {"program": "bir gün önce 15:30 kesimi öncesi son tahmin", "gun_oncesi": "gün başlamadan önceki son tahmin", "gun_ici": "gün içi son güncelleme", "ufuk": "ufuk kovaları (0–24 saat)"}
MOD_AD = {"A": "fiziksel model", "B": "kalibre fiziksel model", "C": "fiziksel model ve öğrenilmiş düzeltme"}


def _neden_yaz(k: str) -> str:
    if k.startswith("bayrak:"):
        return "yükleme kontrolü: " + BAYRAK_AD.get(k[7:], k[7:])
    if k.startswith("olay:"):
        return "olay kaydı: " + " ve ".join(OLAY_AD.get(t, t) for t in k[5:].split("+"))
    if k.startswith("sayac:"):
        return "sayaç verisi " + {"tahmini": "tahmini", "doldurulmus": "doldurulmuş", "elle": "elle girilmiş"}.get(k[6:], k[6:])
    return NEDEN_AD.get(k, k)


def _y(v, hane=1, birim="") -> str:
    if v is None:
        return "—"
    s = f"{float(v):,.{hane}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return s + birim


def dogrulama_durumu(sonuc: dict, simulasyon: bool = False) -> tuple[str, str]:
    """(etiket, açıklama). «Doğrulanmış ölçüm»: uygun ölçümle, en az 14 gün ve %70 kapsama; «Eksik değerlendirme»: altı; «Geriye dönük simülasyon»: tahmin yayımlandığı anda saklanmamış."""
    m = sonuc.get("metrik") or {}; b = (sonuc.get("butunluk") or {}); kap = (b.get("olcum") or {}).get("kapsama_pct")
    simulasyon = bool(simulasyon or (sonuc.get("meta") or {}).get("simulasyon"))
    if simulasyon:
        return "GERİYE DÖNÜK SİMÜLASYON", "Tahminler yayımlandığı anda saklanmış değildir; sonradan elde olan hava verisiyle üretilmiştir. Tarihsel tahmin başarısı olarak OKUNMAZ."
    if m.get("wmape") is None or (m.get("n_gun") or 0) < 14 or kap is None or kap < 70:
        return "EKSİK DEĞERLENDİRME", f"Değerlendirilen gün {m.get('n_gun') or 0}, ölçüm kapsaması {_y(kap, 0, ' %') if kap is not None else '—'}; en az 14 gün ve %70 kapsama gerekir. Sayılar dönemi temsil etmez."
    return "DOĞRULANMIŞ ÖLÇÜM", f"Yayımlandığı anda saklanmış tahmin, uygun ölçümle saat saat karşılaştırıldı ({(b.get('olcum') or {}).get('sinir_etiketi', '')})."


def guclu_zayif(sonuc: dict) -> tuple[list[str], list[str]]:
    """Sayıdan türetilmiş, sıfatsız cümleler; eşikler açık."""
    m = sonuc.get("metrik") or {}; r = sonuc.get("referans") or {}; b = sonuc.get("butunluk") or {}
    g, z = [], []
    w = m.get("wmape")
    if w is not None:
        (g if w <= 10 else z).append(f"Saatlik hata oranı (WMAPE) %{_y(w)} ({'%10 ve altı' if w <= 10 else '%10 üstü'}).")
    nm = m.get("nmbe")
    if nm is not None:
        if abs(nm) <= 2:
            g.append(f"Sistematik sapma düşük: nMBE %{_y(nm)} (±2 puan içinde).")
        else:
            z.append(f"Sistematik {'fazla' if nm > 0 else 'eksik'} tahmin: nMBE %{_y(nm)} (±2 puanın dışında).")
    p = m.get("picp80")
    if p is not None:
        if abs(p - 80) <= 5:
            g.append(f"Aralık içinde kalan saatler %{_y(p, 0)} (hedef %80, ±5 içinde).")
        else:
            z.append(f"Aralık içinde kalan saatler %{_y(p, 0)}: aralık {'dar (fazla iddialı)' if p < 80 else 'geniş (fazla temkinli)'}; hedef %80.")
    for k, v in r.items():   # K3: REF_AD'de olmayan anahtar (ör. ham_fizik eskiden) atlanmaz; iki ölçü ayrı yazılır
        kk = referans_kiyasi(v.get("wmape"), v.get("model_wmape_ayni_saatler"), v.get("beceri_pct"))
        if kk["hukum"] == "hesaplanamadi":
            continue
        hedef = g if kk["hukum"] == "goreli_iyilesme" else z
        hedef.append(f"{referans_adi(k)}: {kk['puan_metin']} ({kk['goreli_metin']}; {kk['hukum_metin']}; referans %{_y(v.get('wmape'))}, PVQuant %{_y(v.get('model_wmape_ayni_saatler'))}).")
    kap = (b.get("olcum") or {}).get("kapsama_pct")
    if kap is not None and kap < 90:
        z.append(f"Ölçüm kapsaması %{_y(kap, 0)}: dönemin bir bölümü ölçülmemiş ya da değerlendirmeden dışlanmış.")
    for gun in (sonuc.get("kesit") or {}).get("en_zayif_gunler", [])[:3]:
        if gun.get("wmape") is not None:
            z.append(f"{gun['kesit']}: hata oranı %{_y(gun['wmape'])} ({gun.get('n_saat')} saat, enerji sapması {_y(gun.get('enerji_sapma_kwh_gun'), 0, ' kWh')}).")
    return g, z


def bagimsiz_dogrulama(tenant_id, plant: dict, gun: int = 30, kural: str = "program", bugun=None, sonuc: dict | None = None, simulasyon: bool = False) -> rs.Rapor:
    """v2.576 (Faz 1 F1-E, Stage 8) — Bağımsız tahmin doğrulama raporu: bagimsiz_dogrulama_service sonucundan (gece kaydı varsa o, yoksa anında hesap).
    Aynı girdi, aynı sözlük sürümü ve aynı tahmin/saat kümesiyle yeniden üretilir; kimlik satırı bunu taşır."""
    from pvquant.services import bagimsiz_dogrulama_service as bd
    if sonuc is None:
        sonuc = (bd.son(tenant_id, plant["id"], kural, gun) if bugun is None else None) or bd.hesapla(tenant_id, plant, gun=gun, kural=kural, bugun=bugun)
    m = sonuc["metrik"]; b = sonuc["butunluk"]; r = sonuc.get("referans") or {}; k = sonuc.get("kesit") or {}; meta = sonuc["meta"]
    simulasyon = bool(simulasyon or (sonuc.get("meta") or {}).get("simulasyon"))
    durum, aciklama = dogrulama_durumu(sonuc, simulasyon)
    bol: list = []
    bol.append(("Durum", f"<b>{durum}</b>. {aciklama}"))
    kimlik = pd.DataFrame([{"Santral": plant.get("name"), "Kurulu güç (kWp)": meta.get("kapasite_kwp"), "Dönem": f"{meta['donem']['bas']} – {meta['donem']['bit']} ({meta['donem'].get('tz')})",
                            "Doğrulanan tahmin": KURAL_AD.get(meta.get("kural"), meta.get("kural")), "Ölçüm kaynağı": b["olcum"].get("sinir_etiketi"), "Hesap sözlüğü": meta.get("sozluk_surumu"),
                            "Hesap zamanı": sonuc.get("hesap_zamani") or meta.get("hesap_zamani")}]).T.rename(columns={0: "Değer"})
    bol.append(("Kimlik ve dönem", kimlik))
    o = b["olcum"]
    olcum = pd.DataFrame([{"Beklenen saat": o["beklenen_saat"], "Ölçülen saat": o["olculdu_saat"], "Ölçüm kapsaması (%)": o.get("kapsama_pct"), "Kırpma saati": o.get("kirpma_saat"),
                           "Saat içi kapsaması bilinmeyen saat": o.get("kapsama_bilinmeyen_saat"), "Gündüz saati": b["gunduz_saat"], "Değerlendirilen gündüz saati": b["degerlendirilen_saat"],
                           "Değerlendirilen (%)": b.get("degerlendirilen_pct")}]).T.rename(columns={0: "Değer"})
    bol.append(("Ölçüm kaynağı ve kalitesi", olcum))
    kk = meta.get("kosu_kunyesi") or {}
    tahmin = pd.DataFrame([{"Tahmin sayısı": meta.get("kosu_sayisi"), "Model": ", ".join(MOD_AD.get(x, x) for x in kk.get("mode", [])) or "—",
                            "Kalibrasyon kimliği": ", ".join(kk.get("kalibrasyon_id", [])) or "—", "Hava verisi kaynağı": ", ".join(kk.get("meteo_source", [])) or "—",
                            "Hava tahmini yaşı (saat, ort.)": kk.get("nwp_yasi_saat_ort"), "Yazılım sürümü": ", ".join(kk.get("yazilim_surumu", [])) or (meta.get("yazilim_surumu") or "—"),
                            "İlk tahmin zamanı": kk.get("ilk_run_at"), "Son tahmin zamanı": kk.get("son_run_at")}]).T.rename(columns={0: "Değer"})
    bol.append(("Tahmin bilgileri (yayımlandığı andaki kayıt)", tahmin))
    olcut = pd.DataFrame([
        {"Ölçüt": "Hata oranı (WMAPE), saatlik toplam", "Değer": m.get("wmape"), "Birim": "%", "Tanım": "Σ|tahmin − gerçek| / Σ gerçek, gündüz saatleri"},
        {"Ölçüt": "Hata oranı (WMAPE), günlük ortalama", "Değer": m.get("wmape_gunluk_ort"), "Birim": "%", "Tanım": "günlük WMAPE'lerin ortalaması"},
        {"Ölçüt": "Ortalama mutlak hata (MAE)", "Değer": m.get("mae_kw"), "Birim": "kW", "Tanım": "saatlik ortalama güç hatası"},
        {"Ölçüt": "Karesel ortalama hata (RMSE)", "Değer": m.get("rmse_kw"), "Birim": "kW", "Tanım": "büyük hataları daha ağır sayar"},
        {"Ölçüt": "nMAE", "Değer": m.get("nmae"), "Birim": "% kurulu güç", "Tanım": "MAE / kurulu güç"},
        {"Ölçüt": "nRMSE", "Değer": m.get("nrmse"), "Birim": "% kurulu güç", "Tanım": "RMSE / kurulu güç"},
        {"Ölçüt": "Sistematik sapma (MBE)", "Değer": m.get("mbe_kw"), "Birim": "kW", "Tanım": "tahmin − gerçek; pozitif = fazla tahmin"},
        {"Ölçüt": "nMBE", "Değer": m.get("nmbe"), "Birim": "% kurulu güç", "Tanım": "MBE / kurulu güç"},
        {"Ölçüt": "Günlük enerji sapması", "Değer": m.get("enerji_sapma_kwh_gun"), "Birim": "kWh/gün", "Tanım": "Σ(tahmin − gerçek) günlük ortalaması"},
        {"Ölçüt": "Değerlendirilen saat", "Değer": m.get("n_saat"), "Birim": "saat", "Tanım": "gündüz, ölçüm uygun, tahmin var"},
        {"Ölçüt": "Değerlendirilen gün", "Değer": m.get("n_gun"), "Birim": "gün", "Tanım": ""},
    ])
    bol.append(("Doğruluk ölçütleri", olcut))
    saat = pd.DataFrame(k.get("saat") or [])
    if not saat.empty:
        saat = saat.rename(columns={"kesit": "Yerel saat", "n_saat": "Saat", "wmape": "WMAPE (%)", "mae_kw": "MAE (kW)", "nmbe": "nMBE (%)", "enerji_sapma_kwh_gun": "Enerji sapması (kWh/gün)"}).drop(columns=["picp80"], errors="ignore")
        bol.append(("Hata dağılımı ve sistematik sapma (saate göre)", saat))
    aralik = pd.DataFrame([{"Aralık içinde kalan saatler (PICP, %)": m.get("picp80"), "P10 altında kalan (%)": m.get("p10_alti"), "P90 üstünde kalan (%)": m.get("p90_ustu"),
                            "Ortalama aralık genişliği (% kurulu güç)": m.get("bant_genisligi_oran"), "Winkler skoru (kW, küçük iyi)": m.get("winkler_kw"), "Aralıklı saat": m.get("bant_n")}]).T.rename(columns={0: "Değer"})
    bol.append(("Tahmin aralığı (P10–P90) kapsaması", aralik))
    if r:
        satirlar = []   # K3: eski «Fark (puan)» sütunu göreli orandı → iki ayrı sütun (yüzde puanı, göreli); ad sözlük dışıysa «Tanımsız referans (anahtar)»
        for ad, v in r.items():
            kk = referans_kiyasi(v.get("wmape"), v.get("model_wmape_ayni_saatler"), v.get("beceri_pct"))
            satirlar.append({"Referans": referans_adi(ad), "Saat": v.get("n_saat"), "Referans WMAPE (%)": v.get("wmape"), "PVQuant WMAPE aynı saatlerde (%)": v.get("model_wmape_ayni_saatler"),
                             "Fark (yüzde puanı)": None if kk["puan"] is None else round(kk["puan"], 1), "Göreli oran (%)": v.get("beceri_pct"), "Sonuç": kk["hukum_metin"],
                             "Not": (v.get("tanim") or "")})
        ref = pd.DataFrame(satirlar)
        bol.append(("Referans modellerle karşılaştırma (aynı saatler, aynı ölçüm)", ref))
    dis = pd.DataFrame([{"Neden": _neden_yaz(kk2), "Saat": n} for kk2, n in sorted(b.get("gunduz_dislanan", {}).items(), key=lambda kv: -kv[1])])
    bol.append(("Eksik ve dışlanan gündüz saatleri", dis if not dis.empty else "Dışlanan gündüz saati yok."))
    bol.append(("Gece davranışı", f"Gece saatleri {b['gece']['n_saat']}; tahmini sıfırdan büyük saat {b['gece']['tahmin_pozitif_saat']} (toplam {_y(b['gece'].get('tahmin_kwh'), 1, ' kWh')}); gerçek üretimi sıfırdan büyük saat {b['gece']['gercek_pozitif_saat']}. Gece hata ölçütlerine girmez."))
    enz = pd.DataFrame(k.get("en_zayif_gunler") or [])
    if not enz.empty:
        enz = enz.rename(columns={"kesit": "Gün", "n_saat": "Saat", "wmape": "WMAPE (%)", "mae_kw": "MAE (kW)", "nmbe": "nMBE (%)", "enerji_sapma_kwh_gun": "Enerji sapması (kWh/gün)"}).drop(columns=["picp80"], errors="ignore")
        bol.append(("En zayıf günler", enz))
    for ad, alan in (("Ufka göre", "ufuk"), ("Mevsime göre", "mevsim"), ("Üretim düzeyine göre (dönem içi üçte birlikler)", "uretim_sinifi")):
        t = pd.DataFrame(k.get(alan) or [])
        if not t.empty:
            bol.append((ad, t.rename(columns={"kesit": "Kesit", "n_saat": "Saat", "wmape": "WMAPE (%)", "mae_kw": "MAE (kW)", "nmbe": "nMBE (%)", "enerji_sapma_kwh_gun": "Enerji sapması (kWh/gün)", "picp80": "PICP (%)"})))
    g, z = guclu_zayif(sonuc)
    bol.append(("Güçlü yanlar", "<br>".join(f"• {x}" for x in g) if g else "Eşiği geçen ölçüt yok."))
    bol.append(("Zayıf yanlar", "<br>".join(f"• {x}" for x in z) if z else "Eşiğin altında kalan ölçüt yok."))
    bol.append(("Yöntem ve sınırlar",
                "Her saat için tek tahmin: seçilen kurala göre o gün için elde olan son tahmin; sonradan yapılan yeniden hesaplar (geriye dönük koşular, sentetik veri) dışarıda. "
                f"Gündüz saati: gerçek üretim ya da tahmin kurulu gücün %{int(meta.get('gunduz_orani', 0.02) * 100)}'sini aşan saat. Ölçüm yoksa, yükleme kontrolünden geçmediyse, "
                "saatin 45 dakikasından azı ölçüldüyse ya da olay kaydında üretimi etkileyen olay varsa saat değerlendirmeye girmez ve nedeniyle sayılır; eksik saat sıfır sayılmaz. "
                "Referanslar aynı saat kümesinde ve aynı ölçümle; son ölçümlere göre tahmin yalnız yayın anından önce ölçülmüş değeri kullanır; sektör referansının ağırlığı dönem öncesi "
                "verilerle öğrenilir, yeterli geçmiş yoksa hesaplanmaz. Ölçüm SCADA ise tesis brüt AC çıkışıdır, sayaç ise bağlantı noktası net; ikisi birbirine çevrilmez. "
                "Sonuç EPİAŞ uzlaştırmasıyla aynı veri değildir."))
    bol.append(("Yeniden üretim kimliği", f"Hesap sözlüğü {meta.get('sozluk_surumu')}; kural {meta.get('kural')}; tahmin kümesi özeti {meta.get('kosu_kumesi_sha')}; saat kümesi özeti {meta.get('saat_kumesi_sha')}; "
                f"kapasite {_y(meta.get('kapasite_kwp'), 0, ' kWp')}; yazılım {meta.get('yazilim_surumu') or '—'}; kayıt {sonuc.get('id') or 'kaydedilmedi (anlık hesap)'}; hesap zamanı {sonuc.get('hesap_zamani') or meta.get('hesap_zamani')}. "
                "Aynı girdi, aynı sözlük ve aynı kümelerle aynı sonuç üretilir."))
    rapor = rs.Rapor(baslik=f"Bağımsız tahmin doğrulama raporu — {plant.get('name', '')}", donem=f"{meta['donem']['bas']} – {meta['donem']['bit']}", santral=plant.get("name", ""), bolumler=bol)
    rapor.kunye = _kunye()
    return rapor


# ---------------- v2.585 (Faz 2 F2-G, Stage 7): Finansal etki raporu ----------------
FINANS_NITELIK_AD = {"resmi": "resmî", "hesaplanan": "hesaplanan", "sozlesme_tahmini": "sözleşme tahmini", "senaryo": "senaryo", "eksik": "eksik"}
FINANS_DURUM_ACIKLAMA = {
    "RESMÎ KARŞILAŞTIRMALI": "EPİAŞ uzlaştırma bildirimi yüklü; dengesizlik ve KGÜP sapma tutarı için resmî değer PVQuant hesabıyla yan yana verilir. Bildirim esastır.",
    "TAHMİNİ HESAP": "Tutarlar PVQuant'ın EPİAŞ saatlik fiyatı ve santral tarifesiyle yeniden hesabıdır; resmî uzlaştırma belgesi değildir.",
    "SENARYO HESABI": "Senaryo fiyatı, varsayılan sistem yönü ya da seçilen pozisyon senaryosu kullanıldı; tutarlar varsayımsaldır, karar için tek başına okunmaz.",
    "EKSİK HESAP": "Ölçüm, program ya da fiyat verisi yetersiz; toplam verilmez. Eksik veriler bölümüne bakın.",
}


def finansal_durum(sonuc: dict) -> tuple[str, str]:
    """Rapor durum etiketi: resmî karşılaştırmalı › senaryo › tahmini hesap › eksik."""
    top = sonuc.get("toplam") or {}; meta = sonuc.get("meta") or {}; resmi = ((sonuc.get("uzlastirma") or {}).get("resmi") or {}).get("bilesenler") or []
    if top.get("tutar_tl") is None:
        d = "EKSİK HESAP"
    elif meta.get("senaryo") or top.get("nitelik") == "senaryo":
        d = "SENARYO HESABI"
    elif resmi:
        d = "RESMÎ KARŞILAŞTIRMALI"
    else:
        d = "TAHMİNİ HESAP"
    return d, FINANS_DURUM_ACIKLAMA[d]


def _tl(v, hane=0) -> str:
    return _y(v, hane, " TL")


def finansal_etki(tenant_id, plant: dict, donem: str | None = None, uretim: str | None = None, bugun=None, sonuc: dict | None = None) -> rs.Rapor:
    """v2.585 (Faz 2 F2-G, Stage 7) — Finansal etki raporu: finansal_etki_service.ozet (gece kaydı ≤36 sa varsa o) ile aynı sayılar; arayüzle aynı hesap
    sürümü ve kapsam. Bölümler: durum, kimlik, üretim ve program, bileşenler, toplam, resmî karşılaştırma, fiyat kaynakları, sözleşme varsayımları, kural
    sürümleri ve dayanak, üretim düşüklüğü, ileriye dönük maruziyet, ne yapmalı, veri kalitesi sınırları, formüller, yeniden üretim kimliği."""
    from pvquant.services import finansal_etki_service as fe
    if sonuc is None:
        d = fe.donem(plant, donem, bugun)
        sonuc = (fe.son_etiketli(tenant_id, plant["id"], d["kod"], uretim, donem_bit=d["bit"], plant=plant) if bugun is None else None) or fe.ozet(tenant_id, plant, d["kod"], uretim, bugun)   # v2.587
    dn = sonuc["donem"]; u = sonuc["uretim"]; top = sonuc["toplam"]; uz = sonuc["uzlastirma"]; ge = sonuc["gelir"]; du = sonuc.get("dusukluk") or {}; ma = sonuc.get("maruziyet") or {}
    meta = sonuc["meta"]; durum, aciklama = finansal_durum(sonuc)
    bol: list = []
    bol.append(("Durum", f"<b>{durum}</b>. {aciklama} İşaret: {meta.get('isaret')}."))
    kimlik = pd.DataFrame([{"Santral": plant.get("name"), "Kurulu güç (kWp)": plant.get("capacity_kwp"), "Dönem": f"{dn['etiket']} ({dn['bas']} – {dn['bit']}, {dn.get('tz')})",
                            "Dönem türü": dn.get("tur"), "Saat": dn.get("saat"), "Üretim girdisi": u["gerceklesen"].get("secim_etiket"), "Hesap sözlüğü": meta.get("sozluk_surumu"),
                            "Hesap durumu": ("gece kaydı" if sonuc.get("kayitli") else "senaryo (kaydedilmez)" if meta.get("senaryo") else "anlık hesap (kaydedilmedi)"),
                            "Hesap zamanı": sonuc.get("hesap_zamani") or meta.get("hesap_zamani")}]).T.rename(columns={0: "Değer"})
    bol.append(("Kimlik ve dönem", kimlik))
    sap = u["sapma"]; g = u["gerceklesen"]; pl = u["planlanan"]
    uretim = pd.DataFrame([{"Planlanan üretim (MWh)": pl.get("mwh"), "Program kaynağı": f"{pl.get('kaynak_etiket')} ({pl.get('bildirilen_saat')} saat bildirilen, {pl.get('oneri_saat')} saat öneri)",
                            "Gerçekleşen üretim (MWh)": g.get("mwh"), "Ölçülen saat": f"{g.get('saat')} / {g.get('beklenen_saat')}", "Ölçüm sınırı": g.get("sinir_etiket"),
                            "Ölçüm kapsaması (%)": (g.get("kapsama") or {}).get("kapsama_pct"), "Gün öncesi tahmin (MWh)": u["tahmin"].get("mwh"),
                            "Üretim ve program farkı (MWh)": sap.get("mwh"), "Fark (%)": sap.get("pct"), "Yön": sap.get("yon"), "Ortak saat": sap.get("ortak_saat")}]).T.rename(columns={0: "Değer"})
    bol.append(("Üretim ve program", uretim))
    bil = pd.DataFrame([{"Bileşen": b["ad"], "Net (TL)": b["tutar_tl"], "Alacak (TL)": b["alacak_tl"], "Borç (TL)": b["borc_tl"], "Nitelik": FINANS_NITELIK_AD.get(b["nitelik"], b["nitelik"]) + (", kısmi" if b.get("kismi") else ""),   # F-24
                         "Toplama girer": "evet" if b["toplanir"] else "hayır", "Kapsam (saat)": (f"{b['kapsam_saat']} / {b['beklenen_saat']}" if b.get("kapsam_saat") is not None and b.get("beklenen_saat") else "—"),
                         "Kaynak": b.get("kaynak") or "—", "Kural sürümü": b.get("kural_surumu") or "—"} for b in sonuc["bilesenler"]])
    bol.append(("Finansal sonuç bileşenleri", bil))
    bol.append(("Toplam", f"<b>{_tl(top.get('tutar_tl'))}</b> net (alacak {_tl(top.get('alacak_tl'))}, borç {_tl(top.get('borc_tl'))}); nitelik <b>{FINANS_NITELIK_AD.get(top.get('nitelik'), top.get('nitelik'))}</b>; "
                f"toplanan: {', '.join(top.get('giren') or []) or 'yok'}; eksik: {', '.join(top.get('eksik') or []) or 'yok'}"
                + (f"; kısmi: {', '.join(top.get('kismi'))} (bu kalemler ölçümü ve programı olan saatlerin yalnız bir bölümünde hesaplandı; toplam kesin değildir)" if top.get("kismi") else "")
                + f". {sonuc.get('toplam_etiket')}."))
    on = sonuc.get("on_hesap") or (meta.get("on_hesap") if isinstance(meta, dict) else None)
    if on:   # K-1 (M4b): ön hesap rapor toplamına katılmaz; tutar etiketiyle AYRI bölümde, formül dayanağı ve dönemle
        bol.append((on["etiket"], f"<b>{_tl(on.get('tutar_tl'))}</b> — {on['donem']['bas']} – {on['donem']['bit']} teslim günlerinin ({on.get('saat')} saat) enerji dengesizlik tutarı, "
                    f"<b>{on['etiket']}</b>. Bu tutar yukarıdaki toplama KATILMADI; toplam bu yüzden kesin değildir. {on.get('formul_dayanagi')} {on.get('kullanim_notu')}"))
    r = uz.get("resmi") or {}
    if r.get("bilesenler"):
        satir = []
        for b in r["bilesenler"]:
            kod = "dengesizlik" if b["kod"] == "dengesizlik_resmi" else "kupst"
            hes = next((x for x in uz["bilesenler"] if x["kod"] == kod), {})
            satir.append({"Kalem": hes.get("ad") or kod, "PVQuant (TL)": hes.get("tutar_tl"), "EPİAŞ bildirimi (TL)": b["tutar_tl"], "Fark (TL)": (r.get("fark") or {}).get(kod),
                          "Mutabakat durumu": (r.get("durum") or {}).get(kod), "Not": " ".join(b.get("notlar") or [])})
        bol.append(("Resmî bildirimle karşılaştırma", pd.DataFrame(satir)))
        bol.append(("Mutabakat notu", f"Fark: {r.get('fark_etiket')}. Güvenilirlik: {(r.get('guvenilirlik') or {}).get('etiket') or '—'}. Bildirim: {(r.get('bildirim') or {}).get('surum_etiket') or '—'}, "
                    f"yükleme {(r.get('bildirim') or {}).get('zaman') or '—'}." + (f" {r['eylem']}" if r.get("eylem") else "")))
    else:
        bol.append(("Resmî bildirimle karşılaştırma", r.get("not") or "Bu dönem için karşılaştırılacak resmî kalem yok."))
    f = uz.get("fiyat") or {}
    bol.append(("Fiyat kaynakları", f"EPİAŞ saatlik fiyat ve sistem yönü: {f.get('epias_saat', 0)} saat; senaryo fiyatı: {f.get('senaryo_saat', 0)} saat"
                + (f" (sistem yönü dengede varsayıldı: {f.get('yon_varsayilan_saat')} saat)" if f.get("yon_varsayilan_saat") else "")
                + (f"; sistem yönü eksik: {f.get('yon_eksik_saat')} saat" if f.get("yon_eksik_saat") else "") + f". Satış fiyatı: {ge['tarife'].get('etiket')}"
                + (f", ortalama {_y(ge['tarife'].get('ortalama_fiyat_tl_mwh'), 0, ' TL/MWh')}" if ge["tarife"].get("ortalama_fiyat_tl_mwh") is not None else "") + "."))
    poz = meta.get("pozisyon") or {}
    bol.append(("Sözleşme varsayımları", pd.DataFrame([{"Satış tarifesi": ge["tarife"].get("etiket"), "Tarife özeti": ((meta.get("tarife") or {}).get("sha") or "tarife yok"),
                "Piyasa pozisyonu": {"program": "satış programa eşit", "uretim": "üretildiği kadar satış", "sabit": f"sabit {poz.get('sabit_mwh')} MWh/saat"}.get(poz.get("kaynak"), poz.get("kaynak")),
                "YEKDEM rejimi": meta.get("yekdem_rejim") or "YEKDEM dışı / belirtilmedi", "Piyasa segmenti": meta.get("segment") or "seçilmedi (lisanslı güneş varsayıldı)",
                "LÜY istisnası": "evet" if meta.get("luy_istisna") else "hayır", "Üretim girdisi": meta.get("uretim_girdisi"), "Senaryo": (meta.get("senaryo") or {}).get("etiket") or "yok"}]).T.rename(columns={0: "Değer"})))
    dy = [{"Bileşen": b["ad"], "Kural sürümü": b.get("kural_surumu") or "—", "Dayanak": b.get("dayanak") or "—"} for b in uz.get("bilesenler") or [] if b.get("kural_surumu") or b.get("dayanak")]
    bol.append(("Kural sürümleri ve dayanak", pd.DataFrame(dy) if dy else "Uzlaştırma kuralı uygulanmadı (hesaplanabilir saat yok)."))
    th = du.get("tahmin_hatasi") or {}
    if du.get("siniflar"):
        sinif = pd.DataFrame([{"Neden sınıfı": x["ad"], "Saat": x["saat"], "Kayıp (kWh)": x.get("kayip_kwh"), "Gelir kaybı tahmini (TL)": x.get("kayip_tl")} for x in du["siniflar"] if x.get("saat")])
        bol.append(("Üretim düşüklüğü", sinif if not sinif.empty else "Üretim düşüklüğü sınıfı yok."))
    bol.append(("Üretim düşüklüğü notu", f"Program farkı: eksik {_y(th.get('eksik_mwh'), 1, ' MWh')}, fazla {_y(th.get('fazla_mwh'), 1, ' MWh')} ({th.get('program') or '—'}); tahmin hatası "
                f"{_y(th.get('wmape'), 1, ' %') if th.get('wmape') is not None else 'hesaplanmadı'}; enerji performansı {_y((du.get('kayip') or {}).get('epi'), 3) if (du.get('kayip') or {}).get('epi') is not None else '—'}. "
                + " ".join(du.get("notlar") or [])))
    if ma.get("aralik_tl"):
        a = ma["aralik_tl"]; o = ma.get("oran_tl_mwh") or {}
        bol.append(("İleriye dönük maruziyet (senaryo)", pd.DataFrame([{"Ufuk": f"{(ma.get('ufuk') or {}).get('bas')} – {(ma.get('ufuk') or {}).get('bit')}", "Program (MWh)": ma.get("program_mwh"),
                    "Temkinli (çeyrek 1, TL)": a.get("p25"), "Orta (ortanca, TL)": a.get("p50"), "İyimser (çeyrek 3, TL)": a.get("p75"), "Oran, ortanca (TL/MWh)": o.get("p50"),
                    "Geçmiş gün": ma.get("gecmis_gun")}]).T.rename(columns={0: "Değer"})))
    else:
        bol.append(("İleriye dönük maruziyet (senaryo)", " ".join(ma.get("notlar") or ["Hesaplanamadı."])))
    on = sonuc.get("oneriler") or []
    bol.append(("Ne yapmalı", pd.DataFrame([{"Tür": x["tur_ad"], "Gözlem": x["metin"], "Sayfa": x.get("sayfa") or "—"} for x in on]) if on else "Dikkat gerektiren gözlem yok; program, ölçüm, fiyat verisi ve bildirim bu dönem için yeterli."))
    sinirlar = list(u.get("notlar") or []) + list(ge.get("notlar") or []) + list(uz.get("notlar") or []) + [n for b in sonuc["bilesenler"] for n in (b.get("notlar") or [])]
    bol.append(("Veri kalitesi sınırları", "<br>".join(f"• {x}" for x in dict.fromkeys(sinirlar)) if sinirlar else "Not yok."))
    bol.append(("Formüller", "Enerji satışı = Σ(gerçekleşen MWh × tarife fiyatı). Enerji dengesizlik tutarı = Σ saatlik EDT (EDT(+) alacak, EDT(−) borç; 19.10.2026'dan EDTA/EDTB ayrık toplama, "
                "DUY m.110); fiyatlar P(−) = max(V, PTF, SMF)·(1+k), P(+) = min(PTF, SMF)·(1−l). KGÜP sapma tutarı = Σ KÜPSM × max(taban, PTF, SMF) × n; KÜPSM = max(0, |sapma| − m × BUDÜP). "
                "Toplam = enerji satışı + dengesizlik + KGÜP sapma tutarı (net, artı santral lehine). Üretim düşüklüğü = Σ max(beklenen − gerçek, 0) × satış fiyatı, neden sınıfına göre (toplanmaz). "
                "İleriye dönük maruziyet = gelecek program (MWh) × son dönemin günlük (EDT net − KÜPST) / planlanan MWh oranının çeyrekleri (toplanmaz)."))
    bol.append(("Yeniden üretim kimliği", f"Hesap sözlüğü {meta.get('sozluk_surumu')}; kural sürümü {meta.get('kural_surumu') or '—'}; üretim girdisi {meta.get('uretim_girdisi')}; "
                f"tarife özeti {(meta.get('tarife') or {}).get('sha') or '—'}; yazılım {meta.get('yazilim_surumu') or '—'}; kayıt {sonuc.get('id') or 'kaydedilmedi'}; hesap zamanı {sonuc.get('hesap_zamani') or meta.get('hesap_zamani')}. "
                "Bu rapor resmî uzlaştırma belgesi değildir; EPİAŞ bildirimi esastır. Aynı dönem, aynı girdi ve aynı sözlükle aynı sonuç üretilir."))
    rapor = rs.Rapor(baslik=f"Finansal etki raporu — {plant.get('name', '')}", donem=dn.get("etiket") or f"{dn['bas']} – {dn['bit']}", santral=plant.get("name", ""), bolumler=bol)
    rapor.kunye = _kunye()
    return rapor


def uret(tenant_id, plant: dict, ad: str, fmt: str = "html", **p) -> tuple[bytes, str]:
    """fmt: html (kabuklu) | md (Markdown; v2.576 — rapor metni makine/sürüm izinde aynen)."""
    if ad not in SABLONLAR:
        raise KeyError(ad)
    r = {"kapasite-testi": kapasite_testi, "fatura": fatura, "kullanilabilirlik": kullanilabilirlik,
         "beklenen-gerceklesen": beklenen_gerceklesen, "bagimsiz-dogrulama": bagimsiz_dogrulama, "finansal-etki": finansal_etki}[ad](tenant_id, plant, **p)
    kok = f"{ad}_{plant['name'].replace(' ', '_')}_{date.today().isoformat()}"
    if fmt == "md":
        return r.markdown().encode("utf-8"), kok + ".md"
    return html_sar(r).encode("utf-8"), kok + ".html"


def html_sar(r: rs.Rapor) -> str:
    """Şablon ve dönem raporlarının ortak HTML kabuğu (v2.525: aylik_rapor_service de kullanır)."""
    return ("<!doctype html><html lang='tr'><head><meta charset='utf-8'><title>" + r.baslik + "</title>"
            "<style>body{font-family:'IBM Plex Sans',system-ui,sans-serif;max-width:860px;margin:32px auto;color:#101D30}"
            "table{border-collapse:collapse;font-size:13px}td,th{padding:6px 10px;border-bottom:1px solid #DDE3EA;text-align:right}"
            "th:first-child,td:first-child{text-align:left}h1{font-size:22px}h2{font-size:14px;letter-spacing:.06em;text-transform:uppercase;color:#45586F}"
            "small{color:#45586F}</style></head><body>" + r.html() + "</body></html>")
