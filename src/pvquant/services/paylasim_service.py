"""v2.289 — Tablo 3.5 satır 6: kuruluşlar arası veri paylaşımı (SFA 'data sharing' kalıbı).

Bir kiracının yöneticisi, bir santralin SEÇİLİ verilerini (tahmin/karne/gerçekleşen özeti) başka bir kiracıya
(toplayıcı, danışman, alıcı kuruluş) zaman sınırlı ve izin kümeli paylaşır; istenirse santral adı takma adla gizlenir
(SFA 'anonymous' kalıbı). Hedef taraf paylaşılan veriyi YALNIZ bu servisin uçlarından okur: paylaşım satırı + süre +
izin denetiminden geçen sorgular sistem bağlamında koşar (RLS kiracı duvarı bilinçli olarak burada aşılır; kapsam bu
dosyadaki üç okuma ile sınırlıdır). Her karar paylasim_denetim'e yazılır (kaynak kiracı görür). İzin kümesi ve rol
sınırı pvquant.ext.platform.paylasim.ROL_IZIN ile aynı dildedir.
"""
from __future__ import annotations

from pvquant.zaman import PIYASA_TZ

import json
import re
from datetime import date, datetime, timezone

import pandas as pd
from pvquant.services import kalite_sozlugu as _ks   # v2.598 (F4-C): flag süzgeci tek sözlükten

PAYLASILABILIR = ("tahmin:oku", "karne:oku", "gerceklesen:oku")
# Sıra 06 (01.01.2027): paylaşımı KURAN tarafa karşı kuruluşun adı verilmez — e-posta adresinden firma adı öğrenilemesin. Yanıt ve
# liste alanları (hedef_kurulus, verilenlerde karsi_kurulus) geriye uyum için durur ve bu sabit etiketi taşır. Paylaşımı ALAN taraf,
# kendisine paylaşan kuruluşun adını görmeye devam eder (paylaşan, adını kendi eylemiyle açmıştır).
KARSI_TARAF_ETIKETI = "alıcı kuruluş"
ESLESMEDI = "paylaşım kurulamadı; adresin, paylaşım yapılabilecek başka bir kuruluşun kayıtlı kullanıcısına ait olduğunu doğrulayın"

def _bugun_piyasa() -> date:
    """Piyasa günü (Europe/Istanbul): bitiş sınırı bu güne göre; testte sahtelenebilir."""
    return pd.Timestamp.now(tz=PIYASA_TZ).date()


_BITIS_BICIM = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def bitis_dogrula(bitis: str | None, bugun: date | None = None) -> str | None:
    """K8.1 (19.12.2026, §78 P1). SAF: paylaşım bitiş tarihini DB'ye dokunmadan doğrular.
    Sözleşme (UI `paylasimSecim.dogrula` ile aynı): None/"" → süresiz (None); «YYYY-AA-GG» takvim günü; bitiş günü DÂHİL;
    `bugun` = piyasa günü (Europe/Istanbul, PIYASA_TZ) — bugün ve ileri tarih geçerli, geçmiş gün reddedilir.
    Geçersiz → ValueError (Türkçe; API 422)."""
    if bitis is None or str(bitis).strip() == "":
        return None
    b = str(bitis).strip()
    if not _BITIS_BICIM.match(b):
        raise ValueError("bitiş tarihi geçersiz; YYYY-AA-GG biçiminde bir takvim günü girin (ör. 2026-12-31)")
    try:
        g = date.fromisoformat(b)
    except ValueError:
        raise ValueError("bitiş tarihi geçersiz; takvimde olmayan bir gün (ör. 2026-02-30 ya da 13. ay)") from None
    if bugun is None:
        bugun = _bugun_piyasa()
    if g < bugun:
        raise ValueError(f"bitiş tarihi geçmişte kalamaz; bugün ({bugun.isoformat()}) ya da ileri bir gün girin")
    return b
ETIKET = {"tahmin:oku": "tahmin", "karne:oku": "karne", "gerceklesen:oku": "gerçekleşen özeti"}


def _denetle(s, kaynak_tenant, kullanici, kullanici_tenant, eylem, plant_id, sonuc, not_=""):
    from sqlalchemy import text
    s.execute(text("INSERT INTO paylasim_denetim(tenant_id,kullanici,kullanici_tenant,eylem,plant_id,sonuc,not_) "
                   "VALUES(:t,:k,:kt,:e,:p,:s,:n)"),
              {"t": kaynak_tenant, "k": kullanici, "kt": kullanici_tenant, "e": eylem, "p": plant_id, "s": "izin" if sonuc else "ret", "n": not_[:200]})


def hedef_bul(eposta: str) -> dict | None:
    """Hedef kuruluş: kullanıcı e-postasından (sistem bağlamı — yalnız kimlik eşleme, veri değil).
    Sıra 06 (01.01.2027): yalnız kiracı kimliği okunur; firma adı OKUNMAZ ve hiçbir yanıta, nota ya da ize taşınmaz."""
    from sqlalchemy import text
    from pvquant.db import sistem_baglami
    with sistem_baglami() as s:
        r = s.execute(text("SELECT tenant_id FROM users WHERE email = :e"), {"e": (eposta or "").strip().lower()}).first()
    return {"tenant_id": str(r.tenant_id)} if r else None


def paylas(tenant_id, kullanici_id, plant: dict, hedef_eposta: str, izinler: list[str], bitis: str | None, takma_ad: str | None) -> dict:
    from sqlalchemy import text
    from pvquant.db import tenant_baglami
    iz = sorted(set(izinler or []))
    if not iz or not set(iz) <= set(PAYLASILABILIR):
        raise ValueError(f"izinler: {PAYLASILABILIR}")
    bitis = bitis_dogrula(bitis)   # K8.1: geçmiş/geçersiz bitiş DB'ye (hedef_bul dâhil) ulaşmadan 422
    hedef = hedef_bul(hedef_eposta)
    if hedef is None or hedef["tenant_id"] == str(tenant_id):
        # Sıra 06: «adres kayıtlı değil» ile «adres kendi kuruluşunuzda» ayrıştırılmaz — tek, jenerik ret
        raise ValueError(ESLESMEDI)
    b = None
    if bitis:
        b = pd.Timestamp(bitis, tz=PIYASA_TZ) + pd.Timedelta(days=1)   # bitiş günü dâhil
    with tenant_baglami(tenant_id) as s:
        pid = s.execute(text(
            "INSERT INTO paylasimlar(kaynak_tenant,hedef_tenant,plant_id,izinler,takma_ad,bitis,olusturan) "
            "VALUES(:k,:h,:p,CAST(:i AS jsonb),:ta,:b,:o) RETURNING id"),
            {"k": tenant_id, "h": hedef["tenant_id"], "p": plant["id"], "i": json.dumps(iz),
             "ta": (takma_ad or "").strip()[:60] or None, "b": b.to_pydatetime() if b is not None else None, "o": kullanici_id}).scalar()
        _denetle(s, tenant_id, kullanici_id, tenant_id, "paylas", plant["id"], True, f"→ {iz}")   # Sıra 06: nota karşı kuruluşun adı yazılmaz
    return {"id": str(pid), "hedef_kurulus": KARSI_TARAF_ETIKETI, "izinler": iz}


def iptal(tenant_id, kullanici_id, paylasim_id) -> bool:
    from sqlalchemy import text
    from pvquant.db import tenant_baglami
    with tenant_baglami(tenant_id) as s:
        n = s.execute(text("UPDATE paylasimlar SET iptal=true WHERE id=:i AND kaynak_tenant=:t AND NOT iptal"),
                      {"i": paylasim_id, "t": tenant_id}).rowcount
        if n:
            _denetle(s, tenant_id, kullanici_id, tenant_id, "paylasim_iptal", None, True, str(paylasim_id))
    return n > 0


def listele(tenant_id) -> dict:
    """Verilenler + alınanlar. Sistem bağlamı + açık WHERE: RLS altında plants/tenants JOIN'i hedef tarafta
    satırı düşürür (karşı kiracının santral satırı görünmez — canlı doğrulama dersi); kapsam WHERE ile aynı
    politikaya sabitlenir (kaynak YA DA hedef = kiracı)."""
    from sqlalchemy import text
    from pvquant.db import sistem_baglami
    with sistem_baglami() as s:
        rows = s.execute(text(
            "SELECT p.id, p.kaynak_tenant, p.hedef_tenant, p.plant_id, p.izinler, p.takma_ad, p.baslangic, p.bitis, p.iptal, "
            " tk.name AS kaynak_kurulus, pl.name AS santral, pl.capacity_kwp "
            "FROM paylasimlar p JOIN tenants tk ON tk.id=p.kaynak_tenant "   # Sıra 06: hedef kuruluşun adı okunmaz (paylaşana gösterilmez)
            "JOIN plants pl ON pl.id=p.plant_id WHERE p.kaynak_tenant=:t OR p.hedef_tenant=:t ORDER BY p.created_at DESC"),
            {"t": tenant_id}).mappings().all()
    def satir(r, alinan: bool):
        ad = (r["takma_ad"] or r["santral"]) if alinan else r["santral"]
        return {"id": str(r["id"]), "santral": ad, "takma_ad": r["takma_ad"], "kapasite_kwp": (None if (alinan and r["takma_ad"]) else float(r["capacity_kwp"])),
                "karsi_kurulus": r["kaynak_kurulus"] if alinan else KARSI_TARAF_ETIKETI, "izinler": list(r["izinler"] or []),
                "bitis": r["bitis"].isoformat() if r["bitis"] else None, "iptal": bool(r["iptal"]),
                "aktif": (not r["iptal"]) and (r["bitis"] is None or pd.Timestamp(r["bitis"]) > pd.Timestamp.now(tz="UTC"))}
    return {"verilenler": [satir(r, False) for r in rows if str(r["kaynak_tenant"]) == str(tenant_id)],
            "alinanlar": [satir(r, True) for r in rows if str(r["hedef_tenant"]) == str(tenant_id)],
            "izin_secenekleri": [{"deger": i, "etiket": ETIKET[i]} for i in PAYLASILABILIR]}


def _gecerli_paylasim(hedef_tenant, paylasim_id, izin: str):
    """Sistem bağlamında paylaşım satırını doğrular; geçersizse PermissionError."""
    from sqlalchemy import text
    from pvquant.db import sistem_baglami
    with sistem_baglami() as s:
        r = s.execute(text(
            "SELECT p.*, pl.name AS santral, pl.tz, pl.capacity_kwp, pl.lat AS santral_lat, pl.lon AS santral_lon FROM paylasimlar p JOIN plants pl ON pl.id=p.plant_id WHERE p.id=:i"),
            {"i": paylasim_id}).mappings().first()
        gecerli = (r is not None and str(r["hedef_tenant"]) == str(hedef_tenant) and not r["iptal"]
                   and (r["bitis"] is None or pd.Timestamp(r["bitis"]) > pd.Timestamp.now(tz="UTC")) and izin in (r["izinler"] or []))
        if r is not None:
            _denetle(s, r["kaynak_tenant"], None, hedef_tenant, izin, r["plant_id"], gecerli, "paylasim")
    if not gecerli:
        raise PermissionError("paylaşım geçersiz, süresi dolmuş ya da izin kapsam dışı")
    return dict(r)


def paylasilan_tahmin(hedef_tenant, paylasim_id) -> dict:
    """Son koşunun günlük P10/P50/P90 toplamları (kayıt sızdırmadan: saatlik değil, günlük; ad takma adla)."""
    from pvquant.services import forecast_service
    from pvquant.services.portfoy_service import gunluk_toplamlar
    r = _gecerli_paylasim(hedef_tenant, paylasim_id, "tahmin:oku")
    df = forecast_service.son_kosu(r["kaynak_tenant"], r["plant_id"])
    ad = r["takma_ad"] or r["santral"]
    if df is None or df.empty:
        return {"santral": ad, "gunler": [], "not": "henüz tahmin üretilmedi"}
    # Paket 7 (T-10): gün kapsamı ortak yardımcıdan. Koordinat yalnız gündüz saatini belirlemek için kullanılır ve yanıta KONMAZ;
    # gündüz saati SAYILARI da paylaşılmaz (gün uzunluğu takma adlı santralın enlemini ele verir — paylaşım kapsamı değişmez).
    # Karşı tarafa yalnız «bu günün toplamı kısmi» işareti gider.
    # YH-006 (27.12.2026): karşı tarafa giden günlük aralık Tahminler ve Yarının riski ile aynı işlevden (`aralik_p10_kwh` / `aralik_p90_kwh`).
    # Eski `p10_kwh` / `p90_kwh` (saatlik kantillerin toplamı) geriye dönük uyumluluk için yanıtta kalır; ekran artık onu göstermez.
    # Kurulu güç yalnız senaryo tavanı olarak kullanılır; yanıta konması eski kurala bağlıdır (takma adda gizli).
    g = gunluk_toplamlar(df, r["tz"] or PIYASA_TZ, lat=r.get("santral_lat"), lon=r.get("santral_lon"), aralik=True, tavan_kw=r.get("capacity_kwp"))
    return {"santral": ad, "kapasite_kwp": (None if r["takma_ad"] else float(r["capacity_kwp"])),
            "gunler": [{"gun": k, "p50_kwh": v["p50_kwh"], "p10_kwh": v.get("p10_kwh"), "p90_kwh": v.get("p90_kwh"),
                        "aralik_p10_kwh": v.get("aralik_p10_kwh"), "aralik_p90_kwh": v.get("aralik_p90_kwh"), "kismi": bool(v.get("kismi"))}
                       for k, v in list(g.items())[:10]]}


def paylasilan_karne(hedef_tenant, paylasim_id) -> dict:
    """Son 30 günün 0–24 s karnesi (WMAPE/nMAE ortalamaları) — santral adı takma adla."""
    from sqlalchemy import text
    from pvquant.db import sistem_baglami
    r = _gecerli_paylasim(hedef_tenant, paylasim_id, "karne:oku")
    with sistem_baglami() as s:
        k = s.execute(text(
            "SELECT count(*) AS gun, avg(mape) AS wmape, avg(nmae) AS nmae, avg(picp80) AS picp FROM skill_daily "
            "WHERE plant_id=:p AND horizon_bucket='0-24' AND date >= current_date - 30"), {"p": r["plant_id"]}).mappings().first()
    return {"santral": r["takma_ad"] or r["santral"], "gun": int(k["gun"] or 0),
            "wmape_pct": round(float(k["wmape"]), 2) if k["wmape"] is not None else None,
            "nmae_pct": round(float(k["nmae"]), 2) if k["nmae"] is not None else None,
            "picp80": round(float(k["picp"]), 3) if k["picp"] is not None else None}


def paylasilan_gerceklesen(hedef_tenant, paylasim_id) -> dict:
    """Son 14 günün günlük gerçekleşen toplamları (kWh) — saatlik ayrıntı paylaşılmaz."""
    from sqlalchemy import text
    from pvquant.db import sistem_baglami
    r = _gecerli_paylasim(hedef_tenant, paylasim_id, "gerceklesen:oku")
    with sistem_baglami() as s:
        g = s.execute(text(
            "SELECT date_trunc('day', ts_utc AT TIME ZONE :tz)::date AS gun, round(sum(power_kw)::numeric, 0) AS kwh FROM scada_hourly "
            f"WHERE plant_id=:p AND {_ks.sql_kosulu('rapor')} AND ts_utc >= now() - interval '14 days' GROUP BY 1 ORDER BY 1"),
            {"p": r["plant_id"], "tz": r["tz"] or PIYASA_TZ}).mappings().all()
    return {"santral": r["takma_ad"] or r["santral"], "gunler": [{"gun": x["gun"].isoformat(), "kwh": float(x["kwh"])} for x in g]}


def denetim(tenant_id, n: int = 50) -> list[dict]:
    from sqlalchemy import text
    from pvquant.db import tenant_baglami
    with tenant_baglami(tenant_id) as s:
        rows = s.execute(text("SELECT zaman, eylem, plant_id, sonuc, not_, kullanici_tenant FROM paylasim_denetim ORDER BY zaman DESC LIMIT :n"),
                         {"n": n}).mappings().all()
    # Sıra 06: v2696 öncesi «paylas» notları karşı kuruluşun adını taşır («→ <ad> [izinler]»; tablo yalnız ekleme, satır düzeltilemez) —
    # okurken ad düşürülür, yalnız izin listesi kalır.
    def _not(r):
        n = r["not_"] or ""
        if r["eylem"] == "paylas" and n.startswith("→"):
            return "→ " + n[n.rfind("["):] if "[" in n else "→"
        return n
    return [{"zaman": r["zaman"].isoformat(), "eylem": r["eylem"], "sonuc": r["sonuc"], "not": _not(r)} for r in rows]
