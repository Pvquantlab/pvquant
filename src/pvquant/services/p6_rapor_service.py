"""P6 V2 6.3 — portföy aylık raporu: girdi toplama ve üç biçim (JSON `portfolio` bloğu 1.5.0, XLSX, PDF) AYNI süzülmüş sözlükten.

  • Üyelik zaman çizgisi onaylı üyeliklerden (`p6_rapor.sahiplik_dilimleri`); ay ortasında başlayan ya da biten üyelik raporu sahiplik dilimlerine böler.
  • Gerçekleşen üretim: kuruluşun kendi santralinde geçerli nitelikli saatlik ölçüm; başka kuruluşun santralinde yalnız onaylı erişim izniyle (`p6_erisim_service.oku`,
    her okumada kapıdan geçer). İzin ya da ölçüm yoksa değer BOŞ kalır ve nedeni yazılır; 0 yazılmaz.
  • Tahmin: her teslim saati için o saate ait son yayın (P50). Sapma yalnız ölçüm ve tahminin BİRLİKTE bulunduğu saatlerden hesaplanır (farklı saat kümeleri kıyaslanmaz).
  • Netleşme ve masraf: mevcut DSG dönem kaydından okunur (hesap yeniden yapılmaz, kayıt değiştirilmez). Kayıt yoksa bölüm boş + neden.
  • Yetki süzgeci üretimden ÖNCE uygulanır; para alanları yalnız düzenleyici ve yöneticiye. Tek santral rapor sözleşmesi (1.4.0) bu modülden etkilenmez.
  • Hiçbir şey yazmaz; zamanlanmış iş, dış gönderim ya da tek santral akışına ek sorgu yoktur."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pandas as pd
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from pvquant.db import tenant_baglami
from pvquant.ext.platform import p6_belge, p6_k1
from pvquant.ext.platform import p6_rapor as pr
from pvquant.services import p6_uye_veri
from pvquant.zaman import PIYASA_TZ  # tek tanım: pvquant.zaman (saat dilimi bekçisi, v2.599)

SURUM = "p6-rapor-1"
BICIMLER = {"json": ("application/json; charset=utf-8", pr.rapor_json), "xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", pr.rapor_xlsx),
            "pdf": ("application/pdf", pr.rapor_pdf)}
FINANS_KALEMLERI = ("edt_grup_tl", "edt_bireysel_tl", "netlesme_farki_tl", "kupst_uye_tl")
NEDEN_OLCUM_YOK = "dönemde geçerli ölçüm yok"
NEDEN_TAHMIN_YOK = "dönemde yayımlanmış tahmin yok"


class RaporYok(LookupError):
    pass


class RaporDegisti(Exception):
    """İstenen içerik özeti şimdi üretilen raporla eşleşmiyor (önizlemeden sonra veri, üyelik ya da yetki değişti)."""


def _utc(gun: date, tz: str) -> datetime:
    return pd.Timestamp(gun, tz=tz).tz_convert("UTC").to_pydatetime()


def _portfoy(tenant_id, portfoy_id) -> dict:
    with tenant_baglami(tenant_id) as s:
        r = s.execute(text("SELECT id, ad, tur FROM portfoy WHERE id = CAST(:p AS uuid)"), {"p": str(portfoy_id)}).first()
    if r is None:
        raise RaporYok("portföy bulunamadı")
    return {"id": str(r.id), "ad": r.ad, "tur": r.tur}


def _olcum_yerel(tenant_id, plant_id: str, b: datetime, e: datetime) -> pd.Series:
    """Kuruluşun kendi santralinin geçerli nitelikli saatlik enerjisi (kWh; indeks UTC saat). Eksik saat satır değildir."""
    with tenant_baglami(tenant_id) as s:
        rows = s.execute(text("SELECT ts_utc, energy_kwh FROM scada_hourly WHERE plant_id = CAST(:p AS uuid) AND ts_utc >= :b AND ts_utc < :e "
                              "AND COALESCE(flag, 'valid') = 'valid' AND energy_kwh IS NOT NULL ORDER BY ts_utc"), {"p": str(plant_id), "b": b, "e": e}).fetchall()
    return pd.Series({pd.Timestamp(r.ts_utc).tz_convert("UTC"): float(r.energy_kwh) for r in rows}, dtype=float)


def _uye_serileri(tenant_id, aktor: dict | None, plant_id: str, tz: str, bas: date, bit: date, izin: dict | None, gun: date) -> tuple[pd.Series, pd.Series, dict]:
    """Bir sahiplik dilimi için (ölçüm kWh, tahmin P50 kW, kaynak künyesi). Okunamayan seri BOŞ döner; nedeni künyede durur."""
    from pvquant.services import p6_erisim_service as es
    bos = pd.Series(dtype=float)
    b, e = _utc(bas, tz), _utc(bit, tz)
    if izin is None:
        y = _olcum_yerel(tenant_id, plant_id, b, e)
        df, yayin = es.son_yayin_tahmini(tenant_id, plant_id, b, e)
        f = bos if df is None else df["p50"].dropna().astype(float)
        f.index = pd.DatetimeIndex(f.index).tz_convert("UTC") if len(f) else f.index
        return y, f, {"tur": "yerel", "izin_id": None, "olcum_nedeni": None if len(y) else NEDEN_OLCUM_YOK, "tahmin_nedeni": None if len(f) else NEDEN_TAHMIN_YOK, "yayin_zamani": yayin}
    kunye = {"tur": "erisim_izni", "izin_id": izin["id"], "olcum_nedeni": None, "tahmin_nedeni": None, "yayin_zamani": None}
    y = f = bos
    try:
        o = es.oku(tenant_id, aktor or {}, izin["id"], "olcum", bas, bit, eylem="rapor", gun=gun)
        y = pd.Series({pd.Timestamp(r["ts_utc"]).tz_convert("UTC"): float(r["enerji_kwh"]) for r in o["satirlar"]
                       if r["enerji_kwh"] is not None and (r["nitelik"] or "valid") == "valid"}, dtype=float)
        y = y[(y.index >= b) & (y.index < e)] if len(y) else y
        kunye["olcum_nedeni"] = None if len(y) else NEDEN_OLCUM_YOK
    except es.ErisimReddi as hata:
        kunye["olcum_nedeni"] = f"erişim izni ölçümü kapsamıyor ya da geçerli değil: {hata}"
    try:
        t = es.oku(tenant_id, aktor or {}, izin["id"], "tahmin", bas, bit, eylem="rapor", gun=gun)
        f = pd.Series({pd.Timestamp(r["ts_utc"]).tz_convert("UTC"): float(r["p50_kw"]) for r in t["satirlar"] if r["p50_kw"] is not None}, dtype=float)
        f = f[(f.index >= b) & (f.index < e)] if len(f) else f
        kunye["tahmin_nedeni"] = None if len(f) else NEDEN_TAHMIN_YOK
        kunye["yayin_zamani"] = t.get("yayin_zamani")
    except es.ErisimReddi as hata:
        kunye["tahmin_nedeni"] = f"erişim izni tahmini kapsamıyor ya da geçerli değil: {hata}"
    return y, f, kunye


def _dilim_kes(y_tum: pd.Series | None, f_tum: tuple | None, b: datetime, e: datetime) -> tuple[pd.Series, pd.Series, dict]:
    """Toplu okunmuş dönem çerçevesinden bir sahiplik diliminin [b, e) saatleri. Sonuç `_uye_serileri`nin yerel yoluyla aynıdır (testle sabit)."""
    bos = pd.Series(dtype=float)
    y = bos if y_tum is None else y_tum[(y_tum.index >= b) & (y_tum.index < e)]
    if f_tum is None:
        f, yayin = bos, None
    else:
        p50 = f_tum[0]["p50"].dropna().astype(float)
        f = p50[(p50.index >= b) & (p50.index < e)]; yayin = f_tum[1]
    return y, f, {"tur": "yerel", "izin_id": None, "olcum_nedeni": None if len(y) else NEDEN_OLCUM_YOK, "tahmin_nedeni": None if len(f) else NEDEN_TAHMIN_YOK, "yayin_zamani": yayin}


def _saat_sayisi(bas: date, bit: date, tz: str) -> int:
    return int(len(pd.date_range(pd.Timestamp(bas, tz=tz), pd.Timestamp(bit, tz=tz), freq="h", inclusive="left"))) if bit > bas else 0


def _gunluk(seriler: list[dict], bas: date, bit: date, tz: str) -> list[dict]:
    """Portföy günlük tablosu. Bir günün toplamı yalnız o gün ÜYE OLAN bütün dilimlerde değer varsa yazılır; yoksa boş kalır (kısmi gün tam gün gibi toplanmaz)."""
    gunler: list[dict] = []
    for d in seriler:
        for ad, s in (("y", d["y"]), ("f", d["f"]), ("oy", d["ortak_y"]), ("of", d["ortak_f"])):
            d[f"g_{ad}"] = (s.groupby(pd.DatetimeIndex(s.index).tz_convert(tz).date).agg(["sum", "size"]) if len(s) else pd.DataFrame(columns=["sum", "size"]))
    g = bas
    while g < bit:
        etkin = [d for d in seriler if d["bas"] <= g < d["bit"]]
        if etkin:
            def _top(ad, _etkin=etkin, _g=g):
                parca = [float(d[f"g_{ad}"].loc[_g, "sum"]) if _g in d[f"g_{ad}"].index else None for d in _etkin]
                return None if any(v is None for v in parca) else sum(parca) / 1000.0
            olcum = sum(int(d["g_y"].loc[g, "size"]) if g in d["g_y"].index else 0 for d in etkin)
            y, f, oy, of = _top("y"), _top("f"), _top("oy"), _top("of")
            gunler.append({"day": g.isoformat(), "actual_mwh": pr._r(y), "forecast_mwh": pr._r(f), "deviation_mwh": pr._r(None if oy is None or of is None else oy - of),
                           "measured_hours": olcum, "expected_hours": _saat_sayisi(g, g + timedelta(days=1), tz) * len(etkin), "members": len(etkin)})
        g += timedelta(days=1)
    return gunler


def _kesinlik(dn: dict, takvim: dict | None, bugun: date) -> dict:
    """Raporun kesinlik durumu. Sistem resmî bildirimi görmez: nihai gün geçse de tutarlar «hesaplanan»dır, kesin sayılmaz (KT-301)."""
    def _tr(v: str) -> str:
        d = date.fromisoformat(v)
        return f"{d.day:02d}.{d.month:02d}.{d.year}"
    if not dn["tamamlandi"]:
        return {"kod": "donem_suruyor", "ad": "Kesin değil: dönem tamamlanmadı"}
    if takvim is None:
        return {"kod": "takvim_yok", "ad": "Kesin değil: bildirim takvimi hesaplanamadı"}
    if bugun < date.fromisoformat(takvim["on_bildirim"]):
        return {"kod": "on_bildirim_oncesi", "ad": f"Kesin değil: ön bildirim günü ({_tr(takvim['on_bildirim'])}) henüz gelmedi"}
    if bugun < date.fromisoformat(takvim["nihai"]):
        return {"kod": "on_bildirim", "ad": f"Kesin değil: yalnız ön bildirim dönemi; nihai bildirim günü {_tr(takvim['nihai'])}"}
    return {"kod": "nihai_gunu_gecti", "ad": "Kesin değil: nihai bildirim günü geçti, ancak tutarlar sistemde hesaplanandır; resmî bildirimle kıyas uzlaştırma belgesi alanındadır"}


def _aylar(bas: date, bit: date) -> list[str]:
    out, g = [], bas
    while g < bit:
        out.append(g.strftime("%Y-%m")); g = pr._sonraki(g)
    return out


def _finans(tenant_id, portfoy: dict, aylar: list[str]) -> tuple[dict | None, str | None]:
    """Dönemin netleşme ve masraf kalemleri mevcut DSG dönem kayıtlarından. Bir ayın kaydı ya da bir kalemi eksikse o kalem toplanmaz (boş kalır)."""
    from pvquant.services import portfoy_varlik_service as pv
    if portfoy["tur"] != "dsg":
        return None, "Netleşme ve masraf bölümü yalnız DSG portföyünde, DSG dönem kaydından üretilir; bu portföy türünde kayıt tutulmaz."
    kayitlar = {a: pv.son_sonuc(tenant_id, portfoy["id"], "dsg", a, azami_yas_saat=None) for a in aylar}
    eksik = [a for a, r in kayitlar.items() if not r]
    if eksik:
        return None, "Hesap kaydı olmayan dönem: " + ", ".join(eksik) + ". Kayıt olmadan tutar üretilmez; 0 yazılmadı."
    # 6.10 / PT-1001: 2027 kuralından etkilenen ayda eski ya da eksik kural kimlikli kayıt kullanılmaz (tutar üretilmez; kayıt değiştirilmez).
    reddedilen = []
    for a, r in kayitlar.items():
        ab = pr._ay(a)
        neden = p6_k1.kayit_kimligi_reddi(r.get("meta_json"), ab, pr._sonraki(ab))
        if neden:
            reddedilen.append(f"{a} ({p6_k1.RED_METNI[neden]})")
    if reddedilen:
        return None, "Güncel kural kimliğiyle hesaplanmamış dönem: " + ", ".join(reddedilen) + ". Yeniden hesaplanmadan tutar gösterilmez; 0 yazılmadı."
    dsgler = [(r.get("sonuc_json") or {}).get("dsg") or {} for r in kayitlar.values()]
    kalem = {k: pr._topla([d.get(k) for d in dsgler]) for k in FINANS_KALEMLERI}
    son = kayitlar[aylar[-1]]; sj = son.get("sonuc_json") or {}; mj = son.get("meta_json") or {}
    soz = sj.get("sozlesme")
    out = {**kalem, "sozlesme": ({k: soz.get(k) for k in ("id", "tur", "dagitim_yontemi", "dogrulama", "belge_adi", "dagilim_etiketi", "gecerli_bas", "gecerli_bit")} if isinstance(soz, dict) else None),
           "yontem_ad": sj.get("yontem_ad"), "fiyat": sj.get("fiyat") if isinstance(sj.get("fiyat"), dict) else None, "hesap_durumu": mj.get("hesap_durumu"),
           "kural_sicili_sha": mj.get("kural_sicili_sha")}
    if len(aylar) == 1:
        out.update({"revizyon_no": son.get("revizyon_no"), "neden": son.get("neden"), "hesap_zamani": str(son.get("hesap_zamani")), "kayit_id": str(son.get("id"))})
    else:
        out.update({"revizyon_no": None, "neden": None, "hesap_zamani": None, "kayit_id": None,
                    "aylar": [{"donem": a, "kayit_id": str(r.get("id")), "revizyon_no": r.get("revizyon_no"), "neden": r.get("neden"), "hesap_zamani": str(r.get("hesap_zamani"))}
                              for a, r in kayitlar.items()]})
    return out, None


def _bildirilen(tenant_id, portfoy_id, bas: date, bit: date) -> tuple[int | None, float | None]:
    """Dönemde yüklenmiş bildirilen program günleri (gün başına en yeni sürüm). Aday şema kurulu değilse (None, None)."""
    try:
        with tenant_baglami(tenant_id) as s:
            rows = s.execute(text("SELECT DISTINCT ON (gun) gun, meta_json->>'toplam_mwh' AS mwh FROM p6_program_kaydi WHERE portfoy_id = CAST(:p AS uuid) AND tur = 'bildirilen' "
                                  "AND gun >= :b AND gun < :e ORDER BY gun, surum DESC"), {"p": str(portfoy_id), "b": bas, "e": bit}).fetchall()
    except DBAPIError:
        return None, None
    if not rows:
        return 0, None
    return len(rows), pr._topla([float(r.mwh) if r.mwh is not None else None for r in rows])


BELGE_KUNYE_ALANLARI = ("belge_id", "fatura_donemi", "versiyon_donemi", "belge_turu", "belge_turu_adi", "kaynak_turu", "kaynak_adi", "surum", "revizyon", "dosya_sha256", "yukleme_zamani")


def _belgeler(tenant_id, portfoy: dict, aylar: list[str]) -> list[dict]:
    """Dönem için onaylanmış uzlaştırma belgelerinin künyesi (6.9). İçerik ve tutar taşınmaz: belge tutarı ile hesap ayrı alanlardır, kıyas kendi ekranındadır."""
    if portfoy["tur"] != "dsg":
        return []
    from pvquant.services import p6_belge_service as bs
    out = []
    try:
        for a in aylar:
            for b in bs.liste(tenant_id, portfoy["id"], a):
                # Bağımsız denetim (P22): anahtarlar `p6_belge_service.liste` çıktısındaki adlarla hizalandı (önceki adlar listede yoktu; kimlik, kaynak, özet ve zaman düşüyordu)
                out.append({k: b.get(k) for k in BELGE_KUNYE_ALANLARI if k in b})
    except DBAPIError:
        return []
    return out


def _risk_ozeti(tenant_id, portfoy_id) -> tuple[dict | None, dict | None]:
    from pvquant.services import p6_risk_service as rs
    kayit = rs.kayitlar(tenant_id, portfoy_id, 5)
    risk = {"records": kayit, "note": "Dönem riski kayıtları (en yeni önce). Yöntem ürün yöntemidir; mevzuat kuralı değildir. Ayrıntı Dönem riski alanındadır."}
    k = rs._fd13(tenant_id, portfoy_id, 1)
    kapsama = {"open": bool(k.get("acik")), "reason": k.get("neden"), "hourly": k.get("sinav_saatlik"), "daily": k.get("sinav_gunluk"), "note": k.get("not")}
    return risk, kapsama


def girdi(tenant_id, aktor: dict | None, portfoy_id, donem: str, son_donem: str | None = None, bugun: date | None = None) -> dict:
    """Rapor girdisi (süzgeçten ÖNCE). Bugün verilmezse piyasa saatinin bugünü."""
    from pvquant.services import portfoy_varlik_service as pv
    g = bugun or pd.Timestamp.now(tz=PIYASA_TZ).date()
    portfoy = _portfoy(tenant_id, portfoy_id)
    dn = pr.donem_coz(donem, g, son_donem)
    uyelikler = pv.uyeler(tenant_id, portfoy["id"], None)
    dilimler = pr.sahiplik_dilimleri(uyelikler, dn["bas"], dn["bit"])
    tzler = {str(u["plant_id"]): (u.get("tz") or PIYASA_TZ) for u in uyelikler}
    bekleyen = sorted({u["santral"] for u in uyelikler if u.get("onay_durumu") == "bekliyor" and pr._gun(u["gecerli_bas"]) < dn["bit"]
                       and (pr._gun(u.get("gecerli_bit")) or date.max) > dn["bas"]})
    izinler = p6_uye_veri.izin_haritasi(tenant_id, portfoy["id"], g)
    # 6.10: kuruluşun kendi santralleri dönemin tamamı için TEK ölçüm ve TEK tahmin sorgusuyla okunur; dilimler bu çerçeveden kesilir. Kuruluşlar arası üyeler
    # (erişim izniyle) ve saat dilimi piyasa diliminden farklı santraller eski yoldan, tek tek okunur.
    toplu_idler = sorted({d["plant_id"] for d in dilimler if d["plant_id"] not in izinler and tzler.get(d["plant_id"], PIYASA_TZ) == PIYASA_TZ and min(d["bit"], dn["kapsanan_bit"]) > d["bas"]})
    toplu_y: dict = {}; toplu_f: dict = {}
    if toplu_idler and dn["kapsanan_bit"] > dn["bas"]:
        b0, e0 = _utc(dn["bas"], PIYASA_TZ), _utc(dn["kapsanan_bit"], PIYASA_TZ)
        toplu_y = p6_uye_veri.olcum_toplu(tenant_id, toplu_idler, b0, e0)
        toplu_f = p6_uye_veri.son_yayin_toplu(tenant_id, toplu_idler, b0, e0)
    seriler: list[dict] = []
    for d in dilimler:
        tz = tzler.get(d["plant_id"], PIYASA_TZ)
        kapsanan_bit = min(d["bit"], dn["kapsanan_bit"])
        if kapsanan_bit <= d["bas"]:      # dilim henüz başlamadı (süren ya da gelecek dönem): ölçüm beklenmez, değer boş
            y = f = pd.Series(dtype=float); kunye = {"tur": "yerel" if d["plant_id"] not in izinler else "erisim_izni", "izin_id": None, "olcum_nedeni": "dönemin bu bölümü henüz gelmedi",
                                                     "tahmin_nedeni": "dönemin bu bölümü henüz gelmedi", "yayin_zamani": None}
        elif d["plant_id"] in toplu_idler:
            y, f, kunye = _dilim_kes(toplu_y.get(d["plant_id"]), toplu_f.get(d["plant_id"]), _utc(d["bas"], tz), _utc(kapsanan_bit, tz))
        else:
            y, f, kunye = _uye_serileri(tenant_id, aktor, d["plant_id"], tz, d["bas"], kapsanan_bit, izinler.get(d["plant_id"]), g)
        ortak = y.index.intersection(f.index) if len(y) and len(f) else pd.DatetimeIndex([], tz="UTC")
        oy, of = (y.loc[ortak], f.loc[ortak]) if len(ortak) else (pd.Series(dtype=float), pd.Series(dtype=float))
        d.update({"uretim_mwh": (float(y.sum()) / 1000.0 if len(y) else None), "tahmin_mwh": (float(f.sum()) / 1000.0 if len(f) else None), "olcum_saat": int(len(y)),
                  "beklenen_saat": _saat_sayisi(d["bas"], max(d["bas"], kapsanan_bit), tz), "ortak_saat": int(len(ortak)),
                  "ortak_uretim_mwh": (float(oy.sum()) / 1000.0 if len(ortak) else None), "ortak_tahmin_mwh": (float(of.sum()) / 1000.0 if len(ortak) else None),
                  "veri": {"tur": kunye["tur"], "neden": kunye["olcum_nedeni"], "tahmin_nedeni": kunye["tahmin_nedeni"]}})
        seriler.append({"bas": d["bas"], "bit": d["bit"], "y": y, "f": f, "ortak_y": oy, "ortak_f": of})
    aylar = _aylar(dn["bas"], dn["bit"])
    finans, finans_nedeni = _finans(tenant_id, portfoy, aylar)
    try:
        takvim = p6_belge.bildirim_takvimi(aylar[-1])
    except p6_belge.BelgeHatasi:
        takvim = None
    bild_gun, bild_mwh = _bildirilen(tenant_id, portfoy["id"], dn["bas"], dn["bit"])
    risk, kapsama = _risk_ozeti(tenant_id, portfoy["id"])
    return {"portfoy": portfoy, "donem": dn, "dilimler": dilimler, "gunluk": _gunluk(seriler, dn["bas"], dn["kapsanan_bit"], PIYASA_TZ), "finans": finans, "finans_nedeni": finans_nedeni,
            "kesinlik": _kesinlik(dn, takvim, g), "takvim": takvim, "risk": risk, "kapsama": kapsama, "belgeler": _belgeler(tenant_id, portfoy, aylar),
            "bildirilen_gun": bild_gun, "bildirilen_mwh": bild_mwh, "dipnotlar": pr.kural_dipnotlari(dn["bas"], dn["bit"], [d.get("segment") for d in dilimler]),
            "bugun": g, "uretim_zamani": datetime.now(timezone.utc).isoformat(timespec="seconds"), "k1": p6_k1.donem_durumu(dn["bas"], dn["bit"]),
            "bekleyen_uyeler": bekleyen, "meta": {"surum": SURUM, "aylar": aylar}}


def rapor(tenant_id, aktor: dict | None, portfoy_id, donem: str, son_donem: str | None = None, bugun: date | None = None) -> dict:
    """Önizleme ve dışa aktarımın ortak kaynağı: rol süzgecinden geçmiş, şemayla doğrulanmış `portfolio` bloğu (1.5.0)."""
    g = girdi(tenant_id, aktor, portfoy_id, donem, son_donem, bugun)
    r = pr.rapor_kur(pr.yetki_suz(g, (aktor or {}).get("role")))
    pr.sema_dogrula(r)
    return r


def dosya(tenant_id, aktor: dict | None, portfoy_id, donem: str, fmt: str = "json", son_donem: str | None = None, bugun: date | None = None, icerik_sha256: str | None = None) -> dict:
    """Aynı rapor sözlüğünden istenen biçim. `icerik_sha256` verilirse ve şimdi üretilen içerik farklıysa dosya üretilmez (önizlenen ile indirilen aynı olsun)."""
    if fmt not in BICIMLER:
        raise pr.RaporHatasi("fmt json, xlsx ya da pdf olmalı")
    r = rapor(tenant_id, aktor, portfoy_id, donem, son_donem, bugun)
    if icerik_sha256 and icerik_sha256 != r["content_sha256"]:
        raise RaporDegisti("Rapor içeriği önizlemeden sonra değişti; önizlemeyi yenileyin.")
    mime, uret = BICIMLER[fmt]
    return {"icerik": uret(r), "tur_mime": mime, "ad": f"portfoy_aylik_raporu_{r['portfolio']['period']['code']}.{fmt}", "icerik_sha256": r["content_sha256"]}
