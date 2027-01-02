"""P6 V2 6.6 — portföy bildirimleri: tarama, tekilleme, ilk/son görülme, kanıtlı düzelme, panel listesi ve dâhilî bilgi kararı.

  • YALNIZ sentetik test profilinde (`PVQ_P6_SENTETIK_PROFIL=1`): kapalıyken tarama hiçbir satır yazmaz, liste boştur.
  • Tarama istek üzerine çalışır (uç ya da çağrı); YENİ ZAMANLANMIŞ İŞ EKLENMEDİ. Tek santral akışına sorgu eklenmez.
  • D13 izleme/uyarı yolu, tekilleme anahtarları ve e-posta akışı OKUNMAZ ve DEĞİŞMEZ; bu modül kendi tablosuna (p6_bildirim) yazar.
  • E-posta taşıyıcısı ürün tarafında BAĞLI DEĞİLDİR (`TASIYICI = None`): gerçek e-posta bu pakette gönderilmez. Testte sahte alıcı verilir.
  • Aynı olay yeniden taranınca yeni satır ve yeni ileti oluşmaz (anahtar benzersizdir); düzelme yalnız kanıtla yazılır.
  • Dâhilî bilgi bildirimi yalnız yöneticiye görünür; karar kullanıcıdadır, kayıt kendiliğinden kapanmaz."""
from __future__ import annotations

import json
import logging
import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import text

from pvquant.db import tenant_baglami
from pvquant.ext.platform import p6_bildirim as pb
from pvquant.ext.platform import p6_saatler as ps
from pvquant.services import p6_ayar, p6_saat_service
from pvquant.services import portfoy_varlik_service as pv

log = logging.getLogger(__name__)
TASIYICI = None          # (kime, konu, gövde) -> bool. Ürün tarafında bilinçli olarak bağlı değil; gerçek e-posta bağlamak ayrı karardır.
SINAV_AZAMI_YAS_SAAT = 36.0
OLAY_PENCERE_GUN = 30
KAPALI_NOTU = "Portföy bildirimleri aday kurallardır ve yalnız sentetik test profilinde etkindir; bu kurulumda kapalı."


class BildirimYok(LookupError):
    pass


class BildirimYetki(PermissionError):
    pass


class BildirimCakisma(RuntimeError):
    pass


def _simdi(simdi: datetime | None) -> datetime:
    n = simdi or datetime.now(timezone.utc)
    return n if n.tzinfo is not None else n.replace(tzinfo=ps.IST)


def _portfoy(tenant_id, portfoy_id) -> dict:
    with tenant_baglami(tenant_id) as s:
        r = s.execute(text("SELECT id, ad, tur FROM portfoy WHERE id = CAST(:p AS uuid)"), {"p": str(portfoy_id)}).first()
    if r is None:
        raise BildirimYok("Portföy bulunamadı.")
    return {"id": str(r.id), "ad": r.ad, "tur": r.tur}


def _tr_gun(v: str) -> str:
    d = date.fromisoformat(v[:10])
    return f"{d.day:02d}.{d.month:02d}.{d.year}"


# ------------------------------------------------------------------------------------------------ kural değerlendirmeleri
def _program_farki(tenant_id, pid: str, now: datetime, ks: list[dict]) -> tuple[list[dict], dict, list[dict]]:
    from pvquant.services import p6_program_service as prs
    teslim = now.astimezone(ps.IST).date() + timedelta(days=1)
    pen = pb.pencere(teslim, now, ks, pid)
    esik = ps.ayar("fark_esigi_pct", teslim, ks, pid)
    k = prs.karsilastirma(tenant_id, pid, teslim)
    f = pb.fark_degerlendir(k, esik["deger"])
    key = pb.anahtar("program_farki", pid, teslim.isoformat())
    kanit = {**f, "teslim_gunu": teslim.isoformat(), "pencere": {x: pen[x] for x in ("bas_tsi", "son_an_tsi", "son_saat", "profil", "kaynak")}, "esik_kaynagi": esik["kaynak"],
             "calisma": k.get("calisma"), "bildirilen": k.get("bildirilen")}
    if f["durum"] == "asim" and pen["icinde"]:
        oran = str(f["oran_pct"]).replace(".", ",")
        return [{"kural": "program_farki", "anahtar": key, "onem": "uyari", "kanit": kanit,
                 "baslik": f"{_tr_gun(teslim.isoformat())} programında fark %{oran} (eşik %{str(f['esik_pct']).replace('.', ',')}); son bildirim {pen['son_saat']}",
                 "eylem": "Bildirilen programı ve çalışma kaydını karşılaştırın; gerekiyorsa güncel programı kendi piyasa sisteminizden bildirin."}], {}, []
    if f["durum"] == "esik_ici":
        return [], {key: kanit}, []
    return [], {}, ([{"kural": "program_farki", "neden": f["neden"], "teslim_gunu": teslim.isoformat()}] if pen["icinde"] else [])


def _bitisler(tenant_id, pid: str, bugun: date, ks: list[dict]) -> tuple[list[dict], dict[str, dict], int]:
    n = int(ps.ayar("bitis_uyari_gun", bugun, ks, pid)["deger"])
    with tenant_baglami(tenant_id) as s:
        uy = s.execute(text("SELECT u.id, u.plant_id, u.gecerli_bit, p.name AS santral FROM portfoy_uyelik u JOIN plants p ON p.id = u.plant_id "
                            "WHERE u.portfoy_id = CAST(:p AS uuid) AND u.onay_durumu = 'onaylandi'"), {"p": pid}).mappings().all()
        iz = []
        if s.execute(text("SELECT to_regclass('p6_erisim_izni') IS NOT NULL")).scalar():
            iz = s.execute(text("SELECT id, hedef_plant_id, gecerli_bit FROM p6_erisim_izni WHERE tenant_id = CAST(:t AS uuid) AND hedef_portfoy_id = CAST(:p AS uuid) "
                                "AND durum = 'onaylandi'"), {"t": str(tenant_id), "p": pid}).mappings().all()
    ad = {str(r["id"]): r["santral"] for r in uy}
    guncel = {("uyelik", str(r["id"])): r["gecerli_bit"] for r in uy} | {("izin", str(r["id"])): r["gecerli_bit"] for r in iz}
    out = []
    for a in pb.bitis_adaylari([dict(r) for r in uy], [dict(r) for r in iz], bugun, n):
        ne = f"«{ad[a['kimlik']]}» üyeliği" if a["tur"] == "uyelik" else "Bir erişim izni"
        out.append({"kural": "uyelik_bitisi", "anahtar": pb.anahtar("uyelik_bitisi", pid, a["tur"], a["kimlik"], a["bitis"]), "onem": "uyari",
                    "kanit": {**a, "uyari_gun": n}, "baslik": f"{ne} {_tr_gun(a['bitis'])} tarihinde bitiyor ({a['kalan_gun']} gün kaldı)",
                    "eylem": "Sözleşme ya da izin uzatılacaksa yeni bitiş tarihini kaydedin; uzatılmayacaksa işlem gerekmez.",
                    "izinler": [a["kimlik"]] if a["tur"] == "izin" else []})
    return out, guncel, n


def _bant(tenant_id, pid: str, now: datetime) -> tuple[list[dict], dict]:
    from pvquant.services import portfoy_program_service as pp
    from pvquant.services import portfoy_tahmin_service as pt
    with tenant_baglami(tenant_id) as s:
        rows = s.execute(text("SELECT id, hesap_zamani, metrik_json, meta_json FROM dogrulama_sonuc WHERE plant_id IS NULL AND kural = :k AND meta_json->>'portfoy_id' = :p "
                              "ORDER BY hesap_zamani DESC LIMIT 2"), {"k": pt.kapsama_kurali("gun_oncesi"), "p": pid}).mappings().all()
    if not rows:
        return [], {}

    def kapi(r) -> dict:
        m = r["meta_json"] or {}
        return pp.kapi("gun_oncesi", pp.UFUK_GUN, r["metrik_json"], m.get("secim_kurali") or "gun_oncesi", m.get("ufuk_gun"), m.get("gunluk_sinav"))
    son = rows[0]
    eski = (now - son["hesap_zamani"]).total_seconds() > SINAV_AZAMI_YAS_SAAT * 3600
    if eski:
        guncel = pp.kapi("gun_oncesi", pp.UFUK_GUN, None, None, None, None); onceki = kapi(son)["acik"]; parca = ("eski", str(son["id"]))
    else:
        guncel = kapi(son); onceki = kapi(rows[1])["acik"] if len(rows) > 1 else False; parca = (str(son["id"]),)
    d = pb.bant_degerlendir(onceki, guncel)
    if d["durum"] == "dogrulanmis":
        return [], {"sinav_id": str(son["id"]), "hesap_zamani": son["hesap_zamani"].isoformat(timespec="seconds"), "kosul": guncel["kosul"]}
    if d["durum"] != "kayip":
        return [], {}
    return [{"kural": "bant_statusu", "anahtar": pb.anahtar("bant_statusu", pid, *parca), "onem": "bilgi" if d["sinif"] == "eksik" else "uyari",
             "kanit": {"sinif": d["sinif"], "neden": guncel.get("neden"), "sinav_id": str(son["id"]), "sinav_zamani": son["hesap_zamani"].isoformat(timespec="seconds"),
                       "sinav_eski": eski, "sinav_saatlik": guncel.get("sinav_saatlik"), "sinav_gunluk": guncel.get("sinav_gunluk")},
             "baslik": d["metin"], "eylem": "Kapsama sınavını Risk ve program alanından yeniden çalıştırın; koşul sağlanana kadar ileri senaryo tutarı gösterilmez."}], {}


def _dahili(tenant_id, portfoy: dict, now: datetime) -> list[dict]:
    """Yalnız toplayıcı portföyünde, o gün geçerli ve onaylı üyeliği olan, bu kuruluşun kendi santrallerinin olayları (başka kuruluşun olay kaydı erişim izni
    alanları arasında değildir; okunmaz)."""
    if portfoy["tur"] != "toplayici":
        return []
    bugun = now.astimezone(ps.IST).date()
    uy = {str(u["plant_id"]): u for u in pv.uyeler(tenant_id, portfoy["id"], bugun) if u.get("onay_durumu") == "onaylandi"}
    if not uy:
        return []
    with tenant_baglami(tenant_id) as s:
        rows = s.execute(text("SELECT id, plant_id, tur, baslangic, bitis, etkilenen_kw, durum FROM olay WHERE plant_id = ANY(CAST(:ids AS uuid[])) AND durum <> 'iptal' "
                              "AND baslangic >= :a AND baslangic <= :b ORDER BY baslangic, id"),
                         {"ids": list(uy), "a": now - timedelta(days=OLAY_PENCERE_GUN), "b": now + timedelta(days=OLAY_PENCERE_GUN)}).mappings().all()
    out = []
    for r in rows:
        u = uy[str(r["plant_id"])]
        d = pb.dahili_degerlendir(dict(r), u.get("capacity_kwp"), now)
        if d is None:
            continue
        ustu = d["sinif"] == "esik_ustu"
        out.append({"kural": "dahili_bilgi", "anahtar": pb.anahtar("dahili_bilgi", portfoy["id"], str(r["id"])), "onem": "uyari" if ustu else "bilgi",
                    "kanit": {"olay_id": str(r["id"]), "plant_id": str(r["plant_id"]), "santral": u.get("santral"), "olay_turu": r["tur"],
                              "baslangic": r["baslangic"].astimezone(ps.IST).isoformat(timespec="minutes"), **{k: d[k] for k in ("sinif", "etkilenen_mw", "esik_mw", "son_an_tsi", "sure_dk")}},
                    "baslik": ("Eşik üstü olay: kamuya açıklanmadıysa 60 dakika içinde açıklama değerlendirmesi" if ustu else "Eşik altı olay: dâhilî bilgi değerlendirmesi gerekli"),
                    "eylem": d["metin"]})
    return out


# ------------------------------------------------------------------------------------------------ tarama
def _alicilar(s, hedef_rol: str) -> list[str]:
    rows = s.execute(text("SELECT email, role FROM users WHERE aktif ORDER BY email")).fetchall()
    return [r.email for r in rows if pb.gorur(r.role, hedef_rol)]


def _ilet(posta, alicilar: list[str], konu: str, govde: str) -> int:
    n = 0
    for kime in alicilar:
        try:
            n += 1 if posta(kime, konu, govde) else 0
        except Exception:   # noqa: BLE001 — bilinçli: taşıyıcı hatası taramayı durdurmaz
            log.warning("p6 bildirim iletisi taşıyıcıya verilemedi")
    return n


def tara(tenant_id, portfoy_id, simdi: datetime | None = None, posta=None) -> dict:
    """Portföyün aday kurallarını bir kez değerlendirir. Döner: yeni / süren / yeniden açılan / düzelen sayıları ve değerlendirilemeyen kurallar."""
    if not p6_ayar.sentetik_profil_acik():
        return {"etkin": False, "neden": KAPALI_NOTU, "yeni": 0, "suren": 0, "yeniden": 0, "duzelen": 0, "ileti": 0, "degerlendirilemeyen": []}
    now = _simdi(simdi); pid = str(portfoy_id)
    portfoy = _portfoy(tenant_id, pid)
    ks = p6_saat_service.kayitlar(tenant_id, pid)
    bugun = now.astimezone(ps.IST).date()
    adaylar: list[dict] = []; saglikli: dict[str, dict] = {}; eksik: list[dict] = []
    a, sag, ek = _program_farki(tenant_id, pid, now, ks); adaylar += a; saglikli |= sag; eksik += ek
    bitis, guncel_bitis, uyari_gun = _bitisler(tenant_id, pid, bugun, ks); adaylar += bitis
    bant, bant_saglikli = _bant(tenant_id, pid, now); adaylar += bant
    adaylar += _dahili(tenant_id, portfoy, now)
    tasiyici = posta or TASIYICI
    ozet = {"etkin": True, "yeni": 0, "suren": 0, "yeniden": 0, "duzelen": 0, "ileti": 0, "degerlendirilemeyen": eksik, "tarama_zamani": now.astimezone(timezone.utc).isoformat(timespec="seconds")}
    kuyruk: list[tuple] = []
    with tenant_baglami(tenant_id) as s:
        gorulen = set()
        for ad in adaylar:
            gorulen.add(ad["anahtar"])
            hedef = pb.HEDEF_ROL[ad["kural"]]
            kanit = json.dumps({**ad["kanit"], "eylem": ad["eylem"]}, ensure_ascii=False, default=str)
            yeni_id = s.execute(text("INSERT INTO p6_bildirim(tenant_id, portfoy_id, kural, anahtar, onem, baslik, kanit_json, hedef_rol, ilk_gorulme, son_gorulme) "
                                     "VALUES(CAST(:t AS uuid), CAST(:p AS uuid), :k, :a, :o, :b, CAST(:j AS jsonb), :h, :n, :n) ON CONFLICT (tenant_id, anahtar) DO NOTHING RETURNING id"),
                                {"t": str(tenant_id), "p": pid, "k": ad["kural"], "a": ad["anahtar"], "o": ad["onem"], "b": ad["baslik"][:300], "j": kanit, "h": hedef, "n": now}).scalar()
            if yeni_id is not None:
                bid, tur = str(yeni_id), "yeni"
            else:
                r = s.execute(text("SELECT id, durum FROM p6_bildirim WHERE anahtar = :a FOR UPDATE"), {"a": ad["anahtar"]}).first()
                bid = str(r.id)
                if r.durum == "duzeldi" and ad["kural"] == "dahili_bilgi":
                    continue                                        # kullanıcı kararıyla kapandı: tarama yeniden açmaz
                tur = "yeniden" if r.durum == "duzeldi" else "suren"
                s.execute(text("UPDATE p6_bildirim SET son_gorulme = :n, gorulme_sayisi = gorulme_sayisi + 1, onem = :o, baslik = :b, kanit_json = CAST(:j AS jsonb), durum = 'acik', "
                               "duzelme_zamani = NULL, duzelme_kaniti_json = NULL WHERE id = :i"), {"n": now, "o": ad["onem"], "b": ad["baslik"][:300], "j": kanit, "i": r.id})
            ozet[tur] += 1
            if tur == "suren":
                continue                                            # aynı olay: yeni ileti ve yeni webhook olayı YOK
            if tasiyici is not None:
                konu, govde = pb.eposta_metni(ad["kural"], portfoy["ad"], ad["baslik"])
                n = _ilet(tasiyici, _alicilar(s, hedef), konu, govde)
                if n:
                    s.execute(text("UPDATE p6_bildirim SET ileti_sayisi = ileti_sayisi + 1 WHERE id = CAST(:i AS uuid)"), {"i": bid})
                    ozet["ileti"] += n
            kuyruk.append((str(uuid.uuid5(uuid.UUID(bid), now.isoformat())), ad.get("izinler") or []))
        for r in s.execute(text("SELECT id, kural, anahtar, kanit_json FROM p6_bildirim WHERE portfoy_id = CAST(:p AS uuid) AND durum = 'acik' FOR UPDATE"), {"p": pid}).fetchall():
            if r.anahtar in gorulen or r.kural == "dahili_bilgi":
                continue
            kn = r.kanit_json or {}; kanit = None
            if r.kural == "program_farki":
                kanit = saglikli.get(r.anahtar)
            elif r.kural == "bant_statusu":
                kanit = bant_saglikli or None
            elif r.kural == "uyelik_bitisi":
                anahtar_ = (kn.get("tur"), kn.get("kimlik"))
                if anahtar_ in guncel_bitis:
                    yeni_bit = guncel_bitis[anahtar_]
                    if yeni_bit is None or (yeni_bit.isoformat() != kn.get("bitis") and (yeni_bit - bugun).days > uyari_gun):   # eşik ayarı değişti diye düzelme YAZILMAZ
                        kanit = {"yeni_bitis": yeni_bit.isoformat() if yeni_bit else None, "onceki_bitis": kn.get("bitis")}
            if kanit:
                s.execute(text("UPDATE p6_bildirim SET durum = 'duzeldi', duzelme_zamani = :n, duzelme_kaniti_json = CAST(:j AS jsonb) WHERE id = :i"),
                          {"n": now, "j": json.dumps(kanit, ensure_ascii=False, default=str), "i": r.id})
                ozet["duzelen"] += 1
    if kuyruk:
        try:
            from pvquant.services import p6_webhook_service as wh
        except ModuleNotFoundError:
            wh = None                                               # 6.7 yaması uygulanmamışsa bildirimler tek başına çalışır
        if wh is not None and "webhook" in p6_ayar.moduller():
            for olay_kimligi, izinler in kuyruk:
                wh.kuyrukla(tenant_id, pid, "portfoy.uyari", olay_kimligi, now, izinler)
    return ozet


# ------------------------------------------------------------------------------------------------ panel ve karar
def _satir(r, now: datetime) -> dict:
    k = dict(r.kanit_json or {}); eylem = k.pop("eylem", None)
    d = {"id": str(r.id), "kural": r.kural, "kural_adi": pb.KURAL_AD[r.kural], "durum": r.durum, "onem": r.onem, "baslik": r.baslik, "eylem": eylem, "kanit": k,
         "hedef_rol": r.hedef_rol, "kamuya_aciklandi": r.kamuya_aciklandi, "ilk_gorulme": r.ilk_gorulme.isoformat(timespec="seconds"),
         "son_gorulme": r.son_gorulme.isoformat(timespec="seconds"), "gorulme_sayisi": int(r.gorulme_sayisi), "ileti_sayisi": int(r.ileti_sayisi),
         "duzelme_zamani": r.duzelme_zamani.isoformat(timespec="seconds") if r.duzelme_zamani else None, "duzelme_kaniti": r.duzelme_kaniti_json,
         "kaynak": "PVQuant portföy taraması (aday kural)"}
    if r.kural == "dahili_bilgi":
        d["kamuya_aciklandi_adi"] = {None: "değerlendirilmedi", True: "evet", False: "hayır"}[r.kamuya_aciklandi]
        if k.get("son_an_tsi") and r.durum == "acik":
            kalan = int((datetime.fromisoformat(k["son_an_tsi"]) - now).total_seconds() // 60)
            d["geri_sayim"] = {"son_an_tsi": k["son_an_tsi"], "kalan_dk": kalan, "gecti": kalan < 0, "sure_dk": k.get("sure_dk")}
    return d


def liste(tenant_id, aktor: dict | None, portfoy_id, durum: str | None = None, simdi: datetime | None = None, n: int = 100) -> dict:
    """Panel listesi: kullanıcı yalnız rolünün hedeflendiği bildirimleri görür (dâhilî bilgi yalnız yöneticiye)."""
    now = _simdi(simdi); pid = str(portfoy_id)
    teslim = now.astimezone(ps.IST).date() + timedelta(days=1)
    ks = p6_saat_service.kayitlar(tenant_id, pid)
    ust = {"etkin": p6_ayar.sentetik_profil_acik(), "hatirlaticilar": pb.hatirlaticilar(teslim, ks, pid),
           "ayarlar": {ad: ps.ayar(ad, teslim, ks, pid) for ad in ("fark_esigi_pct", "bitis_uyari_gun")}, "payda_adi": pb.PAYDA_ADI,
           "kurallar": [{"kod": k, "ad": v, "hedef_rol": pb.HEDEF_ROL[k]} for k, v in pb.KURAL_AD.items()], "kararlar": [{"kod": k, "ad": v} for k, v in pb.KARARLAR.items()],
           "not": pb.ADAY_NOTU + " Tarama istek üzerine çalışır; zamanlanmış iş eklenmedi. E-posta taşıyıcısı bağlı değil: bildirimler yalnız bu panelde görünür."}
    if not ust["etkin"]:
        return {**ust, "neden": KAPALI_NOTU, "bildirimler": []}
    if durum not in (None, "", "acik", "duzeldi"):
        raise pb.BildirimHatasi("durum acik ya da duzeldi olmalı")
    with tenant_baglami(tenant_id) as s:
        rows = s.execute(text("SELECT * FROM p6_bildirim WHERE portfoy_id = CAST(:p AS uuid) AND (CAST(:d AS text) IS NULL OR durum = :d) ORDER BY (durum = 'acik') DESC, son_gorulme DESC, id "
                              "LIMIT :n"), {"p": pid, "d": durum or None, "n": max(1, min(int(n), 500))}).fetchall()
    rol = (aktor or {}).get("role")
    return {**ust, "bildirimler": [_satir(r, now) for r in rows if pb.gorur(rol, r.hedef_rol)]}


def karar_yaz(tenant_id, aktor: dict, portfoy_id, bildirim_id, karar: str, aciklama_zamani: str | None = None, dbp_bildirim_id: str | None = None,
              not_: str | None = None, simdi: datetime | None = None) -> dict:
    """Dâhilî bilgi bildirimi için kullanıcı kararı (yalnız yönetici). «aciklandi» ve «dahili_bilgi_degil» kaydı kanıtla kapatır; «degerlendiriliyor» açık bırakır.
    Eşik üstü olay «dâhilî bilgi değil» diye kapatılamaz. PVQuant açıklama yapmaz; kullanıcının beyanını kaydeder."""
    if not aktor or aktor.get("role") != "admin" or not aktor.get("sub"):
        raise BildirimYetki("Dâhilî bilgi kararını yalnız yönetici kaydeder.")
    if not p6_ayar.sentetik_profil_acik():
        raise BildirimCakisma(KAPALI_NOTU)
    if karar not in pb.KARARLAR:
        raise pb.BildirimHatasi("karar " + ", ".join(pb.KARARLAR) + " içinden olmalı")
    now = _simdi(simdi); n = (not_ or "").strip()
    if len(n) > 300:
        raise pb.BildirimHatasi("Not en çok 300 karakter olabilir.")
    az = None; dbp = None
    if karar == "aciklandi":
        try:
            az = datetime.fromisoformat(str(aciklama_zamani))
        except (TypeError, ValueError):
            raise pb.BildirimHatasi("Açıklama zamanı (tarih ve saat) zorunludur.") from None
        az = az if az.tzinfo is not None else az.replace(tzinfo=ps.IST)
        if az > now + timedelta(minutes=5):
            raise pb.BildirimHatasi("Açıklama zamanı gelecekte olamaz.")
        if dbp_bildirim_id not in (None, ""):
            try:
                dbp = str(uuid.UUID(str(dbp_bildirim_id)))
            except ValueError:
                raise pb.BildirimHatasi("Platform bildirim kimliği UUID olmalı.") from None
    with tenant_baglami(tenant_id, aktor["sub"]) as s:
        r = s.execute(text("SELECT id, kural, durum, kanit_json FROM p6_bildirim WHERE id = CAST(:i AS uuid) AND portfoy_id = CAST(:p AS uuid) FOR UPDATE"),
                      {"i": str(bildirim_id), "p": str(portfoy_id)}).first()
        if r is None:
            raise BildirimYok("Bildirim bulunamadı.")
        if r.kural != "dahili_bilgi":
            raise pb.BildirimHatasi("Karar yalnız dâhilî bilgi bildirimine yazılır; diğer bildirimler kanıtla düzelir.")
        if r.durum != "acik":
            raise BildirimCakisma("Bu bildirim için karar zaten kaydedildi.")
        if karar == "dahili_bilgi_degil" and (r.kanit_json or {}).get("sinif") == "esik_ustu":
            raise pb.BildirimHatasi("Eşik üstü olay «dâhilî bilgi değil» diye kapatılamaz; açıklama zamanını kaydedin ya da değerlendirmeyi sürdürün.")
        kanit = {"karar": karar, "karar_adi": pb.KARARLAR[karar], "karar_veren_id": str(aktor["sub"]), "karar_zamani": now.astimezone(timezone.utc).isoformat(timespec="seconds"),
                 "aciklama_zamani": az.astimezone(ps.IST).isoformat(timespec="minutes") if az else None, "dbp_bildirim_id": dbp, "not": n or None, "beyan": True}
        if karar == "degerlendiriliyor":
            s.execute(text("UPDATE p6_bildirim SET kamuya_aciklandi = false, duzelme_kaniti_json = CAST(:j AS jsonb) WHERE id = :i"), {"j": json.dumps(kanit, ensure_ascii=False), "i": r.id})
        else:
            s.execute(text("UPDATE p6_bildirim SET kamuya_aciklandi = :k, durum = 'duzeldi', duzelme_zamani = :n, duzelme_kaniti_json = CAST(:j AS jsonb) WHERE id = :i"),
                      {"k": karar == "aciklandi", "n": now, "j": json.dumps(kanit, ensure_ascii=False), "i": r.id})
    pv._iz("p6.bildirim.karar", tenant_id, aktor, "p6_bildirim", str(bildirim_id), {"karar": karar})
    return next(b for b in liste(tenant_id, aktor, portfoy_id, None, now, 500)["bildirimler"] if b["id"] == str(bildirim_id))
