"""P6 V2 — 6.8 toplayıcı ↔ santral sahibi erişim izni (servis).

Model: tek satır (`p6_erisim_izni`) iki tarafça görülür (RLS: talep eden VEYA veri sahibi kuruluş). Geçişler hem burada (`p6_erisim.islem_karari`) hem
DB tetikleyicisinde denetlenir. Başka kuruluşun verisi YALNIZ `oku` ile, her çağrıda `kapi`dan geçerek okunur: izin satırı her seferinde DB'den yeniden
okunur (önbellekten karar verilmez), karar denetim izine yazılır, okuma düşük yetkili uygulama rolüyle (RLS açık) ve yalnız onaydaki tek santral için,
izin verilen alan ve gün aralığında yapılır. Ayrıcalıklı (RLS'siz) bağlam, genel tablo okuması ve kuruluşlar arası birleşik sorgu yoktur.
Kuruluşlar arası erişim ayarı (`PVQ_P6_KURULUSLAR_ARASI`) kapalıyken talep açılamaz ve hiçbir izin okuma sağlamaz.

Kimlik eşleme: talepte yazılan e-postadan veri sahibi kuruluş, mevcut paylaşım altyapısının kimlik araması (`paylasim_service.hedef_bul`) ile bulunur;
sonuç talep edene söylenmez (adres bir kuruluşa ait olsa da olmasa da yanıt aynıdır) ve tam adres saklanmaz."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pandas as pd
from sqlalchemy import text

from pvquant.db import tenant_baglami
from pvquant.ext.platform import p6_erisim as pe
from pvquant.services import p6_ayar
from pvquant.zaman import PIYASA_TZ  # tek tanım: pvquant.zaman (saat dilimi bekçisi, v2.599)

SUTUNLAR = ("id, tenant_id, kaynak_tenant_id, hedef_portfoy_id, hedef_plant_id, kaynak_plant_id, kaynak_iletisim_maske, hedef_kurulus_adi, hedef_portfoy_adi, veri_bas, "
            "santral_tanimi, amac, alanlar, gecerli_bas, gecerli_bit, durum, kurum_kaydi, kurum_kaydi_notu, talep_eden_id, talep_zamani, karar_veren_id, karar_zamani, "
            "karar_notu, kapatan_id, kapanma_zamani, surum")


class ErisimHatasi(ValueError):
    """Doğrulama hatası (API 422)."""


class ErisimReddi(PermissionError):
    """Yetki reddi (API 403). `neden` makinece okunur koddur."""
    def __init__(self, neden: str, metin: str | None = None):
        super().__init__(metin or pe.NEDEN.get(neden, neden))
        self.neden = neden


class ErisimDurumHatasi(RuntimeError):
    """Durum çakışması (API 409)."""


class ErisimYok(LookupError):
    """Kayıt yok ya da bu kuruluşa görünmüyor (API 404)."""


def bugun(gun: date | None = None) -> date:
    return gun or pd.Timestamp.now(tz=PIYASA_TZ).date()


def _satir(r) -> dict:
    d = dict(r._mapping)
    for k in ("id", "tenant_id", "kaynak_tenant_id", "hedef_portfoy_id", "hedef_plant_id", "kaynak_plant_id", "talep_eden_id", "karar_veren_id", "kapatan_id"):
        if d.get(k) is not None:
            d[k] = str(d[k])
    d["alanlar"] = list(d.get("alanlar") or [])
    return d


def _aktor(aktor: dict | None) -> tuple[str, str]:
    if not aktor or not aktor.get("sub"):
        raise ErisimReddi("rol_yetersiz", "Bu işlem oturum açmış bir kullanıcı ister.")
    return str(aktor["sub"]), str(aktor.get("role") or "")


def _denetle(s, tenant_id, izin: dict | None, aktor_id: str | None, rol: str | None, eylem: str, sonuc: bool, alan: str | None = None, neden: str | None = None) -> None:
    """Yalnız ekleme denetim izi: kim, hangi izin, hangi eylem/alan, sonuç ve neden kodu. İçerik, sır, belge ya da kişisel veri yazılmaz."""
    s.execute(text("INSERT INTO p6_erisim_denetim(tenant_id, izin_id, kaynak_tenant_id, hedef_tenant_id, aktor_id, aktor_rol, eylem, alan, sonuc, neden) "
                   "VALUES(CAST(:t AS uuid), CAST(:i AS uuid), CAST(:k AS uuid), CAST(:h AS uuid), :a, :r, :e, :al, :s, :n)"),
              {"t": str(tenant_id), "i": (izin or {}).get("id"), "k": (izin or {}).get("kaynak_tenant_id"), "h": (izin or {}).get("tenant_id"),
               "a": aktor_id, "r": rol, "e": eylem, "al": alan, "s": "izin" if sonuc else "ret", "n": neden})


def _izin_oku(s, izin_id: str) -> dict | None:
    r = s.execute(text(f"SELECT {SUTUNLAR} FROM p6_erisim_izni WHERE id = CAST(:i AS uuid)"), {"i": str(izin_id)}).first()
    return _satir(r) if r else None


def _uyelik_gecerli(s, izin: dict, gun: date) -> bool:
    """Hedef santralin, hedef portföyde o gün geçerli VE iki yöneticiyle onaylanmış üyeliği var mı (bekleyen kayıt doğrulanmış sayılmaz)."""
    if not izin.get("hedef_plant_id"):
        return False
    r = s.execute(text("SELECT 1 FROM portfoy_uyelik WHERE portfoy_id = CAST(:p AS uuid) AND plant_id = CAST(:pl AS uuid) AND gecerli_bas <= :g "
                       "AND COALESCE(gecerli_bit, DATE '9999-12-31') > :g AND onay_durumu = 'onaylandi' LIMIT 1"),
                  {"p": izin["hedef_portfoy_id"], "pl": izin["hedef_plant_id"], "g": gun}).first()
    return r is not None


# ------------------------------------------------------------------------------------------------ talep ve kararlar
def talep_ac(tenant_id, aktor: dict, portfoy_id: str, *, kaynak_eposta: str, santral_tanimi: str, amac: str, alanlar, gecerli_bas, gecerli_bit,
             hedef_plant_id: str, gun: date | None = None) -> dict:
    """Toplayıcı (talep eden) kuruluş adına bekleyen izin talebi açar. Aynı portföy + santral için açık (bekleyen/onaylı) talep varsa onu döndürür (çoğaltmaz)."""
    aid, rol = _aktor(aktor)
    if rol not in ("editor", "admin"):
        raise ErisimReddi("rol_yetersiz", "Erişim talebini editör ya da yönetici açar.")
    if not p6_ayar.kuruluslar_arasi_acik():
        raise ErisimReddi("kuruluslar_arasi_kapali")
    g = bugun(gun)
    try:
        maske = pe.eposta_maske(kaynak_eposta)
        v = pe.talep_dogrula(amac=amac, alanlar=alanlar, gecerli_bas=gecerli_bas, gecerli_bit=gecerli_bit, santral_tanimi=santral_tanimi, bugun=g)
    except pe.TalepHatasi as e:
        raise ErisimHatasi(str(e)) from None
    if not hedef_plant_id:
        raise ErisimHatasi("Talebi, portföyünüzdeki santral kaydına bağlayın; üyelik bu kayıt üzerinden doğrulanır.")
    from pvquant.services import paylasim_service
    hedef = paylasim_service.hedef_bul(kaynak_eposta)          # yalnız kimlik eşleme; sonuç yanıta yazılmaz
    kaynak_tid = hedef["tenant_id"] if hedef and hedef["tenant_id"] != str(tenant_id) else None
    if hedef and hedef["tenant_id"] == str(tenant_id):
        raise ErisimHatasi("Bu adres kendi kuruluşunuza ait; kendi santraliniz için erişim izni gerekmez.")
    with tenant_baglami(tenant_id, aid) as s:
        p = s.execute(text("SELECT ad, tur FROM portfoy WHERE id = CAST(:p AS uuid)"), {"p": str(portfoy_id)}).first()
        if p is None:
            raise ErisimYok("portföy bulunamadı")
        if p.tur not in ("toplayici", "dsg"):
            raise ErisimHatasi("Erişim talebi yalnız toplayıcı ve DSG portföyünde açılır; analitik portföy başka kuruluşun verisini okumaz.")
        pl = s.execute(text("SELECT 1 FROM plants WHERE id = CAST(:i AS uuid)"), {"i": str(hedef_plant_id)}).first()
        if pl is None:
            raise ErisimHatasi("Seçilen santral kaydı kuruluşunuzda yok.")
        mevcut = s.execute(text(f"SELECT {SUTUNLAR} FROM p6_erisim_izni WHERE tenant_id = CAST(:t AS uuid) AND hedef_portfoy_id = CAST(:p AS uuid) "
                                "AND hedef_plant_id = CAST(:pl AS uuid) AND durum IN ('bekliyor','onaylandi')"),
                           {"t": str(tenant_id), "p": str(portfoy_id), "pl": str(hedef_plant_id)}).first()
        if mevcut is not None:
            return {**pe.gorunum(_satir(mevcut), str(tenant_id), g), "mevcut": True}
        kad = s.execute(text("SELECT name FROM tenants WHERE id = CAST(:t AS uuid)"), {"t": str(tenant_id)}).scalar() or "Kuruluş"
        r = s.execute(text(
            "INSERT INTO p6_erisim_izni(tenant_id, kaynak_tenant_id, hedef_portfoy_id, hedef_plant_id, kaynak_iletisim_maske, hedef_kurulus_adi, hedef_portfoy_adi, "
            "santral_tanimi, amac, alanlar, gecerli_bas, gecerli_bit, talep_eden_id) VALUES(CAST(:t AS uuid), CAST(:k AS uuid), CAST(:p AS uuid), CAST(:pl AS uuid), "
            f":m, :ka, :pa, :st, :am, CAST(:al AS text[]), :b, :e, CAST(:a AS uuid)) RETURNING {SUTUNLAR}"),
            {"t": str(tenant_id), "k": kaynak_tid, "p": str(portfoy_id), "pl": str(hedef_plant_id), "m": maske, "ka": str(kad)[:200], "pa": str(p.ad)[:200],
             "st": v["santral_tanimi"], "am": v["amac"], "al": v["alanlar"], "b": v["gecerli_bas"], "e": v["gecerli_bit"], "a": aid}).first()
        izin = _satir(r)
        _denetle(s, tenant_id, izin, aid, rol, "talep", True)
    return {**pe.gorunum(izin, str(tenant_id), g), "mevcut": False}


def _gecis(tenant_id, aktor: dict, izin_id: str, islem: str, guncelle: str, prm: dict, eylem: str) -> dict:
    aid, rol = _aktor(aktor)
    from sqlalchemy.exc import DBAPIError
    try:
        with tenant_baglami(tenant_id, aid) as s:
            izin = _izin_oku(s, izin_id)
            if izin is None:
                raise ErisimYok("izin bulunamadı")
            k = pe.islem_karari(izin, islem=islem, kiraci=str(tenant_id), rol=rol)
            if not k["izin"]:
                if k["neden"] == "durum":
                    raise ErisimDurumHatasi(k["metin"])
                raise ErisimReddi(k["neden"], k["metin"])
            r = s.execute(text(f"UPDATE p6_erisim_izni SET {guncelle} WHERE id = CAST(:i AS uuid) AND surum = :sv RETURNING {SUTUNLAR}"),
                          {**prm, "i": str(izin_id), "sv": izin["surum"]}).first()
            if r is None:
                raise ErisimDurumHatasi("İzin bu sırada değişti; sayfayı yenileyip yeniden deneyin.")
            yeni = _satir(r)
            _denetle(s, tenant_id, yeni, aid, rol, eylem, True)
    except DBAPIError as e:   # tetikleyici ikinci savunma hattı: taraf/geçiş ihlali
        m = str(getattr(e, "orig", e))
        if "insufficient_privilege" in type(getattr(e, "orig", e)).__name__.lower() or "yalnız" in m:
            raise ErisimReddi("taraf_degil", m.split("\n")[0]) from None
        raise ErisimHatasi(m.split("\n")[0]) from None
    return pe.gorunum(yeni, str(tenant_id), bugun())


def karar_ver(tenant_id, aktor: dict, izin_id: str, karar: str, *, kaynak_plant_id: str | None = None, veri_bas=None, not_: str | None = None) -> dict:
    """Santral sahibinin yöneticisi talebi onaylar ya da reddeder. Onayda kendi santralini bağlar ve okunabilecek en eski veri gününü seçebilir."""
    if karar not in ("onaylandi", "reddedildi"):
        raise ErisimHatasi("karar onaylandi ya da reddedildi olmalı")
    n = (not_ or "").strip()[:300] or None
    if karar == "reddedildi":
        return _gecis(tenant_id, aktor, izin_id, "ret", "durum = 'reddedildi', karar_notu = :n", {"n": n}, "ret")
    if not kaynak_plant_id:
        raise ErisimHatasi("Onay için kendi santralinizi seçin.")
    vb = None
    if veri_bas not in (None, ""):
        try:
            vb = veri_bas if isinstance(veri_bas, date) else date.fromisoformat(str(veri_bas))
        except ValueError:
            raise ErisimHatasi("Veri başlangıcı YYYY-AA-GG biçiminde olmalı.") from None
    return _gecis(tenant_id, aktor, izin_id, "onay", "durum = 'onaylandi', kaynak_plant_id = CAST(:pl AS uuid), veri_bas = :vb, karar_notu = :n",
                  {"pl": str(kaynak_plant_id), "vb": vb, "n": n}, "onay")


def geri_cek(tenant_id, aktor: dict, izin_id: str) -> dict:
    return _gecis(tenant_id, aktor, izin_id, "geri_cek", "durum = 'geri_cekildi'", {}, "geri_cekme")


def iptal_et(tenant_id, aktor: dict, izin_id: str) -> dict:
    """Onaylı izni taraflardan birinin yöneticisi iptal eder; iptalden sonraki ilk okuma, indirme, önbellek isabeti ve teslim reddedilir."""
    return _gecis(tenant_id, aktor, izin_id, "iptal", "durum = 'iptal'", {}, "iptal")


def daralt(tenant_id, aktor: dict, izin_id: str, *, alanlar=None, gecerli_bit=None) -> dict:
    """Sahip, izni yalnız DARALTIR: alan çıkarır ya da bitişi öne çeker. Genişletme yeni taleptir."""
    parca, prm = [], {}
    if alanlar is not None:
        al = sorted({str(x) for x in alanlar})
        if not al or not set(al) <= set(pe.ALANLAR):
            raise ErisimHatasi("En az bir geçerli alan kalmalı; hepsini kaldırmak için izni iptal edin.")
        parca.append("alanlar = CAST(:al AS text[])"); prm["al"] = al
    if gecerli_bit not in (None, ""):
        try:
            prm["e"] = gecerli_bit if isinstance(gecerli_bit, date) else date.fromisoformat(str(gecerli_bit))
        except ValueError:
            raise ErisimHatasi("Bitiş günü YYYY-AA-GG biçiminde olmalı.") from None
        parca.append("gecerli_bit = :e")
    if not parca:
        raise ErisimHatasi("Daraltılacak alan ya da yeni bitiş günü verin.")
    return _gecis(tenant_id, aktor, izin_id, "daralt", ", ".join(parca), prm, "daraltma")


def kurum_kaydi_yaz(tenant_id, aktor: dict, izin_id: str, kurum_kaydi: str, not_: str | None = None) -> dict:
    """Kurum (EPYS/TPYS) kaydına ilişkin BEYAN — PVQuant izninden ayrı durumdur; PVQuant kurum sistemini görmez ve doğrulamaz."""
    if kurum_kaydi not in pe.KURUM_KAYDI_AD:
        raise ErisimHatasi("kurum kaydı: " + " | ".join(pe.KURUM_KAYDI_AD))
    return _gecis(tenant_id, aktor, izin_id, "kurum_kaydi", "kurum_kaydi = :kk, kurum_kaydi_notu = :n", {"kk": kurum_kaydi, "n": (not_ or "").strip()[:300] or None},
                  "kurum_kaydi")


# ------------------------------------------------------------------------------------------------ listeler
def giden(tenant_id, portfoy_id: str | None = None, gun: date | None = None) -> list[dict]:
    """Talep eden kuruluşun açtığı izinler (portföye göre)."""
    g = bugun(gun)
    with tenant_baglami(tenant_id) as s:
        q = f"SELECT {SUTUNLAR} FROM p6_erisim_izni WHERE tenant_id = CAST(:t AS uuid)"
        prm = {"t": str(tenant_id)}
        if portfoy_id:
            q += " AND hedef_portfoy_id = CAST(:p AS uuid)"; prm["p"] = str(portfoy_id)
        rows = s.execute(text(q + " ORDER BY talep_zamani DESC"), prm).fetchall()
    return [pe.gorunum(_satir(r), str(tenant_id), g) for r in rows]


def gelen(tenant_id, gun: date | None = None) -> list[dict]:
    """Veri sahibi kuruluşa gelen talepler ve verdiği izinler."""
    g = bugun(gun)
    with tenant_baglami(tenant_id) as s:
        rows = s.execute(text(f"SELECT {SUTUNLAR} FROM p6_erisim_izni WHERE kaynak_tenant_id = CAST(:t AS uuid) ORDER BY talep_zamani DESC"), {"t": str(tenant_id)}).fetchall()
    return [pe.gorunum(_satir(r), str(tenant_id), g) for r in rows]


def gecmis(tenant_id, izin_id: str, n: int = 100) -> list[dict]:
    """İznin denetim geçmişi (iki taraf da görür): eylem, alan, sonuç, neden kodu, zaman ve aktörün rolü. Karşı tarafın kullanıcı kimliği gösterilmez."""
    with tenant_baglami(tenant_id) as s:
        if _izin_oku(s, izin_id) is None:
            raise ErisimYok("izin bulunamadı")
        rows = s.execute(text("SELECT tenant_id, aktor_id, aktor_rol, eylem, alan, sonuc, neden, zaman FROM p6_erisim_denetim WHERE izin_id = CAST(:i AS uuid) "
                              "ORDER BY zaman DESC, id DESC LIMIT :n"), {"i": str(izin_id), "n": max(1, min(int(n), 500))}).fetchall()
    return [{"eylem": r.eylem, "alan": r.alan, "sonuc": r.sonuc, "neden": r.neden, "neden_metni": pe.NEDEN.get(r.neden) if r.neden else None,
             "zaman": r.zaman.isoformat(), "aktor_rol": r.aktor_rol, "taraf": "siz" if str(r.tenant_id) == str(tenant_id) else "karsi_taraf",
             "aktor_id": (r.aktor_id if str(r.tenant_id) == str(tenant_id) else None)} for r in rows]


# ------------------------------------------------------------------------------------------------ kapı ve okuma
def kapi(tenant_id, aktor: dict | None, izin_id: str, alan: str, eylem: str = "okuma", *, gun: date | None = None, veri_bas: date | None = None,
         veri_bit: date | None = None, dis_anahtar: bool = False) -> dict:
    """HER okuma, indirme, önbellek isabeti ve teslimden önce çağrılır. İzin satırını DB'den yeniden okur, kararı denetim izine yazar.
    İzinliyse {"izin": satır, "veri_bas", "veri_bit"} döner; değilse ErisimReddi(neden)."""
    aid = str((aktor or {}).get("sub") or "") or None
    rol = str((aktor or {}).get("role") or "")
    g = bugun(gun)
    with tenant_baglami(tenant_id) as s:
        izin = _izin_oku(s, izin_id)
        if izin is not None and pe.taraf(izin, str(tenant_id)) is None:
            izin = None
        uy = _uyelik_gecerli(s, izin, g) if izin and str(izin["tenant_id"]) == str(tenant_id) else False
        k = pe.karar(izin, alan=alan, gun=g, kiraci=str(tenant_id), rol=rol, kuruluslar_arasi=p6_ayar.kuruluslar_arasi_acik(), uyelik_gecerli=uy,
                     veri_bas=veri_bas, veri_bit=veri_bit, dis_anahtar=dis_anahtar)
        _denetle(s, tenant_id, izin, aid, rol or None, eylem, k["izin"], alan, k["neden"])
    if not k["izin"]:
        raise ErisimReddi(k["neden"], k["metin"])
    return {"izin": izin, "veri_bas": k["veri_bas"], "veri_bit": k["veri_bit"]}


def _utc(gun: date, tz: str) -> datetime:
    return pd.Timestamp(gun, tz=tz).tz_convert("UTC").to_pydatetime()


def oku(tenant_id, aktor: dict, izin_id: str, alan: str, bas=None, bit=None, *, eylem: str = "okuma", gun: date | None = None) -> dict:
    """Onaylı izinle veri sahibinin TEK santralinden tek alan okur. Kapı her çağrıda yeniden işler. Eksik saat 0 yazılmaz (satır yoktur).
    Dönen sözlükte kaynak kuruluşun kimliği, santral adı ve izinde olmayan alan bulunmaz."""
    def _g(v):
        if v in (None, ""):
            return None
        return v if isinstance(v, date) else date.fromisoformat(str(v)[:10])
    try:
        ib, ie = _g(bas), _g(bit)
    except ValueError:
        raise ErisimHatasi("bas ve bit YYYY-AA-GG olmalı") from None
    k = kapi(tenant_id, aktor, izin_id, alan, eylem, gun=gun, veri_bas=ib, veri_bit=ie)
    izin = k["izin"]; vb, ve = k["veri_bas"], k["veri_bit"]
    kt, kp = izin["kaynak_tenant_id"], izin["kaynak_plant_id"]
    ust = {"izin_id": izin["id"], "izin_surumu": izin["surum"], "alan": alan, "alan_adi": pe.ALAN_AD[alan], "santral_tanimi": izin["santral_tanimi"],
           "veri_bas": vb.isoformat() if vb else None, "veri_bit": ve.isoformat() if ve else None, "kaynak": "santral sahibinin PVQuant kaydı (erişim izniyle)",
           "saat_dilimi": PIYASA_TZ, "okuma_zamani": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    with tenant_baglami(kt) as s:   # düşük yetkili rol + RLS: yalnız veri sahibinin satırları; tek santral, tek alan
        pl = s.execute(text("SELECT id, capacity_kwp, ac_limit_kw, tz FROM plants WHERE id = CAST(:p AS uuid)"), {"p": kp}).first()
        if pl is None:
            raise ErisimReddi("kaynak_santral_yok")
        tz = pl.tz or PIYASA_TZ
        if alan == "kunye":
            return {**ust, "birim": "kW", "kunye": {"kurulu_guc_kwp": (float(pl.capacity_kwp) if pl.capacity_kwp is not None else None),
                                                    "ac_siniri_kw": (float(pl.ac_limit_kw) if pl.ac_limit_kw is not None else None), "saat_dilimi": tz}}
        b = _utc(vb, tz); e = _utc(ve, tz) if ve else _utc(bugun(gun) + timedelta(days=3), tz)
        if alan == "olcum":
            rows = s.execute(text("SELECT ts_utc, energy_kwh, flag FROM scada_hourly WHERE plant_id = CAST(:p AS uuid) AND ts_utc >= :b AND ts_utc < :e ORDER BY ts_utc"),
                             {"p": kp, "b": b, "e": e}).fetchall()
            return {**ust, "birim": "kWh", "satir": len(rows),
                    "satirlar": [{"ts_utc": r.ts_utc.isoformat(), "enerji_kwh": (float(r.energy_kwh) if r.energy_kwh is not None else None), "nitelik": r.flag} for r in rows],
                    "not": "Eksik saat satır olarak yer almaz; 0 yazılmaz."}
    # tahmin: her teslim saati için o saate ait SON yayın (geriye bakışlı ve elle girilmiş koşular hariç) — yine veri sahibinin bağlamında
    df, yayin = son_yayin_tahmini(kt, kp, b, e)
    satirlar = [] if df is None else [{"ts_utc": t.isoformat(), "p50_kw": _f(r.p50), "p10_kw": _f(r.p10), "p90_kw": _f(r.p90)} for t, r in df.iterrows()]
    return {**ust, "birim": "kW", "satir": len(satirlar), "satirlar": satirlar, "yayin_zamani": yayin,
            "not": "Her saat için o saate ait son yayın. Tahmin olmayan saat satır olarak yer almaz; 0 yazılmaz."}


def son_yayin_tahmini(tenant_id, plant_id: str, bas: datetime, bit: datetime):
    """[bas, bit) için saat başına son yayın (indeks ts_utc; p50/p10/p90 kW) ve en yeni yayın zamanı. Tahmin yoksa (None, None).
    Mevcut okuma yolu (`bagimsiz_dogrulama_service.tahmin_oku`) ve aynı dışlama kuralları (geriye bakışlı koşu, elle etiket) kullanılır."""
    from pvquant.services import bagimsiz_dogrulama_service as bd
    from pvquant.services import karne_kurali as kk
    df, _ = bd.tahmin_oku(tenant_id, plant_id, bas, bit)
    if df is None or df.empty:
        return None, None
    df["ts_utc"] = pd.to_datetime(df["ts_utc"], utc=True); df["run_at"] = pd.to_datetime(df["run_at"], utc=True)
    d = df[~kk.geriye_bakisli(df)]
    d = d[d["etiket"].fillna("") != kk.ETIKET_ELLE]
    if d.empty:
        return None, None
    d = d.sort_values(["ts_utc", "run_at"]).drop_duplicates("ts_utc", keep="last").set_index("ts_utc").sort_index()
    out = pd.DataFrame({"p50": pd.to_numeric(d["p50_kw"], errors="coerce"), "p10": pd.to_numeric(d["p10_kw"], errors="coerce"), "p90": pd.to_numeric(d["p90_kw"], errors="coerce")})
    return out, d["run_at"].max().isoformat(timespec="minutes")


def _f(v):
    return None if v is None or pd.isna(v) else float(v)


def csv_yaz(veri: dict) -> str:
    """`oku` çıktısının CSV hâli (indirme). Başlıkta alan, birim ve izin sürümü; içerik yalnız izinli alan."""
    alan = veri["alan"]
    bas = f"# PVQuant erişim izni {veri['izin_id']} (sürüm {veri['izin_surumu']}) — {veri['alan_adi']} — {veri['santral_tanimi']} — birim {veri['birim']} — zaman UTC\n"
    if alan == "kunye":
        k = veri["kunye"]
        return bas + "alan,deger\n" + "".join(f"{a},{'' if v is None else v}\n" for a, v in k.items())
    if alan == "olcum":
        return bas + "ts_utc,enerji_kwh,nitelik\n" + "".join(f"{r['ts_utc']},{'' if r['enerji_kwh'] is None else r['enerji_kwh']},{r['nitelik'] or ''}\n" for r in veri["satirlar"])
    return bas + "ts_utc,p50_kw,p10_kw,p90_kw\n" + "".join(
        f"{r['ts_utc']},{'' if r['p50_kw'] is None else r['p50_kw']},{'' if r['p10_kw'] is None else r['p10_kw']},{'' if r['p90_kw'] is None else r['p90_kw']}\n" for r in veri["satirlar"])


def yetki_ozeti(tenant_id, portfoy_id: str, rol: str, gun: date | None = None) -> str:
    """Önbellek anahtarının `yetki` parçası: rol + bu portföydeki izinlerin kimlik:sürüm:durum listesi. İptal/daraltma sürümü artırır → eski kayıt eşleşmez."""
    g = bugun(gun)
    with tenant_baglami(tenant_id) as s:
        rows = s.execute(text("SELECT id, surum, durum, gecerli_bas, gecerli_bit FROM p6_erisim_izni WHERE tenant_id = CAST(:t AS uuid) AND hedef_portfoy_id = CAST(:p AS uuid) ORDER BY id"),
                         {"t": str(tenant_id), "p": str(portfoy_id)}).fetchall()
    parca = [f"{str(r.id)[:8]}:{r.surum}:{pe.etkin_durum({'durum': r.durum, 'gecerli_bas': r.gecerli_bas, 'gecerli_bit': r.gecerli_bit}, g)}" for r in rows]
    return f"rol={rol};ka={'1' if p6_ayar.kuruluslar_arasi_acik() else '0'};" + ",".join(parca)


def onayli_izinler(tenant_id, portfoy_id: str, gun: date | None = None) -> dict[str, dict]:
    """hedef_plant_id → izin satırı (yalnız bugün etkin ve onaylı olanlar). KARAR DEĞİLDİR: okuma yine `kapi`dan geçer."""
    g = bugun(gun)
    with tenant_baglami(tenant_id) as s:
        rows = s.execute(text(f"SELECT {SUTUNLAR} FROM p6_erisim_izni WHERE tenant_id = CAST(:t AS uuid) AND hedef_portfoy_id = CAST(:p AS uuid) AND durum = 'onaylandi'"),
                         {"t": str(tenant_id), "p": str(portfoy_id)}).fetchall()
    out = {}
    for r in rows:
        d = _satir(r)
        if d.get("hedef_plant_id") and pe.etkin_durum(d, g) == "onaylandi":
            out[d["hedef_plant_id"]] = d
    return out
