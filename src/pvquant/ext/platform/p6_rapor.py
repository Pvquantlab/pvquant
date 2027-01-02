"""P6 V2 6.3 — portföy aylık raporu (SAF): dönem, sahiplik dilimleri, kural dipnotları, `portfolio` bloğu (şema 1.5.0) ve aynı içerikten XLSX/PDF.

  • Tek santral rapor sözleşmesi (reporting/contracts.py, 1.4.0) DEĞİŞMEZ; portföy bloğu ayrı, eklemeli bir sözleşmedir (1.5.0) ve şema modeliyle doğrulanır.
  • Eksik veri 0 yazılmaz: değer boş (null) kalır, nedeni `missing` listesinde durur. Tamamlanmamış ay açıkça işaretlenir.
  • K-1: formülü teyitsiz 2027 teslim günlerini içeren dönemde tutarlar yalnız «Ön hesap — kurum teyidi bekliyor» etiketiyle `preliminary` altında gösterilir;
    rapor toplamına (`totals.amount_tl`) YAZILMAZ.
  • Yetki süzgeci üretimden ÖNCE uygulanır (`yetki_suz`): üç biçim de süzülmüş aynı sözlükten üretilir."""
from __future__ import annotations

import calendar
import hashlib
import json
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict

from pvquant.ext.platform import p6_cikti, p6_k1
from pvquant.ext.turkiye import kurallar as kr

SEMA_SURUMU = "1.5.0"
AZAMI_AY = 12
AYLAR = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")
ETIKET_HESAP = "hesaplanan"
ETIKET_TAHMIN = "tahmin (her saat için son yayın, P50)"
PARA_ROLLERI = ("editor", "admin")
DURUM_AD = {"tamamlandi": "Dönem tamamlandı", "devam_ediyor": "Dönem sürüyor: rapor tamamlanmamış aydır", "baslamadi": "Dönem henüz başlamadı"}


class RaporHatasi(ValueError):
    pass


def _ay(kod: str) -> date:
    try:
        y, a = str(kod).split("-")
        return date(int(y), int(a), 1)
    except (ValueError, AttributeError):
        raise RaporHatasi("dönem YYYY-AA biçiminde olmalı") from None


def _sonraki(d: date) -> date:
    return date(d.year + (d.month == 12), d.month % 12 + 1, 1)


def donem_coz(donem: str, bugun: date, son_donem: str | None = None) -> dict:
    """Takvim ayı (ya da en çok 12 aylık aralık). Bitiş hariçtir. `kapsanan_bit` bugünü aşmaz: süren ayda yalnız geçmiş günler kapsanır."""
    bas = _ay(donem); son = _ay(son_donem) if son_donem else bas
    if son < bas:
        raise RaporHatasi("son dönem ilk dönemden önce olamaz")
    bit = _sonraki(son)
    ay_sayisi = (son.year - bas.year) * 12 + son.month - bas.month + 1
    if ay_sayisi > AZAMI_AY:
        raise RaporHatasi(f"rapor en çok {AZAMI_AY} ay kapsar")
    durum = "baslamadi" if bugun < bas else ("devam_ediyor" if bugun < bit else "tamamlandi")
    kapsanan = max(bas, min(bit, bugun))
    ad = f"{AYLAR[bas.month - 1]} {bas.year}" + (f" – {AYLAR[son.month - 1]} {son.year}" if son != bas else "")
    return {"kod": bas.strftime("%Y-%m") + (f"_{son.strftime('%Y-%m')}" if son != bas else ""), "ad": ad, "bas": bas, "bit": bit, "gun": (bit - bas).days, "ay_sayisi": ay_sayisi,
            "durum": durum, "durum_adi": DURUM_AD[durum], "tamamlandi": durum == "tamamlandi", "kapsanan_bit": kapsanan, "kapsanan_gun": (kapsanan - bas).days,
            "subat_gunu": calendar.monthrange(bas.year, 2)[1] if bas.month == 2 and son == bas else None}


def _gun(v) -> date | None:
    if v in (None, ""):
        return None
    return v if isinstance(v, date) else date.fromisoformat(str(v)[:10])


def sahiplik_dilimleri(uyelikler: list[dict], bas: date, bit: date) -> list[dict]:
    """Onaylı üyeliklerin dönemle kesişimi. Ay ortasında biten ya da başlayan üyelik raporu sahiplik dönemlerine böler (KT-303); dilimler çakışmaz, üretim iki kez sayılmaz."""
    out = []
    for u in uyelikler:
        if u.get("onay_durumu") != "onaylandi":
            continue
        ub = _gun(u["gecerli_bas"]); ue = _gun(u.get("gecerli_bit")) or date.max
        b, e = max(bas, ub), min(bit, ue)
        if b >= e:
            continue
        out.append({"uyelik_id": str(u["id"]), "plant_id": str(u["plant_id"]), "uye": u["santral"], "bas": b, "bit": e, "gun": (e - b).days, "kurulu_guc_kwp": float(u.get("capacity_kwp") or 0.0),
                    "segment": u.get("segment"), "kaynak": u.get("kaynak"), "dogrulama": u.get("dogrulama"), "donem_icinde_basladi": ub > bas, "donem_icinde_bitti": ue < bit})
    return sorted(out, key=lambda d: (d["uye"].casefold(), d["plant_id"], d["bas"]))


def kural_dipnotlari(bas: date, bit: date, segmentler: list[str] | None = None) -> list[dict]:
    """Dönemde geçerli kural sürümleri, ardışık gün dilimleri hâlinde: dengesizlik sürümü ve V, KÜPST kararı, DSG eşiği etiketi. Sürüm değişen günde yeni dilim açılır (KT-302)."""
    segs = sorted({s for s in (segmentler or []) if s}) or ["lisansli_serbest"]
    out: list[dict] = []; g = bas
    while g < bit:
        k = kr.kural(g)
        kupst = sorted({kr.kupst_kurali(g, s).surum for s in segs})
        imza = (k.edt.surum, k.edt.V, tuple(kupst), p6_k1.dsg_esik_etiketi(g), bool(k.belirsiz_2027))
        if out and out[-1]["_imza"] == imza:
            out[-1]["bit"] = g + timedelta(days=1)
        else:
            out.append({"_imza": imza, "bas": g, "bit": g + timedelta(days=1), "dengesizlik_surumu": k.edt.surum, "v": k.edt.V, "kupst_surumleri": kupst,
                        "dsg_esik_etiketi": imza[3], "on_hesap": bool(k.belirsiz_2027), "kural_surumu": p6_k1.kural_kimligi(g)["surum_tam"]})
        g += timedelta(days=1)
    for d in out:
        d.pop("_imza")
    return out


def _r(v, n=3):
    return None if v is None else round(float(v), n)


def _topla(degerler: list) -> float | None:
    """Biri bile eksikse toplam YAZILMAZ (kısmi toplam tam toplam gibi sunulmaz)."""
    return None if (not degerler or any(v is None for v in degerler)) else float(sum(degerler))


def yetki_suz(g: dict, rol: str | None) -> dict:
    """Üretimden önce süzgeç: para, netleşme, masraf ve sözleşme alanları yalnız düzenleyici ve yöneticiye. İzleyicide bu alanlar hiç üretilmez (boş + neden)."""
    if str(rol or "") in PARA_ROLLERI:
        return {**g, "yetki": {"rol": rol, "para_alanlari": True}}
    return {**g, "finans": None, "finans_nedeni": "Bu rol tutar, netleşme, masraf ve sözleşme alanlarını görmez.", "belgeler": [],
            "yetki": {"rol": rol, "para_alanlari": False}}


def rapor_kur(g: dict) -> dict:
    """Süzülmüş girdiden `portfolio` bloğu. g: portfoy{id, ad, tur}, donem (donem_coz), dilimler (+ uretim_mwh, tahmin_mwh, olcum_saat, beklenen_saat, veri{tur, neden}),
    gunluk, finans|None, finans_nedeni, risk, kapsama, belgeler, takvim, bugun, uretim_zamani."""
    dn = g["donem"]; dil = g["dilimler"]; eksik: list[dict] = []
    if g.get("bekleyen_uyeler"):      # onay bekleyen üyelik rapora girmez; sessizce yok sayılmaz
        eksik.append({"field": "membership_timeline", "member": None,
                      "reason": f"{len(g['bekleyen_uyeler'])} üyelik onay bekliyor; onaylanmadan zaman çizgisine ve toplamlara girmez: " + ", ".join(g["bekleyen_uyeler"])})
    for d in dil:
        if d.get("uretim_mwh") is None:
            eksik.append({"field": "production.actual_mwh", "member": d["uye"], "reason": (d.get("veri") or {}).get("neden") or "ölçüm yok"})
        if d.get("tahmin_mwh") is None:
            eksik.append({"field": "program.forecast_mwh", "member": d["uye"], "reason": (d.get("veri") or {}).get("tahmin_nedeni") or "tahmin yok"})
    uretim = _topla([d.get("uretim_mwh") for d in dil]); tahmin = _topla([d.get("tahmin_mwh") for d in dil])
    olcum = sum(int(d.get("olcum_saat") or 0) for d in dil); beklenen = sum(int(d.get("beklenen_saat") or 0) for d in dil)
    # Sapma yalnız ölçüm ve tahminin BİRLİKTE bulunduğu saatlerden: farklı saat kümelerinin toplamları birbirinden çıkarılmaz.
    ortak_saat = sum(int(d.get("ortak_saat") or 0) for d in dil)
    ortak_u = _topla([d.get("ortak_uretim_mwh") for d in dil]); ortak_t = _topla([d.get("ortak_tahmin_mwh") for d in dil])
    sapma = None if ortak_u is None or ortak_t is None else ortak_u - ortak_t
    tam_olcum = bool(beklenen) and olcum == beklenen
    k1 = p6_k1.donem_durumu(dn["bas"], dn["bit"])
    f = g.get("finans")
    if f is None:
        settlement = None
        eksik.append({"field": "settlement", "member": None, "reason": g.get("finans_nedeni") or "Dönem finans kaydı yok."})
    else:
        kalemler = {"netting_group_tl": f.get("edt_grup_tl"), "individual_imbalance_tl": f.get("edt_bireysel_tl"), "netting_difference_tl": f.get("netlesme_farki_tl"),
                    "charges_kupst_tl": f.get("kupst_uye_tl")}
        for ad, v in kalemler.items():
            if v is None:
                eksik.append({"field": f"settlement.{ad}", "member": None, "reason": "kalem hesap kaydında yok; 0 yazılmadı"})
        toplam = _topla([kalemler["netting_group_tl"], kalemler["individual_imbalance_tl"]])
        settlement = {"label": ETIKET_HESAP if not k1 else p6_k1.ETIKET, "finality": g["kesinlik"]["kod"], "finality_label": g["kesinlik"]["ad"],
                      "items": {k: _r(v, 2) for k, v in (kalemler.items() if not k1 else {}.items())},
                      "preliminary": ({"label": p6_k1.ETIKET, "note": k1["kullanim_notu"], "period": k1["donem"], "items": {k: _r(v, 2) for k, v in kalemler.items()}} if k1 else None),
                      "totals": {"amount_tl": None if k1 else _r(toplam, 2),
                                 "note": ("Ön hesap tutarları rapor toplamına katılmaz." if k1 else "Toplam = grup netleşmesi + bireysel dengesizlik; KÜPST ayrı kalemdir, toplama katılmaz.")},
                      "sign": "borç −, alacak +", "contract": f.get("sozlesme"), "method": f.get("yontem_ad"), "calculation_status": f.get("hesap_durumu"),
                      "price_source": f.get("fiyat"), "revision": {"no": f.get("revizyon_no"), "reason": f.get("neden"), "calculated_at": f.get("hesap_zamani"), "record_id": f.get("kayit_id"),
                                   **({"months": f["aylar"]} if f.get("aylar") else {})},
                      "documents": g.get("belgeler") or [], "calendar": g.get("takvim")}
    blok = {"id": g["portfoy"]["id"], "name": g["portfoy"]["ad"], "type": g["portfoy"]["tur"],
            "period": {"code": dn["kod"], "name": dn["ad"], "start": dn["bas"].isoformat(), "end_exclusive": dn["bit"].isoformat(), "days": dn["gun"], "months": dn["ay_sayisi"],
                       "status": dn["durum"], "status_label": dn["durum_adi"], "complete": dn["tamamlandi"], "covered_until_exclusive": dn["kapsanan_bit"].isoformat(),
                       "covered_days": dn["kapsanan_gun"], "timezone": p6_k1.PIYASA_TZ},
            "membership_timeline": [{"member": d["uye"], "plant_id": d["plant_id"], "start": d["bas"].isoformat(), "end_exclusive": d["bit"].isoformat(), "days": d["gun"],
                                     "installed_kwp": _r(d["kurulu_guc_kwp"], 1), "segment": d.get("segment"), "source": d.get("kaynak"), "verification": d.get("dogrulama"),
                                     "started_in_period": d["donem_icinde_basladi"], "ended_in_period": d["donem_icinde_bitti"],
                                     "actual_mwh": _r(d.get("uretim_mwh")), "forecast_mwh": _r(d.get("tahmin_mwh")), "measured_hours": d.get("olcum_saat"),
                                     "expected_hours": d.get("beklenen_saat"), "common_hours": d.get("ortak_saat"), "data_source": (d.get("veri") or {}).get("tur"), "data_note": (d.get("veri") or {}).get("neden")} for d in dil],
            "capacity": {"installed_kwp_at_start": _r(sum(d["kurulu_guc_kwp"] for d in dil if d["bas"] == dn["bas"]), 1),
                         "installed_kwp_at_end": _r(sum(d["kurulu_guc_kwp"] for d in dil if d["bit"] == dn["bit"]), 1), "member_count": len({d["plant_id"] for d in dil})},
            "production": {"actual_mwh": _r(uretim), "unit": "MWh", "complete": uretim is not None and dn["tamamlandi"] and tam_olcum, "measured_hours": olcum, "expected_hours": beklenen,
                           "measurement_coverage_pct": (round(100.0 * olcum / beklenen, 1) if beklenen else None), "source": "saatlik ölçüm (geçerli nitelikli kayıtlar)"},
            "program": {"forecast_mwh": _r(tahmin), "label": ETIKET_TAHMIN, "reported_days": g.get("bildirilen_gun"), "reported_mwh": _r(g.get("bildirilen_mwh")),
                        "reported_label": "bildirilen (kullanıcının yüklediği program)"},
            "deviation": {"mwh": _r(sapma), "pct": (round(100.0 * sapma / ortak_t, 2) if sapma is not None and ortak_t else None),
                          "definition": "gerçekleşen − tahmin; yalnız ölçüm ve tahminin birlikte bulunduğu saatler", "denominator": "ortak saatlerin tahmin toplamı (MWh)",
                          "common_hours": ortak_saat, "actual_common_mwh": _r(ortak_u), "forecast_common_mwh": _r(ortak_t)},
            "risk": g.get("risk"), "coverage_test": g.get("kapsama"), "settlement": settlement,
            "rule_footnotes": [{"start": d["bas"].isoformat(), "end_exclusive": d["bit"].isoformat(), "imbalance_version": d["dengesizlik_surumu"], "v": d["v"],
                                "kupst_versions": d["kupst_surumleri"], "dsg_threshold_label": d["dsg_esik_etiketi"], "preliminary": d["on_hesap"], "rule_version": d["kural_surumu"]}
                               for d in g["dipnotlar"]],
            "daily": g.get("gunluk") or [], "missing": eksik, "visibility": g.get("yetki") or {},
            "notes": [n for n in (None if dn["tamamlandi"] else f"{dn['durum_adi']}; {dn['kapsanan_gun']} / {dn['gun']} gün kapsandı.",
                                  (None if tam_olcum or uretim is None else f"Gerçekleşen üretim yalnız ölçülen saatlerin toplamıdır ({olcum} / {beklenen} saat); eksik saatler 0 sayılmadı."),
                                  "Eksik değerler boş bırakıldı; 0 yazılmadı.", "Sentetik sınama dışında gerçek kurum belgesiyle doğrulanmadı.") if n]}
    icerik = json.dumps(blok, ensure_ascii=False, sort_keys=True, default=str)
    return {"schema_version": SEMA_SURUMU, "kind": "portfolio_monthly", "generated_at": g["uretim_zamani"], "content_sha256": hashlib.sha256(icerik.encode("utf-8")).hexdigest(),
            "portfolio": blok}


# ------------------------------------------------------------------------------------------------ şema (1.5.0)
class _M(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Period(_M):
    code: str; name: str; start: str; end_exclusive: str; days: int; months: int; status: Literal["tamamlandi", "devam_ediyor", "baslamadi"]; status_label: str
    complete: bool; covered_until_exclusive: str; covered_days: int; timezone: str


class Membership(_M):
    member: str; plant_id: str; start: str; end_exclusive: str; days: int; installed_kwp: float | None; segment: str | None; source: str | None; verification: str | None
    started_in_period: bool; ended_in_period: bool; actual_mwh: float | None; forecast_mwh: float | None; measured_hours: int | None; expected_hours: int | None
    common_hours: int | None; data_source: str | None; data_note: str | None


class Capacity(_M):
    installed_kwp_at_start: float | None; installed_kwp_at_end: float | None; member_count: int


class Production(_M):
    actual_mwh: float | None; unit: str; complete: bool; measured_hours: int; expected_hours: int; measurement_coverage_pct: float | None; source: str


class Program(_M):
    forecast_mwh: float | None; label: str; reported_days: int | None; reported_mwh: float | None; reported_label: str


class Deviation(_M):
    mwh: float | None; pct: float | None; definition: str; denominator: str; common_hours: int; actual_common_mwh: float | None; forecast_common_mwh: float | None


class Preliminary(_M):
    label: str; note: str; period: dict; items: dict[str, float | None]


class Totals(_M):
    amount_tl: float | None; note: str


class Settlement(_M):
    label: str; finality: str; finality_label: str; items: dict[str, float | None]; preliminary: Preliminary | None; totals: Totals; sign: str; contract: dict | None
    method: str | None; calculation_status: str | None; price_source: dict | None; revision: dict; documents: list[dict]; calendar: dict | None


class Footnote(_M):
    start: str; end_exclusive: str; imbalance_version: str; v: float | None; kupst_versions: list[str]; dsg_threshold_label: str; preliminary: bool; rule_version: str


class Missing(_M):
    field: str; member: str | None; reason: str


class PortfolioBlock(_M):
    id: str; name: str; type: str; period: Period; membership_timeline: list[Membership]; capacity: Capacity; production: Production; program: Program; deviation: Deviation
    risk: dict | None; coverage_test: dict | None; settlement: Settlement | None; rule_footnotes: list[Footnote]; daily: list[dict]; missing: list[Missing]; visibility: dict
    notes: list[str]


class PortfolioReport(_M):
    schema_version: Literal["1.5.0"]; kind: Literal["portfolio_monthly"]; generated_at: str; content_sha256: str; portfolio: PortfolioBlock


def sema_dogrula(rapor: dict) -> PortfolioReport:
    return PortfolioReport.model_validate(rapor)


# ------------------------------------------------------------------------------------------------ biçimler (aynı sözlükten)
def tr_sayi(v, n=2) -> str:
    if v is None:
        return ""
    s = f"{float(v):,.{n}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def _tr_gun(v: str) -> str:
    d = date.fromisoformat(v[:10])
    return f"{d.day:02d}.{d.month:02d}.{d.year}"


def _ust(r: dict) -> list[str]:
    b = r["portfolio"]; p = b["period"]
    return [f"Portföy: {b['name']}", f"Dönem: {p['name']} ({_tr_gun(p['start'])} – bitiş hariç {_tr_gun(p['end_exclusive'])}; {p['timezone']})", f"Durum: {p['status_label']}",
            f"Şema {r['schema_version']}; içerik özeti {r['content_sha256'][:16]}; üretim zamanı {r['generated_at']}", "Birimler: enerji MWh, güç kWp, tutar TL (borç −, alacak +)"]


def _tablolar(r: dict) -> list[dict]:
    b = r["portfolio"]; s = b["settlement"]
    t = [{"ad": "Özet", "basliklar": ["Kalem", "Değer", "Birim", "Açıklama"], "satirlar": [
            ["Gerçekleşen üretim", b["production"]["actual_mwh"], "MWh", b["production"]["source"]], ["Tahmin", b["program"]["forecast_mwh"], "MWh", b["program"]["label"]],
            ["Bildirilen program", b["program"]["reported_mwh"], "MWh", f"{b['program']['reported_days'] or 0} gün için yüklendi"],
            ["Sapma", b["deviation"]["mwh"], "MWh", f"{b['deviation']['definition']} ({b['deviation']['common_hours']} saat)"],
            ["Sapma oranı", b["deviation"]["pct"], "%", "payda: " + b["deviation"]["denominator"]],
            ["Ölçüm kapsaması", b["production"]["measurement_coverage_pct"], "%", f"{b['production']['measured_hours']} / {b['production']['expected_hours']} saat"],
            ["Kurulu güç (dönem başı)", b["capacity"]["installed_kwp_at_start"], "kWp", ""], ["Kurulu güç (dönem sonu)", b["capacity"]["installed_kwp_at_end"], "kWp", ""]]},
         {"ad": "Üyelik zaman çizgisi", "basliklar": ["Üye", "Başlangıç", "Bitiş (hariç)", "Gün", "Kurulu güç kWp", "Gerçekleşen MWh", "Tahmin MWh", "Ölçüm saati", "Veri notu"],
          "satirlar": [[m["member"], _tr_gun(m["start"]), _tr_gun(m["end_exclusive"]), m["days"], m["installed_kwp"], m["actual_mwh"], m["forecast_mwh"], m["measured_hours"],
                        m["data_note"] or ""] for m in b["membership_timeline"]]},
         {"ad": "Kural dipnotları", "basliklar": ["Başlangıç", "Bitiş (hariç)", "Dengesizlik sürümü", "V", "KÜPST sürümü", "DSG eşiği", "Ön hesap"],
          "satirlar": [[_tr_gun(f["start"]), _tr_gun(f["end_exclusive"]), f["imbalance_version"], f["v"], ", ".join(f["kupst_versions"]), f["dsg_threshold_label"],
                        "evet" if f["preliminary"] else "hayır"] for f in b["rule_footnotes"]]}]
    if s is not None:
        kalem_ad = {"netting_group_tl": "Grup netleşmesi", "individual_imbalance_tl": "Bireysel dengesizlik", "netting_difference_tl": "Netleşme farkı", "charges_kupst_tl": "KÜPST (masraf)"}
        kaynak = s["preliminary"]["items"] if s["preliminary"] else s["items"]
        t.append({"ad": "Netleşme ve masraf", "basliklar": ["Kalem", "Tutar TL", "Nitelik"],
                  "satirlar": [[kalem_ad[k], v, s["label"]] for k, v in kaynak.items()] + [["Rapor toplamı", s["totals"]["amount_tl"], s["totals"]["note"]],
                                                                                          ["Kesinlik", None, s["finality_label"]],
                                                                                          ["Revizyon", s["revision"].get("no"), s["revision"].get("reason") or ""],
                                                                                          ["Sözleşme niteliği", None, (s["contract"] or {}).get("dogrulama") or "sözleşme kaydı yok"],
                                                                                          ["Dağıtım yöntemi", None, s["method"] or ""]]})
    if b["daily"]:
        t.append({"ad": "Günlük", "basliklar": ["Gün", "Gerçekleşen MWh", "Tahmin MWh", "Sapma MWh"],
                  "satirlar": [[_tr_gun(x["day"]), x["actual_mwh"], x["forecast_mwh"], x["deviation_mwh"]] for x in b["daily"]]})
    t.append({"ad": "Eksikler", "basliklar": ["Alan", "Üye", "Neden"], "satirlar": [[m["field"], m["member"] or "", m["reason"]] for m in b["missing"]]})
    return t


def rapor_json(r: dict) -> bytes:
    return json.dumps(r, ensure_ascii=False, indent=1, default=str).encode("utf-8")


def rapor_xlsx(r: dict) -> bytes:
    ust = _ust(r) + r["portfolio"]["notes"]
    return p6_cikti.xlsx([{**t, "ust": ust if i == 0 else [t["ad"]]} for i, t in enumerate(_tablolar(r))], f"Portföy aylık raporu {r['portfolio']['period']['code']}")


def rapor_pdf(r: dict) -> bytes:
    def h(v):
        return tr_sayi(v, 3 if isinstance(v, float) and abs(v) < 1000 else 2) if isinstance(v, float) else v
    bol = [{"baslik": t["ad"], "basliklar": t["basliklar"], "satirlar": [[h(x) for x in s] for s in t["satirlar"]]} for t in _tablolar(r)]
    return p6_cikti.pdf("Portföy aylık raporu", _ust(r), bol, r["portfolio"]["notes"])
